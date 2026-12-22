"""FIRST3 in-memory contracts for the new accepted-midpoint upper2 delta."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

REVISION = Path(__file__).resolve().parents[1] / 'scripts/revision'
sys.path.insert(0, str(REVISION))
import stage1_v10k_seq20_upper2_verifiedfirst_20261102_r1 as worker
import prepare_submit_stage1_v10k_seq20_upper2_verifiedfirst_once_20261102_r1 as dispatch


class FirstNewUpper2Contracts(unittest.TestCase):
    def test_first1_actual_lower46_real_midpoint_and_unknown_upper_count(self):
        value = dispatch.definition(dispatch.context()); worker.validate_definition(value)
        self.assertEqual((value['target_key'], value['interval']), ('seq20_upper2', [1.0109375, 1.0125]))
        binding = value['scientific_binding']; cut = binding['real_cut']; split = binding['bisection']
        self.assertEqual((binding['accepted_lower']['task_id'], binding['scalar']['task_id'], binding['failed_parent']['task_id']),
            ('t26107', 't26956', 't24653'))
        self.assertEqual(binding['accepted_lower']['observed_count'], 46)
        self.assertEqual(cut['diagnostic_right_min'], 1.0109434486280962)
        self.assertEqual(split['lower_interval'], [1.009375, 1.0109375])
        self.assertTrue(split['shared_midpoint_observed']); self.assertTrue(split['upper_predecessor_accepted'])
        self.assertFalse(binding['failed_parent']['scientific_acceptance'])
        self.assertIsNone(value['expected_count']); self.assertIsNone(split['required_child_count'])
        self.assertNotIn('run_id', value)
        for changed in (dict(value, expected_count=49), dict(value, target_key='seq20_lower2')):
            with self.assertRaises(RuntimeError): worker.validate_definition(changed)
        changed = copy.deepcopy(value); changed['scientific_binding']['real_cut']['diagnostic_right_min'] = 1.0109375
        with self.assertRaises(RuntimeError): worker.validate_definition(changed)
        for key, expected in dict(allocated_logical_cpus=24, scientific_physical_cores=12, memory_gib=64,
                minimum_live_available_memory_gib=96, heartbeat_seconds=300, watchdog_seconds=82800,
                walltime_seconds=86400, tol=1e-9, residual_gate=1e-7, max_parallel_jobs=6, max_jobs_per_node=1).items():
            self.assertEqual(value[key], expected)

    def test_first2_singleton_fresh_account_command_reservation_and_resources(self):
        c = dispatch.context(); run = worker.RUN_PREFIX + '20261102T120000Z'
        prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=worker.KEY, signature=c['signature'],
            prefix=worker.TARGET['prefix'], interval=worker.TARGET['interval'], complete_account_nodes=list(dispatch.NODES),
            account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True,
            expected_count=None, startup_order=worker.STARTUP_ORDER, run_id=run, allowed_nodes=['node003'],
            prepared_at_epoch=time.time(), command=dispatch.phase_command(c, run))
        self.assertIn('--target seq20_upper2', prepared['command'])
        self.assertIn(worker.WORKER_NAME, prepared['command'])
        with patch.object(dispatch, 'reservation_snapshot', return_value=[]):
            argv = dispatch.submission_argv(c, prepared)
            self.assertEqual(argv[argv.index('--cpu') + 1], '12')
            self.assertEqual(argv[argv.index('--ram-mb') + 1], '65536')
            self.assertEqual(argv[argv.index('--max-auto-retry') + 1], '0')
            self.assertEqual(argv[argv.index('--allowed-node') + 1], 'node003')
            for changed in (dict(prepared, allowed_nodes=['node001']), dict(prepared, prepared_at_epoch=time.time() - 121),
                    dict(prepared, command=prepared['command'].replace('seq20_upper2', 'seq20_lower2')),
                    dict(prepared, complete_account_nodes=['node003'])):
                with self.assertRaises(RuntimeError): dispatch.submission_argv(c, changed)
        with patch.object(dispatch, 'reservation_snapshot', return_value=[dict(node='node003')]):
            with self.assertRaises(RuntimeError): dispatch.submission_argv(c, prepared)

    def test_first3_only_two_new_members_and_unchanged_pure_execution_lane(self):
        config = json.loads(dispatch.context()['config'].read_text(encoding='utf-8'))
        config['run_id'] = worker.RUN_PREFIX + '20261102T120000Z'
        body = (json.dumps(config, sort_keys=True, allow_nan=False) + '\n').encode()
        source = (REVISION / worker.WORKER_NAME).read_bytes()
        wire = json.dumps([dict(name=name, bytes=len(data), body_base64=base64.b64encode(data).decode('ascii'))
            for name, data in ((worker.WORKER_NAME, source), ('configs/target.json', body))]).encode('ascii')
        self.assertLessEqual(len(wire), 65536)
        ast.parse(source, feature_version=(3, 10))
        ast.parse(Path(dispatch.__file__).read_bytes(), feature_version=(3, 10))
        self.assertEqual(dispatch.ACCOUNT_STDOUT_LIMIT, 524288)
        self.assertEqual(dispatch.RETAINED_UNKNOWN_NODES, ('node001', 'node004', 'node005'))
        self.assertNotIn(worker.KEY, dispatch.retained.TARGETS)
        self.assertEqual(worker.RESOURCE_HELPER_BYTES, 14963)
        self.assertNotIn('resource_helper.main(', source.decode())
        tree = ast.parse(source)
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'main')
        calls = [node.func.attr for node in ast.walk(main) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
        for name in ('verify_dependency_hashes', 'observe_cpu_placement', 'acquire_locks', 'fresh_target_admission', 'sched_setaffinity', 'run_science'):
            self.assertIn(name, calls)


if __name__ == '__main__': unittest.main()
