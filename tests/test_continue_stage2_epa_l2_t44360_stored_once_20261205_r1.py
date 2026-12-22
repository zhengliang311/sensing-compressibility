"""New caller contracts only; no remote connection or stored-science calculation."""
import copy
import io
import json
import os
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts' / 'revision'))
import continue_stage2_epa_l2_t44360_stored_once_20261205_r1 as new


class CallerContracts(unittest.TestCase):
    def setUp(self):
        self.authority = dict(state='HUMAN_AUTHORIZED_T44360_SINGLE_STORED_CONTINUATION_NEXT_OPPORTUNITY',
            task_id=new.TASK, batch=new.BATCH, node=new.NODE, prepare_this_turn_only=True,
            previous_stored_identity_remains_consumed=True, original_small_copy_reused_not_recollected=True,
            original_stored_command_unchanged=True, future_read=False)
        self.old_intent = dict(state='CONSUMED_BEFORE_ONE_ORIGINAL_BATCH_STORED_REQUEST',
            task_id=new.TASK, batch=new.BATCH, node=new.NODE, remote_writes=False)
        self.hold = dict(state='WAVE6_FIRST14_ACCEPTED_ITEM15_STORED_ESTABLISHMENT_HOLD_NO_NEW_DISPATCH',
            item15=dict(task_id=new.TASK, batch=new.BATCH, node=new.NODE, original_exit_code=0,
                original_exit_token_matches=True, first_copy_completed=True, stored_intent_present=True,
                stored_result_present=False, stored_verified_present=False, selected_node_stored_request_reached=False),
            failure=dict(phase='gateway_connection_before_selected_session_and_node_request', original_outer_exit=2))
        self.documents = {new.AUTHORITY:self.authority,
            new.REVIEW:dict(independent='PASS', reviewed_consumer=new.SCRIPT),
            new.previous.REVIEW:dict(independent='PASS', reviewed_consumer=new.previous.SCRIPT), new.HOLD:self.hold,
            new.previous_path('intent').relative_to(new.LOCAL).as_posix():self.old_intent}
        self.spec = dict(batch=new.BATCH, node=new.NODE, expected=dict(scheduler_task_id=new.TASK,
            original_budget=94, computed_owner_coordinates=32, daily_columns=64))
        self.report = dict(state='PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY', batch=new.BATCH,
            task_id=new.TASK, node=new.NODE, uid=1004, gid=1008, checked_direct_owners=32, checked_daily_columns=64)
        self.saved, self.existing = {}, set()
        self.session = MagicMock()
        self.session.__enter__.return_value = self.session
        self.session.__exit__.return_value = False
        self.session.selected_gateway = 'GPU2'
        self.session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(self.report), stderr='')
        self.patches = [patch.object(new.original, 'read', side_effect=lambda p: copy.deepcopy(self.documents[Path(p).as_posix()])),
            patch.object(new.previous, 'bindings', return_value=self.spec),
            patch.object(new.previous, 'command_for', return_value='UNCHANGED_ORIGINAL_COMMAND'),
            patch.object(new.previous.protocol, 'keys', return_value={}),
            patch.object(new.access, 'KeyObservationSession', return_value=self.session),
            patch.object(Path, 'exists', lambda p: str(p) in self.existing),
            patch.object(new, 'save', side_effect=self.save), patch('sys.stdout', new_callable=io.StringIO),
            patch.dict(os.environ, {key:'synthetic-test-value' for key in new.access.PASSWORD_ENVIRONMENTS})]
        self.mocks = [p.start() for p in self.patches]
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for p in reversed(self.patches):
            p.stop()

    def save(self, label, value):
        path = str(Path(f'{new.BASE}.{label}.json'))
        if path in self.existing:
            raise FileExistsError(path)
        self.existing.add(path)
        self.saved[label] = copy.deepcopy(value)

    def assert_clean(self):
        self.assertTrue(all(key not in os.environ for key in new.access.PASSWORD_ENVIRONMENTS))

    def test_prepare_then_one_fixed_request_and_no_replay(self):
        old = copy.deepcopy(self.documents)
        self.assertEqual(new.main([]), 0)
        self.mocks[4].assert_not_called()
        self.assertEqual(self.saved, {})
        self.assertEqual(new.main(['--execute']), 0)
        self.session.node.assert_called_once_with(new.NODE, 'UNCHANGED_ORIGINAL_COMMAND', timeout=45)
        self.assertEqual(list(self.saved), ['intent', 'result', 'verified'])
        self.assertEqual(self.saved['verified'], self.report)
        self.assertEqual(self.documents, old)
        self.assertEqual(new.main(['--execute']), 2)
        self.assertEqual(self.session.node.call_count, 1)
        self.assert_clean()

    def test_missing_authority_reviews_or_changed_original_hold_stop_before_session(self):
        for name in ('authority', 'new_review', 'old_review', 'hold', 'old_result', 'scope'):
            with self.subTest(name=name):
                docs = copy.deepcopy(self.documents)
                if name == 'authority': self.documents[new.AUTHORITY]['state'] = 'NOT_AUTHORIZED'
                elif name == 'new_review': self.documents[new.REVIEW]['independent'] = 'HOLD'
                elif name == 'old_review': self.documents[new.previous.REVIEW]['independent'] = 'HOLD'
                elif name == 'hold': self.documents[new.HOLD]['item15']['task_id'] = 'tOTHER'
                elif name == 'old_result': self.existing.add(str(new.previous_path('result')))
                elif name == 'scope': self.spec['node'] = 'node002'
                self.assertEqual(new.main(['--execute']), 2)
                self.mocks[4].assert_not_called()
                self.assertEqual(self.saved, {})
                self.assert_clean()
                self.documents = docs
                self.existing.clear()
                self.spec['node'] = new.NODE

    def test_gateway_failure_consumes_only_new_intent_and_retains_failure(self):
        self.session.__enter__.side_effect = RuntimeError('synthetic JumpChainUnavailable')
        self.assertEqual(new.main(['--execute']), 2)
        self.session.node.assert_not_called()
        self.assertEqual(list(self.saved), ['intent', 'failure'])
        self.assertNotIn('result', self.saved)
        self.assertIn('synthetic JumpChainUnavailable', self.saved['failure']['error'])
        self.assert_clean()

    def test_failed_or_mismatched_reply_retained_without_verified_or_second_request(self):
        for name in ('nonzero', 'stderr', 'task', 'batch', 'node'):
            with self.subTest(name=name):
                report = dict(self.report)
                if name in ('task', 'batch', 'node'):
                    report[{'task':'task_id', 'batch':'batch', 'node':'node'}[name]] = 'wrong'
                self.session.node.return_value = SimpleNamespace(returncode=1 if name=='nonzero' else 0,
                    stdout=json.dumps(report), stderr='synthetic failure' if name=='stderr' else '')
                before = self.session.node.call_count
                self.assertEqual(new.main(['--execute']), 2)
                self.assertEqual(self.session.node.call_count, before+1)
                self.assertEqual(list(self.saved), ['intent', 'result', 'failure'])
                self.assertNotIn('verified', self.saved)
                self.assert_clean()
                self.saved.clear()
                self.existing.clear()


if __name__ == '__main__':
    unittest.main()
