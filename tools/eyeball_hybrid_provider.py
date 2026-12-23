"""Evaluation-only, single-flight hybrid provider. Never registered by the website.

The policy layer still selects facts and validates each draft; only a complete
draft from one provider leaves this adapter. Late local results are discarded.
"""
import threading
import time

from chat.providers import ChatEvent
from . import eyeball_hosted_provider as hosted


class DraftFlight:
    """Bound memory and outstanding work even when a socket blocks."""
    def __init__(self, provider, messages, call):
        self.done = threading.Event()
        self.abandoned = threading.Event()
        self.result = None
        self.thread = threading.Thread(target=self._run, args=(provider, messages, call),
                                       daemon=True, name='eyeball-hybrid-eval')
        self.thread.start()

    def _run(self, provider, messages, call):
        start = time.monotonic()
        chunks = []
        size = 0
        stream = None
        try:
            stream = provider.stream(messages)
            for event in stream:
                if self.abandoned.is_set():
                    return
                if event.kind == 'delta':
                    text = event.data.get('text')
                    if not isinstance(text, str):
                        return
                    if text:
                        call.setdefault('first_content_s', time.monotonic() - start)
                        size += len(text)
                        if size > 16000 or len(chunks) >= 16000:
                            return
                        chunks.append(text)
                elif event.kind == 'done':
                    if ''.join(chunks).strip():
                        self.result = tuple(chunks)
                    return
                else:
                    return
        except Exception:
            # Do not echo provider exceptions or request text into logs.
            return
        finally:
            try:
                if stream is not None and hasattr(stream, 'close'):
                    stream.close()
            finally:
                call['provider_elapsed_s'] = time.monotonic() - start
                self.done.set()

    def wait(self, seconds):
        if not self.done.wait(max(0, seconds)):
            self.abandoned.set()
            return None, 'deadline'
        if self.result is None:
            return None, 'failed'
        return self.result, 'complete'


class HybridEvaluation:
    """Persistent across a *serialized synthetic suite*, not a web spend ledger.

    Cost reservations are retained on failure/timeout. No retries at transport
    level. At most one hosted attempt per logical ChatService request.
    """
    def __init__(self, local, cloud, *, local_seconds=1.25, turn_seconds=4.75,
                 max_requests=24, max_reservation_microdollars=150_000):
        if not 0 < local_seconds < turn_seconds <= 5:
            raise ValueError('Invalid latency envelope')
        if not 0 < max_requests <= hosted.MAX_REQUESTS or not 0 < max_reservation_microdollars <= 1_000_000:
            raise ValueError('Invalid cost envelope')
        self.local, self.cloud = local, cloud
        self.local_seconds, self.turn_seconds = local_seconds, turn_seconds
        self.max_requests = max_requests
        self.max_reservation = max_reservation_microdollars
        # Prior evaluator's conservative rates: $0.275/$0.55 per million.
        # Integer microdollars, rounded up. Fixed maximum input/output envelope.
        self.per_request = (hosted.MAX_INPUT * 275 + hosted.MAX_OUTPUT * 550 + 999) // 1000
        self.reserved_microdollars = 0
        self.cloud_count = 0
        self.calls = []
        self._local_flight = None
        self._cloud_flight = None
        self._cloud_disabled = False
        self._trace = None
        self._used_traces = set()
        self._turn_started = None

    def set_trace(self, request_id, attempt):
        if request_id != self._trace:
            self._trace = request_id
            self._turn_started = time.monotonic()
        self.attempt = attempt

    def _remaining(self):
        return self.turn_seconds - (time.monotonic() - self._turn_started)

    def stream(self, messages):
        if self._trace is None:
            raise ValueError('Hybrid requires a traced ChatService request')
        if self._remaining() <= 0:
            raise ValueError('Hybrid turn deadline')
        if self._local_flight is None or self._local_flight.done.is_set():
            call = {'provider': 'local', 'attempt': self.attempt}
            self.calls.append(call)
            self._local_flight = DraftFlight(self.local, messages, call)
            chunks, outcome = self._local_flight.wait(min(self.local_seconds, self._remaining()))
            call['selection'] = outcome
        else:
            chunks, outcome = None, 'local_inflight'
        if chunks is None:
            if (self._cloud_disabled or self._trace in self._used_traces
                    or self.cloud_count >= self.max_requests
                    or self.reserved_microdollars + self.per_request > self.max_reservation
                    or self._remaining() <= 0):
                self.calls.append({'provider': 'none', 'selection': 'fallback_blocked',
                                   'local_outcome': outcome})
                raise ValueError('Hybrid fallback unavailable')
            self._used_traces.add(self._trace)
            self.cloud_count += 1
            self.reserved_microdollars += self.per_request
            call = {'provider': 'hosted', 'attempt': self.attempt,
                    'local_outcome': outcome, 'reserved_microdollars': self.per_request}
            self.calls.append(call)
            self._cloud_flight = DraftFlight(self.cloud, messages, call)
            chunks, outcome = self._cloud_flight.wait(self._remaining())
            call['selection'] = outcome
            if chunks is None:
                # An ambiguous billed call is never replayed. Halt hosted for this run.
                self._cloud_disabled = True
                raise ValueError('Hybrid hosted attempt failed')
            # HostedEvaluation records completed provider usage without prompt text.
            usage = getattr(self.cloud, 'calls', [])
            if usage:
                for name in ('input_tokens', 'output_tokens', 'total_tokens', 'provider_refusal'):
                    if name in usage[-1]:
                        call[name] = usage[-1][name]
        if self._remaining() <= 0:
            raise ValueError('Hybrid turn deadline')
        for text in chunks:
            yield ChatEvent('delta', {'text': text})
        yield ChatEvent('done', {})
