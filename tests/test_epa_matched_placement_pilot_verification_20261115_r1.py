"""First new server-only pilot join checks, synthetic masks/statistics only."""
import copy
from pathlib import Path
import sys
import unittest

import numpy as np

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from scripts.revision import stage2_epa_matched_placement_pilot_verification_20261115_r1 as verify
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as worker
from scripts.revision import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge
from scripts.revision import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as identity


def fixture():
    ids=dict(schema='stage2_epa_88101_baseline_sentinel_ids_20261107_r1',
        state='ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY',scheduler_task_id='t30664',
        case='two_cases',results=[])
    source=dict(schema=verify.INPUT_NAME,scheduler_task_id='t28622',
        state='FIXED_PRIMARY88101_2022_INPUTS_PUBLISHED_ONLY',cases=[],future_archives_opened=False,
        selection_or_parameters_refitted=False,same_key_hour_overwrites=0)
    primary_ledger=[]; primary_lists={name:[] for name in ('model_sse','matched_reference_sse','valid_count')}
    payloads={}
    for case in verify.CASES:
        facts=worker.CASES[case]; n,k=facts['N'],facts['K']; old=identity.CASES[case]
        physical=np.array(['%011d'%i for i in range(n)],dtype='U11'); rank=np.arange(n)
        ids['results'].append(dict(case=case,ranking_row_positions=rank.tolist(),original_training_N=n,
            original_K=k,guidance_task=old['guidance_task'],fit_task=old['fit_task'],baseline_candidate_capacity=k,
            fixed_sentinel_count=n-k,ranked_physical_ids=physical.tolist(),candidate_row_positions=list(range(k)),
            candidate_physical_ids=physical[:k].tolist(),fixed_sentinel_row_positions=list(range(k,n)),
            fixed_sentinel_physical_ids=physical[k:].tolist(),baseline_extra_mandatory_physical_ids=[],
            original_ranking_rebuilt_or_changed=False,actual_IDs_bound=True))
        mask=np.zeros((8760,n),dtype=bool); mask.ravel()[:verify.OBSERVED[case]]=True
        ticks=worker.START_US+np.arange(8760,dtype=np.int64)*3600*1000000
        artifacts={filename:dict(shape=list(array.shape),dtype=str(array.dtype)) for filename,array in (
            ('node_ids.npy',physical),('validation_observed.npy',mask),('validation_timestamps_us.npy',ticks))}
        own=dict(case=case,N=n,K_op=k,validation_rows=8760,raw_observed_count=verify.OBSERVED[case],artifacts=artifacts)
        source['cases'].append(own)
        manifest=dict(schema=verify.INPUT_NAME,summary=own,raw_mask_is_scoring_truth=True,
            fitting_parameters_reused=True,validation_station_or_POC_screening=False)
        names=worker.ORDER_NAMES if case==verify.CASES[0] else tuple(x for x in worker.ORDER_NAMES if x!='physical_only_QR')
        orders={name:list(range(k)) for name in names}
        orders['physical_degree']=list(reversed(range(k)))
        orders['spatial_coverage']=list(range(1,k))+[0]
        if 'physical_only_QR' in orders: orders['physical_only_QR']=list(range(2,k))+[0,1]
        physical_state=dict(state=facts['physical_state'])
        pcomplete=dict(schema=worker.PLACEMENT_NAME,state='TRAINING_PLACEMENT_IDS_CREATED_ONLY',
            scheduler_task_id=facts['placement_task'],node=facts['placement_node'],case=case,uid=1004,gid=1008,
            N=n,candidate_count=k,sentinel_count=n-k,budgets=facts['budgets'],order_count=len(orders),
            random_replicates=99,five_arm_family_complete=case==verify.CASES[0],physical_only_QR=physical_state)
        record=dict(schema=worker.PLACEMENT_NAME,case=case,budgets=facts['budgets'],physical_node_ids=physical.tolist(),
            candidate_rows=list(range(k)),fixed_sentinel_rows=list(range(k,n)),orders=orders,physical_only_QR=physical_state,
            primary_order_recomputed=False,validation_or_future_read=False)
        common={view:mask[:,rows].reshape(365,24,-1).sum(axis=(1,2),dtype=np.int64)
            for view,rows in zip(worker.VIEWS,(np.arange(n),np.arange(k,n)))}
        for budget in facts['budgets']:
            for view in worker.VIEWS:
                j=len(primary_ledger)
                primary_ledger.append([case,'sample_lmmse',budget,view,'available',j,'synthetic',None,None])
                primary_lists['model_sse'].append(common[view].astype(float)*2)
                primary_lists['matched_reference_sse'].append(common[view].astype(float)*3)
                primary_lists['valid_count'].append(common[view])
        ledger=[row for row in worker.build_ledger(case,orders) if row['order_name'] in worker.DETERMINISTIC]
        columns=[]; points=[]; columns_data={name:[] for name in primary_lists}
        for row in ledger:
            if row['status']!='computed': continue
            row['daily_columns']={view:len(columns)+j for j,view in enumerate(worker.VIEWS)}
            row['numerical_diagnostics']=dict(maximum_normalized_backward_error=0.,
                maximum_conservative_forward_error_bound=0.,fixed_time_block_rows=256,
                original_fit_reused=True,original_primary_binding_mutated=False)
            for view in worker.VIEWS:
                columns.append(dict(coordinate_key=row['coordinate_key'],view=view))
                count=common[view]
                data=dict(model_sse=count.astype(float),matched_reference_sse=count.astype(float)*3,valid_count=count)
                for name,array in data.items(): columns_data[name].append(array)
                points.append(dict(coordinate_key=row['coordinate_key'],view=view,
                    model_sse=float(data['model_sse'].sum()),matched_reference_sse=float(data['matched_reference_sse'].sum()),
                    valid_count=int(count.sum())))
        arrays={name:np.column_stack(parts) for name,parts in columns_data.items()}
        arrays['day_start_us']=worker.DAY_START_US.copy()
        complete=dict(schema=worker.NAME,state=worker.STATE,case=case,shard='deterministic',
            scheduler_task_id=verify.TASKS[case],node=verify.NODES[case],uid=1004,gid=1008,
            output=(verify.ROOT/'data'/worker.NAME/case/'deterministic').as_posix(),placement_task=facts['placement_task'],
            order_names=list(worker.DETERMINISTIC),budgets=facts['budgets'],ledger_rows=44,daily_columns=len(columns),
            views=list(worker.VIEWS),primary_daily_task='t30919',primary_metadata_unchanged=True,fitted_again=False,
            future_read=False,predictions_archived=False,inference_or_selection=False,scientific_acceptance=False,
            json_outputs=['ledger.json','columns.json','point_totals.json'],
            status_counts={status:sum(row['status']==status for row in ledger) for status in ('computed','primary_reuse','exact_set_alias','unavailable')},
            artifacts={name+'.npy':dict(shape=list(value.shape),dtype=str(value.dtype)) for name,value in arrays.items()})
        payloads[case]=dict(input_manifest=manifest,physical_ids=physical,raw_mask=mask,timestamps=ticks,
            placement_complete=pcomplete,placement_orders=record,complete=complete,ledger=ledger,
            columns=columns,point_totals=points,arrays=arrays)
    primary_arrays={name:np.column_stack(parts) for name,parts in primary_lists.items()}
    primary_arrays['day_start_us']=worker.DAY_START_US.copy()
    return primary_ledger,primary_arrays,ids,source,payloads


class NewPilotServerVerification(unittest.TestCase):
    def call(self, values):
        return verify.verify_payloads(worker,merge,identity,*values)

    def test_full_two_pilot_original_format_and_minimal_source_scope(self):
        result=self.call(fixture())
        self.assertEqual(result['computed_counts'],{'L1__full_training':30,'L2__full_training':20})
        self.assertEqual(result['cases']['L2__full_training']['unavailable_coordinates'],11)
        self.assertTrue(result['common_raw_mask_verified']); self.assertTrue(result['alias_owners_verified'])
        self.assertFalse(result['loss_values_returned']); self.assertFalse(result['raw_truth_read'])
        paths=[entry['path'] for entry in verify.source_inputs().values()]
        self.assertFalse(any(x in p for p in paths for x in ('validation_pm25.npy','validation_model_coordinate_z.npy',
            'prediction.npy','covariance.npy','physical_basis.npy','2023','2024')))

    def test_canonical_rows_and_alias_owner_cannot_change(self):
        values=fixture(); ledger=values[-1][verify.CASES[0]]['ledger']
        target=next(row for row in ledger if row['status']=='exact_set_alias')
        target['owner_key']=worker.coordinate_key(verify.CASES[0],'physical_degree',2)
        with self.assertRaisesRegex(ValueError,'canonical training'): self.call(values)

    def test_self_consistent_wrong_counts_fail_original_mask_comparison(self):
        values=fixture(); own=values[-1][verify.CASES[0]]
        own['arrays']['valid_count'][0,0]+=1; own['point_totals'][0]['valid_count']+=1
        with self.assertRaisesRegex(ValueError,'original raw-valid mask'): self.call(values)

    def test_pooled_total_or_numeric_quality_failure_is_not_accepted(self):
        values=fixture(); values[-1][verify.CASES[1]]['point_totals'][0]['model_sse']+=1.
        with self.assertRaisesRegex(ValueError,'point score'): self.call(values)
        values=fixture(); row=next(r for r in values[-1][verify.CASES[1]]['ledger'] if r['status']=='computed')
        row['numerical_diagnostics']['maximum_normalized_backward_error']=2e-10
        with self.assertRaisesRegex(ValueError,'solve quality'): self.call(values)

    def test_primary_raw_counts_and_sample_loss_finiteness(self):
        values=fixture(); values[1]['valid_count'][0,0]+=1
        with self.assertRaisesRegex(ValueError,'primary loss/count'): self.call(values)
        values=fixture(); values[1]['model_sse'][0,0]=np.inf
        with self.assertRaisesRegex(ValueError,'primary loss/count'): self.call(values)


if __name__=='__main__': unittest.main()
