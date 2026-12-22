"""FIRST3 for only the authorized seq14 clock-domain continuation delta."""
import ast
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import continue_stage1_v10k_seq14_local_monotonic_once_20261107_r1 as control


class NewSeq14MonotonicContinuation(unittest.TestCase):
    def test_first_direct_authority_new_singleton_identity_unchanged_worker_and_old_hold(self):
        c = control.context(); original = control.retained.context(control.KEY)
        manifest = control.definition(c)
        self.assertEqual(manifest['target_key'], 'seq14_upper1')
        self.assertEqual(manifest['interval'], [.91875, .925])
        self.assertEqual(manifest['scientific_binding']['accepted_lower']['task_id'], 't23093')
        self.assertFalse(manifest['scientific_binding']['scalar']['original_modal_comparison_passed'])
        self.assertEqual((c['snapshot'], c['config'], c['coordinate']),
            (original['snapshot'], original['config'], original['coordinate']))
        self.assertNotEqual(c['base'], original['base']); self.assertNotEqual(c['signature'], original['signature'])
        self.assertEqual(control.source_wire, control.retained.source_wire)
        self.assertEqual(control.NODE_SOURCE, control.retained.NODE_SOURCE)
        self.assertEqual(control.ACCOUNT_SOURCE, control.retained.ACCOUNT_SOURCE)
        self.assertIsNone(manifest['expected_count'])
        for key in ('seq10_right', 'seq12_right'):
            with self.assertRaises(ValueError): control.context(key)
        tree = ast.parse(Path(control.__file__).read_text(), feature_version=(3, 10))
        self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'retained'
            and node.func.attr in ('prepare', 'submit', 'main') for node in ast.walk(tree)))
        original_reader = control.retained.read_record
        def wrong_authority(path):
            record = original_reader(path)
            return {**record, 'maximum_age_seconds': 121} if path == control.AUTHORITY else record
        with patch.object(control.retained, 'read_record', side_effect=wrong_authority):
            with self.assertRaisesRegex(RuntimeError, 'continuation authority'):
                control.definition(c)

    def test_first_request_start_age_ignores_cross_host_wall_clock_but_enforces_original120s(self):
        c = control.context(); facts = dict(captured_at_epoch=10**12)
        with patch.object(control, 'request', return_value=facts) as request, patch.object(control, 'save') as saved, \
                patch.object(control.time, 'monotonic', side_effect=[100., 101., 110.]), \
                patch.object(control.time, 'time', side_effect=AssertionError('wall time is not a freshness clock')):
            returned, started = control.timed_account(c, object(), 'node002')
            report = control.require_account_fresh(c, {node: started for node in control.NODES}, 'synthetic_check')
        self.assertIs(returned, facts); request.assert_called_once()
        self.assertEqual(report['conservative_age_seconds'], {node: 10. for node in control.NODES})
        self.assertEqual(saved.call_args_list[0].args[2]['request_start_monotonic'], 100.)
        self.assertEqual(saved.call_args_list[0].args[2]['remote_capture_epoch_provenance_only'], 10**12)
        starts = {node: 100. for node in control.NODES}
        with patch.object(control, 'save'), patch.object(control.time, 'monotonic', return_value=220.):
            self.assertEqual(control.require_account_fresh(c, starts, 'boundary')['maximum_age_seconds'], 120)
        with patch.object(control, 'save'), patch.object(control.time, 'monotonic', return_value=220.001):
            with self.assertRaisesRegex(RuntimeError, 'expired'):
                control.require_account_fresh(c, starts, 'expired')

    def test_first_cli_prepared_age_is_local_monotonic_and_original_resources_and_single_opportunity_remain(self):
        c = control.context(); run = c['target']['run_prefix'] + '20261107T000000Z'
        prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=control.KEY,
            signature=c['signature'], prefix=c['target']['prefix'], interval=c['target']['interval'],
            complete_account_nodes=list(control.NODES), account_reconciled_for_allowed_nodes=True,
            worker_reobserves_and_holds_resources=True, expected_count=None, startup_order=control.STARTUP_ORDER,
            allowed_nodes=['node006'], run_id=run, command=control.phase_command(c, run),
            prepared_at_epoch=10**12, prepared_at_monotonic=100.,
            freshness_clock='LOCAL_MONOTONIC_REQUEST_START_TO_CHECK')
        with patch.object(control, 'reservation_snapshot', return_value=[]), \
                patch.object(control.time, 'monotonic', return_value=110.), \
                patch.object(control.time, 'time', side_effect=AssertionError('CLI age uses local monotonic')):
            argv = control.submission_argv(c, prepared)
        for flag, expected in (('--cpu', '12'), ('--ram-mb', '65536'), ('--max-auto-retry', '0'),
                ('--allowed-node', 'node006'), ('--signature', control.SIGNATURE)):
            self.assertEqual(argv[argv.index(flag) + 1], expected)
        self.assertIn('--protect-from-auto-eviction', argv); self.assertNotIn('\\', prepared['command'])
        self.assertEqual(set(control.RETAINED_UNKNOWN_NODES), {'node001', 'node004', 'node005'})
        with patch.object(control, 'reservation_snapshot', return_value=[]), \
                patch.object(control.time, 'monotonic', return_value=221.):
            with self.assertRaisesRegex(RuntimeError, 'singleton command/node'):
                control.submission_argv(c, prepared)
        bad = copy.deepcopy(prepared); bad['allowed_nodes'] = ['node004']
        with patch.object(control.time, 'monotonic', return_value=110.):
            with self.assertRaisesRegex(RuntimeError, 'singleton command/node'):
                control.submission_argv(c, bad)


if __name__ == '__main__': unittest.main()
