"""FIRST3 only for this newly authorized scalar-metadata continuation scope."""
import ast
from io import StringIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage1_v10k_seq8_lower1_scalar_metadata_continuation_once_20261104_r1 as control


class FirstMetadataContinuationController(unittest.TestCase):
    def test_first_actual_authority_failure_receipt_and_null_source_binding(self):
        c = control.context(); definition = control.definition(c)
        self.assertIsNone(definition['scientific_binding']['scalar']['task_id'])
        self.assertEqual(definition['scientific_binding']['scalar']['source_record'], control.worker.RELEASE)
        self.assertEqual((c['coordinate'], definition['interval']), ('09875000_09937500', [.9875, .99375]))
        self.assertEqual(c['retired_previous_attempt']['id'], 't28708')
        self.assertEqual(c['retired_previous_attempt']['exit_status_token'], '1793778477454061900:30084:26976')
        original = control.read_record
        def changed(path):
            row = original(path)
            return {**row, 'old_failed_task_or_actual_or_installation_replayed': True} if path == control.AUTHORITY else row
        with patch.object(control, 'read_record', side_effect=changed), patch.object(control.access, 'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError, 'scalar-metadata authority'):
                control.definition(control.context())
            session.assert_not_called()

    def test_first_only_exact_retired_row_exception_and_correct_r3_coordinate(self):
        c = control.context(); control.definition(c)
        old = dict(c['retired_previous_attempt'], status='failed')
        self.assertTrue(control.allow_retired_row(c, old))
        for delta in (dict(id='t99999'), dict(status='running'), dict(exit_status_token='different'),
                      dict(signature=c['signature']), dict(cmd=old['cmd'] + ' changed')):
            self.assertFalse(control.allow_retired_row(c, dict(old, **delta)))
        archive = Mock(); archive.exists.return_value = True
        archive.open.side_effect = lambda **kwargs: StringIO(control.json.dumps(old) + '\n')
        state = Mock(); state.__truediv__ = Mock(return_value=archive)
        with patch.object(control.records, 'queue_tasks', return_value=[old]), patch.object(control.records, 'STATE', state):
            control.require_unattempted(c)
            with patch.object(control.records, 'queue_tasks', return_value=[dict(old, id='t99999')]):
                with self.assertRaisesRegex(RuntimeError, 'not the exact proved retired'):
                    control.require_unattempted(c)
        self.assertEqual(control.TARGET_SOURCE, control.protocol.TARGET_SOURCE)
        line = next(line for line in control.TARGET_SOURCE.splitlines() if line.startswith('coordinate='))
        scope = dict(prefix=control.worker.TARGET['prefix'], re=control.re); exec(line, scope)
        self.assertEqual(scope['coordinate'], c['coordinate'])
        self.assertNotIn('scalar-metadata-continuation', old['signature'])

    def test_first_new_POSIX_singleton_argv_and_selected_failure_stop_retention(self):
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
        self.assertIn('scalar-metadata-continuation', c['signature'])
        self.assertNotIn('seq20', command + c['snapshot'] + c['signature'])
        tree = ast.parse(Path(control.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
        self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'protocol'
            and node.func.attr in ('prepare', 'submit', 'main') for node in ast.walk(tree)))
        session = Mock(); session.selected_gateway = 'GPU2'
        session.login.return_value = SimpleNamespace(returncode=1, stdout='partial continuation', stderr='bounded failure')
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        definition = control.read_record(c['config'].relative_to(control.LOCAL))
        with patch.object(control, 'require_reviews'), patch.object(control, 'definition', return_value=definition), \
                patch.object(control, 'require_unattempted'), patch.object(control, 'save'), \
                patch.object(control.protocol.retained, 'save') as retained, \
                patch.object(control.access, 'KeyObservationSession', return_value=manager), \
                patch.object(control.subprocess, 'run') as cli:
            with self.assertRaisesRegex(RuntimeError, 'no later remote or queue or replay'):
                control.prepare(c)
            self.assertEqual(session.login.call_count, 1)
            session.node.assert_not_called(); cli.assert_not_called()
            retained.assert_called_once_with(c, 'preinstall_target', dict(selected_gateway='GPU2', returncode=1,
                stdout='partial continuation', stderr='bounded failure'))


if __name__ == '__main__': unittest.main()
