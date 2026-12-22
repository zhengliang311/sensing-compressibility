"""Join the original EPA placement losses and apply their frozen joint inference."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
from types import SimpleNamespace

import numpy as np

NAME = 'stage2_epa_matched_placement_full_inference_20261116_r1'
CASE = 'two_cases'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
NODES = tuple('node%03d'%i for i in range(1,7))
STATE = 'EPA_MATCHED_PLACEMENT_FULL_PAIRED_INFERENCE_PUBLISHED_NOT_SELECTION'
MEMORY_BYTES, SUMMARY_BYTES = 4*1024**3, 32768
SCORING = 'stage2_epa_matched_placement_scoring_20261115_r1'
PLACEMENT = 'stage2_epa_training_placement_ids_20261114_r1'
PRIMARY = 'stage2_epa_88101_validation_daily_statistics_20261110_r2'
IDS = 'stage2_epa_88101_baseline_sentinel_ids_20261107_r1'
READER = 'stage2_epa_88101_paired_inference_20261110_r1'
MERGE = 'stage2_epa_88101_matched_placement_merge_20261115_r1'
SAMPLER = 'stage2_epa_88101_paired_inference_math_20261110_r1'
IDENTITY = 'stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1'
SOURCES = dict(scoring=ROOT/'code_snapshots'/SCORING/(SCORING+'.py'),
    merge=ROOT/'code_snapshots/stage2_epa_matched_placement_pilot_verification_20261115_r1'/(MERGE+'.py'),
    primary_reader=ROOT/'code_snapshots'/READER/(READER+'.py'),
    day_sampler=ROOT/'code_snapshots'/READER/(SAMPLER+'.py'),
    training_identity=ROOT/'code_snapshots'/IDENTITY/(IDENTITY+'.py'))
CASES = ('L1__full_training','L2__full_training')
BUDGETS = {CASES[0]:[2,4,8,11,15,23,32,38,47,53,63],
    CASES[1]:[6,16,31,47,62,94,136,156,204,218,272]}
SHARDS = ('deterministic',)+tuple('random_%02d_%02d'%(i,i+10) for i in range(0,99,11))
TASKS = {
    CASES[0]: dict(zip(SHARDS, [('t30957','node004'),('t30960','node002'),('t30962','node001'),
        ('t30964','node006'),('t30967','node003'),('t30969','node001'),('t30971','node003'),
        ('t30973','node001'),('t30975','node003'),('t30976','node006')])),
    CASES[1]: dict(zip(SHARDS, [('t30958','node002'),('t30959','node004'),('t30961','node003'),
        ('t30963','node001'),('t30965','node005'),('t30966','node002'),('t30968','node004'),
        ('t30970','node004'),('t30972','node002'),('t30974','node002')]))}
VIEWS = ('all_network','fixed_sentinel')
CONTROLS = ('physical_degree','spatial_coverage','physical_only_QR','uniform_random_mean')
ARRAYS = ('day_start_us','model_sse','matched_reference_sse','valid_count')
LEDGER_FIELDS = ('coordinate_key','case','order_name','replicate_id','budget','status','owner_key','selected_rows')
INTERVAL_COLUMNS = ('case_index','budget_index','control_index','view_index','status',
    'mse_advantage','simultaneous_lower','bootstrap_sd','positive','undefined_reason')


def definition():
    return dict(schema=NAME,case=CASE,root=ROOT.as_posix(),python=PYTHON.as_posix(),
        snapshot=SNAPSHOT.as_posix(),output=(OUTPUT/CASE).as_posix(),
        frozen_design='configs/stage2_epa_88101_matched_placement_scoring_20261115_r1.json',
        sources={k:v.as_posix() for k,v in SOURCES.items()},
        scoring_tasks={case:{s:list(v) for s,v in groups.items()} for case,groups in TASKS.items()},
        primary_daily_task='t30919',primary_method='sample_lmmse',training_ID_task='t30664',
        cases=list(CASES),budgets=BUDGETS,views=list(VIEWS),controls=list(CONTROLS),
        random_realizations_per_case=99,random_estimand='mean_loss_of_original_99_fixed_placements',
        validation_GMT=['2022-01-01T00:00:00','2023-01-01T00:00:00'],
        ledger_nominal=2266,ledger_available=2255,unavailable_L2_physical_QR=11,reused_primary=22,
        maximum_new_scores=2030,nonprimary_maximum_budget_aliases=203,
        contrasts=176,nonmax_candidate_contrasts=140,structural_zero_contrasts=14,unavailable_contrasts=22,
        replicates=9999,global_replicate_ids=[0,9999],seed=20261109,
        quarter_day_counts=[90,91,92,92],block_days=[28,21,21,35],
        alpha_one_sided_family=.05,critical_order_one_based=9500,
        estimand='control_minus_primary_hourly_MSE_in_(ug/m3)^2',
        family='both_cases_all_available_controls_both_views_nonidentical_budgets',
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=3600,blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        output_policy='exclusive_complete_json_only_max32768B; replicate_estimates_in_memory_only',
        raw_truth_read=False,prediction_recomputed=False,future_read=False,budget_or_deployment_selection=False)


def specification(case=CASE):
    if case!=CASE: raise ValueError('only the complete fixed two-case family is permitted')
    return dict(case=case,output=(OUTPUT/case).as_posix(),complete=(OUTPUT/case/'complete.json').as_posix())


def source_inputs():
    inputs={'training_ids':dict(path=(ROOT/'data'/IDS/'two_cases/complete.json').as_posix(),max_bytes=32768)}
    primary=ROOT/'data'/PRIMARY/'two_cases'
    inputs['primary_complete']=dict(path=(primary/'complete.json').as_posix(),max_bytes=32768)
    for name in ARRAYS:
        inputs['primary_'+name]=dict(path=(primary/(name+'.npy')).as_posix(),
            max_bytes=365*8*(1 if name=='day_start_us' else 88)+512)
    for case in CASES:
        for role,filename,bound in (('placement_complete','complete.json',32768),
                ('placement_orders','placement_orders.json',512*1024)):
            inputs[case+'/'+role]=dict(path=(ROOT/'data'/PLACEMENT/case/filename).as_posix(),max_bytes=bound)
        for shard in SHARDS:
            base=ROOT/'data'/SCORING/case/shard
            for role,bound in (('complete',32768),('ledger',512*1024),('columns',65536),('point_totals',131072)):
                inputs[case+'/'+shard+'/'+role]=dict(path=(base/(role+'.json')).as_posix(),max_bytes=bound)
            for role in ARRAYS:
                inputs[case+'/'+shard+'/'+role]=dict(path=(base/(role+'.npy')).as_posix(),
                    max_bytes=365*8*(1 if role=='day_start_us' else 220)+512)
    return inputs


def load_modules():
    result={}
    for role,path in SOURCES.items():
        spec=importlib.util.spec_from_file_location('epa_full_original_'+role,Path(path))
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        result[role]=module
    merge,days,worker=result['merge'],result['day_sampler'],result['scoring']
    if ((merge.REPLICATES,merge.CRITICAL_RANK,merge.VIEWS,merge.CONTROLS)!=(9999,9500,VIEWS,CONTROLS)
            or {k:list(v) for k,v in merge.CASES.items()}!=BUDGETS
            or (days.REPLICATES,days.SEED,days.QUARTER_DAYS,days.BLOCK_DAYS)!=(9999,20261109,(90,91,92,92),(28,21,21,35))
            or worker.SHARDS!=SHARDS or {k:v['budgets'] for k,v in worker.CASES.items()}!=BUDGETS):
        raise ValueError('installed frozen mathematical family differs')
    return result


def load_math():
    return dict(numpy=np.__version__,**{k:str(Path(v.__file__).resolve()) for k,v in load_modules().items()})


def check_array(value,report,name,shape):
    dtype=np.dtype('int64' if name in ('day_start_us','valid_count') else 'float64')
    if (value.shape!=shape or value.dtype!=dtype
            or report.get('artifacts',{}).get(name+'.npy')!=dict(shape=list(shape),dtype=str(dtype))):
        raise ValueError('original daily array declaration differs: '+name)


def check_block(case,shard,block,expected,worker):
    counts={s:sum(r['status']==s for r in expected) for s in ('computed','primary_reuse','exact_set_alias','unavailable')}
    task,node=TASKS[case][shard]
    wanted=dict(schema=SCORING,state=worker.STATE,case=case,shard=shard,scheduler_task_id=task,node=node,
        uid=1004,gid=1008,output=(ROOT/'data'/SCORING/case/shard).as_posix(),
        placement_task=worker.CASES[case]['placement_task'],order_names=list(worker.orders_in_shard(shard)),
        budgets=BUDGETS[case],ledger_rows=len(expected),status_counts=counts,daily_columns=2*counts['computed'],
        views=list(VIEWS),primary_daily_task='t30919',primary_metadata_unchanged=True,
        fitted_again=False,future_read=False,predictions_archived=False,inference_or_selection=False,
        scientific_acceptance=False,json_outputs=['ledger.json','columns.json','point_totals.json'])
    if any(type(block['complete'].get(k)) is not type(v) or block['complete'][k]!=v for k,v in wanted.items()):
        raise ValueError('original scoring publication identity or coverage differs')
    rows=block['ledger']
    if len(rows)!=len(expected) or any(any(r.get(k)!=e[k] for k in LEDGER_FIELDS) for r,e in zip(rows,expected)):
        raise ValueError('original shard differs from the frozen training placement ledger')
    if set(block['arrays'])!=set(ARRAYS): raise ValueError('original four daily arrays required')
    for name,value in block['arrays'].items():
        check_array(value,block['complete'],name,(365,) if name=='day_start_us' else (365,2*counts['computed']))
    return counts


def merge_payloads(modules,primary_report,primary_arrays,ids,payloads):
    worker,merge,identity=modules['scoring'],modules['merge'],modules['training_identity']
    primary_ledger=modules['primary_reader'].validate_daily_record(primary_report)
    for name,value in primary_arrays.items():
        check_array(value,primary_report,name,(365,) if name=='day_start_us' else (365,88))
    primary=merge.accepted_primary_columns(primary_ledger,primary_arrays)
    for model,reference,count in primary.values():
        if (not np.isfinite(model).all() or not np.isfinite(reference).all() or np.any(model<0)
                or np.any(reference<0) or np.any(count<0) or int(count.sum())<=0
                or np.any((count==0)&((model!=0)|(reference!=0)))):
            raise ValueError('accepted primary daily losses or counts are invalid')
    if set(payloads)!=set(CASES): raise ValueError('both original fixed cases required')
    all_rows,blocks,expected,group_counts=[],[],{},{}
    for case in CASES:
        own=payloads[case];record=own['placement_orders']
        physical=np.asarray(record['physical_node_ids'],dtype='U11')
        ranking=identity.bind_IDs(case,ids,physical,np=np)
        binding=SimpleNamespace(physical_ids=physical,complete_ranking=ranking,
            sentinel_rows=ranking[worker.CASES[case]['K']:])
        orders=worker.bind_orders(case,own['placement_complete'],record,binding)
        canonical=worker.build_ledger(case,orders)
        expected.update({r['coordinate_key']:r for r in canonical})
        if set(own['groups'])!=set(SHARDS): raise ValueError('exact deterministic plus nine original random blocks required')
        for shard in SHARDS:
            block=own['groups'][shard];names=worker.orders_in_shard(shard)
            wanted=[r for r in canonical if r['order_name'] in names]
            group_counts[case+'/'+shard]=check_block(case,shard,block,wanted,worker)
            blocks.append(merge.new_score_block(block['ledger'],block['columns'],block['point_totals'],block['arrays']))
            all_rows.extend(block['ledger'])
    rows,scores=merge.join_ledger(all_rows,blocks,primary,expected)
    counts={s:sum(r['status']==s for r in rows.values()) for s in ('computed','primary_reuse','exact_set_alias','unavailable')}
    maximum_aliases=sum(r['status']=='exact_set_alias' and r['budget']==BUDGETS[r['case']][-1] for r in rows.values())
    if (len(rows)!=2266 or counts['unavailable']!=11 or counts['primary_reuse']!=22
            or counts['computed']>2030 or maximum_aliases!=203 or len(scores)!=4510):
        raise ValueError('complete original 2266-coordinate panel does not close')
    family,difference,count=merge.daily_contrasts(rows,scores)
    if (len(family)!=176 or difference.shape!=(365,140)
            or sum(r['status']=='identical_retained_set' for r in family)!=14
            or sum(r['status']=='unavailable' for r in family)!=22):
        raise ValueError('frozen joint contrast family differs')
    closure=dict(ledger_coordinates=2266,available_coordinates=2255,status_counts=counts,
        maximum_budget_aliases=maximum_aliases,random_realizations_per_case=99,
        scoring_blocks=20,primary_columns_reused=44,available_view_columns=4510,
        counts_match_accepted_primary=True,direct_alias_owners_closed=True,
        point_totals_close=True,group_status_counts=group_counts)
    return family,difference,count,closure


def infer(modules,family,difference,count):
    merge,days=modules['merge'],modules['day_sampler']
    ids,estimates=merge.paired_estimates(difference,count,range(9999),days.day_indices)
    return merge.summarize(family,difference,count,[(ids,estimates)])


def compact_report(task,node,inference,closure):
    rows=[]
    for row in inference['estimates']:
        rows.append([CASES.index(row['case']),BUDGETS[row['case']].index(row['budget']),
            CONTROLS.index(row['control']),VIEWS.index(row['view']),row['status'],row['mse_advantage'],
            row['simultaneous_lower'],row.get('bootstrap_sd'),row['positive'],row.get('undefined_reason')])
    if len(rows)!=176: raise ValueError('all176 original contrasts must be reported')
    return dict(schema=NAME,state=STATE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=(OUTPUT/CASE).as_posix(),source_scoring_tasks=TASKS,primary_daily_task='t30919',
        source_modules={k:v.as_posix() for k,v in SOURCES.items()},
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),closure=closure,
        axes=dict(cases=list(CASES),budgets=BUDGETS,controls=list(CONTROLS),views=list(VIEWS)),
        interval_columns=list(INTERVAL_COLUMNS),interval_rows=rows,
        contrasts=176,candidate_inferential_coordinates=140,structural_zero_contrasts=14,unavailable_contrasts=22,
        inferential_coordinates=inference['inferential_coordinates'],joint_critical_value=inference['joint_critical_value'],
        replicates=9999,replicate_ids_complete_unique=True,seed=20261109,
        quarter_day_counts=[90,91,92,92],block_days=[28,21,21,35],critical_order_one_based=9500,
        one_common_draw_per_replicate=True,estimand='control_minus_primary_hourly_MSE_in_(ug/m3)^2',
        positive_simultaneous_bounds=sum(r[8] for r in rows),
        limitations=['Conditional on two fixed networks, the original99 random placements per network and one validation year.',
            'Quarterly circular blocks omit cross-quarter dependence; simultaneous one-sided coverage is approximate.',
            'L2 physical-only QR remains unavailable. Placement contrasts do not select budget or establish business sufficiency.'],
        raw_truth_read=False,prediction_recomputed=False,replicate_arrays_written=False,
        daily_statistics_recomputed=False,future_read=False,budget_or_deployment_selected=False)


def run(*,task,node):
    modules=load_modules();sources=source_inputs()
    def path(role):
        own=sources[role];p=Path(own['path'])
        if not 0<p.stat().st_size<=own['max_bytes']: raise ValueError('fixed merge input absent/oversized: '+role)
        return p
    def read(role): return json.loads(path(role).read_text(encoding='utf-8'))
    def array(role): return np.load(path(role),mmap_mode='r',allow_pickle=False)
    primary_report=read('primary_complete');primary_arrays={n:array('primary_'+n) for n in ARRAYS}
    ids=read('training_ids');payloads={}
    for case in CASES:
        own={role:read(case+'/'+role) for role in ('placement_complete','placement_orders')}
        own['groups']={}
        for shard in SHARDS:
            prefix=case+'/'+shard+'/'
            block={role:read(prefix+role) for role in ('complete','ledger','columns','point_totals')}
            block['arrays']={role:array(prefix+role) for role in ARRAYS};own['groups'][shard]=block
        payloads[case]=own
    family,difference,count,closure=merge_payloads(modules,primary_report,primary_arrays,ids,payloads)
    report=compact_report(task,node,infer(modules,family,difference,count),closure)
    body=(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>SUMMARY_BYTES: raise RuntimeError('full paired summary exceeds original32KiB readback bound')
    directory=Path(OUTPUT/CASE);directory.mkdir(parents=True,exist_ok=False)
    with (directory/'complete.json').open('xb') as stream:stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--write',action='store_true')
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',binding=definition())));return 0
    node,task=socket.gethostname().split('.',1)[0],os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__)!=('3.10.14','2.1.3')
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed Scheduleurm compute/source/runtime context required')
    if json.loads(Path(SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=definition():
        raise RuntimeError('frozen full-family inference definition differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    report=run(task=task,node=node)
    print(json.dumps(dict(state=report['state'],complete=specification()['complete'])),flush=True);return 0


if __name__=='__main__':raise SystemExit(main())
