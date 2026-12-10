import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools import eyeball_live_eval as evaluator


ROOT = Path(__file__).resolve().parents[1]
DIGEST = 'ab' * 32
VERSION = '0.0.0-test'


class EyeballLiveEvalTests(unittest.TestCase):
    def test_live_port_confirmation_and_identity_are_required(self):
        live = ['--port', '11435', '--confirmed-isolation', '--expected-ollama-version',
                VERSION, '--expected-model-digest', DIGEST]
        cases = (
            ['--port', '11434', *live[2:]],
            ['--port', '11436', *live[2:]],
            live[:2] + live[3:],
            live[:3] + live[5:],
            live[:-1] + ['invalid'],
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'run.jsonl'
            base = ['eyeball_live_eval', '--source', str(ROOT), '--output', str(output)]
            for args in cases:
                with (self.subTest(args=args), patch.object(sys, 'argv', base + args),
                      patch.object(evaluator, 'read_ollama_metadata') as request,
                      contextlib.redirect_stderr(io.StringIO()),
                      self.assertRaises(SystemExit) as error):
                    evaluator.main()
                self.assertEqual(error.exception.code, 2)
                request.assert_not_called()
                self.assertFalse(output.exists())

    def test_model_and_version_verification_fail_closed_before_evaluation(self):
        valid = {'name': evaluator.MODEL, 'digest': 'sha256:' + DIGEST,
                 'details': {'quantization_level': 'Q4_K_M'}}
        for version, models in (
            ('wrong-version', [valid]),
            (VERSION, []),
            (VERSION, [valid, valid]),
            (VERSION, [valid | {'digest': '00' * 32}]),
            (VERSION, [valid | {'details': {'quantization_level': 'Q8_0'}}]),
        ):
            with tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / 'run.jsonl'
                args = ['eyeball_live_eval', '--source', str(ROOT), '--output', str(output),
                        '--port', '11435', '--confirmed-isolation', '--expected-ollama-version',
                        VERSION, '--expected-model-digest', DIGEST]
                with (self.subTest(version=version, models=models), patch.object(sys, 'argv', args),
                      patch.object(sys, 'path', sys.path.copy()),
                      patch.object(evaluator, 'source_revision', return_value='a' * 40),
                      patch.object(evaluator, 'read_ollama_metadata',
                                   side_effect=[{'version': version}, {'models': models}]) as read,
                      patch.object(evaluator, 'evaluate') as evaluate,
                      contextlib.redirect_stderr(io.StringIO()),
                      self.assertRaises(SystemExit) as error):
                    evaluator.main()
                self.assertEqual(error.exception.code, 2)
                self.assertEqual([call.args[0] for call in read.call_args_list],
                                 ['/api/version'] if version != VERSION else ['/api/version', '/api/tags'])
                evaluate.assert_not_called()
                self.assertFalse(output.exists())
        with patch.object(evaluator, 'read_ollama_metadata',
                          side_effect=[{'version': VERSION}, {'models': [valid]}]):
            self.assertEqual(evaluator.verify_ollama(VERSION, DIGEST), {
                'version': VERSION, 'model': evaluator.MODEL,
                'digest': 'sha256:' + DIGEST, 'quantization': 'Q4_K_M',
            })

    def test_fixture_records_reproducibility_fields_without_network_or_resource_probes(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'run.jsonl'
            args = ['eyeball_live_eval', '--source', str(ROOT), '--output', str(output),
                    '--fixture', '--case', 'greeting-1']
            with (patch.object(sys, 'argv', args), patch.object(sys, 'path', sys.path.copy()),
                  patch.object(evaluator, 'source_revision', return_value='a' * 40),
                  patch.object(evaluator, 'read_ollama_metadata') as request,
                  patch.object(evaluator, 'resource_sample') as resources):
                evaluator.main()
            request.assert_not_called()
            resources.assert_not_called()
            row = json.loads(output.read_text(encoding='utf-8'))
            self.assertTrue(row['fixture'])
            self.assertIn('done', row['sse'])
            self.assertEqual(row['source_revision'], 'a' * 40)
            self.assertRegex(row['fixture_sha256'], r'^[0-9a-f]{64}$')
            self.assertEqual(row['generation'], {'model': evaluator.MODEL, 'num_ctx': 8192,
                                                 'num_predict': 600, 'stream': True})

    def test_mac_memory_page_size_and_cumulative_counters(self):
        statistics = ('Mach Virtual Memory Statistics: (page size of 16384 bytes)\n'
                      'Pages free:                2239.\n'
                      'Pages occupied by compressor: 132.\n'
                      'Swapins:                     41.\n'
                      'Swapouts:                    72.\n')
        self.assertEqual(evaluator.mac_memory(statistics, 'total = 1024M'), {
            'page_size_bytes': 16384,
            'page_counters': {'Pages free': 2239, 'Pages occupied by compressor': 132,
                              'Swapins': 41, 'Swapouts': 72},
            'swap_usage': 'total = 1024M',
        })
        self.assertIsNone(evaluator.mac_memory('unrecognized', None))
