"""New final-three verification tests; synthetic old ownership, never old losses."""
import copy
import json
from pathlib import Path
import sys
import unittest

import numpy as np

REPO=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(REPO))
from scripts.revision import stage2_epa_matched_placement_random_final3_verification_20261116_r1 as verify
from scripts.revision import stage2_epa_matched_placement_random_remaining_batch2_verification_20261115_r1 as batch2
from scripts.revision import stage2_epa_matched_placement_random_remaining_batch1_verification_20261115_r1 as batch1
from scripts.revision import stage2_epa_matched_placement_random_second_wave_verification_20261115_r1 as second
from scripts.revision import stage2_epa_matched_placement_random_first_wave_verification_20261115_r1 as first
from scripts.revision import stage2_epa_matched_placement_pilot_verification_20261115_r1 as prior
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as worker
from scripts.revision import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge
from scripts.revision import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as identity
from tests.test_epa_random_remaining_batch2_verification_20261115_r1 import fixture as earlier_fixture


def fixture():
    primary,ids,source,earlier=earlier_fixture(); payloads={}
    for case in verify.CASES:
        old=earlier[case]; k=worker.CASES[case]['K']; n=old['raw_mask'].shape[1]
        orders=old['placement_orders']['orders']; start=77 if case==verify.CASES[0] else 88
        rng=np.random.default_rng(4817)
        for i in range(start,99): orders['uniform_random_%02d'%i]=rng.permutation(k).tolist()
        orders['uniform_random_%02d'%start]=orders['uniform_random_56' if case==verify.CASES[0] else 'uniform_random_67'].copy()
        orders['uniform_random_%02d'%(start+2)]=orders['uniform_random_%02d'%(start+1)].copy()
        orders['uniform_random_%02d'%(start+3)]=orders['physical_degree'].copy()
        orders['uniform_random_%02d'%(start+4)]=orders[worker.PRIMARY].copy()
        if case==verify.CASES[0]:
            orders['uniform_random_88']=orders['uniform_random_78'].copy()
        canonical=worker.build_ledger(case,orders)
        own={key:old[key] for key in ('input_manifest','physical_ids','raw_mask','timestamps','placement_complete','placement_orders')}
        own['old_groups']=dict(old['old_groups'])
        own['old_groups'].update({shard:{key:block[key] for key in ('complete','ledger')} for shard,block in old['groups'].items()})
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
                    count=common[view]; columns.append(dict(coordinate_key=row['coordinate_key'],view=view))
                    for name,array in dict(model_sse=count.astype(float),matched_reference_sse=count.astype(float)*2,valid_count=count).items():
                        vectors[name].append(array)
                    totals.append(dict(coordinate_key=row['coordinate_key'],view=view,model_sse=float(count.sum()),
                        matched_reference_sse=float(count.sum()*2),valid_count=int(count.sum())))
            arrays={name:np.column_stack(parts) if parts else np.empty((365,0),dtype=np.int64 if name=='valid_count' else float)
                for name,parts in vectors.items()}; arrays['day_start_us']=worker.DAY_START_US.copy()
            complete=copy.deepcopy(next(iter(old['groups'].values()))['complete'])
            task,node=verify.TASKS[case][shard]
            counts={status:sum(row['status']==status for row in rows) for status in ('computed','primary_reuse','exact_set_alias','unavailable')}
            complete.update(shard=shard,scheduler_task_id=task,node=node,
                output=(verify.ROOT/'data'/worker.NAME/case/shard).as_posix(),order_names=list(names),
                status_counts=counts,daily_columns=len(columns),
                artifacts={name+'.npy':dict(shape=list(array.shape),dtype=str(array.dtype)) for name,array in arrays.items()})
            own['groups'][shard]=dict(complete=complete,ledger=rows,columns=columns,point_totals=totals,arrays=arrays)
        payloads[case]=own
    return primary,ids,source,payloads


class NewFinalThreeContracts(unittest.TestCase):
    def call(self,values): return verify.verify_payloads(worker,prior,first,second,batch1,batch2,merge,identity,*values)

    def test_three_exact_originals_all_alias_classes_and_only_new_loss_paths(self):
        values=fixture(); result=self.call(values)
        self.assertEqual(result['task_ids'],['t30974','t30975','t30976'])
        self.assertEqual(result['ledger_coordinates'],363)
        self.assertEqual(result['computed_coordinates']+result['exact_set_aliases'],363)
        for key in ('primary','deterministic','accepted_random_group','same_wave_earlier_group','same_random_group'):
            self.assertGreater(sum(row['alias_owner_kinds'][key] for row in result['groups'].values()),0)
        for case in verify.CASES:
            for shard,block in values[-1][case]['groups'].items():
                self.assertEqual(result['summary_counts_by_task'][verify.TASKS[case][shard][0]],block['complete']['status_counts'])
            self.assertTrue(all(set(block)=={'complete','ledger'} for block in values[-1][case]['old_groups'].values()))
        self.assertFalse(result['settled_loss_arrays_read']); self.assertFalse(result['loss_values_returned'])
        self.assertLess(len(json.dumps(result)),16384)
        paths=[entry['path'] for entry in verify.source_inputs().values()]
        self.assertEqual(len(paths),73)
        for case in verify.CASES:
            for shard in ('deterministic',)+verify.OLD_SHARDS[case]:
                self.assertFalse(any('/'+case+'/'+shard+'/' in path and path.endswith('.npy') for path in paths))
        self.assertFalse(any('daily_statistics' in path and path.endswith('.npy') for path in paths))

    def test_newly_accepted_predecessor_owner_change_is_rejected(self):
        values=fixture(); old=values[-1][verify.CASES[1]]['old_groups']['random_66_76']['ledger']
        row=next(row for row in old if row['order_name']=='uniform_random_67' and row['budget']==31)
        row['status']='exact_set_alias'
        with self.assertRaisesRegex(ValueError,'alias owner'): self.call(values)

    def test_forward_owner_in_final_group_cannot_be_silently_used(self):
        values=fixture(); rows=values[-1][verify.CASES[0]]['groups']['random_77_87']['ledger']
        row=next(row for row in rows if row['status']=='exact_set_alias')
        row['owner_key']=worker.coordinate_key(verify.CASES[0],'uniform_random_88',row['budget'])
        with self.assertRaisesRegex(ValueError,'canonical training'): self.call(values)

    def test_self_consistent_wrong_new_day_counts_fail_raw_mask(self):
        values=fixture(); block=values[-1][verify.CASES[0]]['groups']['random_77_87']
        block['arrays']['valid_count'][0,0]+=1; block['point_totals'][0]['valid_count']+=1
        with self.assertRaisesRegex(ValueError,'original common raw mask'): self.call(values)

    def test_new_sse_quality_and_task_bindings_are_required(self):
        values=fixture(); values[-1][verify.CASES[1]]['groups']['random_88_98']['point_totals'][0]['model_sse']+=1
        with self.assertRaisesRegex(ValueError,'point score'): self.call(values)
        values=fixture(); block=values[-1][verify.CASES[1]]['groups']['random_88_98']
        next(row for row in block['ledger'] if row['status']=='computed')['numerical_diagnostics']['maximum_normalized_backward_error']=2e-10
        with self.assertRaisesRegex(ValueError,'solve quality'): self.call(values)
        values=fixture(); values[-1][verify.CASES[0]]['groups']['random_77_87']['complete']['scheduler_task_id']='t30974'
        with self.assertRaisesRegex(ValueError,'task, scope'): self.call(values)


if __name__=='__main__': unittest.main()
