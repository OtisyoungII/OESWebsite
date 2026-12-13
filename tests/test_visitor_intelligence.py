from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from oes_core_launcher.telemetry import TelemetryStore
from oes_core_launcher.visitor_report import report_window, visitor_report
from oes_core_launcher.visitor_prototype import Network, VisitorPrototype, interest_topic


class VisitorReportTests(unittest.TestCase):
    def test_exact_window_daily_totals_and_correlated_outcomes(self):
        now = int(datetime(2026, 12, 12, 13, 30, tzinfo=timezone.utc).timestamp())
        with TemporaryDirectory() as folder:
            store = TelemetryStore(Path(folder) / 'reports.db', now=lambda: now)
            with store._db() as db:
                for i, (stamp, kind, request, duration) in enumerate([
                    (now - 86401, 'website_session_started', None, None),
                    (now - 86400, 'website_session_started', None, None),
                    (now - 86399, 'website_session_started', None, None),
                    (now - 3, 'request_accepted', 'a', None),
                    (now - 2, 'response_completed', 'a', 700),
                    (now - 1, 'request_accepted', 'b', None),
                    (now, 'safe_error', 'b', None),
                ]):
                    db.execute('INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?,?)',
                               (str(i), stamp, kind, request, None, duration, None, None, '{}', None))
            report = visitor_report(store, '24 hours')
            self.assertEqual(report['totals']['website_session_started'], 2)
            self.assertEqual(report['outcomes'], {'Completed': 1, 'Safe error': 1})
            self.assertEqual(report['latency']['p95_ms'], 700)
            with store._db() as db:
                db.execute("INSERT INTO daily_metrics VALUES ('2026-12-11','website_session_started',3,0,0,0)")
            self.assertEqual(visitor_report(store, 'Custom UTC dates', '2026-12-11',
                                            '2026-12-11')['totals']['website_session_started'], 3)

    def test_invalid_custom_dates(self):
        with self.assertRaises(ValueError):
            report_window('Custom UTC dates', 1000, '2026-12-12', '2026-12-11')


class ConsentPrototypeTests(unittest.TestCase):
    def test_off_by_default_and_consent_withdrawal(self):
        self.assertIsNone(VisitorPrototype(lambda: 0).visit(consent=True))
        clock = [0]
        collector = VisitorPrototype(lambda: clock[0], enabled=True, campaigns=('launch',))
        token, first = collector.visit(consent=True, campaign='launch', referral='unapproved')
        self.assertEqual(first['campaign'], 'launch')
        self.assertIsNone(first['referral'])
        self.assertFalse(first['returning'])
        clock[0] += 1800
        _, next_visit = collector.visit(token, consent=True, authenticated_test=True)
        self.assertTrue(next_visit['returning'])
        self.assertEqual(next_visit['traffic'], 'internal_test')
        self.assertIsNone(collector.visit(token, consent=False))
        self.assertNotIn(token, collector.visitors)

    def test_lead_permission_is_separate_and_no_join_key_exists(self):
        collector = VisitorPrototype(lambda: 0, enabled=True)
        fields = dict(name='Test Name', company='Test Company', email='person@example.test',
                      topic='enterprise_ai')
        self.assertIsNone(collector.submit_lead(**fields))
        lead = collector.submit_lead(**fields, contact_permission=True)
        self.assertEqual(collector.submit_lead(**fields, contact_permission=True), lead)
        self.assertNotIn('visitor_id', collector.leads[lead])
        collector.withdraw_lead(lead)
        self.assertFalse(collector.leads)

    def test_network_and_interest_are_inferred_not_identity(self):
        row = Network('US', 64512, 'Fixture network', 'university', 'low', 'fixture')
        self.assertIn('employment are unverified', row.notice)
        self.assertEqual(interest_topic(route='oes_question'), ('product_inquiry', 'inferred'))
        self.assertEqual(interest_topic(declared='enterprise_ai'), ('enterprise_ai', 'declared'))
