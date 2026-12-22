"""Verify the three final EPA random blocks without reopening settled losses."""
from __future__ import annotations
import json
import os
from pathlib import Path, PurePosixPath
import socket
import sys

import numpy as np

NAME='stage2_epa_matched_placement_random_final3_verification_20261116_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT=ROOT/'code_snapshots'/NAME
PRIOR_NAME='stage2_epa_matched_placement_pilot_verification_20261115_r1'
FIRST_NAME='stage2_epa_matched_placement_random_first_wave_verification_20261115_r1'
SECOND_NAME='stage2_epa_matched_placement_random_second_wave_verification_20261115_r1'
BATCH1_NAME='stage2_epa_matched_placement_random_remaining_batch1_verification_20261115_r1'
BATCH2_NAME='stage2_epa_matched_placement_random_remaining_batch2_verification_20261115_r1'
WORKER_NAME='stage2_epa_matched_placement_scoring_20261115_r1'
MERGE_NAME='stage2_epa_88101_matched_placement_merge_20261115_r1'
INPUT_NAME='stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1'
CASES=('L1__full_training','L2__full_training')
OLD_SHARDS={CASES[0]:('random_00_10','random_11_21','random_22_32','random_33_43','random_44_54','random_55_65','random_66_76'),
            CASES[1]:('random_00_10','random_11_21','random_22_32','random_33_43','random_44_54','random_55_65','random_66_76','random_77_87')}
TASKS={CASES[0]:{'random_77_87':('t30975','node003'),'random_88_98':('t30976','node006')},
       CASES[1]:{'random_88_98':('t30974','node002')}}
FIELDS=('coordinate_key','case','order_name','replicate_id','budget','status','owner_key','selected_rows')


def source_inputs():
    inputs=dict(ids=dict(path=(ROOT/'data/stage2_epa_88101_baseline_sentinel_ids_20261107_r1/two_cases/complete.json').as_posix(),max_bytes=32768),
        input_complete=dict(path=(ROOT/'data'/INPUT_NAME/'complete.json').as_posix(),max_bytes=32768),
        primary_complete=dict(path=(ROOT/'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases/complete.json').as_posix(),max_bytes=32768))
    for case,n in zip(CASES,(76,312)):
        base=ROOT/'data'/INPUT_NAME/case
        for role,filename,bound in (('input_manifest','manifest.json',32768),('physical_ids','node_ids.npy',n*44+512),
                ('raw_mask','validation_observed.npy',8760*n+512),('timestamps','validation_timestamps_us.npy',8760*8+512)):
            inputs[case+'/'+role]=dict(path=(base/filename).as_posix(),max_bytes=bound)
        placement=ROOT/'data/stage2_epa_training_placement_ids_20261114_r1'/case
        for role,filename,bound in (('placement_complete','complete.json',32768),('placement_orders','placement_orders.json',512*1024)):
            inputs[case+'/'+role]=dict(path=(placement/filename).as_posix(),max_bytes=bound)
        for shard in ('deterministic',)+OLD_SHARDS[case]:
            base=ROOT/'data'/WORKER_NAME/case/shard
            for role,bound in (('complete',32768),('ledger',512*1024)):
                inputs[case+'/'+shard+'/'+role]=dict(path=(base/(role+'.json')).as_posix(),max_bytes=bound)
        for shard in TASKS[case]:
            base=ROOT/'data'/WORKER_NAME/case/shard
            for role,bound in (('complete',32768),('ledger',512*1024),('columns',65536),('point_totals',131072)):
                inputs[case+'/'+shard+'/'+role]=dict(path=(base/(role+'.json')).as_posix(),max_bytes=bound)
            for role in ('day_start_us','model_sse','matched_reference_sse','valid_count'):
                inputs[case+'/'+shard+'/'+role]=dict(path=(base/(role+'.npy')).as_posix(),
                    max_bytes=365*8*(1 if role=='day_start_us' else 220)+512)
    return inputs


def check_new_complete(case,shard,value,expected,worker):
    counts={status:sum(row['status']==status for row in expected)
        for status in ('computed','primary_reuse','exact_set_alias','unavailable')}
    task,node=TASKS[case][shard]
    wanted=dict(schema=WORKER_NAME,state=worker.STATE,case=case,shard=shard,scheduler_task_id=task,node=node,
        uid=1004,gid=1008,output=(ROOT/'data'/WORKER_NAME/case/shard).as_posix(),
        placement_task=worker.CASES[case]['placement_task'],order_names=list(worker.orders_in_shard(shard)),
        budgets=worker.CASES[case]['budgets'],ledger_rows=121,status_counts=counts,daily_columns=2*counts['computed'],
        views=list(worker.VIEWS),primary_daily_task='t30919',primary_metadata_unchanged=True,fitted_again=False,
        future_read=False,predictions_archived=False,inference_or_selection=False,scientific_acceptance=False,
        json_outputs=['ledger.json','columns.json','point_totals.json'])
    if any(type(value.get(key)) is not type(want) or value[key]!=want for key,want in wanted.items()):
        raise ValueError('new final-three task, scope or ownership count differs')
    if counts['primary_reuse'] or counts['unavailable'] or counts['exact_set_alias']<11 or counts['computed']>110:
        raise ValueError('impossible new random ownership count')
    return counts


def verify_payloads(worker,prior,first,second,batch1,batch2,merge,identity,primary_ledger,ids,input_complete,payloads):
    if set(payloads)!=set(CASES): raise ValueError('both exact EPA cases required')
    primary=[row for row in primary_ledger if row[1]=='sample_lmmse']
    expected_primary={(case,k,view) for case in CASES for k in worker.CASES[case]['budgets'] for view in worker.VIEWS}
    if (len(primary)!=44 or {(r[0],r[2],r[3]) for r in primary}!=expected_primary or any(r[4]!='available' for r in primary)):
        raise ValueError('settled primary metadata does not bind all44 original owners')
    groups={}; summary_counts_by_task={}; total_computed=total_aliases=0
    for case in CASES:
        item=payloads[case]
        binding,common=prior.bind_input(case,input_complete,item['input_manifest'],item['physical_ids'],
            item['raw_mask'],item['timestamps'],ids,identity,worker)
        orders=worker.bind_orders(case,item['placement_complete'],item['placement_orders'],binding)
        canonical=worker.build_ledger(case,orders)
        expected_by_key={row['coordinate_key']:row for row in canonical}
        if set(item['old_groups'])!=set(('deterministic',)+OLD_SHARDS[case]) or set(item['groups'])!=set(TASKS[case]):
            raise ValueError('exact accepted earlier and new wave groups required')
        all_actual={}; owner_group={}; settled=set()
        for shard,block in item['old_groups'].items():
            if shard=='deterministic':
                prior.check_complete(case,block['complete'],worker); expected_length=44
            else:
                names=worker.orders_in_shard(shard)
                expected=[row for row in canonical if row['order_name'] in names]
                if shard in first.SHARDS:
                    first.check_complete(case,shard,block['complete'],expected,worker)
                elif shard in second.TASKS[case]:
                    second.check_new_complete(case,shard,block['complete'],expected,worker)
                elif shard in batch1.TASKS[case]:
                    batch1.check_new_complete(case,shard,block['complete'],expected,worker)
                else:
                    batch2.check_new_complete(case,shard,block['complete'],expected,worker)
                expected_length=121
            rows=block['ledger']
            if len(rows)!=expected_length or len({row['coordinate_key'] for row in rows})!=expected_length:
                raise ValueError('accepted earlier ownership ledger is not unique')
            for row in rows:
                key=row['coordinate_key']
                if key in all_actual: raise ValueError('earlier outputs duplicate an ownership key')
                all_actual[key]=row; owner_group[key]=shard; settled.add(key)
        counts_by_group={}
        for shard,block in item['groups'].items():
            names=worker.orders_in_shard(shard)
            expected=[row for row in canonical if row['order_name'] in names]
            first.exact_rows(block['ledger'],expected)
            counts_by_group[shard]=check_new_complete(case,shard,block['complete'],expected,worker)
            for row in block['ledger']:
                key=row['coordinate_key']
                if key in all_actual: raise ValueError('new coordinate already owned')
                all_actual[key]=row; owner_group[key]=shard
        for shard,block in item['groups'].items():
            counts=counts_by_group[shard]; ncol=2*counts['computed']
            aliases=dict(primary=0,deterministic=0,accepted_random_group=0,same_wave_earlier_group=0,same_random_group=0)
            for row in block['ledger']:
                if row['status']=='exact_set_alias':
                    owner=all_actual.get(row['owner_key']); wanted=expected_by_key.get(row['owner_key'])
                    if (owner is None or wanted is None or any(owner.get(f)!=wanted[f] for f in FIELDS)
                            or owner['status'] not in ('computed','primary_reuse') or owner['case']!=case
                            or owner['budget']!=row['budget'] or sorted(owner['selected_rows'])!=sorted(row['selected_rows'])):
                        raise ValueError('final-three alias owner is absent, changed, indirect or a different physical set')
                    old_shard=owner_group[row['owner_key']]
                    if owner['status']=='primary_reuse': kind='primary'
                    elif old_shard=='deterministic': kind='deterministic'
                    elif row['owner_key'] in settled: kind='accepted_random_group'
                    elif old_shard==shard: kind='same_random_group'
                    else:
                        if worker.SHARDS.index(old_shard)>=worker.SHARDS.index(shard):
                            raise ValueError('final-three alias points forward')
                        kind='same_wave_earlier_group'
                    aliases[kind]+=1
                elif row['status']=='computed':
                    diagnostic=row.get('numerical_diagnostics',{})
                    for name,limit in (('maximum_normalized_backward_error',1e-10),
                                       ('maximum_conservative_forward_error_bound',1e-4)):
                        value=diagnostic.get(name)
                        if not isinstance(value,(int,float)) or not np.isfinite(value) or not 0<=value<=limit:
                            raise ValueError('new final-three solve quality failed')
                    if (diagnostic.get('fixed_time_block_rows')!=256 or diagnostic.get('original_fit_reused') is not True
                            or diagnostic.get('original_primary_binding_mutated') is not False):
                        raise ValueError('new final-three numerical path differs')
            if sum(aliases.values())!=counts['exact_set_alias']: raise ValueError('alias ownership categories do not close')
            if set(block['arrays'])!={'day_start_us','model_sse','matched_reference_sse','valid_count'}:
                raise ValueError('exact four new arrays required')
            for name,value in block['arrays'].items():
                shape=(365,) if name=='day_start_us' else (365,ncol)
                dtype='int64' if name in ('day_start_us','valid_count') else 'float64'
                prior.declared_array(value,block['complete']['artifacts'],name+'.npy',shape,dtype)
            scores=merge.new_score_block(block['ledger'],block['columns'],block['point_totals'],block['arrays'])
            for (_,view),(_,_,count) in scores.items():
                if not np.array_equal(count,common[view]): raise ValueError('new final-three count differs from original common raw mask')
            task,node=TASKS[case][shard]; summary_counts_by_task[task]=counts
            groups[case+'/'+shard]=dict(task_id=task,original_node=node,ledger_coordinates=121,
                computed_coordinates=counts['computed'],exact_set_aliases=counts['exact_set_alias'],alias_owner_kinds=aliases,
                daily_columns=ncol,point_totals_close=True,common_raw_mask_verified=True,numerical_quality_pass=True)
            total_computed+=counts['computed']; total_aliases+=counts['exact_set_alias']
    return dict(state='EPA_MATCHED_PLACEMENT_RANDOM_FINAL3_SERVER_VERIFICATION_PASSED',
        task_ids=['t30974','t30975','t30976'],ledger_coordinates=363,computed_coordinates=total_computed,
        exact_set_aliases=total_aliases,summary_counts_by_task=summary_counts_by_task,groups=groups,
        common_raw_mask_verified=True,alias_owners_verified=True,primary_metadata_only=True,
        settled_loss_arrays_read=False,raw_truth_read=False,prediction_recomputed=False,future_read=False,
        loss_values_returned=False,inference_or_selection=False,full_99_realization_panel_complete=False)


def run():
    node=socket.gethostname().split('.',1)[0]
    if node not in tuple('node%03d'%i for i in range(1,7)) or (os.getuid(),os.getgid())!=(1004,1008):
        raise RuntimeError('new final-three verification requires approved compute account')
    if (Path.cwd().resolve()!=Path(ROOT).resolve() or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path(sys.executable).resolve()!=Path(ROOT.parent/'conda_envs/scomp-py310/bin/python').resolve()
            or sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3'):
        raise RuntimeError('new final-three verification source/runtime differs')
    import importlib.util
    def load(name,path):
        spec=importlib.util.spec_from_file_location(name,Path(path)); module=importlib.util.module_from_spec(spec)
        sys.modules[name]=module; spec.loader.exec_module(module); return module
    prior_snapshot=ROOT/'code_snapshots'/PRIOR_NAME
    prior=load('accepted_epa_pilot_verifier',prior_snapshot/(PRIOR_NAME+'.py'))
    first=prior.import_file('accepted_epa_first_random_verifier',ROOT/'code_snapshots'/FIRST_NAME/(FIRST_NAME+'.py'))
    second=prior.import_file('accepted_epa_second_random_verifier',ROOT/'code_snapshots'/SECOND_NAME/(SECOND_NAME+'.py'))
    batch1=prior.import_file('accepted_epa_remaining_batch1_verifier',ROOT/'code_snapshots'/BATCH1_NAME/(BATCH1_NAME+'.py'))
    batch2=prior.import_file('accepted_epa_remaining_batch2_verifier',ROOT/'code_snapshots'/BATCH2_NAME/(BATCH2_NAME+'.py'))
    worker=prior.import_file('accepted_epa_scoring_worker',prior.WORKER_PATH)
    merge=prior.import_file('accepted_epa_merge',prior_snapshot/(MERGE_NAME+'.py'))
    reader=prior.import_file('accepted_epa_primary_metadata',prior.READER_PATH)
    identity=worker.modules(production=True)['files'].training
    sources=source_inputs()
    def path(role):
        entry=sources[role]; p=Path(entry['path'])
        if not 0<p.stat().st_size<=entry['max_bytes']: raise ValueError('new final-three input absent/oversized: '+role)
        return p
    def read(role): return json.loads(path(role).read_text(encoding='utf-8'))
    primary=reader.validate_daily_record(read('primary_complete'))
    ids,input_complete=read('ids'),read('input_complete'); payloads={}
    for case in CASES:
        own={role:read(case+'/'+role) for role in ('input_manifest','placement_complete','placement_orders')}
        for role in ('physical_ids','raw_mask','timestamps'):
            own[role]=np.load(path(case+'/'+role),mmap_mode='r',allow_pickle=False)
        own['old_groups']={shard:{role:read(case+'/'+shard+'/'+role) for role in ('complete','ledger')}
            for shard in ('deterministic',)+OLD_SHARDS[case]}
        own['groups']={}
        for shard in TASKS[case]:
            prefix=case+'/'+shard+'/'
            block={role:read(prefix+role) for role in ('complete','ledger','columns','point_totals')}
            block['arrays']={role:np.load(path(prefix+role),mmap_mode='r',allow_pickle=False)
                for role in ('day_start_us','model_sse','matched_reference_sse','valid_count')}
            own['groups'][shard]=block
        payloads[case]=own
    result=verify_payloads(worker,prior,first,second,batch1,batch2,merge,identity,primary,ids,input_complete,payloads)
    result.update(node=node,uid=1004,gid=1008); return result


def main():
    if sys.argv[1:]: raise ValueError('fixed original final three takes no path or task arguments')
    print(json.dumps(run(),sort_keys=True,allow_nan=False))


if __name__=='__main__': main()
