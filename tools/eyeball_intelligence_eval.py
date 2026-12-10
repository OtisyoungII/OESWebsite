"""Synthetic Eyeball benchmark. Run python -m tools.eyeball_intelligence_eval."""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from chat.situation import SituationAnalyzer, response_contract

CASES = Path(__file__).with_name('eyeball_intelligence_cases.json')


def evaluate():
    analyzer = SituationAnalyzer()
    results = []
    for case in json.loads(CASES.read_text(encoding='utf-8')):
        history = case.get('history', [])
        start = perf_counter_ns()
        state, continuity = analyzer.analyze(case['message'], history, {})
        contract = response_contract(state, continuity)
        elapsed = perf_counter_ns() - start
        results.append({
            'id': case['id'],
            'category': case['category'],
            'action': state.response_action,
            'grounding': state.grounding_mode,
            'expected': case.get('action'),
            'pass': (state.response_action == case['action'] if 'action' in case else None),
            'contract_bytes': len(contract.encode('utf-8')),
            'routing_us': round(elapsed / 1000, 2),
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    rows = evaluate()
    scored = [row for row in rows if row['pass'] is not None]
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        print(f'{len(rows)} cases; {sum(r["pass"] for r in scored)}/{len(scored)} routing assertions')
        print(f'Median local classification and contract: {median(r["routing_us"] for r in rows):.2f} us')
        for row in scored:
            if not row['pass']:
                print(f'{row["id"]}: expected {row["expected"]}, got {row["action"]}')
    return int(any(not row['pass'] for row in scored))


if __name__ == '__main__':
    raise SystemExit(main())
