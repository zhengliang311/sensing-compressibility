"""Verify only the four new EPA random-placement blocks, without old loss reads."""
from __future__ import annotations
import json
import os
from pathlib import Path, PurePosixPath
import socket
import sys

import numpy as np

NAME = 'stage2_epa_matched_placement_random_first_wave_verification_20261115_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT = ROOT/'code_snapshots'/NAME
PRIOR_NAME = 'stage2_epa_matched_placement_pilot_verification_20261115_r1'
PRIOR_SNAPSHOT = ROOT/'code_snapshots'/PRIOR_NAME
WORKER_NAME = 'stage2_epa_matched_placement_scoring_20261115_r1'
MERGE_NAME = 'stage2_epa_88101_matched_placement_merge_20261115_r1'
READER_NAME = 'stage2_epa_88101_paired_inference_20261110_r1'
INPUT_NAME = 'stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1'
CASES = ('L1__full_training','L2__full_training')
SHARDS = ('random_00_10','random_11_21')
TASKS = {
    CASES[0]: {'random_00_10':('t30960','node002'),'random_11_21':('t30962','node001')},
    CASES[1]: {'random_00_10':('t30959','node004'),'random_11_21':('t30961','node003')},
}
FIELDS = ('coordinate_key','case','order_name','replicate_id','budget','status','owner_key','selected_rows')


def source_inputs():
    inputs = dict(ids=dict(path=(ROOT/'data/stage2_epa_88101_baseline_sentinel_ids_20261107_r1/two_cases/complete.json').as_posix(),max_bytes=32768),
        input_complete=dict(path=(ROOT/'data'/INPUT_NAME/'complete.json').as_posix(),max_bytes=32768),
        primary_complete=dict(path=(ROOT/'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases/complete.json').as_posix(),max_bytes=32768))
    for case,n in zip(CASES,(76,312)):
        base = ROOT/'data'/INPUT_NAME/case
        for role,filename,bound in (('input_manifest','manifest.json',32768),('physical_ids','node_ids.npy',n*44+512),
                ('raw_mask','validation_observed.npy',8760*n+512),('timestamps','validation_timestamps_us.npy',8760*8+512)):
            inputs[case+'/'+role] = dict(path=(base/filename).as_posix(),max_bytes=bound)
        placement = ROOT/'data/stage2_epa_training_placement_ids_20261114_r1'/case
        for role,filename,bound in (('placement_complete','complete.json',32768),('placement_orders','placement_orders.json',512*1024)):
            inputs[case+'/'+role] = dict(path=(placement/filename).as_posix(),max_bytes=bound)
        pilot = ROOT/'data'/WORKER_NAME/case/'deterministic'
        for role,filename,bound in (('deterministic_complete','complete.json',32768),('deterministic_ledger','ledger.json',256*1024)):
            inputs[case+'/'+role] = dict(path=(pilot/filename).as_posix(),max_bytes=bound)
        for shard in SHARDS:
            output = ROOT/'data'/WORKER_NAME/case/shard
            for role,bound in (('complete',32768),('ledger',512*1024),('columns',65536),('point_totals',131072)):
                inputs[case+'/'+shard+'/'+role] = dict(path=(output/(role+'.json')).as_posix(),max_bytes=bound)
            for name in ('day_start_us','model_sse','matched_reference_sse','valid_count'):
                inputs[case+'/'+shard+'/'+name] = dict(path=(output/(name+'.npy')).as_posix(),
                    max_bytes=365*8*(1 if name=='day_start_us' else 220)+512)
    return inputs


def exact_rows(rows,expected):
    if len(rows)!=len(expected) or any(any(row.get(field)!=want[field] for field in FIELDS)
            for row,want in zip(rows,expected)):
        raise ValueError('new random rows differ from canonical training-derived ledger')


def check_complete(case,shard,value,expected,worker):
    counts={status:sum(row['status']==status for row in expected)
        for status in ('computed','primary_reuse','exact_set_alias','unavailable')}
    task,node=TASKS[case][shard]
    wanted=dict(schema=WORKER_NAME,state=worker.STATE,case=case,shard=shard,scheduler_task_id=task,
        node=node,uid=1004,gid=1008,output=(ROOT/'data'/WORKER_NAME/case/shard).as_posix(),
        placement_task=worker.CASES[case]['placement_task'],order_names=list(worker.orders_in_shard(shard)),
        budgets=worker.CASES[case]['budgets'],ledger_rows=121,status_counts=counts,daily_columns=2*counts['computed'],
        views=list(worker.VIEWS),primary_daily_task='t30919',primary_metadata_unchanged=True,fitted_again=False,
        future_read=False,predictions_archived=False,inference_or_selection=False,scientific_acceptance=False,
        json_outputs=['ledger.json','columns.json','point_totals.json'])
    if any(type(value.get(key)) is not type(want) or value[key]!=want for key,want in wanted.items()):
        raise ValueError('original random block complete identity/status count differs')
    if counts['primary_reuse'] or counts['unavailable'] or counts['exact_set_alias']<11 or counts['computed']>110:
        raise ValueError('fixed random family contains an impossible ownership status')
    return counts


def verify_payloads(worker,prior,merge,identity,primary_ledger,ids,input_complete,payloads):
    """New blocks only; settled primary and pilot losses are not inputs."""
    if set(payloads)!=set(CASES): raise ValueError('both cases required')
    primary_rows=[row for row in primary_ledger if row[1]=='sample_lmmse']
    required={(case,k,view) for case in CASES for k in worker.CASES[case]['budgets'] for view in worker.VIEWS}
    if (len(primary_rows)!=44 or {(row[0],row[2],row[3]) for row in primary_rows}!=required
            or any(row[4]!='available' for row in primary_rows)):
        raise ValueError('settled primary metadata no longer names all44 original owners')
    groups={}; summary_counts_by_task={}; total_computed=total_aliases=0
    for case in CASES:
        item=payloads[case]
        binding,common=prior.bind_input(case,input_complete,item['input_manifest'],item['physical_ids'],
            item['raw_mask'],item['timestamps'],ids,identity,worker)
        orders=worker.bind_orders(case,item['placement_complete'],item['placement_orders'],binding)
        canonical=worker.build_ledger(case,orders)
        expected_by_key={row['coordinate_key']:row for row in canonical}
        prior.check_complete(case,item['deterministic_complete'],worker)
        deterministic=item['deterministic_ledger']
        old_by_key={row['coordinate_key']:row for row in deterministic}
        if len(deterministic)!=44 or len(old_by_key)!=44:
            raise ValueError('settled deterministic ownership ledger is not unique')
        if set(item['groups'])!=set(SHARDS): raise ValueError('exact first two random groups required')
        all_actual=dict(old_by_key); group_owner={}; status_counts={}
        for shard in SHARDS:
            block=item['groups'][shard]
            names=worker.orders_in_shard(shard)
            expected=[row for row in canonical if row['order_name'] in names]
            exact_rows(block['ledger'],expected)
            status_counts[shard]=check_complete(case,shard,block['complete'],expected,worker)
            for row in block['ledger']:
                key=row['coordinate_key']
                if key in all_actual: raise ValueError('two outputs claim one coordinate')
                all_actual[key]=row; group_owner[key]=shard
        for shard in SHARDS:
            block=item['groups'][shard]; counts=status_counts[shard]; ncol=2*counts['computed']
            alias_kinds=dict(primary=0,deterministic=0,other_random_group=0,same_random_group=0)
            for row in block['ledger']:
                if row['status']=='exact_set_alias':
                    owner=all_actual.get(row['owner_key'])
                    wanted=expected_by_key.get(row['owner_key'])
                    if (owner is None or wanted is None or any(owner.get(f)!=wanted[f] for f in FIELDS)
                            or owner['status'] not in ('computed','primary_reuse')
                            or owner['case']!=case or owner['budget']!=row['budget']
                            or sorted(owner['selected_rows'])!=sorted(row['selected_rows'])):
                        raise ValueError('random alias owner is absent, changed, indirect or a different physical set')
                    if owner['status']=='primary_reuse': kind='primary'
                    elif row['owner_key'] in old_by_key: kind='deterministic'
                    elif group_owner[row['owner_key']]==shard: kind='same_random_group'
                    else: kind='other_random_group'
                    alias_kinds[kind]+=1
                elif row['status']=='computed':
                    diagnostic=row.get('numerical_diagnostics',{})
                    for name,limit in (('maximum_normalized_backward_error',1e-10),
                                       ('maximum_conservative_forward_error_bound',1e-4)):
                        value=diagnostic.get(name)
                        if not isinstance(value,(int,float)) or not np.isfinite(value) or not 0<=value<=limit:
                            raise ValueError('new random numerical quality summary failed')
                    if (diagnostic.get('fixed_time_block_rows')!=256 or diagnostic.get('original_fit_reused') is not True
                            or diagnostic.get('original_primary_binding_mutated') is not False):
                        raise ValueError('new random numerical path differs')
            if sum(alias_kinds.values())!=counts['exact_set_alias']:
                raise ValueError('alias classification does not close')
            if set(block['arrays'])!={'day_start_us','model_sse','matched_reference_sse','valid_count'}:
                raise ValueError('exact four new daily arrays required')
            for name,value in block['arrays'].items():
                shape=(365,) if name=='day_start_us' else (365,ncol)
                dtype='int64' if name in ('day_start_us','valid_count') else 'float64'
                prior.declared_array(value,block['complete']['artifacts'],name+'.npy',shape,dtype)
            scores=merge.new_score_block(block['ledger'],block['columns'],block['point_totals'],block['arrays'])
            for (_,view),(_,_,count) in scores.items():
                if not np.array_equal(count,common[view]):
                    raise ValueError('new random daily count differs from original common raw mask')
            task,node=TASKS[case][shard]
            summary_counts_by_task[task]=counts
            groups[case+'/'+shard]=dict(task_id=task,original_node=node,ledger_coordinates=121,
                computed_coordinates=counts['computed'],exact_set_aliases=counts['exact_set_alias'],
                alias_owner_kinds=alias_kinds,daily_columns=ncol,point_totals_close=True,
                common_raw_mask_verified=True,numerical_quality_pass=True)
            total_computed+=counts['computed']; total_aliases+=counts['exact_set_alias']
    return dict(state='EPA_MATCHED_PLACEMENT_RANDOM_FIRST_WAVE_SERVER_VERIFICATION_PASSED',
        task_ids=['t30959','t30960','t30961','t30962'],ledger_coordinates=484,
        computed_coordinates=total_computed,exact_set_aliases=total_aliases,groups=groups,
        summary_counts_by_task=summary_counts_by_task,
        common_raw_mask_verified=True,alias_owners_verified=True,primary_metadata_only=True,
        settled_loss_arrays_read=False,raw_truth_read=False,prediction_recomputed=False,
        future_read=False,loss_values_returned=False,inference_or_selection=False,
        full_99_realization_panel_complete=False)


def run():
    node=socket.gethostname().split('.',1)[0]
    if node not in tuple('node%03d'%i for i in range(1,7)) or (os.getuid(),os.getgid())!=(1004,1008):
        raise RuntimeError('new random verification requires approved compute node/account')
    if (Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path(sys.executable).resolve()!=Path(ROOT.parent/'conda_envs/scomp-py310/bin/python').resolve()
            or sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3'):
        raise RuntimeError('new random verification source/runtime differs')
    import importlib.util
    def load(name,path):
        spec=importlib.util.spec_from_file_location(name,Path(path)); module=importlib.util.module_from_spec(spec)
        sys.modules[name]=module; spec.loader.exec_module(module); return module
    prior=load('accepted_epa_pilot_checker',PRIOR_SNAPSHOT/(PRIOR_NAME+'.py'))
    worker=prior.import_file('accepted_epa_placement_worker',prior.WORKER_PATH)
    merge=prior.import_file('accepted_epa_placement_merge',PRIOR_SNAPSHOT/(MERGE_NAME+'.py'))
    reader=prior.import_file('accepted_epa_primary_metadata_reader',prior.READER_PATH)
    identity=worker.modules(production=True)['files'].training
    sources=source_inputs()
    def path(role):
        entry=sources[role]; p=Path(entry['path'])
        if not 0<p.stat().st_size<=entry['max_bytes']: raise ValueError('new random verifier input absent/oversized: '+role)
        return p
    def read(role): return json.loads(path(role).read_text(encoding='utf-8'))
    # Deliberately do not call reader.read_daily(): those loss arrays are settled.
    primary_ledger=reader.validate_daily_record(read('primary_complete'))
    ids,input_complete=read('ids'),read('input_complete'); payloads={}
    for case in CASES:
        own={role:read(case+'/'+role) for role in ('input_manifest','placement_complete','placement_orders',
            'deterministic_complete','deterministic_ledger')}
        for role in ('physical_ids','raw_mask','timestamps'):
            own[role]=np.load(path(case+'/'+role),mmap_mode='r',allow_pickle=False)
        own['groups']={}
        for shard in SHARDS:
            prefix=case+'/'+shard+'/'
            block={role:read(prefix+role) for role in ('complete','ledger','columns','point_totals')}
            block['arrays']={role:np.load(path(prefix+role),mmap_mode='r',allow_pickle=False)
                for role in ('day_start_us','model_sse','matched_reference_sse','valid_count')}
            own['groups'][shard]=block
        payloads[case]=own
    result=verify_payloads(worker,prior,merge,identity,primary_ledger,ids,input_complete,payloads)
    result.update(node=node,uid=1004,gid=1008)
    return result


def main():
    if sys.argv[1:]: raise ValueError('fixed four original random groups take no arguments')
    print(json.dumps(run(),sort_keys=True,allow_nan=False))


if __name__=='__main__': main()
