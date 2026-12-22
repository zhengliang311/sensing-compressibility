"""FIRST3 only: new training-ID split/binding and fixed small source contract."""
import base64
import copy
import json
from pathlib import Path
import sys
import unittest
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import stage2_epa_88101_baseline_sentinel_ids_20261107_r1 as w


def fixture(case):
    n=w.COHORTS[case]['N']; ids=np.asarray(['%011d'%i for i in range(n)],dtype='U11')
    ranking=np.arange(n-1,-1,-1,dtype=np.int64)
    return dict(physical_ids=ids,ranking=ranking,ranked_ids=ids[ranking],fit_physical_ids=ids.copy())


class FirstBaselineSentinelIDs(unittest.TestCase):
    def test_first_explicit_ID_metadata_return_not_numpy_artifact_claim(self):
        value=w.report_for([],task='t99999',node='node002',numpy_version='2.1.3')
        self.assertNotIn('arrays_returned_locally',value)
        self.assertFalse(value['numpy_array_artifacts_returned_locally'])
        self.assertTrue(value['training_identity_metadata_lists_returned'])

    def test_first_fixed_tail_preserves_original_order_and_disjoint_complete_partition(self):
        rows=[]
        for case,item in w.COHORTS.items():
            arrays=fixture(case); result=w.bind_ids(case,**arrays,np=np); cap=item['candidate_capacity']
            self.assertEqual(result['candidate_row_positions'],arrays['ranking'][:cap].tolist())
            self.assertEqual(result['fixed_sentinel_physical_ids'],arrays['ranked_ids'][cap:].tolist())
            self.assertEqual(len(result['fixed_sentinel_physical_ids']),item['sentinel_count'])
            self.assertFalse(set(result['candidate_physical_ids']) & set(result['fixed_sentinel_physical_ids']))
            self.assertEqual(len(result['candidate_physical_ids'])+len(result['fixed_sentinel_physical_ids']),item['N'])
            self.assertEqual(result['baseline_extra_mandatory_physical_ids'],[])
            self.assertFalse(result['institutional_constraints_investigated'])
            rows.append(result)
        report=w.report_for(rows,task='t99999',node='node002',numpy_version='2.1.3')
        self.assertLessEqual(len(json.dumps(report).encode()),32768)
        self.assertFalse(report['validation_2022_or_future_read']); self.assertFalse(report['prediction_or_scoring_run'])

    def test_first_wrong_axis_rank_or_fitted_ID_join_rejected_without_any_value_input(self):
        case='L1__full_training'; arrays=fixture(case)
        for role in ('physical_ids','fit_physical_ids','ranked_ids','ranking'):
            wrong=copy.deepcopy(arrays)
            if role=='ranking': wrong[role][0]=wrong[role][1]
            else: wrong[role][0]='99999999999'
            with self.assertRaisesRegex(ValueError,'binding differs'): w.bind_ids(case,**wrong,np=np)

    def test_first_config_fixed_ID_only_roles_and_source_pair_size(self):
        for case,item in w.COHORTS.items():
            guidance=dict(schema=item['guidance_name'],scheduler_task_id=item['guidance_task'],
                state=item['guidance_state'],case=case,N=item['N'],K_op=item['original_K'],
                graph_task=item['graph_task'],boundary_task=item['boundary_task'])
            fit=dict(schema=w.FIT_NAME,scheduler_task_id=item['fit_task'],case=case,
                state='TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',
                source_task='t24652',training_rows=35064,target=dict(N=item['N'],boundary_task=item['boundary_task']))
            w.bind_metadata(case,guidance,fit)
            wrong=dict(fit,source_task='wrong-source')
            with self.assertRaisesRegex(ValueError,'metadata differs'):w.bind_metadata(case,guidance,wrong)
        config=json.loads((ROOT/'configs'/(w.NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config,w.binding_definition()); self.assertEqual(w.CASES,('two_cases',))
        inputs=w.source_inputs(); self.assertEqual(len(inputs),12)
        self.assertEqual({key.split('__',2)[-1] for key in inputs},{'guidance_complete','physical_ids','ranking','ranked_ids','fit_complete','fit_physical_ids'})
        self.assertTrue(all(row['path'].startswith(w.ROOT.as_posix()+'/data/') for row in inputs.values()))
        self.assertTrue(all('2022' not in row['path'] and 'covariance.npy' not in row['path'] for row in inputs.values()))
        files=[ROOT/'scripts/revision'/(w.NAME+'.py'),ROOT/'configs'/(w.NAME+'.json')]
        wire=json.dumps([dict(name=p.name,bytes=p.stat().st_size,body_b64=base64.b64encode(p.read_bytes()).decode('ascii')) for p in files])
        self.assertLessEqual(len(wire.encode('ascii')),65536)


if __name__=='__main__':unittest.main()
