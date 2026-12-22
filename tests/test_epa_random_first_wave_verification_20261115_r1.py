"""New random-wave ownership and count checks; only synthetic fixtures."""
import copy
import json
from pathlib import Path
import sys
import unittest

import numpy as np

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from scripts.revision import stage2_epa_matched_placement_random_first_wave_verification_20261115_r1 as verify
from scripts.revision import stage2_epa_matched_placement_pilot_verification_20261115_r1 as prior
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as worker
from scripts.revision import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge
from scripts.revision import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as identity
from tests.test_epa_matched_placement_pilot_verification_20261115_r1 import fixture as old_synthetic_fixture


def fixture():
    primary_ledger,_,ids,source,pilots=old_synthetic_fixture()
    payloads={}
    for case in verify.CASES:
        pilot=pilots[case]; k=worker.CASES[case]['K']
        orders=pilot['placement_orders']['orders']
        rng=np.random.default_rng(721)
        for index in range(22): orders['uniform_random_%02d'%index]=rng.permutation(k).tolist()
        orders['uniform_random_01']=orders['uniform_random_00'].copy()
        orders['uniform_random_11']=orders['uniform_random_00'].copy()
        orders['uniform_random_12']=orders['physical_degree'].copy()
        orders['uniform_random_13']=orders[worker.PRIMARY].copy()
        canonical=worker.build_ledger(case,orders)
        own={name:pilot[name] for name in ('input_manifest','physical_ids','raw_mask','timestamps','placement_complete','placement_orders')}
        own['deterministic_complete']=pilot['complete']; own['deterministic_ledger']=pilot['ledger']; own['groups']={}
        mask=own['raw_mask']; n=mask.shape[1]
        common={view:mask[:,rows].reshape(365,24,-1).sum(axis=(1,2),dtype=np.int64)
            for view,rows in zip(worker.VIEWS,(np.arange(n),np.arange(k,n)))}
        for shard in verify.SHARDS:
            names=worker.orders_in_shard(shard)
            ledger=[copy.deepcopy(row) for row in canonical if row['order_name'] in names]
            columns=[]; points=[]; vectors={name:[] for name in ('model_sse','matched_reference_sse','valid_count')}
            for row in ledger:
                if row['status']!='computed': continue
                row['daily_columns']={view:len(columns)+j for j,view in enumerate(worker.VIEWS)}
                row['numerical_diagnostics']=dict(maximum_normalized_backward_error=0.,
                    maximum_conservative_forward_error_bound=0.,fixed_time_block_rows=256,
                    original_fit_reused=True,original_primary_binding_mutated=False)
                for view in worker.VIEWS:
                    columns.append(dict(coordinate_key=row['coordinate_key'],view=view))
                    count=common[view]
                    data=dict(model_sse=count.astype(float),matched_reference_sse=count.astype(float)*2,valid_count=count)
                    for name,array in data.items(): vectors[name].append(array)
                    points.append(dict(coordinate_key=row['coordinate_key'],view=view,model_sse=float(count.sum()),
                        matched_reference_sse=float(count.sum()*2),valid_count=int(count.sum())))
            arrays={name:np.column_stack(parts) if parts else np.empty((365,0),dtype=np.int64 if name=='valid_count' else float)
                for name,parts in vectors.items()}
            arrays['day_start_us']=worker.DAY_START_US.copy()
            counts={status:sum(row['status']==status for row in ledger) for status in ('computed','primary_reuse','exact_set_alias','unavailable')}
            task,node=verify.TASKS[case][shard]
            complete=dict(schema=worker.NAME,state=worker.STATE,case=case,shard=shard,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=(verify.ROOT/'data'/worker.NAME/case/shard).as_posix(),
                placement_task=worker.CASES[case]['placement_task'],order_names=list(names),budgets=worker.CASES[case]['budgets'],
                ledger_rows=121,status_counts=counts,daily_columns=len(columns),views=list(worker.VIEWS),primary_daily_task='t30919',
                primary_metadata_unchanged=True,fitted_again=False,future_read=False,predictions_archived=False,
                inference_or_selection=False,scientific_acceptance=False,json_outputs=['ledger.json','columns.json','point_totals.json'],
                artifacts={name+'.npy':dict(shape=list(array.shape),dtype=str(array.dtype)) for name,array in arrays.items()})
            own['groups'][shard]=dict(complete=complete,ledger=ledger,columns=columns,point_totals=points,arrays=arrays)
        payloads[case]=own
    return primary_ledger,ids,source,payloads


class NewRandomWaveContracts(unittest.TestCase):
    def call(self,values): return verify.verify_payloads(worker,prior,merge,identity,*values)

    def test_all_four_original_formats_cross_group_aliases_and_no_settled_loss_inputs(self):
        values=fixture(); result=self.call(values)
        self.assertEqual(result['task_ids'],['t30959','t30960','t30961','t30962'])
        self.assertEqual(result['ledger_coordinates'],484)
        self.assertEqual(result['computed_coordinates']+result['exact_set_aliases'],484)
        for case in verify.CASES:
            first=result['groups'][case+'/random_00_10']['alias_owner_kinds']
            later=result['groups'][case+'/random_11_21']['alias_owner_kinds']
            self.assertGreater(first['same_random_group'],0)
            self.assertGreater(later['other_random_group'],0)
            self.assertGreater(later['deterministic'],0)
            self.assertGreater(later['primary'],0)
        for case in verify.CASES:
            for shard in verify.SHARDS:
                task=verify.TASKS[case][shard][0]
                self.assertEqual(result['summary_counts_by_task'][task],values[-1][case]['groups'][shard]['complete']['status_counts'])
        self.assertLess(len(json.dumps(result)),16384)
        self.assertFalse(result['settled_loss_arrays_read']); self.assertFalse(result['loss_values_returned'])
        paths=[v['path'] for v in verify.source_inputs().values()]
        self.assertEqual(len(paths),51)
        self.assertFalse(any('/deterministic/' in path and path.endswith('.npy') for path in paths))
        self.assertFalse(any('daily_statistics' in path and path.endswith('.npy') for path in paths))
        self.assertFalse(any('validation_pm25.npy' in path or 'prediction.npy' in path for path in paths))

    def test_new_alias_cannot_change_owner_or_reference_uncompleted_future_group(self):
        values=fixture(); ledger=values[-1][verify.CASES[0]]['groups']['random_11_21']['ledger']
        row=next(row for row in ledger if row['status']=='exact_set_alias')
        row['owner_key']=worker.coordinate_key(verify.CASES[0],'uniform_random_22',row['budget'])
        with self.assertRaisesRegex(ValueError,'canonical training'): self.call(values)

    def test_referenced_settled_owner_metadata_is_checked_without_old_arrays(self):
        values=fixture(); rows=values[-1][verify.CASES[0]]['deterministic_ledger']
        row=next(row for row in rows if row['order_name']=='physical_degree' and row['budget']==2)
        row['selected_rows']=list(reversed(row['selected_rows']))
        with self.assertRaisesRegex(ValueError,'random alias owner'): self.call(values)

    def test_new_count_and_point_self_consistency_cannot_replace_true_common_mask(self):
        values=fixture(); block=values[-1][verify.CASES[1]]['groups']['random_00_10']
        block['arrays']['valid_count'][0,0]+=1; block['point_totals'][0]['valid_count']+=1
        with self.assertRaisesRegex(ValueError,'common raw mask'): self.call(values)

    def test_nonfinite_new_loss_and_changed_task_are_rejected(self):
        values=fixture(); block=values[-1][verify.CASES[1]]['groups']['random_11_21']
        block['arrays']['model_sse'][0,0]=np.inf
        with self.assertRaisesRegex(ValueError,'invalid daily'): self.call(values)
        values=fixture(); values[-1][verify.CASES[1]]['groups']['random_11_21']['complete']['scheduler_task_id']='t30959'
        with self.assertRaisesRegex(ValueError,'identity/status'): self.call(values)


if __name__=='__main__': unittest.main()
