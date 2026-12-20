"""Commercial regression. All draw data and provider drafts below are synthetic."""
import json
from datetime import datetime, timezone
from unittest.mock import Mock
from pathlib import Path
import unittest

from chat.capabilities import CapabilityResult, Evidence, TavilyPublicLookup, eyeball_capabilities
from chat.service import ChatService
from tests.test_capabilities import DraftProvider, PublicLookup, registry

INCIDENT = json.loads((Path(__file__).parent / 'fixtures/eyeball_product_awareness.json').read_text())
QUESTION = INCIDENT['turns'][0]
INVITE = 'https://testflight.apple.com/join/CD35ByXj'
ROW = 'Michigan Daily 3 evening 2026-09-25 winning numbers: 0-4-2'


def results(*rows):
    return CapabilityResult(True, tuple(Evidence(
        'Draw archive', f'https://example.{domain}/results', '2026-09-25T21:00:00Z', row)
        for domain, row in zip(('org', 'net', 'com'), rows)), 'ok')


class ProductAwareness(unittest.TestCase):
    def ask(self, question, result=None, history=None, draft='General response.', capabilities=None):
        self.lookup = PublicLookup(result or CapabilityResult(False))
        self.provider = DraftProvider(draft)
        service = ChatService(self.provider, capabilities=capabilities or registry(self.lookup))
        events = list(service.stream(question, history or [], {}))
        self.assertEqual(events[-1].kind, 'done')
        return ''.join(e.data['text'] for e in events if e.kind == 'delta')

    def test_incident_then_constrained_lookup(self):
        reply = self.ask(QUESTION)
        self.assertIn('state and game', reply)
        self.assertIn(INVITE, reply)
        self.assertFalse(self.lookup.requests or self.provider.calls)
        answer = self.ask('Michigan Daily 3', results(ROW, ROW), [
            {'role': 'user', 'content': QUESTION},
            {'role': 'assistant', 'content': reply}])
        self.assertEqual(self.lookup.requests, ['michigan daily 3 evening todays winning numbers'])
        self.assertIn('0-4-2', answer)
        self.assertIn('https://example.org/results', answer)
        self.assertEqual(answer.count(INVITE), 1)

    def test_adapter_sends_only_draw_fields(self):
        client = Mock()
        client.search.return_value = {'results': [
            {'url': item.url, 'title': item.source, 'content': item.content}
            for item in results(ROW, ROW).evidence]}
        lookup = TavilyPublicLookup('fixture', Mock(return_value=client),
                                    clock=lambda: datetime(2026, 9, 25, 21, tzinfo=timezone.utc))
        reply = self.ask('Michigan Daily 3 evening results today? Answer me at visitor@example.org',
                         capabilities=registry(lookup))
        self.assertIn('0-4-2', reply)
        client.search.assert_called_once()
        self.assertEqual(client.search.call_args.kwargs['query'],
                         'michigan daily 3 evening today winning numbers')

    def test_fail_closed(self):
        for result in [None, results(ROW), results(ROW, ROW.replace('0-4-2', '9-9-9')),
                       results(ROW, ROW.replace('09-25', '09-24')),
                       results(ROW, ROW.replace('evening', 'midday')),
                       results(ROW, ROW.replace('Michigan', 'Ohio'))]:
            reply = self.ask('Michigan daily 3 evening winning numbers today?', result)
            self.assertIn("couldn't verify", reply)
            self.assertNotIn('0-4-2', reply)
            self.assertIn(INVITE, reply)
            self.assertEqual(len(self.lookup.requests), 1)

    def test_registry(self):
        for need, expected in [
            ('Does OES have a lottery app?', INVITE),
            ('Help me analyze lottery results', INVITE),
            ('I want to track draw history', INVITE),
            ('I need a tool for market discovery', 'id6770096789'),
            ('financial market analysis', 'id6770096789'),
            ('Can OES help me analyze stocks?', 'id6770096789'),
            ('I need to manage baseball rosters', 'https://sportfolio.otisexecutionsystems.com/'),
            ('sports analytics', 'field testing'),
            ('I want to find business opportunities', 'private development'),
            ('What is Scout?', 'private development'),
            ('I need a custom website', '/business-solutions'),
            ('I need a custom app for my baseball team', '/business-solutions'),
            ('I need custom technology solutions', '/business-solutions')]:
            with self.subTest(need=need):
                answer = self.ask(need)
                self.assertIn(expected, answer)
                self.assertFalse(self.lookup.requests or self.provider.calls)
                if 'Scout' in answer:
                    self.assertNotIn('https:', answer)

    def test_no_placement(self):
        for question in ['Explain market analysis', 'I love baseball', 'What is a lottery?',
                         'What are the raffle winning numbers?', 'No apps, just explain draw history',
                         'I need to manage my sales team', 'What is a stock?']:
            with self.subTest(question=question):
                self.assertEqual(self.ask(question), 'General response.')

    def test_opt_out_and_unrelated_context(self):
        self.assertNotIn(INVITE, self.ask('No ads. ' + QUESTION))
        self.assertNotIn(INVITE, self.ask('Michigan Daily 3', history=[
            {'role': 'user', 'content': QUESTION}, {'role': 'user', 'content': 'Tell me about baseball'}]))
        self.assertFalse(self.lookup.requests)

    def test_capability_denial_correction(self):
        answer = self.ask('How would you check that?', draft="I cannot access the internet.")
        self.assertIn('approved public lookup', answer)
        answer = self.ask('What is the latest score of the Detroit Lions game?',
                          results('Detroit Lions final score 21-10.'),
                          draft=["I cannot browse the web.", 'Detroit Lions final score 21-10.'])
        self.assertEqual(answer, 'Detroit Lions final score 21-10.')
        self.assertEqual(len(self.provider.calls), 2)
        self.assertEqual(len(self.lookup.requests), 1)

    def test_lookup_boundaries(self):
        self.assertIn('approved public lookup', self.ask('Can you access the internet?'))
        self.assertIn('unavailable', self.ask('Can you browse the web?', capabilities=eyeball_capabilities()))
        answer = self.ask('What is the latest score of the Detroit Lions game?',
                          draft="I don't have internet access.")
        self.assertNotIn('internet access', answer)
        self.assertNotIn('Sportfolio', answer)
        self.assertEqual(len(self.lookup.requests), 1)
