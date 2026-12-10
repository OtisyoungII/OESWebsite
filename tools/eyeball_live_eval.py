"""Run synthetic ChatService qualification against a dedicated local Ollama."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler

CASES = Path(__file__).with_name('eyeball_intelligence_cases.json')
MODEL = 'llama3.2:latest'
LOCAL_PORT = 11435
LOCAL_URL = f'http://127.0.0.1:{LOCAL_PORT}'
OUTPUT_LIMIT = 600


def command_output(command):
    try:
        return subprocess.check_output(command, text=True, timeout=3,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def mac_memory(vm_stat, swap_usage):
    if not vm_stat:
        return None
    page_size = re.search(r'page size of (\d+) bytes', vm_stat)
    if not page_size:
        return None
    counters = {}
    for label in ('Pages free', 'Pages occupied by compressor', 'Swapins', 'Swapouts'):
        match = re.search(rf'^{label}:\s+(\d+)\.', vm_stat, re.MULTILINE)
        if match:
            counters[label] = int(match.group(1))
    return {'page_size_bytes': int(page_size[1]), 'page_counters': counters,
            'swap_usage': swap_usage}


def resource_sample():
    sample = {'platform': sys.platform, 'logical_cpus': os.cpu_count(),
              'process_cpu_seconds': time.process_time()}
    if hasattr(os, 'getloadavg'):
        sample['load_average'] = os.getloadavg()
    if sys.platform == 'darwin':
        sample['unified_memory_bytes'] = command_output(['/usr/sbin/sysctl', '-n', 'hw.memsize'])
        sample['memory_pressure_level'] = command_output(
            ['/usr/sbin/sysctl', '-n', 'kern.memorystatus_vm_pressure_level'])
        sample['mac_memory'] = mac_memory(
            command_output(['/usr/bin/vm_stat']),
            command_output(['/usr/sbin/sysctl', '-n', 'vm.swapusage']))
    elif sys.platform == 'win32':
        sample['nvidia_used_total_mib_util_percent'] = command_output(
            ['nvidia-smi', '--query-gpu=memory.used,memory.total,utilization.gpu',
             '--format=csv,noheader,nounits'])
    elif sys.platform.startswith('linux'):
        try:
            fields = ('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'SwapFree:')
            sample['linux_memory_kib'] = {
                name.rstrip(':'): int(amount)
                for name, amount, *_ in (
                    line.split() for line in Path('/proc/meminfo').read_text().splitlines())
                if name in fields
            }
        except (OSError, ValueError):
            sample['linux_memory_kib'] = None
    return sample


def read_ollama_metadata(endpoint):
    from chat.providers import NoRedirect, open_response

    opener = build_opener(ProxyHandler({}), NoRedirect())
    with open_response(opener, Request(LOCAL_URL + endpoint), 3) as response:
        raw = response.read(1048577)
    if len(raw) > 1048576:
        raise ValueError('Ollama metadata exceeded the response limit.')
    return json.loads(raw)


def verify_ollama(expected_version, expected_digest):
    version = read_ollama_metadata('/api/version')
    if not isinstance(version, dict) or version.get('version') != expected_version:
        raise ValueError('Ollama version does not match the expected version.')
    inventory = read_ollama_metadata('/api/tags')
    models = inventory.get('models') if isinstance(inventory, dict) else None
    if not isinstance(models, list):
        raise ValueError('Ollama model inventory is invalid.')
    matches = [model for model in models if isinstance(model, dict) and model.get('name') == MODEL]
    if len(matches) != 1:
        raise ValueError(f'Ollama inventory must contain exactly one {MODEL} entry.')
    digest = matches[0].get('digest')
    if not isinstance(digest, str) or digest.removeprefix('sha256:') != expected_digest:
        raise ValueError('Ollama model digest does not match the expected digest.')
    details = matches[0].get('details')
    if not isinstance(details, dict) or details.get('quantization_level') != 'Q4_K_M':
        raise ValueError('Ollama model quantization must be Q4_K_M.')
    return {'version': expected_version, 'model': MODEL, 'digest': 'sha256:' + expected_digest,
            'quantization': 'Q4_K_M'}


def source_revision(source):
    if not (source / '.git').exists():
        return None
    return command_output(['git', '-C', str(source), 'rev-parse', '--verify', 'HEAD'])


class EvaluationProvider:
    def __init__(self, fixture):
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
                           'options': {'num_ctx': CONTEXT_BUDGET, 'num_predict': OUTPUT_LIMIT}}).encode()
        req = Request(LOCAL_URL + '/api/chat', data=data,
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


def evaluate(case, fixture):
    from chat.capabilities import CapabilityRegistry, CapabilityResult
    from chat.service import ChatService

    events = []
    requests = []

    class NoNetworkLookup(CapabilityRegistry):
        def invoke(self, profile, name, request):
            requests.append(name)
            return CapabilityResult(False, (), 'unavailable')

    provider = EvaluationProvider(fixture)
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
    p.add_argument('--expected-ollama-version')
    p.add_argument('--expected-model-digest')
    p.add_argument('--case', action='append', default=[])
    args = p.parse_args()
    if not args.fixture:
        if not args.confirmed_isolation or args.port != LOCAL_PORT:
            p.error(f'Live mode requires explicit isolation on loopback port {LOCAL_PORT}.')
        digest = (args.expected_model_digest or '').removeprefix('sha256:')
        if not args.expected_ollama_version or not re.fullmatch(r'[0-9a-f]{64}', digest):
            p.error('Live mode requires the expected Ollama version and full model digest.')
    source = args.source.resolve()
    if not (source / 'chat' / 'service.py').is_file():
        p.error('Source must be an OESWebsite checkout or exported revision.')
    revision = source_revision(source)
    if not args.fixture and revision is None:
        p.error('Live mode requires a Git checkout with a recorded source revision.')
    sys.path.insert(0, str(source))
    from chat.worker_protocol import CONTEXT_BUDGET

    fixture_data = CASES.read_bytes()
    cases = json.loads(fixture_data)
    requested = set(args.case)
    if requested - {case['id'] for case in cases}:
        p.error('Unknown case ID.')
    metadata = {'fixture': args.fixture, 'source': str(source), 'source_revision': revision,
                'fixture_sha256': hashlib.sha256(fixture_data).hexdigest(),
                'generation': {'model': MODEL, 'num_ctx': CONTEXT_BUDGET,
                               'num_predict': OUTPUT_LIMIT, 'stream': True}}
    if not args.fixture:
        try:
            metadata['ollama'] = verify_ollama(args.expected_ollama_version, digest)
        except (OSError, ValueError) as error:
            p.error(f'Ollama verification failed: {error}')
        metadata['resources_before_run'] = resource_sample()
    with args.output.open('x', encoding='utf8') as output:
        for case in cases:
            if requested and case['id'] not in requested:
                continue
            result = evaluate(case, args.fixture)
            result.update(metadata, end_utc=datetime.now(timezone.utc).isoformat())
            if not args.fixture:
                resources = resource_sample()
                result['resources_after'] = resources
                result['gpu_after_used_total_mib_util_percent'] = resources.get(
                    'nvidia_used_total_mib_util_percent')
            output.write(json.dumps(result, ensure_ascii=False) + '\n')
            output.flush()
            if not args.fixture and ('error' in result['sse'] or 'done' not in result['sse']):
                raise SystemExit('Stopped on incomplete or failed stream; no retry.')


if __name__ == '__main__':
    main()
