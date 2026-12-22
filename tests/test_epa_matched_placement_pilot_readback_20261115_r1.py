"""New pilot original-only collector contracts, with no remote or real results."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'scripts/revision'))
import readback_stage2_epa_matched_placement_pilots_once_20261115_r1 as reader


def fixture(case='L1__full_training'):
    item = reader.control.descriptor(case, 'node003')
    receipt = dict(item, state='DETERMINISTIC_SCORING_PILOT_SUBMITTED_NOT_ACCEPTED',
        task_id='t999999', result_sync=False, scientific_acceptance=False)
    row = dict(item, id='t999999', status='done', exit_code=0, exit_status_token='synthetic-token',
        exit_status_path='/tmp/scheduleurm_exit_t999999_synthetic', log_path='/tmp/sched_t999999.log')
    return item, receipt, row


class NewOriginalReadbackContracts(unittest.TestCase):
    def test_identity_and_nonterminal_stop_before_session(self):
        item, receipt, row = fixture()
        self.assertEqual(reader.bind_task('L1__full_training', receipt, row), item)
        running = dict(row, status='running', exit_code=None)
        self.assertIsNone(reader.bind_task('L1__full_training', receipt, running))
        for key, changed in (('signature', 'another_task'), ('exit_status_token', ''), ('log_path', '/tmp/another.log')):
            bad = dict(row, **{key: changed})
            with self.assertRaises(RuntimeError): reader.bind_task('L1__full_training', receipt, bad)

    def test_complete_summary_keeps_l2_hold_and_arrays_unverified(self):
        for case, computed, aliases, unavailable in (
                ('L1__full_training', 30, 3, 0), ('L2__full_training', 20, 2, 11)):
            item, _, _ = fixture(case)
            wanted = reader.wanted_summary(case, item, 't999999')
            value = dict(wanted, status_counts=dict(computed=computed, primary_reuse=11,
                exact_set_alias=aliases, unavailable=unavailable), daily_columns=computed*2,
                json_outputs=['ledger.json', 'columns.json', 'point_totals.json'],
                artifacts={name+'.npy': dict(shape=[365, computed*2], dtype=dtype) for name, dtype in (
                    ('model_sse','float64'), ('matched_reference_sse','float64'), ('valid_count','int64'))})
            value['artifacts']['day_start_us.npy'] = dict(shape=[365], dtype='int64')
            self.assertEqual(reader.check_summary(value, wanted), value['status_counts'])
            bad = copy.deepcopy(value); bad['status_counts']['unavailable'] = 0 if unavailable else 11
            with self.assertRaisesRegex(RuntimeError, 'ledger-count'): reader.check_summary(bad, wanted)
            bad = copy.deepcopy(value); bad['artifacts']['valid_count.npy']['dtype'] = 'float64'
            with self.assertRaisesRegex(RuntimeError, 'shapes'): reader.check_summary(bad, wanted)
            self.assertFalse(value['scientific_acceptance'])

    def test_selected_failure_retained_before_parse_and_no_followup(self):
        _, receipt, row = fixture()
        saved, calls = [], []
        class Session:
            selected_gateway = 'GPU2'
            def __init__(self, keys): pass
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, *args, **kwargs):
                calls.append(args)
                return SimpleNamespace(returncode=1, stdout='not JSON', stderr='synthetic failure')
        def read(path):
            if path == reader.REVIEW: return dict(independent='PASS', reviewed_reader=reader.READER)
            return receipt
        with patch.object(reader.control, 'read', side_effect=read), \
                patch.object(reader.control, 'save', side_effect=lambda label, value:saved.append((label,value))), \
                patch.object(reader.control.records, 'exact_queue_records', return_value={'t999999':row}), \
                patch.object(reader.control.access, 'KeyObservationSession', Session), \
                patch.object(reader.protocol, 'keys', return_value={}), \
                patch.object(reader.control.access.transport, 'python_command', return_value='synthetic request'), \
                patch.object(Path, 'exists', return_value=False):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                reader.collect('L1__full_training')
        self.assertEqual(len(calls), 1)
        self.assertEqual([label.rsplit('.',1)[1] for label,_ in saved], ['readback_intent','readback_result'])
        self.assertEqual(saved[-1][1]['stdout'], 'not JSON')


if __name__ == '__main__': unittest.main()
