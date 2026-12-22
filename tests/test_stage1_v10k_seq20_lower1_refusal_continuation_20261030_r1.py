"""FIRST three memory-only contracts for this concrete new same-run continuation."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/revision/continue_stage1_v10k_seq20_lower1_local_refusal_once_20261030_r1.py'
SPEC = importlib.util.spec_from_file_location('new_seq20_lower1_local_refusal', SOURCE)
q = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(q)


class NewLower1ContinuationContracts(unittest.TestCase):
    def test_only_independently_proven_same_run_precreation_refusal(self):
        trace = ('  File "command.py", line 92, in cmd_submit\n    with deps.state_lock():\n'
            '  File "locks.py", line 72, in _ensure_lock_file\n    path.touch()\n'
            "PermissionError: [Errno 13] Permission denied: " + repr(str(q.original.records.STATE / '.lock')) + '\n')
        result = dict(returncode=1, uncertain=False, stdout='', stderr=trace)
        proof = dict(state='PASS_CONFIRMED_LOCAL_STATE_ACCESS_REFUSAL_BEFORE_TASK_CREATION', independent='PASS',
            target_key=q.KEY, run_id=q.RUN, signature=q.original.context(q.KEY)['signature'],
            canonical_state=q.original.records.STATE.as_posix(), canonical_queue_and_archive_read_only_reconciliation=dict(
                new_signature_matches=0, new_run_id_matches=0, task_created_by_this_invocation=False))
        q.validate_refusal(result, proof)
        for changed in (dict(stdout='submitted t999'), dict(uncertain=True), dict(stderr=trace.replace('path.touch()', 'save_state()'))):
            with self.assertRaises(RuntimeError): q.validate_refusal(dict(result, **changed), proof)
        for changed in (dict(target_key='seq20_right'), dict(run_id=q.RUN+'x'), dict(canonical_state='alternate')):
            with self.assertRaises(RuntimeError): q.validate_refusal(result, dict(proof, **changed))

    def test_resource_hold_stops_actual_and_failures_clear_four_environment_names(self):
        with mock.patch.object(q, 'bound_original', return_value={'key':q.KEY}), mock.patch.object(q, 'path') as path, \
                mock.patch.object(q, 'save') as save, mock.patch.object(q, 'fresh_prepare', return_value=q.held('resource hold')), \
                mock.patch.object(q, 'submit') as submit:
            path.return_value.exists.return_value=False
            self.assertEqual(q.run_once()['state'], 'SEQ20_LOWER1_LINKED_ADMISSION_HOLD_ACTUAL_UNATTEMPTED')
            submit.assert_not_called(); self.assertEqual(save.call_args_list[0].args[0], 'run_intent')
        with mock.patch.dict(os.environ, {name:'synthetic' for name in q.original.access.PASSWORD_ENVIRONMENTS}), \
                mock.patch.object(q, 'run_once', side_effect=RuntimeError('selected request failed')), \
                mock.patch.object(q, 'save'), mock.patch('builtins.print'):
            self.assertEqual(q.main(['--execute']),2)
            self.assertTrue(all(name not in os.environ for name in q.original.access.PASSWORD_ENVIRONMENTS))

    def test_same_sole_cli_explicit_context_and_first_canonical_receipt_only(self):
        c=q.original.context(q.KEY); receipt=dict(task_id='t39999',run_id=q.RUN,scientific_acceptance=False)
        with mock.patch.object(q, 'bound_original', return_value=c), mock.patch.object(q.original, 'submit', return_value=receipt) as submit, \
                mock.patch.object(q.original, 'save') as save:
            self.assertEqual(q.submit(c),receipt)
            submit.assert_called_once_with(dict(c,base=q.BASE))
            save.assert_called_once_with(c,'receipt',receipt)
        with mock.patch.object(q, 'bound_original', return_value=c), mock.patch.object(q.original, 'submit', side_effect=RuntimeError('uncertain')), \
                mock.patch.object(q.original, 'save') as save:
            with self.assertRaises(RuntimeError): q.submit(c)
            save.assert_not_called()


if __name__=='__main__': unittest.main()
