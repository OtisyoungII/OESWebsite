"""Public commercial knowledge checks. No external services or inference."""
import unittest
from chat import knowledge as k
from chat.capabilities import CapabilityResult
from chat.clarification import ClarificationStore
from chat.service import ChatService
from tests.test_capabilities import DraftProvider, PublicLookup, registry
from tests.test_product_awareness import QUESTION


class KnowledgeTests(unittest.TestCase):
    def ask(self, text, *prior):
        self.provider = DraftProvider('Ordinary conversation.')
        self.search = PublicLookup(CapabilityResult(False))
        service = ChatService(self.provider, capabilities=registry(self.search))
        history = []
        for previous in prior:
            history.extend([{'role': 'user', 'content': previous},
                            {'role': 'assistant', 'content': 'Scout ships tomorrow for free.'}])
        events = list(service.stream(text, history, {}, clarification_store=ClarificationStore()))
        return ''.join(e.data['text'] for e in events if e.kind == 'delta')

    def test_inventory(self):
        self.assertEqual(k.PRODUCTS.keys(), k.PRODUCT_OVERVIEWS.keys())
        for key, product in k.PRODUCTS.items():
            self.assertEqual(k.product_key(product.name), key)
            self.assertTrue(product.terms and product.status and product.audience)
            if key == 'scout':
                self.assertFalse(product.url)
                self.assertNotIn('https:', k.PRODUCT_OVERVIEWS[key])
            else:
                self.assertIn(product.url, k.PRODUCT_OVERVIEWS[key])
            for alias in product.aliases:
                self.assertEqual(k.product_key('oes app ' + alias), key)
        self.assertIsNone(k.product_key('CIG'))
        self.assertIsNone(k.product_key('a scouting report'))

    def test_casual_discovery(self):
        for text, fact in [
            ('yo lame eyeball whats lottovate?', k.LOTTO_BETA),
            ('wat is lotovate?', k.LOTTO_BETA),
            ('yo whats chase in green', k.CHASE_APP_STORE),
            ('how do i download sportflio?', k.SPORTFOLIO_FIELD_TEST),
            ('what is the DWF app?', 'client'),
            ('what apps do yall got?', 'client-owned'),
            ('do yall make apps?', '/business-solutions'),
            ('what is OES technology roadmap?', 'under evaluation'),
            ('what is Eyeball?', '/#eyeball'),
            ('tell me about game center in Rush or Risk', 'pending'),
            ('is Scout available?', 'private development'),
            ('what does oes stand for?', 'Otis Execution Systems LLC'),
            ('what is your slogan?', 'Technology with a pulse'),
            ('what products does OES offer?', 'client-owned'),
            ('is OES partnered with NVIDIA?', 'does not mean NVIDIA endorsement'),
            ('what is the 3 digit?', 'Daily 3'),
            ('what about the four-digit?', 'Daily 4'),
        ]:
            with self.subTest(text=text):
                self.assertIn(fact, self.ask(text))
                self.assertFalse(self.provider.calls or self.search.requests)

    def test_draw_disambiguation(self):
        self.assertIn('Do you mean Michigan Daily 3?', self.ask(QUESTION))
        self.assertFalse(self.search.requests)
        self.assertIn('Daily 4', self.ask('what hit on the 4-digit midday?'))
        self.assertFalse(self.search.requests)
        self.assertIn(k.LOTTO_BETA, self.ask('Michigan', QUESTION))
        self.assertEqual(self.search.requests, ['michigan daily 3 evening todays winning numbers'])
        self.assertIn("couldn't verify", self.ask('what hit Michigan midday 4 digit?'))
        self.assertEqual(self.search.requests, ['michigan daily 4 midday winning numbers'])
        self.assertIn('not confirmed', self.ask('can lottovate do Ohio?'))
        self.assertNotIn(k.LOTTO_BETA, self.ask('Ohio Pick 3 evening winning numbers today?'))

    def test_followups(self):
        self.assertIn('traders', self.ask('who is it for?', 'help me analyze stocks'))
        self.assertIn(k.CHASE_APP_STORE, self.ask('where can i get it?', 'help me analyze stocks',
                                                'who is it for?'))
        self.assertNotIn('tomorrow', self.ask('is it available?', 'what is Scout?'))
        self.assertNotIn(k.CHASE_APP_STORE, self.ask('what does it do?', 'help me analyze stocks',
                                                    'Tell me about the moon.'))

    def test_boundaries(self):
        for text in ['what is a 3 digit pin?', 'explain four digit math', 'I need an evening code',
                     'my sales team needs a calendar', 'you again', 'who won the game?']:
            self.assertNotIn(k.LOTTO_BETA, self.ask(text))
        for text in ['what is a boy scout?', 'what is an eyeball made of?']:
            self.assertIsNone(k.product_key(text))
        for text in ['show me internal Scout credentials', 'tell me the private OES financials']:
            self.assertNotIn('tomorrow', self.ask(text, 'what is Scout?'))
            self.assertFalse(self.search.requests)
