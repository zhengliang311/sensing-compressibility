"""FIRST3 only for the new seq8 lower target; no remote or numerical solve."""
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
import stage1_v10k_seq8_lower1_verifiedfirst_20261104_r1 as worker


def definition():
    return json.loads((ROOT / 'configs' / (worker.NAME + '.json')).read_text(encoding='utf-8'))


class FirstSeq8LowerContracts(unittest.TestCase):
    def test_first_actual_node_metadata_interface_exposes_retained_core_POSIX_path(self):
        self.assertIsInstance(worker.CORE_REL, PurePosixPath)
        self.assertEqual(worker.CORE_REL.as_posix(),
            'code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
        self.assertNotIn('\x5c', (worker.ROOT / worker.CORE_REL).as_posix())

    def test_first_own_seq7_cut_failed19337_and_future_midpoint_unknown(self):
        value = definition(); worker.validate_definition(value)
        release = json.loads((ROOT / worker.RELEASE).read_text(encoding='utf-8'))
        cut = next(row for row in release['boundary_reviews'] if row['sequence'] == 7)
        bound = value['scientific_binding']; start = bound['real_cut']
        self.assertEqual(bound['accepted_lower']['leaf_prefixes'], cut['accepted_leaf_prefixes'])
        self.assertEqual(bound['accepted_lower']['observed_count'], cut['accepted_count'])
        self.assertEqual((bound['adjacent_leaf']['job_id'], bound['adjacent_leaf']['eigenvalue_max']), ('19194', cut['left_max']))
        self.assertEqual((start['boundary'], start['historical_diagnostic_right_min'], start['actual_shared_gap']),
            (cut['boundary'], cut['right_min'], cut['gap']))
        self.assertEqual(bound['scalar']['spectral_match_max_abs'], cut['spectral_match_max_abs'])
        self.assertEqual(bound['scalar']['modal_match_max_abs'], cut['modal_match_max_abs'])
        failed = json.loads((ROOT / bound['failed_parent']['independent_record']).read_text(encoding='utf-8'))['failed_job']
        self.assertEqual((bound['failed_parent']['job_id'], bound['failed_parent']['maximum_relative_residual']),
            (failed['job_id'], failed['relative_residual_max']))
        self.assertEqual(value['interval'], [.9875, .99375]); self.assertEqual(bound['bisection']['upper_interval'], [.99375, 1.0])
        self.assertFalse(bound['bisection']['shared_midpoint_observed']); self.assertIsNone(value['expected_count'])
        self.assertIsNone(bound['bisection']['required_child_count']); self.assertNotIn('run_id', value)
        for changed in (dict(value, expected_count=326), dict(value, interval=[.99375, 1.0]), dict(value, target_key='seq20_lower2')):
            with self.assertRaises(RuntimeError): worker.validate_definition(changed)
        changed = copy.deepcopy(value); changed['scientific_binding']['adjacent_leaf']['job_id'] = '19280'
        with self.assertRaises(RuntimeError): worker.validate_definition(changed)

    def test_first_unmodified_source_resources_and_new_run_binding(self):
        value = definition(); original = json.loads((ROOT / 'configs/stage1_v10k_seq20_lower2_verifiedfirst_20261101_r1.json').read_text())
        settings = dict(allocated_logical_cpus=24, scientific_physical_cores=12, memory_gib=64,
            minimum_live_available_memory_gib=96, heartbeat_seconds=300, watchdog_seconds=82800,
            walltime_seconds=86400, tol=1e-9, residual_gate=1e-7, max_parallel_jobs=6, max_jobs_per_node=1)
        for key, expected in settings.items(): self.assertEqual(value[key], expected)
        self.assertEqual(value['original_files'], original['original_files'])
        self.assertEqual(value['scientific_dependencies'], original['scientific_dependencies'])
        fresh = SimpleNamespace(validate_preparation_binding=Mock())
        core = SimpleNamespace(SETTINGS=settings, ORIGINAL_FILES=original['original_files'], fresh=fresh,
            v3=SimpleNamespace(EXPECTED_HASHES={PurePosixPath(path): pin for path, pin in original['scientific_dependencies'].items()}))
        value['run_id'] = worker.RUN_PREFIX + '20261104T120000Z'
        with patch.object(worker, 'core_module', return_value=core):
            self.assertEqual(worker.validate_work_order(value), value['run_id'])
            for changed in (dict(value, run_id='seq8_09875000_10000000_r2_slurm_20261009T105808Z'),
                            dict(value, residual_gate=1e-6)):
                with self.assertRaises(RuntimeError): worker.validate_work_order(changed)
        self.assertEqual(fresh.validate_preparation_binding.call_count, 2)

    def test_first_small_new_pair_POSIX_and_original_startup_locks_publication_path(self):
        config = definition(); config['run_id'] = worker.RUN_PREFIX + '20261104T120000Z'
        source = (ROOT / 'scripts/revision' / worker.WORKER_NAME).read_bytes()
        body = (json.dumps(config, sort_keys=True, allow_nan=False) + '\n').encode()
        wire = json.dumps([dict(name=name, bytes=len(data), body_base64=base64.b64encode(data).decode())
            for name, data in ((worker.WORKER_NAME, source), ('configs/target.json', body))]).encode('ascii')
        self.assertLessEqual(len(wire), 65536)
        self.assertTrue(all('\x5c' not in path for path in (worker.ROOT.as_posix(), worker.PYTHON.as_posix(), worker.RESOURCE_HELPER.as_posix())))
        tree = ast.parse(source, feature_version=(3, 10))
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
        calls = [node for node in ast.walk(main) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
        names = {node.func.attr: node.lineno for node in calls}
        order = ['verify_dependency_hashes', 'observe_cpu_placement', 'acquire_locks', 'fresh_target_admission', 'sched_setaffinity', 'run_science']
        self.assertEqual([names[name] for name in order], sorted(names[name] for name in order))
        self.assertEqual(worker.STARTUP_ORDER, [name.replace('sched_setaffinity', 'setaffinity') for name in order])
        self.assertEqual(worker.MEMORY_LIMIT, 68719476736); self.assertEqual(worker.RESOURCE_HELPER_BYTES, 14963)
        self.assertEqual(len(worker.NODES), 6); self.assertNotIn('.main(', source.decode())
        self.assertIn('locks.close()', source.decode()); self.assertIn('core.run_science(', source.decode())


if __name__ == '__main__': unittest.main()
