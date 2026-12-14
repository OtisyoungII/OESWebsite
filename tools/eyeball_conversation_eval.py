"""Run synthetic ChatService qualification with local or authorized hosted inference."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import platform
import re
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler

if __package__:
    from . import eyeball_hosted_provider as hosted
else:
    import eyeball_hosted_provider as hosted

CASES = Path(__file__).with_name('eyeball_conversation_sequences.json')
MODEL = 'llama3.2:latest'
GENERATION = {'num_predict': 600, 'temperature': 0, 'seed': 17}
HOSTED_BASELINE = 'e282b989458a03e27a1a37aa2a9a88d0adbe3460'
HOSTED_CANDIDATE = 'c9ad9609377b171c6142207f7c3a34a8ee5a4f7e'
HOSTED_CONTEXTUAL_PROPOSAL = '489dcc27e8092cf0ce45c56cf9db258ea67813e5'
HOSTED_SUITE = '6dc5ce157739271e132f7622874cdf0bce03cd8ec3a310257feb2a6a36c074f2'


def command_output(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=3,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def mac_pressure_level():
    return command_output('/usr/sbin/sysctl', '-n', 'kern.memorystatus_vm_pressure_level')


def require_normal_mac_pressure():
    if sys.platform == 'darwin':
        level = mac_pressure_level()
        if level != '1':
            raise ValueError(f'Mac memory pressure is not normal (level {level or "unavailable"}).')


def resource_sample():
    sample = {'platform': platform.system(), 'logical_cpus': os.cpu_count(),
              'evaluator_cpu_s': time.process_time()}
    if hasattr(os, 'getloadavg'):
        sample['host_load_average'] = list(os.getloadavg())
    if sys.platform == 'darwin':
        level = mac_pressure_level()
        if level and level.isdecimal():
            sample['mac_memory_pressure_level'] = int(level)
        total = command_output('sysctl', '-n', 'hw.memsize')
        if total and total.isdecimal():
            sample['unified_memory_total_bytes'] = int(total)
        vm = command_output('vm_stat')
        if vm:
            page = re.search(r'page size of (\d+) bytes', vm)
            if page:
                for label, value in re.findall(r'^([^\r\n:]+):\s*(\d+)\.', vm, re.M):
                    if label in {'Pages free', 'Pages speculative', 'Pages occupied by compressor',
                                 'Swapins', 'Swapouts'}:
                        sample.setdefault('vm_stat_pages', {})[label] = int(value)
                sample['vm_page_size_bytes'] = int(page.group(1))
    elif sys.platform.startswith('linux'):
        try:
            text = Path('/proc/meminfo').read_text(encoding='ascii')
        except OSError:
            pass
        else:
            for name, amount in re.findall(r'^(MemTotal|MemAvailable):\s*(\d+) kB', text, re.M):
                sample['host_' + name.lower() + '_bytes'] = int(amount) * 1024
    elif sys.platform == 'win32':
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
                (name, ctypes.c_uint64) for name in ('total_phys', 'available_phys',
                'total_page', 'available_page', 'total_virtual', 'available_virtual',
                'available_extended_virtual')]

        memory = MemoryStatus()
        memory.length = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            sample['host_memtotal_bytes'] = memory.total_phys
            sample['host_memavailable_bytes'] = memory.available_phys
    gpu = command_output('nvidia-smi', '--query-gpu=memory.used,memory.total,utilization.gpu',
                         '--format=csv,noheader,nounits')
    if gpu:
        cards = []
        for line in gpu.splitlines():
            values = [value.strip() for value in line.split(',')]
            if len(values) == 3 and all(value.isdecimal() for value in values):
                cards.append(dict(zip(('used_mib', 'total_mib', 'util_percent'), map(int, values))))
        if cards:
            sample['nvidia_gpus'] = cards
    return sample


def verify_model(port, expected_digest, expected_version):
    from chat.providers import NoRedirect

    opener = build_opener(ProxyHandler({}), NoRedirect())
    base = f'http://127.0.0.1:{port}'
    with opener.open(base + '/api/version', timeout=3) as response:
        version = json.loads(response.read(8192))['version']
    if version != expected_version:
        raise ValueError('Ollama version mismatch')
    with opener.open(base + '/api/tags', timeout=3) as response:
        models = json.loads(response.read(1024 * 1024))['models']
    matches = [model for model in models if model.get('name') == MODEL]
    if len(matches) != 1:
        raise ValueError('Expected installed Ollama model not found')
    model = matches[0]
    digest = model['digest'].removeprefix('sha256:')
    if digest != expected_digest:
        raise ValueError('Ollama model digest mismatch')
    return {'model': MODEL, 'digest': digest, 'ollama_version': version,
            'quantization': model.get('details', {}).get('quantization_level')}


class EvaluationProvider:
    def __init__(self, port, fixture):
        self.port = port
        self.fixture = fixture
        self.calls = []
        self.memory_pressure_blocked = False

    def check_memory_pressure(self):
        if self.memory_pressure_blocked:
            raise ValueError('A previous memory pressure check stopped this turn.')
        try:
            require_normal_mac_pressure()
        except ValueError:
            self.memory_pressure_blocked = True
            raise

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

        self.check_memory_pressure()
        data = json.dumps({'model': MODEL, 'messages': messages, 'stream': True,
                           'options': {'num_ctx': CONTEXT_BUDGET, **GENERATION}}).encode()
        req = Request(f'http://127.0.0.1:{self.port}/api/chat', data=data,
                      headers={'Content-Type': 'application/json'})
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with open_response(opener, req, 10) as response:
            next_pressure_check = time.monotonic() + 2
            for line in bounded_lines(response, started, 90):
                if sys.platform == 'darwin' and time.monotonic() >= next_pressure_check:
                    self.check_memory_pressure()
                    next_pressure_check = time.monotonic() + 2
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


def evaluate(case, provider, architecture):
    from chat.capabilities import CapabilityRegistry, CapabilityResult
    from chat.service import ChatService

    events = []
    requests = []

    class NoNetworkLookup(CapabilityRegistry):
        def invoke(self, profile, name, request):
            requests.append(name)
            return CapabilityResult(False, (), 'unavailable')

    experiment = {}
    if architecture == 'proposal':
        from chat import discovery_experiment
        experiment['discovery_experiment'] = discovery_experiment
    previous_calls = len(provider.calls)
    service = ChatService(provider, capabilities=NoNetworkLookup(),
                          telemetry=lambda event, **fields: events.append(
                              {'event': event, 'outcome': fields.get('outcome'),
                               'reason': fields.get('reason'), 'dimensions': fields.get('dimensions')}),
                          **experiment)
    started = time.monotonic()
    first_visible = None
    stream = []
    for event in service.stream(case['message'], case.get('history', []), {}):
        if first_visible is None and event.kind == 'delta' and event.data.get('text'):
            first_visible = time.monotonic() - started
        stream.append(event)
    return {'case': case, 'output': ''.join(e.data.get('text', '') for e in stream if e.kind == 'delta'),
            'sse': [e.kind for e in stream], 'telemetry': events, 'tool_selection': requests,
            'provider_calls': provider.calls[previous_calls:], 'elapsed_s': time.monotonic() - started,
            'first_visible_s': first_visible,
            'memory_pressure_blocked': getattr(provider, 'memory_pressure_blocked', False),
            'exclude_exchange': any(e.kind == 'done' and e.data.get('history') == 'exclude_exchange'
                                    for e in stream)}



def update_history(history, message, result):
    if 'done' in result['sse'] and result['output'] and not result['exclude_exchange']:
        history.extend([{'role': 'user', 'content': message},
                        {'role': 'assistant', 'content': result['output']}])
    return history[-10:]


def main():
    global MODEL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--architecture', choices=['default', 'proposal'], default='default')
    parser.add_argument('--backend', choices=['ollama', 'openai'], default='ollama')
    parser.add_argument('--model')
    parser.add_argument('--fixture', action='store_true', help='Offline plumbing only')
    parser.add_argument('--confirmed-isolation', action='store_true')
    parser.add_argument('--expected-digest')
    parser.add_argument('--expected-version')
    parser.add_argument('--project-id')
    parser.add_argument('--confirmed-credit-coverage', action='store_true')
    parser.add_argument('--authorized-hosted-run', action='store_true')
    args = parser.parse_args()

    use_hosted = args.backend == 'openai'
    hosted_session = None
    source = args.source.resolve()
    output_path = args.output.resolve()
    if not (source / 'chat' / 'service.py').is_file():
        parser.error('Use a checked-out OESWebsite revision.')
    if not output_path.parent.is_dir() or command_output(
            'git', '-C', str(output_path.parent), 'rev-parse', '--show-toplevel'):
        parser.error('The output directory must exist and be outside any Git checkout.')
    if output_path.exists():
        parser.error('Use a new output filename.')
    if use_hosted and args.model not in (None, hosted.MODEL):
        parser.error(f'The hosted comparison is pinned to {hosted.MODEL}.')
    if use_hosted and not args.fixture and (
            not args.confirmed_isolation or not args.confirmed_credit_coverage
            or not args.authorized_hosted_run
            or not re.fullmatch(r'proj_[A-Za-z0-9_-]+', args.project_id or '')):
        parser.error('Hosted inference requires the isolated project ID, verified credit coverage and owner authorization.')
    if not use_hosted and not args.fixture and (
            not args.confirmed_isolation or not re.fullmatch(r'[a-f0-9]{64}', args.expected_digest or '')
            or not args.expected_version):
        parser.error('Live mode requires isolation confirmation, installed digest and Ollama version.')

    port = 11435
    MODEL = (args.model or 'llama3.2:latest') if not use_hosted else hosted.MODEL
    sys.path.insert(0, str(source))
    from chat.worker_protocol import CONTEXT_BUDGET

    revision = command_output('git', '-C', str(source), 'rev-parse', 'HEAD')
    if not revision or command_output('git', '-C', str(source), 'status', '--porcelain') != '':
        parser.error('Commit changes before recording comparative results.')
    case_bytes = CASES.read_bytes()
    fixture_hash = sha256(case_bytes).hexdigest()
    metadata = {'revision': revision, 'scenarios_sha256': fixture_hash,
                'generation': {'num_ctx': CONTEXT_BUDGET,
                               **(hosted.GENERATION if use_hosted else GENERATION)},
                'architecture': args.architecture, 'fixture': args.fixture,
                'backend': args.backend, 'model': MODEL}
    if use_hosted:
        metadata['comparison'] = 'hosted-model'
        metadata['request_budget'] = hosted.MAX_REQUESTS
        if not args.fixture:
            allowed_revisions = (
                (HOSTED_CANDIDATE, HOSTED_CONTEXTUAL_PROPOSAL) if args.architecture == 'proposal'
                else (HOSTED_BASELINE, HOSTED_CANDIDATE)
            )
            if revision not in allowed_revisions or fixture_hash != HOSTED_SUITE:
                parser.error('Hosted inference requires a reviewed source revision and the pinned synthetic suite.')
            key = os.environ.get('OPENAI_API_KEY')
            if not key:
                parser.error('No credential for the approved evaluation project is available.')
            hosted_session = hosted.HostedEvaluation(key, args.project_id)
            try:
                hosted_session.verify_model()
            except (OSError, ValueError):
                parser.error('Could not verify the hosted model for the designated project.')
    elif not args.fixture:
        try:
            require_normal_mac_pressure()
        except ValueError as error:
            parser.error(str(error))
        try:
            metadata.update(verify_model(port, args.expected_digest, args.expected_version))
        except (OSError, KeyError, TypeError, ValueError):
            parser.error('The isolated listener, digest, or version could not be verified.')

    with output_path.open('x', encoding='utf-8') as output:
        for sequence in json.loads(case_bytes):
            history = []
            for index, message in enumerate(sequence['turns'], 1):
                provider = hosted_session or EvaluationProvider(port, args.fixture)
                result = evaluate({'message': message, 'history': history}, provider, args.architecture)
                result.pop('case')
                result.update(run=metadata, scenario=sequence['id'], turn=index, message=message,
                              end_utc=datetime.now(timezone.utc).isoformat())
                if not args.fixture and not use_hosted:
                    result['resources'] = resource_sample()
                output.write(json.dumps(result, ensure_ascii=False) + '\n')
                output.flush()
                if hosted_session and hosted_session.halted:
                    raise SystemExit('Hosted transport or budget check stopped the run. No retry.')
                if (not args.fixture and not use_hosted and sys.platform == 'darwin'
                        and (result['memory_pressure_blocked']
                             or result['resources'].get('mac_memory_pressure_level') != 1)):
                    raise SystemExit('Stopped after recording the turn because Mac memory pressure could not be confirmed normal.')
                if not args.fixture and ('error' in result['sse'] or 'done' not in result['sse']):
                    raise SystemExit('Incomplete or failed turn. No retry.')
                history = update_history(history, message, result)


if __name__ == '__main__':
    main()
