import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from chat.discovery_experiment import render
from chat.commercial import spanish_service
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


class Assignment028Commercial(unittest.TestCase):
    def test_design_and_maintenance_have_separate_authority(self):
        provider = Mock()
        service = ChatService(provider, capabilities=Mock())
        for inquiry, expected in (
            ('Does OES offer web design?', 'OES builds interactive websites'),
            ('Does OES design web pages?', 'OES builds interactive websites'),
            ('Can OES maintain my website?', 'Maintenance for this project is unconfirmed'),
            ('Does OES offer maintenance?', 'Maintenance for this project is unconfirmed'),
        ):
            with self.subTest(inquiry=inquiry):
                events = list(service.stream(inquiry, [], {}))
                self.assertEqual([event.kind for event in events], ['start', 'delta', 'done'])
                self.assertIn(expected, events[1].data['text'])
        provider.stream.assert_not_called()

    def test_spanish_conversation_with_unconfirmed_terms(self):
        provider, capabilities = Mock(), Mock()
        service = ChatService(provider, capabilities=capabilities)
        history = []
        for inquiry, expected in (
            ('¿Puede OES diseñar una página web para mi negocio?', 'OES desarrolla sitios web interactivos'),
            ('¿Podría aceptar reservas?', 'Para delimitar la función'),
            ('¿Incluye el mantenimiento?', 'El mantenimiento no está confirmado'),
            ('Cuánto costaría?', 'El precio del proyecto no está confirmado'),
            ('¿Incluye alojamiento gratis?', 'El alojamiento y su costo no están confirmados'),
        ):
            with self.subTest(inquiry=inquiry):
                events = list(service.stream(inquiry, history, {}, locale='es'))
                self.assertEqual([event.kind for event in events], ['start', 'delta', 'done'])
                answer = events[1].data['text']
                self.assertIn(expected, answer)
                history.extend((visitor(inquiry), {'role': 'assistant', 'content': answer}))
        provider.stream.assert_not_called()
        capabilities.invoke.assert_not_called()
        for inquiry in ('¿OES puede diseñar una aplicación y qué ingresos tiene?',
                        '¿OES puede diseñar una aplicación gratis?'):
            self.assertIsNone(spanish_service(inquiry))
            self.assertEqual(classify_project(inquiry, history, 'es').intent, ProjectIntent.OTHER)

    def test_extended_project_within_browser_bound_preserves_original_subject(self):
        provider = Mock()
        provider.stream.side_effect = lambda _: iter((
            ChatEvent('delta', {'text': 'Both interfaces could use the same booking calendar.'}),
            ChatEvent('done', {}),
        ))
        service = ChatService(provider, capabilities=Mock())
        history = []
        for inquiry in ('Can OES build a website and a mobile app?', 'Could we add an API?',
                        'We need a booking form.', 'We want a calendar.', 'Could it sync reservations?'):
            history.extend((visitor(inquiry), {'role': 'assistant', 'content': 'Untrusted prior reply.'}))
        inquiry = 'Could both share a booking calendar?'
        events = list(service.stream(inquiry, history, {}))
        self.assertIn('same booking calendar', events[1].data['text'])
        prompt = provider.stream.call_args.args[0]
        self.assertIn(history[0], prompt)
        self.assertIn('website and app and integration', prompt[0]['content'])
        self.assertFalse(any(item['role'] == 'assistant' for item in prompt))
        self.assertEqual(classify_project(inquiry, history[2:]).intent, ProjectIntent.OTHER)
        self.assertEqual(classify_project(inquiry, history + [visitor('Tell me a joke.')]).intent,
                         ProjectIntent.OTHER)
