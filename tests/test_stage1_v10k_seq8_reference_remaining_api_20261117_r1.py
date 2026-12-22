"""New remaining-API observation envelope contracts; no actual remote action."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/revision/observe_stage1_v10k_seq8_reference_remaining_api_once_20261117_r1.py'
ENV_KEYS = ('GPU2_PASSWORD', 'GPU1_PASSWORD', 'LINUX311_PASSWORD', 'HPC_PASSWORD')


class RemainingApiTests(unittest.TestCase):
    def load(self, result):
        calls, saved = [], []
        class Session:
            selected_gateway = 'synthetic'
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, node, command, timeout):
                calls.append((node, command, timeout))
                return result
        fake = types.SimpleNamespace(LOCAL=Path.cwd(), keys=lambda: {}, access=types.SimpleNamespace(
            PASSWORD_ENVIRONMENTS=ENV_KEYS, KeyObservationSession=lambda _: Session(),
            transport=types.SimpleNamespace(python_command=lambda source, *args: (source, args))))
        spec = importlib.util.spec_from_file_location('remaining_api_test_module', SOURCE)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'prepare_submit_stage1ab_three_ready_routes_once_20261103_r1': fake}):
            spec.loader.exec_module(module)
        module.save = lambda label, value: saved.append((label, value))
        return module, calls, saved

    @staticmethod
    def report(node='node003'):
        binding = dict(state='LOG_BINDING_METADATA_ONLY', event_or_matrix_created=False, solver_executed=False)
        report = dict(state='REMAINING_REFERENCE_API_CAPTURE', node=node, uid=1004, gid=1008,
                      source_modified=False, compiled=False, solver_executed=False,
                      binding_result=dict(returncode=0, stdout=json.dumps(binding), stderr=''))
        return types.SimpleNamespace(returncode=0, stdout=json.dumps(report), stderr='')

    def test_success_retains_capture_and_passes_one_probe_argument(self):
        module, calls, saved = self.load(self.report())
        compile(module.SOURCE, '<remaining source>', 'exec')
        compile(module.PROBE, '<logging probe>', 'exec')
        with patch.dict(os.environ, {k: 'synthetic' for k in ENV_KEYS}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
            self.assertTrue(all(k not in os.environ for k in ENV_KEYS))
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1][1], (module.PROBE,))
        self.assertEqual([label for label, _ in saved], ['intent', 'result', 'observed'])

    def test_remote_failure_retains_result_and_never_replays(self):
        result = types.SimpleNamespace(returncode=2, stdout='retained incomplete capture', stderr='')
        module, calls, saved = self.load(result)
        with patch.dict(os.environ, {k: 'synthetic' for k in ENV_KEYS}):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                module.main()
            self.assertTrue(all(k not in os.environ for k in ENV_KEYS))
        self.assertEqual(len(calls), 1)
        self.assertEqual(saved[-1][1]['stdout'], result.stdout)
        self.assertEqual([label for label, _ in saved], ['intent', 'result'])

    def test_wrong_node_capture_is_not_accepted(self):
        module, calls, saved = self.load(self.report('node002'))
        with self.assertRaisesRegex(RuntimeError, 'identity'):
            module.main()
        self.assertEqual(len(calls), 1)
        self.assertEqual([label for label, _ in saved], ['intent', 'result'])


if __name__ == '__main__':
    unittest.main()
