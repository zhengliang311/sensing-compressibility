"""FIRST four missing actions and their own fixed binding; synthetic RAM only."""
import ast
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
import stage1_v10k_four_followup_scalars_20261031_r1 as worker
import prepare_submit_stage1_v10k_four_followup_scalars_once_20261031_r1 as control
import stage1_v10k_seq17_replacement_tree_scalar_20261020_r3 as tree


class FourMissingScalarActions(unittest.TestCase):
    def test_seq16_two_new_tree_matches_and_hold(self):
        lv=np.array([.8126,.8187]);uv=np.array([.8189,.8249]);le=np.array([.1,.2]);ue=np.array([.3,.4])
        fv=np.r_[lv,uv];fe=np.r_[le,ue]
        arrays=dict(lower16=(lv,le),upper16=(uv,ue),failed16=(fv,fe),history16=(np.r_[.801,.8123,fv],np.r_[.8,.9,fe]))
        result=worker.seq16_tree(arrays,original=control.contract,tree=tree)
        self.assertTrue(result['comparison_passed']);self.assertEqual(result['new_per_mode_comparisons'],2)
        self.assertEqual(result['reused_settled'],['t23152','t19723']);self.assertFalse(result['settled_matches_recomputed'])
        arrays['upper16']=(uv,ue+np.array([0.,2e-6]))
        self.assertFalse(worker.seq16_tree(arrays,original=control.contract,tree=tree)['comparison_passed'])

    def test_seq18_only_new_outer_match_reuses_inner_geometry(self):
        lv=np.array([.969,.97183]);uv=np.array([.97190,.97495]);le=np.array([.1,.2]);ue=np.array([.3,.4])
        arrays=dict(lower18=(lv,le),upper18=(uv,ue),history18=(np.r_[.9501,.96,.96866,lv,uv],np.r_[.7,.8,.9,le,ue]))
        with patch.object(worker,'geometry',wraps=worker.geometry) as geometry:
            result=worker.seq18_outer(arrays,original=control.contract,tree=tree)
        self.assertTrue(result['comparison_passed']);self.assertEqual(result['new_per_mode_comparisons'],1)
        self.assertEqual(geometry.call_count,1);self.assertEqual(geometry.call_args.args[2],.96875)
        self.assertEqual(result['inner_join']['task_id'],'t23153');self.assertFalse(result['inner_join']['recomputed'])
        self.assertFalse(result['extra_t13492_reference_read']);self.assertFalse(result['older_119_or_219_leaf_arrays_read'])

    def test_seq20_real_midpoint_not_inferred_count_and_seq14_location_only(self):
        lv=np.array([1.0065,1.0093]);le=np.array([.1,.2]);pv=np.r_[lv,1.0095,1.012];pe=np.array([.1,.2,.3,.4])
        result=worker.seq20_midpoint(dict(lower20=(lv,le),failed20=(pv,pe)),original=control.contract,tree=tree)
        self.assertTrue(result['comparison_passed']);self.assertIsNone(result['upper_expected_count']);self.assertFalse(result['upper_ready_or_submitted'])
        result=worker.seq20_midpoint(dict(lower20=(lv,le),failed20=(lv,le)),original=control.contract,tree=tree)
        self.assertFalse(result['comparison_passed']);self.assertIsNone(result['boundary']['accepted_right_min'])
        lv=np.linspace(.9126,.9186,81);le=np.ones(81);de=le.copy();de[7]-=1.7e-6
        with patch.object(tree,'mode_match',side_effect=AssertionError('no settled comparison repeat')):
            result=worker.seq14_diagnostic(dict(lower14=(lv,le),failed14=(np.r_[lv,.92],np.r_[de,.5])),original=control.contract,tree=tree)
        self.assertEqual(result['exceeding_mode_count'],1);self.assertEqual(result['largest_difference_rows'][0]['mode_index_zero_based'],7)
        self.assertGreater(result['largest_difference_rows'][0]['signed_modal_difference'],0)
        self.assertIsNone(result['comparison_passed']);self.assertEqual(result['new_per_mode_comparisons'],0)
        self.assertTrue(result['original_modal_disagreement_hold_remains']);self.assertFalse(result['block_energy_or_tolerance_change'])

    def test_new_binding_wire_resources_and_retained_raw_failure(self):
        config=control.definition();self.assertEqual(tuple(config['cases']),tuple(worker.CASES))
        self.assertEqual(len(control.source_inputs(config)),24);self.assertEqual(config['retained_holds'],['seq8','seq10','seq12','seq14_upper'])
        wire=[]
        for name in control.NAMES:
            body=(control.LOCAL/('configs' if name.endswith('.json') else 'scripts/revision')/name).read_bytes()
            wire.append(dict(name=name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
            if name.endswith('.py'):ast.parse(body,feature_version=(3,10))
        self.assertLessEqual(len(json.dumps(wire).encode('ascii')),65536)
        ast.parse(Path(control.__file__).read_bytes(),feature_version=(3,10));ast.parse(control.INPUT_STAT,feature_version=(3,10))
        for case in worker.CASES:
            item=control.task(case,['node002']);self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(1,1024,0,False))
            self.assertIn('--protect-from-auto-eviction',item['argv']);self.assertIn('--skip-launch-staging',item['argv'])
        reply=SimpleNamespace(returncode=2,stdout='unparsed actual Result',stderr='')
        with patch.object(control,'save') as save,patch.object(control.json,'loads',wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError,'no later remote/queue/replay'):control.retain('new_failure',reply,'GPU2')
            self.assertEqual(save.call_args.args[1]['stdout'],reply.stdout);loads.assert_not_called()


if __name__=='__main__':unittest.main()
