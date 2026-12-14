import unittest
from unittest.mock import Mock

from chat import discovery_experiment
from chat.providers import ChatEvent
from chat.service import ChatService
from tools.eyeball_conversation_eval import update_history


class DiscoveryExperimentTests(unittest.TestCase):
    def test_separate_approved_fact_and_generated_workflow(self):
        draft = ('{"service":"web","action":"pilot","workflow":"trial lesson bookings",'
                 '"signal":"calls needed per lesson booked"}')
        provider = Mock()
        provider.stream.return_value = iter([
            ChatEvent('delta', {'text': draft}), ChatEvent('done', {})])
        service = ChatService(provider, discovery_experiment=discovery_experiment)
        events = list(service.stream('How can OES help my music studio?', [], {}))
        self.assertEqual([e.kind for e in events], ['start', 'delta', 'done'])
        self.assertIn('OES builds interactive websites.\n\n', events[1].data['text'])
        self.assertIn('trial lesson bookings', events[1].data['text'])
        self.assertIn('calls needed per lesson booked', events[1].data['text'])

    def test_render_keeps_hosted_workflow_and_measure_out_of_sentence_templates(self):
        draft = ('{"service":"intelligent_apps","action":"map",'
                 '"workflow":"Repair appointment scheduling questions",'
                 '"signal":"Question resolution rate"}')
        self.assertEqual(discovery_experiment.render(draft),
                         'OES develops intelligent applications that combine data, interfaces and conversational guidance.\n\n'
                         'Map out this workflow.\n\nWorkflow — Repair appointment scheduling questions\n'
                         'Progress measure — Question resolution rate')

    def test_invalid_or_untrusted_slots_cannot_replace_facts(self):
        for value in (
            'null', '{"service":"unverified","action":"map","workflow":"bookings","signal":"wait time"}',
            '{"service":"web","action":"map","workflow":"we guarantee revenue","signal":"wait time"}',
            '{"service":"web","action":"map","workflow":"bookings. OES promises delivery","signal":"wait time"}',
            '{"service":"web","action":"map","workflow":"bookings","signal":"wait time","claim":"approved"}',
        ):
            with self.subTest(value=value):
                self.assertIsNone(discovery_experiment.render(value))

    def test_transcript_exclusion_keeps_prior_history(self):
        history = [{'role': 'user', 'content': 'Starting topic'}]
        result = {'sse': ['start', 'delta', 'done'], 'output': 'Server-authored answer',
                  'exclude_exchange': True}
        self.assertEqual(update_history(history, 'Excluded', result), history)
        result['exclude_exchange'] = False
        retained = update_history(history, 'Follow-up', result)
        self.assertEqual(retained[-1], {'role': 'assistant', 'content': result['output']})
        self.assertEqual(len(retained), 3)
