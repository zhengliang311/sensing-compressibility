"""FIRST3 new nullable predecessor contract through the real retained receipt path."""
import ast
import base64
import copy
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_v10k_seq8_lower1_scalar_metadata_continuation_20261104_r1 as worker


def definition():
    return json.loads((ROOT / 'configs' / (worker.NAME + '.json')).read_text(encoding='utf-8'))


class BeforeSolverBoundary(RuntimeError): pass
class RunInterrupted(RuntimeError): pass


def real_core_with_mock_IO():
    # Compile the unchanged real function body, not a model of receipt construction.
    source = (ROOT / 'scripts/revision/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py').read_text(encoding='utf-8')
    node = next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == 'run_science')
    written = []
    atomic = Mock(side_effect=lambda path, item: written.append((path, copy.deepcopy(item))))
    solver = Mock(side_effect=BeforeSolverBoundary('stop before solver command/streams/Popen'))
    launch = Mock(side_effect=AssertionError('no actual solver process'))
    env = dict(Path=Path, v3=SimpleNamespace(RESULT_DIR_REL=Path('results'), atomic_json_no_replace=atomic),
        STARTUP_ORDER=worker.STARTUP_ORDER, RESOURCE_POLICY='human_authorized_measured_cpu_pool_20261016_r3',
        MEMORY_LIMIT=worker.MEMORY_LIMIT, engine=SimpleNamespace(utc_now=lambda: 'synthetic-time',
            ensure_absent=Mock(), RunInterruptedError=RunInterrupted),
        signal=SimpleNamespace(SIGTERM=15, SIGINT=2, getsignal=Mock(return_value=None), signal=Mock()),
        solver_command=solver, terminate_science=Mock(), subprocess=SimpleNamespace(Popen=launch, DEVNULL=-3))
    exec(compile(ast.Module(body=[node], type_ignores=[]), '<unchanged retained run_science>', 'exec'), env)
    return env, written, atomic, solver, launch


class FirstMetadataContinuation(unittest.TestCase):
    def test_first_true_run_science_receipt_accepts_null_and_stops_before_solver(self):
        value = definition(); worker.validate_definition(value)
        env, written, atomic, solver, launch = real_core_with_mock_IO(); locks = SimpleNamespace(close=Mock(), fds=())
        with patch.object(Path, 'mkdir'):
            with self.assertRaises(BeforeSolverBoundary):
                env['run_science'](Path('/synthetic'), Path('/synthetic/solver.py'), value,
                    worker.RUN_PREFIX + '20261104T120000Z', 't90031', 'node003', list(range(12)), list(range(24)), locks)
        receipt = next(item for path, item in written if path.name == 'receipt.json')
        self.assertIsNone(receipt['preceding_comparison_task'])
        self.assertIsNone(receipt['scientific_binding']['scalar']['task_id'])
        self.assertEqual(receipt['dependency_binding']['scalar']['source_record'], worker.RELEASE)
        self.assertEqual(receipt['interval'], [.9875, .99375]); self.assertEqual(receipt['scheduler_task_id'], 't90031')
        self.assertEqual([path.name for path, _ in written], ['intent.json', 'receipt.json', 'claim.json', 'exit.json'])
        solver.assert_called_once(); launch.assert_not_called(); locks.close.assert_called_once()

    def test_first_reproduces_old_missing_key_in_same_real_body_without_IO_or_process(self):
        value = definition(); del value['scientific_binding']['scalar']['task_id']
        env, written, atomic, solver, launch = real_core_with_mock_IO()
        with patch.object(Path, 'mkdir') as mkdir:
            with self.assertRaisesRegex(KeyError, 'task_id'):
                env['run_science'](Path('/synthetic'), Path('/synthetic/solver.py'), value,
                    'old-synthetic-run', 't90030', 'node003', list(range(12)), list(range(24)), SimpleNamespace())
            mkdir.assert_not_called()
        atomic.assert_not_called(); solver.assert_not_called(); launch.assert_not_called(); self.assertEqual(written, [])

    def test_first_only_metadata_and_new_identity_delta_with_small_POSIX_pair(self):
        value = definition(); old = json.loads((ROOT / 'configs/stage1_v10k_seq8_lower1_verifiedfirst_20261104_r1.json').read_text())
        self.assertNotEqual(value['schema'], old['schema']); self.assertNotEqual(value['target_key'], old['target_key'])
        self.assertNotEqual(value['code_snapshot'], old['code_snapshot'])
        binding = copy.deepcopy(value['scientific_binding']); self.assertIsNone(binding['scalar'].pop('task_id'))
        self.assertEqual(binding, old['scientific_binding'])
        for key in ('interval', 'prefix', 'parent_prefix', 'original_files', 'scientific_dependencies', 'admission',
                    'allocated_logical_cpus', 'scientific_physical_cores', 'memory_gib', 'minimum_live_available_memory_gib',
                    'walltime_seconds', 'watchdog_seconds', 'heartbeat_seconds', 'tol', 'residual_gate', 'max_parallel_jobs', 'max_jobs_per_node'):
            self.assertEqual(value[key], old[key])
        self.assertEqual(value['pre_solver_previous_attempt']['task_id'], 't28708')
        self.assertIsNone(value['expected_count']); self.assertFalse(binding['bisection']['shared_midpoint_observed'])
        source = (ROOT / 'scripts/revision' / worker.WORKER_NAME).read_bytes(); ast.parse(source, feature_version=(3, 10))
        value['run_id'] = worker.RUN_PREFIX + '20261104T120000Z'; body = json.dumps(value).encode()
        wire = json.dumps([dict(name=name, bytes=len(data), body_base64=base64.b64encode(data).decode())
            for name, data in ((worker.WORKER_NAME, source), ('configs/target.json', body))]).encode()
        self.assertLessEqual(len(wire), 65536)
        self.assertIsInstance(worker.ROOT, PurePosixPath); self.assertIsInstance(worker.CORE_REL, PurePosixPath)
        self.assertNotIn('\x5c', (worker.ROOT / worker.CORE_REL).as_posix())


if __name__ == '__main__': unittest.main()
