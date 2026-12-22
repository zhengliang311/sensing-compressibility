"""Original random-placement daily losses; release only the first 11 orders per case."""
from __future__ import annotations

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

NAME = 'stage2_eea_webtris_matched_placement_random_20261117_r1'
STATE = 'EEA_WEBTRIS_RANDOM_PLACEMENT_BLOCK_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
BASE_NAME = 'stage2_eea_webtris_matched_placement_scoring_20261117_r1'
BASE_WORKER = ROOT/'code_snapshots'/BASE_NAME/(BASE_NAME+'.py')


def _base_module():
    if Path(__file__).resolve()==Path(SNAPSHOT/(NAME+'.py')).resolve():
        spec=importlib.util.spec_from_file_location('accepted_eea_webtris_daily_scoring',BASE_WORKER)
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        return module
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    return importlib.import_module('scripts.revision.'+BASE_NAME)


base=_base_module()
CASES, NODES, PYTHON, VIEWS = base.CASES, base.NODES, base.PYTHON, base.VIEWS
MEMORY_BYTES = base.MEMORY_BYTES
ALL_SHARDS = {'random%02d_%02d'%(i,i+10):(i,i+11) for i in range(0,99,11)}
SHARDS = ('random00_10',)
PILOTS = {'eea_l0':('t30981','node003'),'webtris_l0':('t30982','node004')}


def output_for(case,shard):
    if shard=='deterministic':return base.OUTPUT/case/shard
    if shard not in ALL_SHARDS:raise ValueError('unknown original random range')
    return OUTPUT/case/shard


def specification(case,shard='random00_10'):
    start,stop=ALL_SHARDS[shard]
    return dict(CASES[case],case=case,shard=shard,random_start=start,random_stop=stop,
        output=output_for(case,shard).as_posix(),complete=(output_for(case,shard)/'complete.json').as_posix())


def expected_source_bindings():
    return dict(base.expected_source_bindings(),base_worker=BASE_WORKER.as_posix())


def load_math():
    paths=dict(base.load_math(),base_worker=str(Path(base.__file__).resolve()))
    if paths!=expected_source_bindings():raise RuntimeError('accepted source paths differ')
    return paths


def definition():
    return dict(schema=NAME,cases=CASES,shards=list(SHARDS),random_range=[0,11],
        original_random_orders=99,all_original_ranges={k:list(v) for k,v in ALL_SHARDS.items()},
        root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),output=OUTPUT.as_posix(),
        base_worker=BASE_WORKER.as_posix(),source_bindings=expected_source_bindings(),views=list(VIEWS),
        scoring='reuse_frozen_native_daily_SSE_counts_and_same_information_reference_without_refit',
        owner_order='four_original_deterministic_orders_then_uniform_random_00_through_98',
        alias_rule='same_case_and_budget_exact_sorted_selected_rows_to_first_direct_owner',
        alias_storage='owner_daily_source_and_columns_only_no_duplicate_loss_arrays',
        random_reference='future_equal_mean_of_99_original_placement_losses_not_mean_predictions',
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,timeout_seconds=3600,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        output_policy='new_owner_daily_arrays_ledger_columns_point_totals_server_only_complete_max32768B_last',
        deterministic_predecessors={case:dict(task_id=v[0],node=v[1]) for case,v in PILOTS.items()},
        first_block_only=True,primary_prediction_recomputed=False,retraining=False,random_redraw=False,
        future_read=False,inference_or_count_selection=False,scientific_acceptance=False)


def source_inputs(case):
    service,_=base.modules()
    sources=service.source_inputs(case)
    placement=ROOT/'data'/base.PLACEMENT_NAME/case
    for role,filename,bound in [('placement_complete','complete.json',32768),
            ('placement_orders','placement_orders.json',512*1024)]:
        sources[role]=dict(path=(placement/filename).as_posix(),max_bytes=bound)
    for role,filename,bound in [('complete','complete.json',32768),('ledger','ledger.json',512*1024),
            ('columns','columns.json',65536),('point_totals','point_totals.json',131072)]:
        sources['deterministic_'+role]=dict(path=(output_for(case,'deterministic')/filename).as_posix(),max_bytes=bound)
    for role,path in expected_source_bindings().items():sources['source_'+role]=dict(path=path,max_bytes=131072)
    return sources


def build_global_ledger(case,orders):
    """Declare every original coordinate once; aliases always name the first owner."""
    result=[];owners={}
    for name in base.ALL_ORDERS:
        shard='deterministic' if name in base.DETERMINISTIC else list(ALL_SHARDS)[int(name[-2:])//11]
        for budget in CASES[case]['budgets']:
            key='%s/%s/k%d'%(case,name,budget);selected=orders[name][:budget]
            set_key=(case,budget,tuple(sorted(selected)))
            if set_key in owners:status='exact_set_alias';owner,owner_shard=owners[set_key]
            else:
                status='primary_saved_prediction' if name==base.PRIMARY else 'computed'
                owner,owner_shard=key,shard;owners[set_key]=(owner,owner_shard)
            result.append(dict(coordinate_key=key,case=case,order_name=name,budget=budget,shard=shard,
                status=status,owner_key=owner,owner_shard=owner_shard,selected_rows=selected,
                daily_source=output_for(case,owner_shard).as_posix(),daily_columns=None))
    return result


def group_ledger(ledger,shard):
    if shard not in ALL_SHARDS:raise ValueError('not an original random range')
    return [dict(row) for row in ledger if row['shard']==shard]


def load_owner_metadata(case,shard,expected_rows,*,reader=None):
    """Bind an accepted deterministic predecessor's small metadata, not its arrays."""
    if shard!='deterministic':raise ValueError('prior random blocks need their own later acceptance release')
    reader=reader or base.read_json;out=output_for(case,shard)
    complete=reader(out/'complete.json',32768)
    expected=dict(schema=base.NAME,state=base.STATE,case=case,shard=shard,
        scheduler_task_id=PILOTS[case][0],node=PILOTS[case][1],uid=1004,gid=1008,
        output=out.as_posix(),order_names=list(base.DETERMINISTIC),budgets=CASES[case]['budgets'],
        views=list(VIEWS),calendar_days=CASES[case]['days'],native_rows=CASES[case]['rows'],
        primary_prediction_recomputed=False,future_read=False,random_scoring_performed=False)
    if any(complete.get(k)!=v for k,v in expected.items()):raise ValueError('accepted deterministic predecessor differs')
    ledger=reader(out/'ledger.json',512*1024);columns=reader(out/'columns.json',65536)
    totals=reader(out/'point_totals.json',131072)
    wanted=[r for r in expected_rows if r['shard']==shard]
    if len(ledger)!=len(wanted) or complete['ledger_rows']!=len(wanted):raise ValueError('predecessor ledger incomplete')
    if len(columns)!=len(totals) or len(columns)!=complete['daily_columns']:raise ValueError('predecessor columns incomplete')
    owners={};cursor=0
    for row,want in zip(ledger,wanted):
        if any(row.get(k)!=want[k] for k in ('coordinate_key','case','order_name','budget','status','owner_key','selected_rows')):
            raise ValueError('predecessor physical owner differs')
        if row['status']=='exact_set_alias':
            if row['owner_key'] not in owners or row['daily_columns']!=owners[row['owner_key']]['daily_columns']:
                raise ValueError('predecessor alias is not a previous direct owner')
            continue
        cols=dict(zip(VIEWS,(cursor,cursor+1)))
        if row['daily_columns']!=cols:raise ValueError('predecessor direct columns differ')
        point={}
        for view,col in cols.items():
            identity=dict(coordinate_key=row['coordinate_key'],view=view)
            if columns[col]!=identity or any(totals[col].get(k)!=v for k,v in identity.items()):
                raise ValueError('predecessor column and total owner differ')
            point[view]=totals[col]
        owners[row['coordinate_key']]=dict(daily_source=out.as_posix(),daily_columns=cols,point_totals=point)
        cursor+=2
    if cursor!=len(columns):raise ValueError('unused predecessor columns')
    return owners


def common_day_counts(case,loaded):
    s=CASES[case];steps=1440//s['step_minutes']
    ticks=np.arange(np.datetime64(s['start'],'us'),np.datetime64(s['stop'],'us'),
        np.timedelta64(s['step_minutes'],'m')).astype(np.int64)
    if (loaded.mask.dtype!=np.bool_ or loaded.mask.shape!=(s['rows'],s['N'])
            or loaded.timestamps.dtype!=np.int64 or not np.array_equal(loaded.timestamps,ticks)):
        raise ValueError('fixed native mask or calendar differs')
    return np.column_stack([loaded.mask[:,rows].reshape(s['days'],steps,-1).sum(axis=(1,2),dtype=np.int64)
        for rows in (np.arange(s['N']),loaded.binding.sentinel_rows)])


def run(case,*,shard,task,node,output,loaded,placement_complete,placement_orders,kernel,scoring,helper,
        truth_loader,owner_loader=None):
    if shard not in SHARDS:raise ValueError('only original first random block released')
    started=time.monotonic();s=CASES[case];output=Path(output)
    orders=base.bind_orders(case,placement_complete,placement_orders,loaded.binding)
    global_ledger=build_global_ledger(case,orders);ledger=group_ledger(global_ledger,shard)
    owner_loader=owner_loader or load_owner_metadata
    owners=owner_loader(case,'deterministic',global_ledger)
    common_counts=common_day_counts(case,loaded);count_totals=common_counts.sum(axis=0)
    owner_count=sum(row['status']=='computed' for row in ledger)
    output.mkdir(parents=True,exist_ok=False)
    arrays={name:np.empty((s['days'],2*owner_count),dtype=np.int64 if name=='valid_count' else np.float64)
        for name in ('model_sse','matched_reference_sse','valid_count')}
    columns=[];totals=[];cursor=0;truth=None;external=set()
    for row in ledger:
        if row['status']=='exact_set_alias':
            if row['owner_key'] not in owners:raise ValueError('alias owner is not already available')
            owner=owners[row['owner_key']]
            if owner['daily_source']!=row['daily_source']:raise ValueError('alias source differs from original direct owner')
            for view,count in zip(VIEWS,count_totals):
                if owner['point_totals'][view]['valid_count']!=int(count):raise ValueError('alias valid count differs')
            row['daily_columns']=dict(owner['daily_columns'])
            if row['owner_shard']!=shard:external.add(row['daily_source'])
            continue
        prediction,diagnostics=helper.predict_selected(loaded.binding,row['selected_rows'],loaded.model,loaded.mask,kernel)
        if truth is None:truth=truth_loader()
        daily,point=base.daily_statistics(case,truth,prediction,loaded.mask,loaded.binding.training_mean_original,
            row['selected_rows'],loaded.binding.sentinel_rows,loaded.timestamps,scoring)
        if not np.array_equal(daily['valid_count'],common_counts):raise ValueError('random placement changed raw-valid day counts')
        row['daily_columns']=dict(zip(VIEWS,(cursor,cursor+1)));row['numerical_diagnostics']=diagnostics
        # Publication uses the fixed remote path; synthetic tests may write elsewhere.
        owners[row['owner_key']]=dict(daily_source=row['daily_source'],daily_columns=row['daily_columns'],point_totals=point)
        for name in arrays:arrays[name][:,cursor:cursor+2]=daily[name]
        for view in VIEWS:
            identity=dict(coordinate_key=row['coordinate_key'],view=view)
            columns.append(identity);totals.append(dict(identity,**point[view]))
        cursor+=2
        print(json.dumps(dict(state='RANDOM_DAILY_COORDINATE_COMPLETE',case=case,
            order=row['order_name'],budget=row['budget'])),flush=True)
        del prediction,daily
    day_start=loaded.timestamps[::1440//s['step_minutes']]
    for name,array in list(arrays.items())+[('day_start_us',day_start)]:
        with (output/(name+'.npy')).open('xb') as stream:np.save(stream,array,allow_pickle=False)
    for filename,value in [('ledger.json',ledger),('columns.json',columns),('point_totals.json',totals)]:
        base._write_json(output/filename,value)
    counts={state:sum(row['status']==state for row in ledger) for state in ('computed','exact_set_alias')}
    start,stop=ALL_SHARDS[shard];peak=None
    if sys.platform.startswith('linux'):
        import resource
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report=dict(schema=NAME,state=STATE,case=case,shard=shard,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=output.as_posix(),placement_task=s['placement_task'],primary_task=s['primary_task'],fit_task=s['fit_task'],
        partition_task='t30932',random_range=[start,stop],order_names=['uniform_random_%02d'%i for i in range(start,stop)],
        budgets=s['budgets'],views=list(VIEWS),ledger_rows=len(ledger),status_counts=counts,daily_columns=cursor,
        calendar_days=s['days'],native_rows=s['rows'],native_step_minutes=s['step_minutes'],time_basis=s['time_basis'],unit=s['unit'],
        artifacts={name+'.npy':dict(shape=list(a.shape),dtype=str(a.dtype))
            for name,a in list(arrays.items())+[('day_start_us',day_start)]},
        json_outputs=['ledger.json','columns.json','point_totals.json'],external_owner_sources=sorted(external),
        common_day_view_raw_mask_counts=True,exact_set_alias_owners_resolved=True,
        primary_prediction_recomputed=False,raw_valid_truth_only=True,matched_information_reference=True,
        original_primary_unchanged=True,predictions_archived=False,retraining=False,random_redraw=False,future_read=False,
        random_scoring_performed=True,inference_or_count_selection=False,scientific_acceptance=False,
        worker_self_peak_rss_kib=peak,elapsed_seconds=time.monotonic()-started)
    base._write_json(output/'complete.json',report,small=True)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=CASES,required=True)
    parser.add_argument('--shard',choices=SHARDS,required=True);parser.add_argument('--write',action='store_true')
    args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',case=args.case,shard=args.shard)));return 0
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve() or sys.version.split()[0]!='3.10.14'
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('original Scheduleurm compute/runtime/BLAS1 context required')
    if base.read_json(SNAPSHOT/(NAME+'.json'),65536)!=definition():raise RuntimeError('fixed first random definition differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    import scipy
    if (np.__version__,scipy.__version__)!=('2.1.3','1.13.1'):raise RuntimeError('accepted runtime differs')
    load_math();service,helper=base.modules(production=True);core=service._modules()
    loaded=service.load_case(args.case);sources=source_inputs(args.case)
    records={key:base.read_json(sources[key]['path'],sources[key]['max_bytes']) for key in ('placement_complete','placement_orders')}
    report=run(args.case,shard=args.shard,task=task,node=node,output=specification(args.case,args.shard)['output'],loaded=loaded,
        kernel=core['lmmse'],scoring=core['matched'],helper=helper,
        truth_loader=lambda:service._array(loaded.sources,'truth',loaded.truth_artifacts),**records)
    print(json.dumps(report,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())
