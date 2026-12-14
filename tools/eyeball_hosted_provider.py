"""OpenAI Responses transport for the isolated synthetic benchmark."""
import json
import time
from urllib.request import ProxyHandler, Request, build_opener

MODEL = 'gpt-6-luna'
ORIGIN = 'https://api.openai.com'
MAX_REQUESTS = 48
MAX_INPUT = 16_384
MAX_OUTPUT = 600
GENERATION = {'max_output_tokens': MAX_OUTPUT, 'reasoning': {'effort': 'none'},
              'service_tier': 'default', 'stream': True, 'store': False}


class HostedEvaluation:
    """Keep one request budget across all turns and stop on a transport failure."""

    def __init__(self, key, project_id):
        from chat.providers import NoRedirect

        self.headers = {'Authorization': 'Bearer ' + key, 'OpenAI-Project': project_id,
                        'Content-Type': 'application/json'}
        self.opener = build_opener(ProxyHandler({}), NoRedirect())
        self.request_count = 0
        self.halted = False
        self.calls = []

    def verify_model(self):
        from chat.providers import open_response

        request = Request(f'{ORIGIN}/v1/models/{MODEL}', headers=self.headers)
        with open_response(self.opener, request, 5) as response:
            data = json.loads(response.read(8193))
        if not isinstance(data, dict) or data.get('id') != MODEL:
            raise ValueError('Unexpected hosted model metadata.')

    def stream(self, messages):
        from chat.providers import ChatEvent, bounded_lines, open_response

        if self.halted:
            raise ValueError('This hosted run already stopped.')
        self.halted = True
        if self.request_count >= MAX_REQUESTS:
            raise ValueError('Hosted request budget exhausted.')

        if any(message.get('role') not in {'system', 'user', 'assistant'}
               or not isinstance(message.get('content'), str) for message in messages):
            raise ValueError('Hosted evaluation accepts text messages only.')
        inputs = [{'role': message['role'], 'content': message['content']} for message in messages]
        payload = json.dumps({'model': MODEL, 'input': inputs, 'tools': [],
                              'truncation': 'disabled', **GENERATION},
                             ensure_ascii=False).encode('utf-8')
        # Budget one token per serialized byte plus a reserve for API framing.
        input_estimate = len(payload) + 512
        if input_estimate > MAX_INPUT:
            raise ValueError('Hosted input allowance exceeded.')

        self.request_count += 1
        call = {'request': self.request_count, 'conservative_input_estimate': input_estimate}
        self.calls.append(call)
        request = Request(f'{ORIGIN}/v1/responses', data=payload, headers=self.headers)
        started = time.monotonic()
        with open_response(self.opener, request, 10) as response:
            for line in bounded_lines(response, started, 90):
                if not line.startswith(b'data:'):
                    continue
                record = json.loads(line.removeprefix(b'data:').strip())
                event = record.get('type')
                if event in {'response.output_text.delta', 'response.refusal.delta'}:
                    content = record.get('delta')
                    if isinstance(content, str) and content:
                        call.setdefault('first_content_s', time.monotonic() - started)
                        if event == 'response.refusal.delta':
                            call['provider_refusal'] = True
                        yield ChatEvent('delta', {'text': content})
                elif event in {'response.completed', 'response.incomplete', 'response.failed'}:
                    result = record.get('response', {})
                    usage = result.get('usage') or {}
                    call['provider_elapsed_s'] = time.monotonic() - started
                    call['status'] = event
                    for field in ('input_tokens', 'output_tokens', 'total_tokens'):
                        value = usage.get(field)
                        if type(value) is int:
                            call[field] = value
                    if (event != 'response.completed' or result.get('model') != MODEL
                            or result.get('service_tier') not in {'default', None}
                            or not 0 < call.get('input_tokens', 0) <= MAX_INPUT
                            or not 0 <= call.get('output_tokens', -1) <= MAX_OUTPUT):
                        raise ValueError('Hosted completion failed identity, usage, or completion checks.')
                    self.halted = False
                    yield ChatEvent('done', {})
                    return
                elif event == 'error':
                    raise ValueError('Hosted evaluator returned an error.')
        raise ValueError('Hosted stream ended without a completed response.')
