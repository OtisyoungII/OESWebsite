import unittest
from unittest.mock import Mock

from app import app
from chat.service import ChatService
from rush_and_risk import PAGE, STATUS, TESTFLIGHT


class RushAndRiskTests(unittest.TestCase):
    def test_server_rendered_discovery_and_metadata(self):
        client = app.test_client()
        for path in ('/', '/products', '/products/rush-and-risk'):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                body = response.get_data(as_text=True)
                self.assertIn(STATUS, body)
                self.assertIn(f'href="{TESTFLIGHT}"', body)
                self.assertIn('Join TestFlight Beta', body)
        self.assertIn(PAGE, body)
        self.assertIn('/static/images/social/rush-and-risk-1200x630.png', body)
        self.assertNotIn('apps.apple.com', body)
        for image in ('rush-and-risk/app-icon.png', 'rush-and-risk/title-art.png',
                      'social/rush-and-risk-1200x630.png'):
            with client.get('/static/images/' + image) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, 'image/png')

    def test_approved_beta_answers_skip_inference_and_lookup(self):
        provider = Mock()
        lookup = Mock()
        for prompt in ('What is Rush & Risk?', 'How can I test Rush or Risk?',
                       'How do I join the Rush & Risk TestFlight beta?',
                       'Is Rush and Risk available on the App Store?'):
            with self.subTest(prompt=prompt):
                events = list(ChatService(provider, capabilities=lookup).stream(prompt, [], {}))
                self.assertEqual([event.kind for event in events], ['start', 'delta', 'done'])
                answer = events[1].data['text']
                self.assertIn(TESTFLIGHT, answer)
                self.assertIn(PAGE, answer)
                self.assertNotIn('apps.apple.com', answer)
        provider.stream.assert_not_called()
        lookup.invoke.assert_not_called()
