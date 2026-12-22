"""FIRST new restricted-comparison cases; synthetic scalar arrays only."""
import ast
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

REVISION=Path(__file__).resolve().parents[1]/'scripts/revision'
sys.path.insert(0,str(REVISION))
import stage1_v10k_three_closure_scalar_followups_20261030_r1 as worker
import prepare_submit_stage1_v10k_three_closure_scalar_followups_once_20261030_r1 as dispatch
import stage1_v10k_seq17_replacement_tree_scalar_20261020_r3 as tree


class NewThreeScalarContracts(unittest.TestCase):
    def test_two_new_lower_midpoints_match_and_hold_disagreement(self):
        for key in ('seq14_midpoint','seq16_midpoint'):
            case=worker.CASES[key];start,end=case['failed']['interval'];cut=case['split']
            av=np.array([start+.001,cut-.001]);ae=np.array([.1,.2])
            pv=np.r_[av,cut+.001,end-.001];pe=np.array([.1,.2,.3,.4])
            arrays=dict(accepted=(av,ae),failed=(pv,pe));summary=dict(failed=dict(relative_residual_max=case['failed']['maximum_relative_residual']))
            value=worker.compare(key,arrays,summary,original=dispatch.contract,tree=tree)
            self.assertTrue(value['comparison_passed']);self.assertTrue(value['new_upper_boundary_numerically_eligible'])
            self.assertIsNone(value['new_upper_expected_count']);self.assertFalse(value['diagnostic_partition']['counts_are_completeness_witnesses'])
            arrays['accepted']=(av,ae+np.array([0.,2e-6]))
            value=worker.compare(key,arrays,summary,original=dispatch.contract,tree=tree)
            self.assertFalse(value['comparison_passed']);self.assertFalse(value['new_upper_boundary_numerically_eligible'])
            arrays=dict(accepted=(av,ae),failed=(pv[:2],pe[:2]))
            value=worker.compare(key,arrays,summary,original=dispatch.contract,tree=tree)
            self.assertFalse(value['comparison_passed']);self.assertIsNone(value['boundary']['actual_shared_gap'])

    def test_new_inner_upper_match_reuses_settled_lower_without_lower_arrays(self):
        key='seq18_inner_upper_match';case=worker.CASES[key];start,end=case['failed']['interval'];settled=case['settled_lower']
        pv=np.array([start+.001,settled['failed_parent_left_neighbor'],settled['failed_parent_right_neighbor'],end-.0001]);pe=np.array([.1,.2,.3,.4])
        arrays=dict(accepted=(pv[2:].copy(),pe[2:].copy()),failed=(pv,pe))
        summary=dict(failed=dict(relative_residual_max=case['failed']['maximum_relative_residual']))
        value=worker.compare(key,arrays,summary,original=dispatch.contract,tree=tree)
        self.assertTrue(value['comparison_passed']);self.assertTrue(value['accepted_inner_subtree_scalar_consistency_passed'])
        self.assertEqual(value['new_per_mode_comparisons'],1)
        self.assertEqual(value['reused_lower_comparison']['task_id'],'t22204');self.assertFalse(value['reused_lower_comparison']['recomputed'])
        self.assertEqual(set(arrays),{'accepted','failed'})
        self.assertTrue(value['full_outer_parent_reconciliation_pending']);self.assertFalse(value['full_stage1_or_energy_promoted'])
        arrays['accepted']=(arrays['accepted'][0]+np.array([2e-8,0.]),arrays['accepted'][1])
        self.assertFalse(worker.compare(key,arrays,summary,original=dispatch.contract,tree=tree)['comparison_passed'])

    def test_new_three_binding_install_wire_310_and_raw_failure(self):
        config=dispatch.definition();self.assertEqual(tuple(config['cases']),tuple(worker.CASES))
        self.assertEqual(len(dispatch.source_inputs(config)),14)
        self.assertEqual(config['execution']['allowed_nodes'],['node002','node003','node006'])
        wire=[]
        for name in dispatch.NAMES:
            path=dispatch.LOCAL/('configs' if name.endswith('.json') else 'scripts/revision')/name;body=path.read_bytes()
            wire.append(dict(name=name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
            if name.endswith('.py'):ast.parse(body,feature_version=(3,10))
        self.assertLessEqual(len(json.dumps(wire).encode('ascii')),65536)
        ast.parse(Path(dispatch.__file__).read_bytes(),feature_version=(3,10));ast.parse(dispatch.INPUT_STAT,feature_version=(3,10))
        for key in worker.CASES:
            task=dispatch.task(key,['node003']);self.assertEqual(task['cpu_cores'],1);self.assertEqual(task['ram_mib'],1024)
            self.assertEqual(task['max_auto_retry'],0);self.assertFalse(task['result_sync'])
        reply=SimpleNamespace(returncode=2,stdout='incomplete new scalar Result',stderr='')
        with patch.object(dispatch,'save') as save,patch.object(dispatch.json,'loads',wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError,'no later remote/queue/replay'):dispatch.retain('new_result',reply,'GPU2')
            self.assertEqual(save.call_args.args[1]['stdout'],reply.stdout);loads.assert_not_called()


if __name__=='__main__':unittest.main()
