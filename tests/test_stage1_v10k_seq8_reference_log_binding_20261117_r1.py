"""Two new complete source-to-child-environment contracts, with no remote/import probe."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/revision/observe_stage1_v10k_seq8_reference_log_binding_once_20261117_r1.py'
ENV_KEYS = ('GPU2_PASSWORD', 'GPU1_PASSWORD', 'LINUX311_PASSWORD', 'HPC_PASSWORD')


class LogBindingTests(unittest.TestCase):
    def envelope(self, child):
        requests, subprocesses, saved = [], [], []
        def run(argv, **kwargs):
            subprocesses.append((argv, kwargs))
            return child
        class Session:
            selected_gateway = 'synthetic'
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, node, command, timeout):
                requests.append((node, timeout))
                source, args = command
                capture = io.StringIO()
                with patch('sys.argv', ['synthetic', *args]), patch('socket.gethostname', return_value=node), \
                        patch('os.getuid', return_value=1004, create=True), \
                        patch('os.getgid', return_value=1008, create=True), \
                        patch('subprocess.run', side_effect=run), contextlib.redirect_stdout(capture):
                    try:
                        exec(compile(source, '<new Log source>', 'exec'), {})
                    except SystemExit as exit:
                        code = exit.code
                return types.SimpleNamespace(returncode=code, stdout=capture.getvalue(), stderr='')
        route = types.SimpleNamespace(LOCAL=ROOT, keys=lambda: {}, access=types.SimpleNamespace(
            PASSWORD_ENVIRONMENTS=ENV_KEYS, KeyObservationSession=lambda _: Session(),
            transport=types.SimpleNamespace(python_command=lambda source, *args: (source, args))))
        spec = importlib.util.spec_from_file_location('new_log_binding_contract', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {'prepare_submit_stage1ab_three_ready_routes_once_20261103_r1': route}):
            spec.loader.exec_module(module)
        module.save = lambda label, value: saved.append((label, value))
        return module, requests, subprocesses, saved

    def test_original_submission_environment_reaches_probe(self):
        child = types.SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(dict(
            state='LOG_BINDING_METADATA_ONLY', event_or_matrix_created=False, solver_executed=False)))
        module, requests, subprocesses, saved = self.envelope(child)
        intent = json.loads((ROOT / 'logs/stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1.dispatch.submission_intent.json').read_text())
        original = dict(token.split('=', 1) for token in shlex.split(intent['command']) if '=' in token)
        with patch.dict(os.environ, {**{key: 'synthetic' for key in ENV_KEYS}, 'PYTHONPATH': 'wrong-inherited'}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
            self.assertTrue(all(key not in os.environ for key in ENV_KEYS))
        self.assertEqual(requests, [('node003', 40)])
        self.assertEqual(len(subprocesses), 1)
        argv, kwargs = subprocesses[0]
        self.assertEqual(argv[-1], module.PROBE)
        compile(argv[-1], '<unexecuted Log probe>', 'exec')
        self.assertEqual(argv[:-1], ['/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python', '-B', '-c'])
        for key in ('PYTHONPATH', 'PETSC_DIR', 'PETSC_ARCH', 'CUDA_VISIBLE_DEVICES',
                    'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'PYTHONDONTWRITEBYTECODE'):
            self.assertEqual(kwargs['env'][key], original[key])
        accepted = json.loads((ROOT / 'logs/stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1_originals/complete.json').read_text())
        self.assertEqual(kwargs['env']['SLEPC_DIR'], accepted['definition']['source'])
        self.assertTrue(kwargs['env']['LD_LIBRARY_PATH'].startswith(accepted['definition']['library_directory'] + ':' + original['PETSC_DIR'] + '/test/lib:'))
        self.assertNotIn('matrix.c', module.SOURCE)
        self.assertEqual([label for label, _ in saved], ['intent', 'result', 'observed'])

    def test_child_import_failure_retains_result_and_stops(self):
        child = types.SimpleNamespace(returncode=1, stdout='', stderr="ModuleNotFoundError: No module named 'petsc4py'\n")
        module, requests, subprocesses, saved = self.envelope(child)
        with patch.dict(os.environ, {key: 'synthetic' for key in ENV_KEYS}):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                module.main()
            self.assertTrue(all(key not in os.environ for key in ENV_KEYS))
        self.assertEqual(len(requests), 1)
        self.assertEqual(len(subprocesses), 1)
        self.assertEqual([label for label, _ in saved], ['intent', 'result'])
        retained = saved[-1][1]
        self.assertEqual(retained['returncode'], 2)
        self.assertEqual(json.loads(retained['stdout'])['binding_result']['stderr'], child.stderr)


if __name__ == '__main__':
    unittest.main()
