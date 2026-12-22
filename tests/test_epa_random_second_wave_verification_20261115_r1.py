"""First new second-wave checks, with synthetic new blocks and old metadata only."""
import copy
import json
from pathlib import Path
import sys
import unittest

import numpy as np

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from scripts.revision import stage2_epa_matched_placement_random_second_wave_verification_20261115_r1 as verify
from scripts.revision import stage2_epa_matched_placement_random_first_wave_verification_20261115_r1 as first
from scripts.revision import stage2_epa_matched_placement_pilot_verification_20261115_r1 as prior
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as worker
from scripts.revision import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge
from scripts.revision import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as identity
from tests.test_epa_random_first_wave_verification_20261115_r1 import fixture as earlier_synthetic_fixture


def fixture():
    primary,ids,source,earlier=earlier_synthetic_fixture(); payloads={}
    for case in verify.CASES:
        old=earlier[case]; k=worker.CASES[case]['K']; n=old['raw_mask'].shape[1]
        orders=old['placement_orders']['orders']; rng=np.random.default_rng(3115)
        for index in range(22,44): orders['uniform_random_%02d'%index]=rng.permutation(k).tolist()
        orders['uniform_random_22']=orders['uniform_random_00'].copy()
        orders['uniform_random_24']=orders['uniform_random_23'].copy()
        orders['uniform_random_25']=orders['physical_degree'].copy()
        orders['uniform_random_26']=orders[worker.PRIMARY].copy()
        orders['uniform_random_33']=orders['uniform_random_23'].copy()
        canonical=worker.build_ledger(case,orders)
        own={key:old[key] for key in ('input_manifest','physical_ids','raw_mask','timestamps','placement_complete','placement_orders')}
        own['old_groups']={'deterministic':dict(complete=old['deterministic_complete'],ledger=old['deterministic_ledger'])}
        for shard in verify.OLD_SHARDS:
            own['old_groups'][shard]={key:old['groups'][shard][key] for key in ('complete','ledger')}
        own['groups']={}
        common={view:old['raw_mask'][:,rows].reshape(365,24,-1).sum(axis=(1,2),dtype=np.int64)
            for view,rows in zip(worker.VIEWS,(np.arange(n),np.arange(k,n)))}
        for shard in verify.TASKS[case]:
            names=worker.orders_in_shard(shard)
            rows=[copy.deepcopy(row) for row in canonical if row['order_name'] in names]
            columns=[]; totals=[]; vectors={name:[] for name in ('model_sse','matched_reference_sse','valid_count')}
            for row in rows:
                if row['status']!='computed': continue
                row['daily_columns']={view:len(columns)+j for j,view in enumerate(worker.VIEWS)}
                row['numerical_diagnostics']=dict(maximum_normalized_backward_error=0.,
                    maximum_conservative_forward_error_bound=0.,fixed_time_block_rows=256,
                    original_fit_reused=True,original_primary_binding_mutated=False)
                for view in worker.VIEWS:
                    count=common[view]
                    columns.append(dict(coordinate_key=row['coordinate_key'],view=view))
                    for name,array in dict(model_sse=count.astype(float),matched_reference_sse=count.astype(float)*2,valid_count=count).items():
                        vectors[name].append(array)
                    totals.append(dict(coordinate_key=row['coordinate_key'],view=view,model_sse=float(count.sum()),
                        matched_reference_sse=float(count.sum()*2),valid_count=int(count.sum())))
            arrays={name:np.column_stack(parts) if parts else np.empty((365,0),dtype=np.int64 if name=='valid_count' else float)
                for name,parts in vectors.items()}; arrays['day_start_us']=worker.DAY_START_US.copy()
            complete=copy.deepcopy(old['groups']['random_00_10']['complete'])
            task,node=verify.TASKS[case][shard]
            counts={status:sum(row['status']==status for row in rows) for status in ('computed','primary_reuse','exact_set_alias','unavailable')}
            complete.update(shard=shard,scheduler_task_id=task,node=node,
                output=(verify.ROOT/'data'/worker.NAME/case/shard).as_posix(),order_names=list(names),
                status_counts=counts,daily_columns=len(columns),
                artifacts={name+'.npy':dict(shape=list(array.shape),dtype=str(array.dtype)) for name,array in arrays.items()})
            own['groups'][shard]=dict(complete=complete,ledger=rows,columns=columns,point_totals=totals,arrays=arrays)
        payloads[case]=own
    return primary,ids,source,payloads


class NewSecondWaveContracts(unittest.TestCase):
    def call(self,values): return verify.verify_payloads(worker,prior,first,merge,identity,*values)

    def test_three_original_scope_and_all_ownership_classes_without_old_losses(self):
        values=fixture(); result=self.call(values)
        self.assertEqual(result['task_ids'],['t30963','t30964','t30965'])
        self.assertEqual(result['ledger_coordinates'],363)
        self.assertEqual(result['computed_coordinates']+result['exact_set_aliases'],363)
        counts={key:sum(row['alias_owner_kinds'][key] for row in result['groups'].values())
            for key in ('primary','deterministic','accepted_random_group','same_wave_earlier_group','same_random_group')}
        self.assertTrue(all(value>0 for value in counts.values()))
        for case in verify.CASES:
            for shard,block in values[-1][case]['groups'].items():
                self.assertEqual(result['summary_counts_by_task'][verify.TASKS[case][shard][0]],block['complete']['status_counts'])
            self.assertTrue(all(set(block)=={'complete','ledger'} for block in values[-1][case]['old_groups'].values()))
        self.assertFalse(result['settled_loss_arrays_read']); self.assertFalse(result['loss_values_returned'])
        self.assertLess(len(json.dumps(result)),16384)
        paths=[entry['path'] for entry in verify.source_inputs().values()]
        self.assertEqual(len(paths),51)
        forbidden=('deterministic','random_00_10','random_11_21','daily_statistics')
        self.assertFalse(any(path.endswith('.npy') and any(part in path for part in forbidden) for path in paths))
        self.assertFalse(any('validation_pm25.npy' in path or 'prediction.npy' in path for path in paths))

    def test_changed_accepted_owner_is_rejected_from_metadata_only(self):
        values=fixture(); rows=values[-1][verify.CASES[1]]['old_groups']['random_00_10']['ledger']
        row=next(row for row in rows if row['order_name']=='uniform_random_00' and row['budget']==31)
        row['status']='exact_set_alias'
        with self.assertRaisesRegex(ValueError,'second-wave alias owner'): self.call(values)

    def test_alias_cannot_skip_to_a_later_unreleased_group(self):
        values=fixture(); rows=values[-1][verify.CASES[1]]['groups']['random_33_43']['ledger']
        row=next(row for row in rows if row['status']=='exact_set_alias')
        row['owner_key']=worker.coordinate_key(verify.CASES[1],'uniform_random_44',row['budget'])
        with self.assertRaisesRegex(ValueError,'canonical training'): self.call(values)

    def test_new_point_and_count_agreement_does_not_replace_mask_check(self):
        values=fixture(); block=values[-1][verify.CASES[0]]['groups']['random_22_32']
        block['arrays']['valid_count'][0,0]+=1; block['point_totals'][0]['valid_count']+=1
        with self.assertRaisesRegex(ValueError,'original common raw mask'): self.call(values)

    def test_sse_closure_quality_and_actual_task_mismatch_hold(self):
        values=fixture(); block=values[-1][verify.CASES[1]]['groups']['random_33_43']
        block['point_totals'][0]['model_sse']+=1
        with self.assertRaisesRegex(ValueError,'point score'): self.call(values)
        values=fixture(); block=values[-1][verify.CASES[1]]['groups']['random_33_43']
        next(row for row in block['ledger'] if row['status']=='computed')['numerical_diagnostics']['maximum_normalized_backward_error']=2e-10
        with self.assertRaisesRegex(ValueError,'solve quality'): self.call(values)
        values=fixture(); values[-1][verify.CASES[0]]['groups']['random_22_32']['complete']['scheduler_task_id']='t30963'
        with self.assertRaisesRegex(ValueError,'task, scope'): self.call(values)


if __name__=='__main__': unittest.main()
