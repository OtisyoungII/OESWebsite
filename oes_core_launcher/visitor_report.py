"""Read-only visitor reporting over the existing OES Core telemetry store."""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from .telemetry import _metric_keys

RANGES = ('Lifetime', '24 hours', '7 days', '30 days', 'Custom UTC dates')
PRODUCT_EVENTS = ('product_card_activated', 'external_product_link_activated',
                  'testflight_link_activated', 'web_app_link_activated')


def report_window(selection, now, first='', last=''):
    if selection == 'Lifetime':
        return 0, now + 1
    if selection == RANGES[-1]:
        start, end = date.fromisoformat(first), date.fromisoformat(last)
        if end < start:
            raise ValueError('End date must be on or after start date.')
        stamp = lambda day: int(datetime.combine(day, datetime.min.time(), timezone.utc).timestamp())
        return stamp(start), min(stamp(end) + 86400, now + 1)
    days = {'24 hours': 1, '7 days': 7, '30 days': 30}[selection]
    return now - days * 86400, now + 1


def visitor_report(store, selection, first='', last=''):
    import json

    start, end = report_window(selection, int(store.now()), first, last)
    totals, days, latency = defaultdict(int), defaultdict(int), []
    samples = duration_sum = 0
    complete_start = (start + 86399) // 86400 * 86400
    complete_end = end // 86400 * 86400

    def utc_day(stamp):
        return datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()

    with store.lock, store._db(readonly=True) as db:
        db.execute('BEGIN')
        for row in db.execute(
                'SELECT day,metric,count,duration_count,duration_sum FROM daily_metrics '
                'WHERE day>=? AND day<?', (utc_day(complete_start), utc_day(complete_end))):
            key = row['metric']
            totals[key] += row['count']
            if key == 'website_session_started':
                days[row['day']] += row['count']
            if key == 'response_completed':
                samples += row['duration_count']
                duration_sum += row['duration_sum']

        for row in db.execute(
                'SELECT * FROM events WHERE occurred_at>=? AND occurred_at<? '
                'AND (occurred_at<? OR occurred_at>=?)',
                (start, end, complete_start, complete_end)):
            event = dict(row)
            event['dimensions'] = json.loads(event['dimensions'])
            for key in _metric_keys(event):
                totals[key] += 1
            if event['event_type'] == 'website_session_started':
                days[utc_day(event['occurred_at'])] += 1
            if event['event_type'] == 'response_completed' and event['duration_ms'] is not None:
                samples += 1
                duration_sum += event['duration_ms']

        latency = [row[0] for row in db.execute(
            "SELECT duration_ms FROM events WHERE event_type='response_completed' "
            'AND occurred_at>=? AND occurred_at<? AND duration_ms IS NOT NULL ORDER BY duration_ms',
            (start, end))]
        outcomes = defaultdict(int)
        for accepted, completed, failed, cancelled in db.execute("""
            SELECT MAX(event_type='request_accepted'), MAX(event_type='response_completed'),
                   MAX(event_type='safe_error'), MAX(event_type='request_cancelled')
            FROM events WHERE request_id IS NOT NULL AND occurred_at>=? AND occurred_at<?
              AND event_type IN ('request_accepted','response_completed','safe_error','request_cancelled')
            GROUP BY request_id
            """, (start, end)):
            if accepted:
                state = ('Conflicting terminal events' if completed + failed + cancelled > 1
                         else 'Completed' if completed else 'Safe error' if failed
                         else 'Cancelled' if cancelled else 'No terminal event observed')
                outcomes[state] += 1
        oldest = db.execute('SELECT MIN(occurred_at) FROM events').fetchone()[0]

    def percentile(p):
        return latency[int((len(latency) - 1) * p)] if latency else None

    return {'totals': dict(totals), 'days': sorted(days.items()), 'outcomes': dict(outcomes),
            'coverage_start': oldest, 'partial_days': start % 86400 != 0 or end % 86400 != 0,
            'latency': {'mean_ms': duration_sum // samples if samples else None,
                        'p50_ms': percentile(.5), 'p95_ms': percentile(.95),
                        'samples': len(latency), 'aggregate_samples': samples}}
