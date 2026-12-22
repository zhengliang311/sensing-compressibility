"""Compute unconsumed L2 direct-owner batches after all three first batches pass."""
import argparse
import importlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
import numpy as np

NAME='stage2_epa_l2_fault_remaining_20261127_r1'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON=ROOT.parent/'conda_envs/scomp-py310/bin/python'
CASE='L2__full_training'
SNAPSHOT=ROOT/'code_snapshots'/NAME
PLAN_NAME='stage2_epa_l2_fault_plan_20261126_r1'
PLAN_SOURCE=ROOT/'code_snapshots'/PLAN_NAME/(PLAN_NAME+'.py')
PLAN=ROOT/'data'/PLAN_NAME/CASE/'owner_plan'
OUTPUT=PLAN.parent/'batches'
OWNER_MATH_NAME='stage2_epa_l1_fault_blocks_20261125_r1'
OWNER_MATH_SOURCE=ROOT/'code_snapshots'/OWNER_MATH_NAME/(OWNER_MATH_NAME+'.py')
OWNER_TOTALS={6:42,16:570,31:786,47:800,62:800,94:800,136:800,156:800,204:800,218:800,272:784}
ACCEPTED_FIRST=frozenset(('k0006_p000','k0031_p000','k0272_p000'))
ALL_BATCH_ROWS=[['k%04d_p%03d'%(k,start//32),k,min(32,total-start)]
    for k,total in OWNER_TOTALS.items() for start in range(0,total,32)]
BATCHES={b:k for b,k,n in ALL_BATCH_ROWS if b not in ACCEPTED_FIRST}
COUNTS={b:n for b,k,n in ALL_BATCH_ROWS if b not in ACCEPTED_FIRST}
METHODS=('sample_lmmse','tikhonov');VIEWS=('all_network','fixed_sentinel')
NODES=tuple('node%03d'%i for i in range(1,7))
MEMORY_BYTES=4*1024**3
STATE='L2_FAULT_BATCH_DIRECT_OWNERS_PUBLISHED_PENDING_STORED_ACCEPTANCE'


def specification(batch):
    if batch not in BATCHES:raise ValueError('only242 unconsumed original-plan batches are allowed')
    output=OUTPUT/batch
    return dict(batch=batch,case=CASE,output=output.as_posix(),complete=(output/'complete.json').as_posix(),
        resources=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=14400),
        expected_complete=dict(schema=NAME,state=STATE,case=CASE,batch=batch,original_budget=BATCHES[batch],
            owner_plan_task='t39085',computed_owner_coordinates=COUNTS[batch],daily_columns=2*COUNTS[batch],calendar_days=365,
            original_sample_fit_task='t28713',original_graph_task='t26960',calibration_shards=6,
            normal_daily_task='t30919',accepted_pilot_task='t38232',accepted_pilot_read=False,
            accepted_pilot_recomputed=False,normal_prediction_recomputed=False,peer_results_read=False,
            truth_counts_exactly_equal_to_original_daily=True,original_random_weights_preserved=True,
            future_read=False,formal_inference_or_selection=False,full_panel_assembled=False))


def definition():
    return dict(schema=NAME,case=CASE,root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),
        output=OUTPUT.as_posix(),owner_plan=PLAN.as_posix(),owner_plan_task='t39085',
        original_plan_source=PLAN_SOURCE.as_posix(),pure_owner_math_source=OWNER_MATH_SOURCE.as_posix(),
        remaining_batch_rows=[r for r in ALL_BATCH_ROWS if r[0] in BATCHES],
        excluded_accepted_first_batches=sorted(ACCEPTED_FIRST),remaining_batches=242,remaining_new_owners=7686,
        accepted_plan_counts=dict(nominal=8800,unique=7798,new_owners=7782,pilot=16,aliases=1002,batches=245),
        nominal_weights='Preserve every original ledger reference: random numerator1/denominator99; leverage separately weight1',
        owner_rule='Read only plan.batches[batch].owner_keys; preserve original direct IDs, budget, method and output; no pilot or peer result read',
        reference_rule='Original normal daily statistics reused; only surviving valid retained inputs substituted in model and training-mean baseline',
        score_rule='Original 2022 truth mask,8760hours,312stations and40 fixed sentinels; input failures never delete scoring truth',
        numerical_limits=dict(sample_normalized_backward=1e-10,sample_conservative_forward=1e-4,tikhonov_backward=1e-9),
        execution=dict(allowed_nodes=list(NODES),blas_threads=1,virtual_limit_bytes=MEMORY_BYTES,max_auto_retry=0,result_sync=False),
        new_environment=False,retraining=False,future_read=False)


def _module(name,path,production):
    if not production:
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
        return importlib.import_module('scripts.revision.'+name)
    spec=importlib.util.spec_from_file_location(name,path.as_posix())
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module


def modules(*,production=False):
    planner=_module(PLAN_NAME,PLAN_SOURCE,production)
    return dict(planner.modules(production=production),planner=planner,
        owner_math=_module(OWNER_MATH_NAME,OWNER_MATH_SOURCE,production))


def source_bindings_expected():
    # The installed source contracts are fixed; no production dependency is imported locally here.
    service=ROOT/'code_snapshots/stage2_epa_88101_validation_service_20261109_r1/scripts/revision'
    names=dict(files='stage2_epa_88101_service_file_binding_20261109_r1',
        service='stage2_epa_88101_retained_prediction_service_20261108_r1',scoring='stage2_epa_guideline_scoring_20261109_r1')
    result={role:(service/(name+'.py')).as_posix() for role,name in names.items()}
    pilot='stage2_epa_persistent_fault_pilot_20261125_r1';panel='stage2_epa_persistent_fault_panel_20261125_r2'
    daily='stage2_epa_matched_placement_scoring_20261115_r1'
    result.update(panel=(ROOT/'code_snapshots'/panel/(panel+'.py')).as_posix(),
        pilot=(ROOT/'code_snapshots'/pilot/(pilot+'.py')).as_posix(),
        fault=(ROOT/'code_snapshots'/pilot/'stage2_epa_persistent_fault_inputs_20261125_r1.py').as_posix(),
        daily=(ROOT/'code_snapshots'/daily/(daily+'.py')).as_posix(),
        planner=PLAN_SOURCE.as_posix(),owner_math=OWNER_MATH_SOURCE.as_posix())
    return result


def source_inputs(batch,*,math=None):
    specification(batch);math=modules() if math is None else math
    sources=math['files'].source_inputs(CASE)
    sources.update(owner_plan=dict(path=(PLAN/'owner_plan.json').as_posix(),max_bytes=16777216),
        owner_plan_complete=dict(path=(PLAN/'complete.json').as_posix(),max_bytes=32768),
        planner_source=dict(path=PLAN_SOURCE.as_posix(),max_bytes=32768),
        owner_math_source=dict(path=OWNER_MATH_SOURCE.as_posix(),max_bytes=32768),
        normal_complete=dict(path=(math['pilot'].NORMAL/'complete.json').as_posix(),max_bytes=32768))
    for shard,item in math['planner'].definition()['calibration_shards'].items():
        sources['calibration_'+shard]=dict(path=item['path'],max_bytes=32768)
    for key in ('model_sse','matched_reference_sse','valid_count','day_start_us'):
        sources['normal_'+key]=dict(path=(math['pilot'].NORMAL/(key+'.npy')).as_posix(),max_bytes=300000)
    return sources


def bind_plan(batch,binding,plan,complete,math):
    spec=specification(batch);expected=math['planner'].specification()['expected_complete']
    if any(type(complete.get(k)) is not type(v) or complete[k]!=v for k,v in expected.items()):
        raise ValueError('accepted L2 plan summary differs')
    if (complete.get('scheduler_task_id'),complete.get('all_random_weights_preserved'),complete.get('batch_count'))!=('t39085',True,245):
        raise ValueError('original L2 plan identity differs')
    summary={r[0]:r[1:] for r in complete['batch_rows']}
    if list(complete['batch_rows'])!=ALL_BATCH_ROWS or summary.get(batch)!=[BATCHES[batch],COUNTS[batch]]:
        raise ValueError('actual original remaining-batch count differs')
    if (plan.get('schema'),plan.get('case'),plan.get('all_random_replicates_retained'),plan.get('future_read'))!=(PLAN_NAME,CASE,99,False):
        raise ValueError('original L2 plan payload identity differs')
    if (plan['physical_ids']!=binding.physical_ids.tolist() or plan['complete_training_ranking']!=binding.complete_ranking.tolist()
        or plan['fixed_sentinel_rows']!=binding.sentinel_rows.tolist()):raise ValueError('original L2 training axes differ')
    part=plan['batches'][batch];keys=part['owner_keys']
    if (part['original_budget'],part['new_owner_coordinates'],part['output'],len(keys),len(set(keys)))!=(BATCHES[batch],COUNTS[batch],spec['output'],COUNTS[batch],COUNTS[batch]):
        raise ValueError('original plan output or direct-owner scope differs')
    owners=[plan['owners'][key] for key in keys]
    for key,own in zip(keys,owners):
        if (own['owner_key'],own['case'],own['original_budget'],own['owner_batch'],own['source_directory'])!=(key,CASE,BATCHES[batch],batch,spec['output']):
            raise ValueError('owner belongs to another batch, budget or output')
        failed=np.asarray(own['failed_rows'],dtype=np.int64)
        if (own['method'] not in METHODS or own.get('daily_columns') is not None
            or len(set(failed.tolist()))!=len(failed) or not set(failed).issubset(binding.complete_ranking[:BATCHES[batch]])
            or sorted(binding.physical_ids[failed].tolist())!=own['failed_physical_ids']):
            raise ValueError('new direct-owner failure IDs or method differs')
    keyset=set(keys);ledger=[r for r in plan['ledger'] if r['owner_key'] in keyset]
    if {r['owner_key'] for r in ledger}!=keyset:raise ValueError('a direct owner has no original nominal coordinate')
    for row in ledger:
        own=plan['owners'][row['owner_key']]
        if (row['case'],row['original_budget'],row['method'],row['owner_batch'])!=(CASE,BATCHES[batch],own['method'],batch):
            raise ValueError('cross-budget or cross-method alias')
        if (row['weight_numerator'],row['weight_denominator'])!=(1,99 if row['family']=='random' else 1):
            raise ValueError('original nominal failure weight changed')
    return owners,ledger


def bind_references(reports,normal,math):
    calibration=math['planner'].bind_calibration(reports,math['service'])
    if (normal.get('schema'),normal.get('scheduler_task_id'),normal.get('state'),normal.get('future_read'))!=(
        math['pilot'].NORMAL_NAME,'t30919','DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE',False):
        raise ValueError('original normal reference differs')
    columns={}
    for k in math['planner'].BUDGETS:
        for method in METHODS:
            for view in VIEWS:
                rows=[r for r in normal['ledger_rows'] if r[:4]==[CASE,method,k,view]]
                if len(rows)!=1 or rows[0][4]!='available' or type(rows[0][5]) is not int:raise ValueError('L2 normal coordinate unavailable')
                columns[(k,method,view)]=rows[0][5]
    if len(set(columns.values()))!=44:raise ValueError('normal daily columns duplicated')
    return calibration,columns


def compact_statistics(records):
    result=[]
    for method in METHODS:
        rows=[r for r in records if r['method']==method]
        if not rows:continue
        limits={'maximum_solve_backward_error':1e-9} if method=='tikhonov' else {
            'maximum_normalized_backward_error':1e-10,'maximum_conservative_forward_error_bound':1e-4}
        maxima={k:max(r['diagnostics'][k] for r in rows) for k in limits}
        if any(not np.isfinite(v) or v>limits[k] for k,v in maxima.items()):raise ValueError('original numerical quality limit exceeded')
        result.append(dict(method=method,computed_owners=len(rows),numerical_maxima=maxima,
            views={v:dict(valid_count_values=sorted({r['totals'][v]['valid_count'] for r in rows}),
                minimum_model_rmse=min(r['totals'][v]['rmse_original'] for r in rows),
                maximum_model_rmse=max(r['totals'][v]['rmse_original'] for r in rows),
                positive_matched_gain=sum(r['totals'][v]['matched_gain_MSE']>0 for r in rows),
                negative_matched_gain=sum(r['totals'][v]['matched_gain_MSE']<0 for r in rows)) for v in VIEWS}))
    return result


def evaluate_owners(loaded,owners,normal_arrays,normal_columns,truth_loader,math):
    """Reuse the exact numerical scorer, adapting its fixed L1 column label to L2."""
    arrays,old_columns,records,points=math['owner_math'].evaluate_owners(
        loaded,owners,normal_arrays,normal_columns,truth_loader,math)
    owned={r['owner_key']:r for r in owners};columns=[]
    for index,column in enumerate(old_columns):
        owner=owned[column['owner_key']]
        if (column['column'],column['case'],column['original_budget'],column['method'],column['view'])!=(
            index,math['owner_math'].CASE,owner['original_budget'],owner['method'],VIEWS[index%2]):
            raise ValueError('reused numerical scorer column ownership differs')
        columns.append(dict(column,case=CASE))
    return arrays,columns,records,points


def run(*,batch,task,node,math,runtime,directory):
    import resource
    started=time.monotonic();sources=source_inputs(batch,math=math);pilot=math['pilot']
    complete=pilot.read_json(sources['owner_plan_complete']['path'])
    plan=pilot.read_json(sources['owner_plan']['path'],limit=16777216)
    normal=pilot.read_json(sources['normal_complete']['path'])
    reports={s:pilot.read_json(sources['calibration_'+s]['path']) for s in math['planner'].CALIBRATION_SHARDS}
    calibration,normal_columns=bind_references(reports,normal,math)
    if plan['original_lambda_by_budget']!=calibration:raise ValueError('plan versus original calibration differs')
    normal_arrays={}
    for key in ('model_sse','matched_reference_sse','valid_count','day_start_us'):
        path=Path(sources['normal_'+key]['path'])
        if path.stat().st_size>300000:raise ValueError('original normal daily input exceeds bound')
        array=np.load(path,mmap_mode='r',allow_pickle=False);decl=normal['artifacts'][path.name]
        if list(array.shape)!=decl['shape'] or str(array.dtype)!=decl['dtype']:raise ValueError('normal daily artifact differs')
        normal_arrays[key]=array
    if normal_arrays['model_sse'].shape!=(365,88) or not np.array_equal(normal_arrays['day_start_us'],math['daily'].DAY_START_US):
        raise ValueError('original normal daily calendar differs')
    loaded=math['files'].load_case(CASE)
    owners,ledger=bind_plan(batch,loaded.binding,plan,complete,math)
    pilot._write_json(directory/'batch_manifest.json',dict(schema=NAME,batch=batch,owner_plan_task='t39085',
        owners=owners,nominal_ledger=ledger,random_weight_denominator=99,leverage_separate=True,future_read=False))
    def truth_loader():return math['files']._array(loaded.sources,'raw_truth',loaded.raw_truth_record,
        'validation_pm25.npy',(8760,312),'float64')
    arrays,columns,records,points=evaluate_owners(loaded,owners,normal_arrays,normal_columns,truth_loader,math)
    statistics=compact_statistics(records)
    if (len(records),len(columns),arrays['model_sse'].shape)!=(COUNTS[batch],2*COUNTS[batch],(365,2*COUNTS[batch])):
        raise ValueError('remaining batch computation incomplete')
    artifacts={}
    for key,array in arrays.items():
        with (directory/(key+'.npy')).open('xb') as stream:np.save(stream,array,allow_pickle=False)
        artifacts[key+'.npy']=dict(shape=list(array.shape),dtype=str(array.dtype))
    for name,value in (('columns',columns),('owner_records',records),('point_scores',points)):
        pilot._write_json(directory/(name+'.json'),value)
    result=dict(specification(batch)['expected_complete'],scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=runtime,
        nominal_references_to_batch=len(ledger),aliased_nominal_references=sum(r['coordinate_key']!=r['owner_key'] for r in ledger),
        selected_lambda=dict((r['budget'],r['selected_lambda']) for r in calibration)[BATCHES[batch]],
        artifacts=artifacts,by_method=statistics,elapsed_seconds=time.monotonic()-started,
        worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    pilot._write_json(directory/'complete.json',result,limit=32768)
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--batch',choices=BATCHES,required=True)
    parser.add_argument('--write',action='store_true');args=parser.parse_args(argv);spec=specification(args.batch)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',definition=definition(),specification=spec)));return 0
    import resource
    import scipy
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
        or Path.cwd()!=Path(ROOT.as_posix()) or Path(sys.executable).resolve()!=Path(PYTHON.as_posix()).resolve()
        or Path(__file__).resolve()!=Path((SNAPSHOT/(NAME+'.py')).as_posix()).resolve()
        or (sys.version.split()[0],np.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1')
        or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed L2 batch node/account/runtime/source differs')
    if json.loads(Path((SNAPSHOT/(NAME+'.json')).as_posix()).read_text(encoding='utf-8'))!=definition():raise RuntimeError('installed scope differs')
    _,hard=resource.getrlimit(resource.RLIMIT_AS);resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    math=modules(production=True);directory=Path(spec['output']);directory.mkdir(parents=True,exist_ok=False)
    runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,virtual_limit_bytes=MEMORY_BYTES,
        imported_sources={k:m.__file__ for k,m in math.items()})
    result=run(batch=args.batch,task=task,node=node,math=math,runtime=runtime,directory=directory)
    print(json.dumps(dict(state=result['state'],batch=args.batch,complete=spec['complete'])));return 0


if __name__=='__main__':raise SystemExit(main())
