"""FIRST3 adopted-partition tests; small saved metadata and synthetic IDs only."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from scripts.revision import stage2_three_mature_random_sentinel_ids_20261111_r1 as worker
from scripts.revision import prepare_submit_stage2_three_mature_random_sentinel_ids_once_20261111_r1 as control

ROOT=Path(__file__).resolve().parents[1]


class FixedRandomSentinels(unittest.TestCase):
    def test_all_three_saved_metadata_bind_to_own_training_axes(self):
        for case,s in worker.COHORTS.items():
            path=ROOT/'logs/stage1b_full_training_complete_ranking_originals_20261020_r1'/s['ranking_case']/'complete.json'
            complete=json.loads(path.read_text(encoding='utf-8'));worker.bind_metadata(case,complete)
            wrong=copy.deepcopy(complete);wrong['inputs']['boundary_node_axis']=wrong['inputs']['original_node_axis']
            with self.subTest(case=case),self.assertRaises(ValueError):worker.bind_metadata(case,wrong)
            wrong=copy.deepcopy(complete);wrong['case']='wrong_case'
            with self.assertRaises(ValueError):worker.bind_metadata(case,wrong)

    def test_one_uniform_draw_preserves_remaining_rank_ids_and_all_budgets(self):
        for case,s in worker.COHORTS.items():
            n=s['N'];ids=np.arange(n).astype(s['physical_dtype']);ranking=np.arange(n-1,-1,-1,dtype=np.int64)
            arrays,summary=worker.select_partition(case,ids,ids.copy(),ranking,ids[ranking])
            expected_rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261111,s['case_index'],0])))
            expected=np.sort(expected_rng.choice(n,size=s['sentinel_count'],replace=False))
            np.testing.assert_array_equal(arrays['fixed_sentinel_row_positions'],expected)
            keep=~np.isin(ranking,expected);np.testing.assert_array_equal(arrays['candidate_row_positions'],ranking[keep])
            np.testing.assert_array_equal(arrays['candidate_physical_ids'],ids[ranking[keep]])
            np.testing.assert_array_equal(np.sort(arrays['constrained_ranking_rows']),np.arange(n))
            self.assertEqual(summary['original_budgets'],s['budgets']);self.assertEqual(summary['draws'],1)
            self.assertLessEqual(max(s['budgets']),len(arrays['candidate_row_positions']))
            self.assertEqual(summary['fixed_sentinel_count'],(n+9)//10)
            with self.assertRaises(ValueError):worker.select_partition(case,ids,ids[::-1],ranking,ids[ranking])

    def test_new_adoption_configuration_minimal_inputs_and_dispatch(self):
        self.assertEqual(json.loads((ROOT/control.CONFIG).read_text(encoding='utf-8')),worker.binding_definition())
        adoption=json.loads((ROOT/worker.ADOPTION).read_text(encoding='utf-8'))
        self.assertEqual(adoption['case_sentinel_counts'],{'eea_l0':15,'webtris_l0':75,'tamu_load_l0':113})
        self.assertEqual(len(worker.source_inputs()),15);self.assertEqual(len(control.inputs_for()),16)
        for case in worker.COHORTS:
            self.assertEqual(set(worker.cohort_inputs(case)),{'ranking_complete','physical_ids','boundary_ids','ranking','ranked_ids'})
        item=control.descriptor('node003')
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(1,1024,0,False))
        self.assertIn('timeout 300s env',item['command']);self.assertNotIn('\\',item['command'])
        with patch.object(control,'read',return_value={}),patch.object(control.access,'KeyObservationSession') as session,patch.object(control,'save'):
            with self.assertRaisesRegex(RuntimeError,'independent review'):control.prepare()
            session.assert_not_called()


if __name__=='__main__':unittest.main()
