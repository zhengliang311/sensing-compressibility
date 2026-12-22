"""First contracts only for the new, fixed two-coordinate continuation mode."""
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
C = importlib.import_module('prepare_submit_stage1b_three_selected_layer_fixed_outer_once_20261107_r1')


def original_records():
    relative = lambda suffix: Path(str(C.BASE) + suffix).relative_to(C.LOCAL).as_posix()
    return {
        C.PAIR_REVIEW: dict(independent='PASS', reviewed_controller=C.CONTROLLER,
                            reviewed_mode='continue-uncreated-pair-once'),
        C.PAIR_AUTHORITY: dict(state='HUMAN_AUTHORIZED_SECTION73_UNCREATED_WEBTRIS_TAMU_PAIR_ONCE',
            fixed_cases={'webtris_l0': 'W_corr', 'tamu_load_l0': 'W_mi'}, source_reinstallation=False,
            max_auto_retry=0, result_sync=False),
        relative('.selected.webtris_l0.submission_intent.json'): dict(
            C.descriptor('selected', 'webtris_l0', 'node004'),
            state='CONSUMED_BEFORE_ONE_SELECTED_LAYER_FIXED_OUTER_NODE_ADMISSION'),
        relative('.selected.webtris_l0.submit.disposition.json'): dict(
            state='HOLD_NEW_SELECTED_LAYER_FIXED_OUTER_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',
            error_type='AuthenticationException', error='Authentication failed: transport shut down or saw EOF'),
        relative('.selected.eea_l0.submission_receipt.json'): dict(
            C.descriptor('selected', 'eea_l0', 'node003'),
            state='NEW_SELECTED_LAYER_FIXED_OUTER_SUBMITTED_NOT_ACCEPTED',
            task_id='t30640', scientific_acceptance=False),
    }


class UncreatedPairContinuationContracts(unittest.TestCase):
    def test_new_authority_exact_old_failure_and_created_EEA_are_separate(self):
        values = original_records()
        with patch.object(C, 'read', side_effect=lambda path: values[Path(path).as_posix()]), \
                patch.object(C.Path, 'exists', return_value=False):
            C.require_pair_review()
            C.require_original_pair_uncreated()
            values[C.PAIR_AUTHORITY]['fixed_cases']['eea_l0'] = 'W_layer5'
            with self.assertRaisesRegex(RuntimeError, 'exact new human'):
                C.require_pair_review()
        values = original_records()
        with patch.object(C, 'read', side_effect=lambda path: values[Path(path).as_posix()]), \
                patch.object(C.Path, 'exists', side_effect=lambda path: False, autospec=True):
            self.assertNotEqual(C.PAIR_BASE, C.BASE)
        # A genuinely reachable old CLI result invalidates this pre-command-only exception.
        with patch.object(C, 'read', side_effect=lambda path: values[Path(path).as_posix()]), \
                patch.object(C.Path, 'exists', autospec=True,
                    side_effect=lambda path: str(path).endswith('.selected.webtris_l0.submission_result.json')):
            with self.assertRaisesRegex(RuntimeError, 'later/uncertain attempt'):
                C.require_original_pair_uncreated()

    def test_pair_reuses_installation_keeps_original_signatures_and_stops_on_first_failure(self):
        inventory = [dict(name='worker.py', bytes=10), dict(name='config.json', bytes=20)]
        installed = dict(returncode=0, stderr='', stdout=json.dumps(dict(
            first_copy_bytes_compared=True, members=inventory, scientific_execution=False,
            state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY')))
        events = []
        with patch.object(C, 'require_reviews', return_value=object()), \
                patch.object(C, 'require_pair_review'), patch.object(C, 'require_original_pair_uncreated'), \
                patch.object(C, 'installed_inventory', return_value=inventory), patch.object(C, 'read', return_value=installed), \
                patch.object(C, 'require_unattempted'), \
                patch.object(C, 'save', side_effect=lambda label, value, base=C.BASE: events.append((label, base))), \
                patch.object(C, 'prepare', side_effect=AssertionError('no old prepare/install')), \
                patch.object(C, 'submit', side_effect=AssertionError('no old actual submit')), \
                patch.object(C, 'submit_once', side_effect=lambda family, case, node, worker, members, base:
                    dict(case=case, node=node, task_id='synthetic_' + case, base=str(base))) as sole:
            report = C.continue_uncreated_pair_once('selected', 'node004', 'node005')
            self.assertEqual([row['case'] for row in report['task_receipts']], list(C.PAIR_CASES))
            self.assertEqual(sole.call_count, 2)
            self.assertTrue(all(call.args[-1] == C.PAIR_BASE for call in sole.call_args_list))
            self.assertEqual(events, [('pair.continuation_intent', C.PAIR_BASE)])
            for case, node in zip(C.PAIR_CASES, ('node004', 'node005')):
                item = C.descriptor('selected', case, node)
                self.assertEqual(item['signature'], 'sensing-compressibility/' + C.NAME + '/' + case)
                self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1,4096,0,False))
                self.assertIn('timeout 7200s', item['command']); self.assertNotIn('\\', item['command'])
            sole.reset_mock(); sole.side_effect = RuntimeError('selected request failed')
            with self.assertRaisesRegex(RuntimeError, 'selected request failed'):
                C.continue_uncreated_pair_once('selected', 'node004', 'node005')
            self.assertEqual(sole.call_count, 1)
            self.assertEqual(sole.call_args.args[1], 'webtris_l0')

    def test_new_base_result_retained_before_failure_no_CLI_and_main_exit_cleanup(self):
        events = []
        session = SimpleNamespace(selected_gateway='synthetic', node=lambda *args, **kwargs:
            SimpleNamespace(returncode=1, stdout='new bounded failure', stderr='new failure'))
        manager = SimpleNamespace(__enter__=lambda self: session, __exit__=lambda *args: None)
        class Session:
            def __enter__(self): return session
            def __exit__(self, *args): return False
        item = C.descriptor('selected', 'webtris_l0', 'node004')
        worker = C.worker_module('selected')
        with patch.object(C, 'require_unattempted'), \
                patch.object(C, 'save', side_effect=lambda label, value, base=C.BASE: events.append((label, base, value))), \
                patch.object(C.protocol, 'keys', return_value={}), \
                patch.object(C.access, 'KeyObservationSession', return_value=Session()), \
                patch.object(C.access.transport, 'python_command', return_value='synthetic metadata only'), \
                patch.object(C.subprocess, 'run') as cli:
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'):
                C.submit_once('selected', 'webtris_l0', item['node'], worker, [], C.PAIR_BASE)
            self.assertEqual([event[0] for event in events], ['selected.webtris_l0.submission_intent', 'selected.webtris_l0.visibility'])
            self.assertTrue(all(event[1] == C.PAIR_BASE for event in events))
            self.assertEqual(events[-1][2]['returncode'], 1); cli.assert_not_called()
        saved = []
        with patch.object(C, 'continue_uncreated_pair_once', side_effect=RuntimeError('new mode hold')), \
                patch.object(C, 'save', side_effect=lambda label, value, base=C.BASE: saved.append((label, base))), \
                patch.dict(os.environ, {key: 'synthetic-only' for key in C.access.PASSWORD_ENVIRONMENTS}), \
                contextlib.redirect_stdout(io.StringIO()):
            code = C.main(['continue-uncreated-pair-once', '--family', 'selected', '--web-node', 'node004', '--tamu-node', 'node005'])
            self.assertEqual(code, 2)
            self.assertTrue(all(key not in os.environ for key in C.access.PASSWORD_ENVIRONMENTS))
        self.assertEqual(saved[-1][1], C.PAIR_BASE)


if __name__ == '__main__': unittest.main()
