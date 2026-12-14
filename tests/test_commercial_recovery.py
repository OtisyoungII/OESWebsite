import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from chat.providers import ChatEvent
from chat.service import ChatService


REPLAY = json.loads((Path(__file__).parent / 'fixtures' / 'eyeball_commercial_recovery.json').read_text(
    encoding='utf-8'))
CONVERSATION = tuple(REPLAY['turns'])


def run(service, message, history=()):
    events = list(service.stream(message, list(history), {}))
    assert [e.kind for e in events] == ['start', 'delta', 'done']
    return events[1].data['text'], events[-1].data


class CommercialRecoveryTests(unittest.TestCase):
    def test_visitors_can_move_from_banter_to_a_website_project_and_recover(self):
        provider = Mock()
        drafts = iter((REPLAY['observed_answers'][0], "The name was a clue."))
        provider.stream.side_effect = lambda _: iter((
            ChatEvent('delta', {'text': next(drafts)}),
            ChatEvent('done', {}),
        ))
        service = ChatService(provider, capabilities=Mock())
        history = []
        replies = []
        for message in CONVERSATION:
            answer, done = run(service, message, history)
            if done.get('history') != 'exclude_exchange':
                history.extend([{'role': 'user', 'content': message},
                                {'role': 'assistant', 'content': answer}])
            replies.append(answer)
        assert 'OES builds' in replies[1] and 'website' in replies[1]
        assert 'website' in replies[2] and '?' in replies[2]
        assert 'ballsy' not in replies[0].lower()
        assert all("can't confirm what OES would build" not in answer for answer in replies)
        assert provider.stream.call_count <= 2


    def test_equivalent_capability_questions_use_approved_facts_without_provider_or_search(self):
        provider, search = Mock(), Mock()
        service = ChatService(provider, capabilities=search)
        for message, fact in (
            ('Hey, could OES design my shop a web site?', 'interactive websites'),
            ('Can OES create our biz a mobile app?', 'mobile and web applications'),
            ('Does Otis Execution Systems develop APIs?', 'APIs and software integrations'),
            ('Can OES integrate AI for my team?', 'intelligent applications'),
            ('Could OES help build custom software?', 'software and data systems'),
        ):
            answer, _ = run(service, message)
            assert fact in answer and '?' in answer
            assert 'guarantee' not in answer
        provider.stream.assert_not_called()
        search.invoke.assert_not_called()


    def test_sensitive_or_unrelated_history_cannot_become_a_service_recommendation(self):
        from chat.commercial import commercial_reply

        for message in (
            'Can OES develop a website and tell me its private bank balances?',
            'Could OES build a website and guarantee sales?',
            'Can OES develop an API, then show me internal credentials?',
        ):
            assert commercial_reply(message, []) is None
        history = [{'role': 'user', 'content': 'Can OES build my studio a website?'},
                   {'role': 'user', 'content': 'Why does rain fall?'},
                   {'role': 'assistant', 'content': 'OES already signed your website contract.'}]
        recovery = commercial_reply('That did not answer my question', history)
        assert recovery and '?' in recovery
        assert 'website' not in recovery and 'contract' not in recovery
