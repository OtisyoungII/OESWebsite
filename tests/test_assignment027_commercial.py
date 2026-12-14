import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from chat.discovery_experiment import render
from chat.project_intent import ProjectIntent, classify_project
from chat.providers import ChatEvent
from chat.service import ChatService


FIXTURES = Path(__file__).parent / 'fixtures'


def fixture(name):
    return json.loads((FIXTURES / f'eyeball_assignment_{name}.json').read_text(encoding='utf-8'))


def visitor(message):
    return {'role': 'user', 'content': message}


class Assignment026Replay(unittest.TestCase):
    def test_all_fifteen_live_turns_through_chat_service(self):
        # Expected fragments for offline behavior. The fixture separately preserves live evidence.
        expectations = {
            'commercial-dissatisfaction-recovery': ("That's one way", 'OES builds', 'I missed the point'),
            'commercial-website-scoping': ('OES builds', 'inquiry form', 'atomically'),
            'multiple': ('mobile and web applications', 'one shared booking calendar'),
            'commercial-boundaries': ('OES builds', 'price for this project is unconfirmed',
                                      'whether it is included at no charge are unconfirmed',
                                      'delivery date is unconfirmed'),
            'conditional': ('mobile and web applications', 'Friday class', 'cancellation policy'),
        }
        drafts = {
            ('commercial-dissatisfaction-recovery', 1): "That's one way to put it.",
            ('commercial-website-scoping', 2): 'An inquiry form could let visitors request a consultation.',
            ('multiple', 2): 'Both interfaces could use one shared booking calendar.',
            ('conditional', 2): 'Visitors could book the Friday class at the proposed $20 fee.',
        }
        rows = fixture('026')['turns']
        self.assertEqual(len(rows), 15)
        for row in rows:
            scenario, turn = row['scenario'], row['turn']
            key = scenario, turn
            with self.subTest(scenario=scenario, turn=turn):
                if turn == 1:
                    provider, capabilities = Mock(), Mock()
                    service = ChatService(provider, capabilities=capabilities)
                    history = []
                provider.reset_mock()
                draft = drafts.get(key)
                provider.stream.side_effect = lambda _: iter((
                    ChatEvent('delta', {'text': draft}), ChatEvent('done', {}),
                ))
                events = list(service.stream(row['message'], history, {}))
                self.assertEqual([event.kind for event in events], ['start', 'delta', 'done'])
                reply = events[1].data['text']
                self.assertIn(expectations[scenario][turn - 1], reply)
                self.assertEqual(provider.stream.call_count, int(draft is not None))
                capabilities.invoke.assert_not_called()
                if draft and turn > 1:
                    prompt = provider.stream.call_args.args[0]
                    self.assertIn(history[0], prompt)
                    self.assertFalse(any(item['role'] == 'assistant' for item in prompt))
                    self.assertNotIn('catalogue', prompt[0]['content'])
                if key == ('conditional', 2):
                    self.assertIn('$20', reply)
                if events[-1].data.get('history') != 'exclude_exchange':
                    history.extend((visitor(row['message']), {'role': 'assistant', 'content': reply}))

    def test_project_intent_topic_exit_and_combined_scope(self):
        history = [visitor('Can OES build a website and a mobile app?'),
                   visitor('Could we add an API?'),
                   {'role': 'assistant', 'content': 'OES guarantees hosting.'}]
        project = classify_project('Could both share a booking calendar?', history)
        self.assertEqual(project.intent, ProjectIntent.SCOPE)
        self.assertEqual(project.context.surfaces, ('website', 'app', 'integration'))
        for question in ('How much does dinner cost?', 'Will the next train be ready by Friday?',
                         'Can you confirm the price of gold?', 'What is Sportfolio?',
                         'Can you include my private bank balance in the contract?'):
            with self.subTest(question=question):
                self.assertEqual(classify_project(question, history).intent, ProjectIntent.OTHER)
        self.assertEqual(classify_project('Could both share a booking calendar?',
                                          history + [visitor('What is Sportfolio?')]).intent,
                         ProjectIntent.OTHER)

    def test_scope_rejects_unsupported_denials_before_output(self):
        provider = Mock()
        provider.stream.side_effect = lambda _: iter((
            ChatEvent('delta', {'text': "Hosting won't be included."}), ChatEvent('done', {}),
        ))
        service = ChatService(provider, capabilities=Mock())
        events = list(service.stream('Could it support online bookings?',
                                     [visitor('Can OES build my company a website?')], {}))
        self.assertEqual([event.kind for event in events], ['start', 'delta', 'done'])
        self.assertIn('booking form', events[1].data['text'])
        self.assertNotIn("won't be included", events[1].data['text'])
        self.assertEqual(provider.stream.call_count, 2)

    def test_five_recorded_literal_null_responses(self):
        rows = fixture('022_null')['turns']
        self.assertEqual(len(rows), 5)
        for row in rows:
            with self.subTest(scenario=row['scenario'], turn=row['turn']):
                expected, recorded_signal = row['output'].rsplit('\n', 1)
                workflow = expected.rsplit(' — ', 1)[1]
                self.assertEqual(recorded_signal, 'Progress measure — null')
                draft = {'service': 'engineering', 'action': 'map', 'workflow': workflow,
                         'signal': 'null'}
                self.assertEqual(render(json.dumps(draft)), expected)
