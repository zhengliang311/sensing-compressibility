"""New L2 owner planning only; synthetic axes and existing small metadata."""
import copy
from collections import defaultdict
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.revision import stage2_epa_l2_fault_plan_20261126_r1 as w


def fixture(math):
    ids=np.asarray(['%011d'%i for i in range(312)])
    rank=np.arange(311,-1,-1,dtype=np.int64)
    binding=SimpleNamespace(case=w.CASE,K_op=272,physical_ids=ids,complete_ranking=rank,
        sentinel_rows=rank[272:],stage1_low_frequency_basis=np.eye(312)[:,:272])
    manifest=math['panel'].l2_manifest(binding,math);rows=[]
    for scenario in manifest['scenarios']:
        for method in math['panel'].METHODS:
            key=scenario['scenario_id']+'/'+method
            rows.append(dict(scenario=scenario['scenario_id'],method=method,status='computed',
                coordinate_key=key,owner_key=key,daily_columns=[2*len(rows),2*len(rows)+1]))
    complete=dict(schema=w.PANEL_NAME,scheduler_task_id='t38232',case=w.CASE,original_budget=272,
        coordinates=16,daily_columns=32,records=rows,future_read=False)
    return binding,manifest,complete


def calibration_metadata():
    base=ROOT/'logs/stage2_epa_88101_l2_lazy_tikhonov_calibration_20261108_r1_originals/calibration'/w.CASE
    fields=('schema','state','scheduler_task_id','case','shard','validation_2022_or_future_read','selected_lambda_by_budget')
    return {shard:{k:v for k,v in json.loads((base/shard/'complete.json').read_text(encoding='utf-8')).items() if k in fields}
        for shard in w.CALIBRATION_SHARDS}


class L2ActualPlanningInterfaces(unittest.TestCase):
    def test_actual_six_shard_metadata_and_frozen_training_only_inputs(self):
        math=w.modules();reports=calibration_metadata()
        selected=w.bind_calibration(reports,math['service'])
        self.assertEqual(selected,w.definition()['original_lambda_by_budget'])
        self.assertEqual([r['selected_lambda'] for r in selected[:3]],[1.,10.,10.])
        wrong=copy.deepcopy(reports);wrong['low6']['selected_lambda_by_budget'][0]['selected_lambda']=1e-4
        with self.assertRaisesRegex(ValueError,'per-budget'):w.bind_calibration(wrong,math['service'])
        wrong=copy.deepcopy(reports);wrong['k136']['scheduler_task_id']='t30697'
        with self.assertRaisesRegex(ValueError,'identity'):w.bind_calibration(wrong,math['service'])
        self.assertEqual(json.loads((ROOT/'configs'/(w.NAME+'.json')).read_text()),w.definition())
        sources=w.source_inputs(math=math)
        self.assertEqual(set(sources),set(w.definition()['training_asset_roles'])|
            {'pilot_manifest','pilot_complete','frozen_panel_source'}|{'calibration_'+s for s in w.CALIBRATION_SHARDS})
        self.assertEqual(len(sources),16)
        self.assertFalse({'validation_z','raw_observed','raw_truth','covariance','mean_z'}&set(sources))
        self.assertEqual(w.source_bindings_expected(),dict(math['panel'].source_bindings_expected(),panel=w.PANEL_SOURCE.as_posix()))
        self.assertEqual(w.specification()['resources'],dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600))

    def test_l2_8800_ledger_99_weights_seed16_and_actual_owner_sized_batches(self):
        math=w.modules();binding,manifest,complete=fixture(math)
        plan=w.make_plan(binding,manifest,complete,w.definition()['original_lambda_by_budget'],math)
        self.assertEqual((len(plan['ledger']),len(plan['normal_references'])),(8800,22))
        self.assertEqual(len(plan['full_candidate_priorities']),100)
        accepted=[o for o in plan['owners'].values() if o['owner_batch']=='accepted_l2_pilot']
        self.assertEqual(len(accepted),16)
        self.assertTrue(all(o['original_task']=='t38232' and o['source_directory']==w.PILOT_OUTPUT.as_posix() for o in accepted))
        identities=set();grouped=defaultdict(list)
        for own in plan['owners'].values():
            identity=(own['case'],own['original_budget'],own['method'],tuple(own['failed_physical_ids']))
            self.assertNotIn(identity,identities);identities.add(identity)
        for row in plan['ledger']:
            own=plan['owners'][row['owner_key']]
            self.assertEqual((own['case'],own['original_budget'],own['method']),
                (row['case'],row['original_budget'],row['method']))
            self.assertEqual(row['owner_batch'],own['owner_batch'])
            if row['family']=='random':
                self.assertEqual((row['weight_numerator'],row['weight_denominator']),(1,99))
                grouped[(row['original_budget'],row['nominal_percent'],row['method'])].append(row['replicate'])
            if row['original_budget']==272 and (row['family']=='leverage' or row['replicate']==0):
                self.assertEqual(own['owner_batch'],'accepted_l2_pilot')
        self.assertEqual(len(grouped),88);self.assertTrue(all(sorted(v)==list(range(99)) for v in grouped.values()))
        assigned=[]
        for batch,item in plan['batches'].items():
            self.assertTrue(1<=item['new_owner_coordinates']<=32)
            self.assertEqual(len(item['owner_keys']),item['new_owner_coordinates'])
            for key in item['owner_keys']:
                own=plan['owners'][key];self.assertEqual(own['owner_batch'],batch)
                self.assertEqual(own['original_budget'],item['original_budget'])
                self.assertEqual(own['source_directory'],item['output']);assigned.append(key)
        self.assertEqual(len(assigned),len(set(assigned)));self.assertEqual(len(assigned),len(plan['owners'])-16)
        bad=copy.deepcopy(complete);bad['records'][0]['owner_key']='an_alias'
        with self.assertRaisesRegex(ValueError,'direct-owner'):w.make_plan(binding,manifest,bad,[],math)

    def test_bound_production_loader_and_small_publisher_never_load_validation(self):
        math=w.modules();binding,manifest,complete=fixture(math);sources=w.source_inputs(math=math)
        graph=dict(scheduler_task_id='t26960',artifacts={})
        fit=dict(scheduler_task_id='t28713',case=w.CASE,state='TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',validation_or_future_read=False)
        with patch.object(math['files'],'_compute_node'),patch.object(math['files'],'_path',side_effect=lambda s,r:r), \
                patch.object(math['files'],'_json',side_effect=[{},graph,fit]), \
                patch.object(math['service'].identity,'bind_IDs',return_value=binding.complete_ranking), \
                patch.object(np,'load',side_effect=[binding.physical_ids,binding.physical_ids.copy(),binding.complete_ranking]), \
                patch.object(math['files'],'_array',return_value=np.eye(312)) as load_basis:
            actual=w.load_binding(math,sources)
        load_basis.assert_called_once_with(sources,'full_basis',{},'node_basis.npy',(312,312),'float64')
        self.assertEqual((actual.K_op,len(actual.sentinel_rows)),(272,40))
        reports=calibration_metadata();mapping={sources['calibration_'+s]['path']:r for s,r in reports.items()}
        mapping[sources['pilot_manifest']['path']]=manifest;mapping[sources['pilot_complete']['path']]=complete
        publications={}
        def publish(path,value,*,limit=None):
            if limit:self.assertLessEqual(len(json.dumps(value).encode()),limit)
            publications[Path(path).name]=value
        resource=SimpleNamespace(RUSAGE_SELF=0,getrusage=lambda _:SimpleNamespace(ru_maxrss=1024))
        with patch.dict(sys.modules,{'resource':resource}),patch.object(w,'load_binding',return_value=binding), \
                patch.object(w,'modules',side_effect=AssertionError('must reuse production-bound modules')), \
                patch.object(math['files'],'load_case',side_effect=AssertionError('no validation load')), \
                patch.object(math['pilot'],'read_json',side_effect=lambda path,**kw:mapping[str(path)]), \
                patch.object(math['pilot'],'_write_json',side_effect=publish), \
                patch.object(Path,'stat',return_value=SimpleNamespace(st_size=1234)):
            result=w.run_plan(task='t999261',node='synthetic_only',math=math,runtime={},directory=Path('memory'))
        self.assertEqual(set(publications),{'owner_plan.json','complete.json'})
        self.assertEqual(result['new_owner_coordinates']+16,result['unique_owner_coordinates'])
        self.assertEqual(sum(r[2] for r in result['batch_rows']),result['new_owner_coordinates'])
        self.assertFalse(result['validation_payload_read']);self.assertFalse(result['computation_batches_released'])
        self.assertFalse(result['accepted_pilot_recomputed']);self.assertFalse(result['future_read'])


if __name__=='__main__':unittest.main()
