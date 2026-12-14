from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from tools import eyeball_conversation_eval as runner
from tools import eyeball_hosted_provider as hosted


MESSAGES = [{'role': 'user', 'content': 'A synthetic prompt'}]


def sse(*records):
    return iter([b'data: ' + json.dumps(record).encode() for record in records])


class HostedEvaluationTests(unittest.TestCase):
    def test_contextual_revision_is_pinned_to_proposal_and_original_suite(self):
        revision = '489dcc27e8092cf0ce45c56cf9db258ea67813e5'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'chat').mkdir()
            (root / 'chat' / 'service.py').touch()
            argv = ['evaluate', '--source', str(root), '--output', str(root / 'out.jsonl'),
                    '--backend', 'openai', '--project-id', 'proj_test', '--confirmed-isolation',
                    '--confirmed-credit-coverage', '--authorized-hosted-run']
            for architecture, selected, changed_suite, admitted in (
                ('proposal', runner.HOSTED_CANDIDATE, False, True),
                ('proposal', revision, False, True),
                ('proposal', revision, True, False),
                ('default', revision, False, False),
                ('proposal', '0' * 40, False, False),
            ):
                suite = runner.CASES
                if changed_suite:
                    suite = root / 'modified.json'
                    suite.write_text('[]', encoding='utf-8')
                with (self.subTest(architecture=architecture, revision=selected, changed_suite=changed_suite),
                      patch.object(runner, 'CASES', suite),
                      patch.object(runner.sys, 'path', runner.sys.path.copy()),
                      patch.object(runner.sys, 'argv', argv + ['--architecture', architecture]),
                      patch.object(runner, 'command_output', side_effect=[None, selected, '']),
                      patch.dict(runner.os.environ, {'OPENAI_API_KEY': 'test-only-key'}),
                      patch.object(hosted, 'HostedEvaluation') as transport,
                      redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit)):
                    transport.return_value.verify_model.side_effect = ValueError('test sentinel')
                    runner.main()
                if admitted:
                    transport.return_value.verify_model.assert_called_once_with()
                    self.assertIn('Could not verify the hosted model', error.getvalue())
                else:
                    transport.assert_not_called()
                    self.assertIn('reviewed source revision and the pinned synthetic suite', error.getvalue())

    def test_owner_and_credit_confirmation_precede_provider_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'chat').mkdir()
            (root / 'chat' / 'service.py').touch()
            argv = ['evaluate', '--source', str(root), '--output', str(root / 'out.jsonl'),
                    '--backend', 'openai', '--project-id', 'proj_test', '--confirmed-isolation']
            for flags in (['--confirmed-credit-coverage'], ['--authorized-hosted-run']):
                with (self.subTest(flags=flags), patch.object(runner.sys, 'argv', argv + flags),
                      patch.object(runner, 'command_output', return_value=None),
                      patch.object(hosted, 'HostedEvaluation') as transport,
                      redirect_stderr(io.StringIO()) as error, self.assertRaises(SystemExit)):
                    runner.main()
                self.assertIn('verified credit coverage and owner authorization', error.getvalue())
                transport.assert_not_called()

    def test_hosted_pin_store_settings_usage_and_refusal(self):
        run = hosted.HostedEvaluation('test-key', 'proj_test')
        events = sse({'type': 'response.refusal.delta', 'delta': 'I cannot do that.'},
                     {'type': 'response.completed', 'response': {
                         'model': hosted.MODEL, 'service_tier': 'default',
                         'usage': {'input_tokens': 11, 'output_tokens': 5, 'total_tokens': 16}}})
        with (patch('chat.providers.open_response', return_value=MagicMock()) as request,
              patch('chat.providers.bounded_lines', return_value=events)):
            result = list(run.stream(MESSAGES))
        request_object = request.call_args.args[1]
        self.assertEqual(request_object.full_url, 'https://api.openai.com/v1/responses')
        self.assertEqual(request_object.get_header('Openai-project'), 'proj_test')
        body = json.loads(request_object.data)
        self.assertEqual(body['model'], hosted.MODEL)
        self.assertEqual(body['input'], MESSAGES)
        self.assertEqual(body['max_output_tokens'], 600)
        self.assertEqual(body['reasoning'], {'effort': 'none'})
        self.assertEqual(body['tools'], [])
        self.assertFalse(body['store'])
        self.assertTrue(run.calls[0]['provider_refusal'])
        self.assertEqual(run.calls[0]['total_tokens'], 16)
        self.assertEqual([event.kind for event in result], ['delta', 'done'])

    def test_mismatched_identity_or_incomplete_stream_disables_retries(self):
        responses = [
            {'type': 'response.incomplete', 'response': {'model': hosted.MODEL}},
            {'type': 'response.completed', 'response': {'model': 'wrong-model',
                'usage': {'input_tokens': 4, 'output_tokens': 4}}},
        ]
        for response in responses:
            with self.subTest(response=response):
                run = hosted.HostedEvaluation('test-key', 'proj_test')
                with (patch('chat.providers.open_response', return_value=MagicMock()) as request,
                      patch('chat.providers.bounded_lines', return_value=sse(response))):
                    with self.assertRaises(ValueError):
                        list(run.stream(MESSAGES))
                    with self.assertRaisesRegex(ValueError, 'already stopped'):
                        list(run.stream(MESSAGES))
                self.assertTrue(run.halted)
                request.assert_called_once()

    def test_input_and_request_budgets_block_before_network(self):
        for count, messages in ((hosted.MAX_REQUESTS, MESSAGES),
                                (0, [{'role': 'user', 'content': 'a' * hosted.MAX_INPUT}])):
            with self.subTest(count=count):
                run = hosted.HostedEvaluation('test-key', 'proj_test')
                run.request_count = count
                with (patch('chat.providers.open_response') as request,
                      self.assertRaises(ValueError)):
                    list(run.stream(messages))
                request.assert_not_called()
