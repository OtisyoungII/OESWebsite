from contextlib import redirect_stderr
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from tools import eyeball_conversation_eval as evaluator


class MacMemoryPressureTests(unittest.TestCase):
    def test_live_cli_blocks_before_ollama_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            (source / 'chat').mkdir(parents=True)
            (source / 'chat' / 'service.py').touch()
            output = root / 'result.jsonl'
            args = ['eyeball_conversation_eval', '--source', str(source),
                    '--output', str(output), '--confirmed-isolation',
                    '--expected-version', '0.0.0', '--expected-digest', 'a' * 64]

            for level in ('2', '4', None):
                with (self.subTest(level=level), patch.object(evaluator.sys, 'platform', 'darwin'),
                      patch.object(evaluator.sys, 'argv', args),
                      patch.object(evaluator.sys, 'path', evaluator.sys.path.copy()),
                      patch.object(evaluator, 'command_output', side_effect=[None, 'c' * 40, '']),
                      patch.object(evaluator, 'mac_pressure_level', return_value=level),
                      patch.object(evaluator, 'verify_model') as verify,
                      redirect_stderr(io.StringIO()) as errors,
                      self.assertRaises(SystemExit) as stopped):
                    evaluator.main()
                self.assertEqual(stopped.exception.code, 2)
                self.assertIn('Mac memory pressure', errors.getvalue())
                verify.assert_not_called()
                self.assertFalse(output.exists())

    def test_pressure_during_stream_closes_response_and_blocks_retry(self):
        provider = evaluator.EvaluationProvider(11435, fixture=False)
        messages = [{'role': 'system', 'content': 'Synthetic instruction'},
                    {'role': 'user', 'content': 'Synthetic message'}]
        response = MagicMock()
        with (patch.object(evaluator.sys, 'platform', 'darwin'),
              patch.object(evaluator, 'mac_pressure_level', side_effect=['1', '2']) as pressure,
              patch.object(evaluator.time, 'monotonic', side_effect=[0, 0, 3, 4]),
              patch('chat.providers.open_response', return_value=response) as open_response,
              patch('chat.providers.bounded_lines',
                    return_value=iter([b'{"message":{"content":"Synthetic reply"}}']))):
            with self.assertRaisesRegex(ValueError, 'Mac memory pressure'):
                list(provider.stream(messages))
            with self.assertRaisesRegex(ValueError, 'previous memory pressure check'):
                list(provider.stream(messages))
        self.assertTrue(provider.memory_pressure_blocked)
        response.__exit__.assert_called_once()
        open_response.assert_called_once()
        self.assertEqual(pressure.call_count, 2)
