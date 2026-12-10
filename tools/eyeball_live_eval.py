"""Run synthetic ChatService qualification against a dedicated local Ollama."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler

CASES = Path(__file__).with_name('eyeball_intelligence_cases.json')
MODEL = 'llama3.2:latest'


def gpu_sample():
    try:
        return subprocess.check_output(
            ['nvidia-smi', '--query-gpu=memory.used,memory.total,utilization.gpu',
             '--format=csv,noheader,nounits'], text=True, timeout=3,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


class EvaluationProvider:
    def __init__(self, port, fixture):
        self.port = port
        self.fixture = fixture
        self.calls = []

    def stream(self, messages):
        from chat.providers import ChatEvent, NoRedirect, bounded_lines, open_response
        from chat.worker_protocol import CONTEXT_BUDGET, context_cost

        started = time.monotonic()
        call = {'prompt_bytes': len(messages[0]['content'].encode()),
                'history_messages': len(messages) - 2, 'context_cost': context_cost(messages)}
        self.calls.append(call)
        if self.fixture:
            yield ChatEvent('delta', {'text': 'I can help think through that question.'})
            yield ChatEvent('done', {})
            return

        data = json.dumps({'model': MODEL, 'messages': messages, 'stream': True,
                           'options': {'num_ctx': CONTEXT_BUDGET, 'num_predict': 600}}).encode()
        req = Request(f'http://127.0.0.1:{self.port}/api/chat', data=data,
                      headers={'Content-Type': 'application/json'})
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with open_response(opener, req, 10) as response:
            for line in bounded_lines(response, started, 90):
                record = json.loads(line)
                if record.get('error'):
                    raise ValueError('Ollama evaluation failed')
                content = record.get('message', {}).get('content', '')
                if content:
                    call.setdefault('first_content_s', time.monotonic() - started)
                    yield ChatEvent('delta', {'text': content})
                if record.get('done') is True:
                    for name in ('prompt_eval_count', 'prompt_eval_duration', 'eval_count',
                                 'eval_duration', 'load_duration', 'total_duration'):
                        if type(record.get(name)) is int:
                            call[name] = record[name]
                    if call.get('eval_duration', 0) > 0 and 'eval_count' in call:
                        call['tokens_per_second'] = call['eval_count'] * 1e9 / call['eval_duration']
                    yield ChatEvent('done', {})
                    return
        raise ValueError('Incomplete Ollama stream')


def evaluate(case, port, fixture):
    from chat.capabilities import CapabilityRegistry, CapabilityResult
    from chat.service import ChatService

    events = []
    requests = []

    class NoNetworkLookup(CapabilityRegistry):
        def invoke(self, profile, name, request):
            requests.append(name)
            return CapabilityResult(False, (), 'unavailable')

    provider = EvaluationProvider(port, fixture)
    service = ChatService(provider, capabilities=NoNetworkLookup(),
                          telemetry=lambda event, **fields: events.append(
                              {'event': event, 'outcome': fields.get('outcome'),
                               'reason': fields.get('reason'), 'dimensions': fields.get('dimensions')}))
    started = time.monotonic()
    stream = list(service.stream(case['message'], case.get('history', []), {},
                                 locale=case.get('locale', 'en')))
    return {'case': case, 'output': ''.join(e.data.get('text', '') for e in stream if e.kind == 'delta'),
            'sse': [e.kind for e in stream], 'telemetry': events, 'tool_selection': requests,
            'provider_calls': provider.calls, 'elapsed_s': time.monotonic() - started}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixture', action='store_true')
    p.add_argument('--port', type=int)
    p.add_argument('--confirmed-isolation', action='store_true')
    p.add_argument('--case', action='append', default=[])
    args = p.parse_args()
    if not args.fixture and (not args.confirmed_isolation or args.port not in range(1, 65536)
                             or args.port == 11434):
        p.error('Live mode requires a separately verified loopback Ollama instance, never production port 11434.')
    source = args.source.resolve()
    if not (source / 'chat' / 'service.py').is_file():
        p.error('Source must be an OESWebsite checkout or exported revision.')
    sys.path.insert(0, str(source))
    cases = json.loads(CASES.read_text(encoding='utf8'))
    requested = set(args.case)
    if requested - {case['id'] for case in cases}:
        p.error('Unknown case ID.')
    with args.output.open('x', encoding='utf8') as output:
        for case in cases:
            if requested and case['id'] not in requested:
                continue
            result = evaluate(case, args.port, args.fixture)
            result.update(fixture=args.fixture, source=str(source),
                          end_utc=datetime.now(timezone.utc).isoformat())
            if not args.fixture:
                result['gpu_after_used_total_mib_util_percent'] = gpu_sample()
            output.write(json.dumps(result, ensure_ascii=False) + '\n')
            output.flush()
            if not args.fixture and ('error' in result['sse'] or 'done' not in result['sse']):
                raise SystemExit('Stopped on incomplete or failed stream; no retry.')


if __name__ == '__main__':
    main()
