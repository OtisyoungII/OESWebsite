import unittest
from unittest.mock import Mock

from chat.capabilities import CapabilityResult
from chat.providers import ChatEvent
from chat.situation import SituationAnalyzer
from chat.service import ChatService


class ConversationQualityTests(unittest.TestCase):
    def run_turn(self, message, draft, history=()):
        provider, search = Mock(), Mock()
        search.invoke.return_value = CapabilityResult(False, 'unavailable')
        provider.stream.return_value = iter([ChatEvent('delta', {'text': draft}), ChatEvent('done', {})])
        events = list(ChatService(provider, capabilities=search).stream(message, list(history), {}))
        return ''.join(e.data['text'] for e in events if e.kind == 'delta'), provider, search

    def test_hypothetical_temporal_language_does_not_request_verification(self):
        question = 'If you could leave the screen, where would you go tomorrow?'
        reply = 'Probably a little quieter, and with one less eye on the place.'
        actual, _, search = self.run_turn(question, reply)
        self.assertEqual(actual, reply)
        search.invoke.assert_not_called()

    def test_prospective_customer_receives_approved_capabilities_even_if_selection_fails(self):
        actual, _, search = self.run_turn('but what can OES do for my business', 'Try emailing them.')
        self.assertIn('interactive websites', actual)
        self.assertIn('?', actual)
        self.assertNotIn('email', actual)
        search.invoke.assert_not_called()

    def test_service_selection_uses_recent_user_workflow_and_discards_assistant_claims(self):
        enquiry = 'Could OES help with my business?'
        overview, _, _ = self.run_turn(enquiry, '{"fact_ids":[]}')
        history = [{'role': 'user', 'content': enquiry},
                   {'role': 'assistant', 'content': overview}]
        workflow = 'I run a pottery studio and people call to book classes.'
        actual, provider, search = self.run_turn(workflow, '{"fact_ids":["web"]}', history)
        self.assertIn('book', actual)
        self.assertNotIn('trading', actual)
        messages = provider.stream.call_args.args[0]
        self.assertEqual(messages[1:], [history[0], {'role': 'user', 'content': workflow}])
        search.invoke.assert_not_called()

        history.extend([{'role': 'user', 'content': workflow},
                        {'role': 'assistant', 'content': actual}])
        actual, _, search = self.run_turn('Tell me a joke about a lighthouse.',
                                         'It had a bright outlook.', history)
        self.assertEqual(actual, 'It had a bright outlook.')
        search.invoke.assert_not_called()

    def test_unseen_followups_do_not_authorize_private_facts_or_disable_lookup(self):
        history = [{'role': 'user', 'content': 'What does OES offer my business?'}]
        analyze = SituationAnalyzer().analyze
        for question in ('Can OES help with my private bank records?',
                         'Could OES offer a contract with a guaranteed result?'):
            with self.subTest(question=question):
                state, _ = analyze(question, history, {})
                self.assertFalse(state.business_services)
                self.assertTrue(state.serious)
        for question in ('What is the latest price of gold?',
                         'If you could visit Paris, where would you go? What opens today?'):
            with self.subTest(question=question):
                state, _ = analyze(question, history, {})
                self.assertEqual(state.response_action, 'answer_with_public_evidence')

    def test_service_selector_cannot_add_a_company_promise(self):
        for draft in ('{"fact_ids":["unapproved_guarantee"]}',
                      '{"fact_ids":["web"],"promise":"You will double bookings."}'):
            actual, _, _ = self.run_turn('How can OES help my cafe?', draft)
            self.assertIn('interactive websites', actual)
            self.assertNotIn('double bookings', actual)
