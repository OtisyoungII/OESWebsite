"""Network-free tests of single-flight selection and reserved spend."""
import threading
import time
import unittest

from chat.providers import ChatEvent
from tools.eyeball_hybrid_provider import HybridEvaluation


class Provider:
    def __init__(self, text, gate=None, fail=False, partial=False):
        self.text, self.gate, self.fail, self.partial = text, gate, fail, partial
        self.calls = []

    def stream(self, messages):
        self.calls.append(messages)
        yield ChatEvent('delta', {'text': self.text})
        if self.gate:
            self.gate.wait(1)
        if self.fail:
            raise ValueError('unavailable')
        if not self.partial:
            yield ChatEvent('done', {})


def collect(provider, trace='one', attempt=1):
    provider.set_trace(trace, attempt)
    return list(provider.stream([{'role': 'system', 'content': 'approved OES facts'},
                                 {'role': 'user', 'content': 'synthetic greeting'}]))


class HybridTests(unittest.TestCase):
    def make(self, local, cloud, **kwargs):
        return HybridEvaluation(local, cloud, local_seconds=.03, turn_seconds=.25, **kwargs)

    def test_warm_local_no_hosted(self):
        local, cloud = Provider('local'), Provider('hosted')
        hybrid = self.make(local, cloud)
        self.assertEqual(collect(hybrid), [ChatEvent('delta', {'text':'local'}), ChatEvent('done', {})])
        self.assertEqual(hybrid.reserved_microdollars, 0)
        self.assertEqual(len(cloud.calls), 0)

    def test_late_local_never_leaks_and_busy_skips_local(self):
        gate = threading.Event()
        local, cloud = Provider('local partial', gate), Provider('hosted')
        hybrid = self.make(local, cloud)
        try:
            events = collect(hybrid)
            self.assertEqual(events, [ChatEvent('delta', {'text':'hosted'}), ChatEvent('done', {})])
            self.assertEqual(collect(hybrid, 'two'), events)
            self.assertEqual(len(local.calls), 1)
            self.assertEqual(len(cloud.calls), 2)
            self.assertEqual(local.calls[0], cloud.calls[0])
        finally:
            gate.set()
            hybrid._local_flight.done.wait(1)
        self.assertEqual(hybrid.reserved_microdollars, hybrid.per_request * 2)

    def test_partial_and_error_fallback(self):
        for local in (Provider('partial', partial=True), Provider('error', fail=True)):
            hybrid = self.make(local, Provider('hosted'))
            self.assertEqual(collect(hybrid)[0].data['text'], 'hosted')

    def test_no_second_hosted_for_validation_retry(self):
        hybrid = self.make(Provider('bad', fail=True), Provider('hosted'))
        collect(hybrid)
        with self.assertRaises(ValueError):
            collect(hybrid, 'one', 2)
        self.assertEqual(hybrid.cloud_count, 1)

    def test_budget_reserves_before_dispatch_and_never_refunds_failure(self):
        cloud = Provider('failed', fail=True)
        hybrid = self.make(Provider('bad', fail=True), cloud)
        for trace in ('one','two'):
            with self.assertRaises(ValueError):
                collect(hybrid, trace)
        self.assertEqual(len(cloud.calls), 1)
        self.assertEqual(hybrid.reserved_microdollars, hybrid.per_request)

    def test_request_cap(self):
        cloud = Provider('hosted')
        hybrid = self.make(Provider('bad', fail=True), cloud, max_requests=1)
        collect(hybrid)
        with self.assertRaises(ValueError):
            collect(hybrid,'two')
        self.assertEqual(len(cloud.calls), 1)

    def test_dollar_cap(self):
        cloud = Provider('hosted')
        hybrid = self.make(Provider('bad', fail=True), cloud, max_reservation_microdollars=1)
        with self.assertRaises(ValueError):
            collect(hybrid)
        self.assertEqual(len(cloud.calls), 0)

    def test_hosted_stall_is_bounded_and_never_replayed(self):
        gate = threading.Event()
        cloud = Provider('partial hosted', gate)
        hybrid = self.make(Provider('bad', fail=True), cloud)
        started = time.monotonic()
        try:
            with self.assertRaises(ValueError):
                collect(hybrid)
            self.assertLess(time.monotonic() - started, .6)
            with self.assertRaises(ValueError):
                collect(hybrid,'two')
            self.assertEqual(hybrid.cloud_count, 1)
        finally:
            gate.set()
            hybrid._cloud_flight.done.wait(1)
