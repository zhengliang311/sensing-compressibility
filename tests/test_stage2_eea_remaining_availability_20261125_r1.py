"""New mask-pattern/profile interfaces only; synthetic masks, no original arrays."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import stage2_eea_remaining_availability_20261125_r1 as w
import prepare_submit_stage2_eea_remaining_availability_once_20261125_r1 as c


class EEAAvailabilityContracts(unittest.TestCase):
    def test_yearwise_real_mask_patterns_empty_hours_and_unretained_counts(self):
        mask=np.asarray([[1,0,1,0,1],[1,0,0,1,1],[0,0,1,1,1],
                         [0,1,1,0,1],[1,1,0,1,1],[0,0,1,1,1]],dtype=bool)
        ranking=np.asarray([1,0,2,3,4],dtype=np.int64)
        rows,budgets=w.profile(mask,ranking,(1,2),(('a',0,3),('b',3,6)),np=np)
        self.assertEqual([(r['budget'],r['year']) for r in rows],[(1,'a'),(1,'b'),(2,'a'),(2,'b')])
        self.assertEqual([r['availability_patterns'] for r in rows],[1,2,2,3])
        self.assertEqual([r['empty_input_rows'] for r in rows],[3,1,1,1])
        self.assertEqual([r['largest_pattern_rows'] for r in rows],[3,2,2,1])
        self.assertEqual([r['unretained_scored_count'] for r in rows],[9,8,7,7])
        self.assertEqual([r['seven_lambda_factorization_coordinates'] for r in budgets],[7,21])
        self.assertEqual([r['pooled_unretained_scored_count'] for r in budgets],[17,14])
        with self.assertRaisesRegex(ValueError,'boolean'):w.profile(mask.astype(np.uint8),ranking,(1,2),(('a',0,3),('b',3,6)),np=np)

    def test_original4096_cap_includes_empty_pattern_and_preserves_blocked_budget(self):
        integers=np.arange(4097,dtype=np.uint16)
        selected=((integers[:,None]>>np.arange(13,dtype=np.uint16))&1).astype(bool)
        mask=np.column_stack((selected,np.ones(4097,dtype=bool)))
        rows,budgets=w.profile(mask,np.arange(14,dtype=np.int64),(12,13),(('synthetic_training',0,4097),),np=np)
        self.assertEqual([r['availability_patterns'] for r in rows],[4096,4097])
        self.assertEqual([r['empty_input_rows'] for r in rows],[2,1])
        self.assertEqual([r['within_all_year_limits'] for r in budgets],[True,False])
        self.assertEqual([r['pattern_limit'] for r in rows],[4096,4096])
        self.assertEqual(rows[1]['unretained_scored_count'],4097)
        self.assertNotIn(3,w.BUDGETS)

    def test_real_source_imports_config_and_new_controller_scope(self):
        with patch.object(w,'ORIGINAL_SOURCE',ROOT/'scripts/revision'/(w.ORIGINAL_NAME+'.py')), \
                patch.object(w,'TRAIN_BINDER',ROOT/'scripts/revision/stage2_three_mature_train_only_covariance_20261110_r1.py'), \
                patch.object(w,'CORE',ROOT/'scripts/revision/stage2_train_only_graph_signal_validation.py'):
            imported=w.load_math()
            self.assertEqual(imported['original_pattern_limit'],4096)
            self.assertEqual(Path(imported['original_calibration_source']).resolve(),w.ORIGINAL_SOURCE.resolve())
        self.assertEqual(json.loads((ROOT/c.CONFIG).read_text(encoding='utf-8')),w.binding_definition())
        inputs=c.required_inputs();self.assertEqual(len(inputs),16)
        self.assertTrue({'model','operator','raw_truth','validation_z','covariance'}.isdisjoint(inputs))
        self.assertEqual(set(w.source_inputs())&{'mask','timestamps','ids','graph_ids','ranking','sentinels'},
            {'mask','timestamps','ids','graph_ids','ranking','sentinels'})
        wire,inventory=c.members();self.assertLessEqual(len(wire),65536)
        self.assertEqual([r['name'] for r in inventory],[w.NAME+'.py',w.NAME+'.json'])
        compile(c.NODE,'new-profile-node','exec')
        self.assertIn('source_bindings=worker.load_math()',c.NODE)
        item=c.descriptor('node006')
        self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
        self.assertIn('timeout 300s',item['cmd']);self.assertNotIn('--budget',item['cmd'])
        audit=c.queue_audit(item,[dict(signature='other',status='queued',allowed_nodes=['node006'],cpu_cores=999)])
        self.assertTrue(audit['exact_signature_absent'])
        expected=c.expected_complete('t999030','node006')
        self.assertEqual((expected['coordinates'],expected['budget_count']),(44,11))
        self.assertFalse(expected['remaining_calibration_released'])
        self.assertNotIn('all_budgets_within_pattern_limit',expected)


if __name__=='__main__':unittest.main()
