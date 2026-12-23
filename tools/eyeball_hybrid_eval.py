"""Reuse the pinned Eyeball conversation evaluator for hybrid qualification.

Default: deterministic delayed transports (no network). Live opt-in requires
a reviewed clean SHA, isolated local listener, credit and owner confirmation.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import statistics
import sys
import time
from urllib.request import build_opener, ProxyHandler

from . import eyeball_conversation_eval as base
from . import eyeball_hosted_provider as hosted


def fixture(delay):
    from chat.providers import ChatEvent

    class Provider:
        def stream(self, messages):
            time.sleep(delay)
            yield ChatEvent('delta', {'text': 'I can help think through that question.'})
            yield ChatEvent('done', {})
    return Provider()


def percentile(values, fraction):
    import math
    return sorted(values)[max(0, math.ceil(len(values) * fraction) - 1)] if values else None


def local_residency():
    from chat.providers import NoRedirect
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open('http://127.0.0.1:11435/api/ps', timeout=.25) as response:
            data = json.loads(response.read(1_048_576))
        return 'resident' if any(m.get('name') == base.MODEL for m in data['models']) else 'unloaded'
    except (OSError, ValueError, KeyError, TypeError):
        return 'unknown'


def run(args):
    from .eyeball_hybrid_provider import HybridEvaluation
    raw = base.CASES.read_bytes()
    # Test the exact original, reviewed suite, plus the reported greeting.
    if sha256(raw).hexdigest() != base.HOSTED_SUITE:
        raise ValueError('Unexpected synthetic suite hash')
    cases = json.loads(raw) + [{'id': 'reported-greeting', 'turns': ['hi u quirky eyeball']}]
    revision = base.command_output('git', '-C', str(args.source), 'rev-parse', 'HEAD')
    if args.live:
        if (args.source != Path(__file__).resolve().parents[1]
                or not args.confirmed_isolation or not args.confirmed_credit_coverage
                or not args.authorized_hosted_run or revision != args.reviewed_sha
                or base.command_output('git', '-C', str(args.source), 'status', '--porcelain') != ''
                or not re.fullmatch(r'[a-f0-9]{40}', args.reviewed_sha or '')
                or not re.fullmatch(r'proj_[A-Za-z0-9_-]+', args.project_id or '')
                or not re.fullmatch(r'[a-f0-9]{64}', args.expected_digest or '')
                or not args.expected_version):
            raise ValueError('Live approvals, reviewed SHA, isolated version/digest and project required')
        key = os.environ.get('OPENAI_API_KEY')
        if not key:
            raise ValueError('No approved evaluation credential')
        base.require_normal_mac_pressure()
        metadata = base.verify_model(11435, args.expected_digest, args.expected_version)
        local = base.EvaluationProvider(11435, False)
        cloud = hosted.HostedEvaluation(key, args.project_id)
        # Only after all operator checks and authorization.
        cloud.verify_model()
    else:
        local = fixture(args.local_delay)
        cloud = fixture(args.hosted_delay)
        metadata = {'local_delay_s': args.local_delay, 'hosted_delay_s': args.hosted_delay}
    provider = HybridEvaluation(local, cloud)
    if args.fixture_local_only:
        # Same policy/evaluator and fixture. Give the baseline no hybrid deadline.
        local.calls = []
        original_stream = local.stream
        def baseline_stream(messages):
            started = time.monotonic()
            call = {'provider': 'local'}
            local.calls.append(call)
            for event in original_stream(messages):
                if event.kind == 'delta':
                    call.setdefault('first_content_s', time.monotonic() - started)
                if event.kind == 'done':
                    call['provider_elapsed_s'] = time.monotonic() - started
                yield event
        local.stream = baseline_stream
        selected_provider = local
    else:
        selected_provider = provider
    rows = []
    with args.output.open('x', encoding='utf-8') as output:
        for sequence in cases:
            history = []
            previous_reserved = provider.reserved_microdollars
            previous_cloud_calls = provider.cloud_count
            sequence_rows = []
            for index, message in enumerate(sequence['turns'], 1):
                if args.live:
                    base.require_normal_mac_pressure()
                residency = local_residency() if args.live else 'simulated'
                result = base.evaluate({'message': message, 'history': history}, selected_provider, 'default')
                result.pop('case')
                result.update(scenario=sequence['id'], turn=index, message=message,
                              fixture=not args.live, revision=revision, metadata=metadata,
                              suite_sha256=sha256(raw).hexdigest(), local_residency_before=residency)
                # Snapshot the call metrics; late local callbacks cannot change the recorded row.
                if args.live:
                    result['resources_after'] = base.resource_sample()
                    base.require_normal_mac_pressure()
                result = json.loads(json.dumps(result))
                rows.append(result)
                sequence_rows.append(result)
                output.write(json.dumps(result) + '\n')
                output.flush()
                history = base.update_history(history, message, result)
                if args.live and ('error' in result['sse'] or provider._cloud_disabled
                                  or getattr(local, 'memory_pressure_blocked', False)):
                    raise ValueError('Live failure; stopped without rerun')
            calls = [c for r in sequence_rows for c in r['provider_calls'] if c['provider'] == 'hosted']
            known = [c for c in calls if 'input_tokens' in c and 'output_tokens' in c]
            # Uncached Standard estimate from the existing evaluation, not invoice data.
            estimated_usd = sum(c['input_tokens'] * .10 + c['output_tokens'] * .50 for c in known) / 1_000_000
            output.write(json.dumps({'conversation': sequence['id'],
                                     'known_usage_calls': len(known),
                                     'estimated_usage_usd': estimated_usd if len(known) == len(calls) and args.live else None,
                                     'reserved_microdollars': provider.reserved_microdollars - previous_reserved,
                                     'hosted_attempts': provider.cloud_count - previous_cloud_calls}) + '\n')
        visible = [r['first_visible_s'] for r in rows if r['first_visible_s'] is not None]
        elapsed = [r['elapsed_s'] for r in rows]
        by_residency = {}
        for label in sorted({r['local_residency_before'] for r in rows}):
            group = [r for r in rows if r['local_residency_before'] == label]
            times = [r['first_visible_s'] for r in group if r['first_visible_s'] is not None]
            by_residency[label] = {'turns': len(group), 'visible': len(times),
                                   'first_visible_p95_s': percentile(times, .95),
                                   'completion_p95_s': percentile([r['elapsed_s'] for r in group], .95)}
        summary = {'by_residency': by_residency, 'turns': len(rows), 'completed': sum('done' in r['sse'] for r in rows),
                   'visible_count': len(visible), 'first_visible_median_s': statistics.median(visible) if visible else None,
                   'first_visible_p95_s': percentile(visible, .95),
                   'completion_p95_s': percentile(elapsed, .95),
                   'under_2s': sum(v <= 2 for v in visible), 'under_5s': sum(v <= 5 for v in visible),
                   'hosted_attempts': provider.cloud_count,
                   'reserved_microdollars': provider.reserved_microdollars,
                   'fixture': not args.live, 'baseline': args.fixture_local_only}
        output.write(json.dumps({'summary': summary}) + '\n')
    print(json.dumps(summary))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--fixture-local-only', action='store_true')
    parser.add_argument('--local-delay', type=float, default=.15)
    parser.add_argument('--hosted-delay', type=float, default=.35)
    parser.add_argument('--confirmed-isolation', action='store_true')
    parser.add_argument('--confirmed-credit-coverage', action='store_true')
    parser.add_argument('--authorized-hosted-run', action='store_true')
    parser.add_argument('--project-id')
    parser.add_argument('--reviewed-sha')
    parser.add_argument('--expected-version')
    parser.add_argument('--expected-digest')
    args = parser.parse_args()
    args.source = args.source.resolve()
    args.output = args.output.resolve()
    if not args.output.parent.is_dir() or base.command_output(
            'git', '-C', str(args.output.parent), 'rev-parse', '--show-toplevel'):
        parser.error('Use an existing output directory outside Git')
    if args.output.exists():
        parser.error('Use a new output filename')
    if args.live and args.fixture_local_only:
        parser.error('Use the existing Ollama evaluator for the live local-only baseline')
    if not 0 <= args.local_delay <= 120 or not 0 <= args.hosted_delay <= 10:
        parser.error('Invalid fixture delay')
    sys.path.insert(0, str(args.source))
    run(args)


if __name__ == '__main__':
    main()
