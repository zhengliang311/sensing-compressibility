"""FIRST3 for the new once-only seq8 controller binding, no actual Session/CLI."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage1_v10k_seq8_lower1_verifiedfirst_once_20261104_r1 as control


class FirstNewSeq8Controller(unittest.TestCase):
    def test_first_actual_local_seq7_19194_19337_and_direct_human_binding(self):
        c = control.context(); definition = control.definition(c)
        self.assertEqual((c['coordinate'], definition['interval']), ('09875000_09937500', [.9875, .99375]))
        self.assertEqual(definition['scientific_binding']['adjacent_leaf']['job_id'], '19194')
        self.assertEqual(definition['scientific_binding']['failed_parent']['job_id'], '19337')
        self.assertIsNone(definition['expected_count'])
        self.assertFalse(definition['scientific_binding']['bisection']['shared_midpoint_observed'])
        original = control.read_record
        def changed(path):
            value = original(path)
            return {**value, 'old_actual_or_recovery_replay_authorized': True} if path == control.AUTHORITY else value
        with patch.object(control, 'read_record', side_effect=changed), patch.object(control.access, 'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError, 'human seq8 lower authority'):
                control.definition(c)
            session.assert_not_called()

    def test_first_new_context_POSIX_sole_singleton_resource_argv_and_no_old_actual(self):
        c = control.context(); run = control.worker.RUN_PREFIX + '20261104T120000Z'
        command = control.phase_command(c, run)
        prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=control.worker.KEY,
            signature=c['signature'], prefix=control.worker.TARGET['prefix'], interval=control.worker.TARGET['interval'],
            complete_account_nodes=list(control.NODES), account_reconciled_for_allowed_nodes=True,
            worker_reobserves_and_holds_resources=True, expected_count=None, startup_order=control.STARTUP_ORDER,
            allowed_nodes=['node002'], run_id=run, command=command, prepared_at_epoch=control.time.time())
        with patch.object(control, 'reservation_snapshot', return_value=[]): argv = control.submission_argv(c, prepared)
        for flag, value in (('--cpu', '12'), ('--ram-mb', '65536'), ('--max-auto-retry', '0'), ('--allowed-node', 'node002')):
            self.assertEqual(argv[argv.index(flag) + 1], value)
        self.assertIn('--protect-from-auto-eviction', argv)
        self.assertNotIn('\\', command + control.ROOT + control.PYTHON)
        self.assertIn(control.worker.KEY, command)
        self.assertIn('newdirection', c['signature'])
        self.assertNotIn('seq20', command + c['snapshot'] + c['signature'])
        tree = ast.parse(Path(control.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
        self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'protocol'
            and node.func.attr in ('prepare', 'submit', 'main') for node in ast.walk(tree)))

    def test_first_selected_failure_retained_under_new_scope_before_any_later_request_or_CLI(self):
        c = control.context(); session = Mock()
        session.selected_gateway = 'GPU2'
        session.login.return_value = SimpleNamespace(returncode=1, stdout='partial new target', stderr='bounded failure')
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        definition = control.read_record(c['config'].relative_to(control.LOCAL))
        with patch.object(control, 'require_reviews'), patch.object(control, 'definition', return_value=definition), \
                patch.object(control, 'require_unattempted'), patch.object(control, 'save'), \
                patch.object(control.protocol.retained, 'save') as capture, \
                patch.object(control.access, 'KeyObservationSession', return_value=manager), \
                patch.object(control.subprocess, 'run') as cli:
            with self.assertRaisesRegex(RuntimeError, 'no later remote or queue or replay'):
                control.prepare(c)
            self.assertEqual(session.login.call_count, 1)
            session.node.assert_not_called(); cli.assert_not_called()
            capture.assert_called_once_with(c, 'preinstall_target', dict(selected_gateway='GPU2', returncode=1,
                stdout='partial new target', stderr='bounded failure'))


if __name__ == '__main__': unittest.main()
