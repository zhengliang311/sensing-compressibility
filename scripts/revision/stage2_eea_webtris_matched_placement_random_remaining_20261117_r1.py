"""Remaining original random blocks, released only with accepted direct-owner facts."""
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

NAME='stage2_eea_webtris_matched_placement_random_remaining_20261117_r1'
STATE='EEA_WEBTRIS_RANDOM_REMAINING_BLOCK_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT,OUTPUT=ROOT/'code_snapshots'/NAME,ROOT/'data'/NAME
FIRST_NAME='stage2_eea_webtris_matched_placement_random_20261117_r1'
FIRST_WORKER=ROOT/'code_snapshots'/FIRST_NAME/(FIRST_NAME+'.py')


def _first_module():
    if Path(__file__).resolve()==Path(SNAPSHOT/(NAME+'.py')).resolve():
        spec=importlib.util.spec_from_file_location('accepted_eea_webtris_random_first',FIRST_WORKER)
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        return module
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    return importlib.import_module('scripts.revision.'+FIRST_NAME)


first=_first_module();base=first.base
CASES,NODES,PYTHON,VIEWS=first.CASES,first.NODES,first.PYTHON,first.VIEWS
MEMORY_BYTES=first.MEMORY_BYTES
ALL_SHARDS=first.ALL_SHARDS
SHARDS=tuple(ALL_SHARDS)[1:]
OWNER_ORDER=('deterministic',*ALL_SHARDS)
METADATA_BOUNDS={'complete.json':32768,'ledger.json':512*1024,'columns.json':65536,'point_totals.json':131072}


def output_for(case,shard):
    if shard in ('deterministic','random00_10'):return first.output_for(case,shard)
    if shard not in SHARDS:raise ValueError('unknown original block')
    return OUTPUT/case/shard


def specification(case,shard):
    if shard not in SHARDS:raise ValueError('remaining original block required')
    start,stop=ALL_SHARDS[shard]
    return dict(CASES[case],case=case,shard=shard,random_start=start,random_stop=stop,
        output=output_for(case,shard).as_posix(),complete=(output_for(case,shard)/'complete.json').as_posix())


def expected_source_bindings():
    return dict(first.expected_source_bindings(),first_worker=FIRST_WORKER.as_posix())


def load_math():
    paths=dict(first.load_math(),first_worker=str(Path(first.__file__).resolve()))
    if paths!=expected_source_bindings():raise RuntimeError('accepted numerical source paths differ')
    return paths


def definition():
    return dict(schema=NAME,cases=CASES,shards=list(SHARDS),original_random_orders=99,
        original_ranges={k:list(v) for k,v in ALL_SHARDS.items()},
        root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),output=OUTPUT.as_posix(),
        first_worker=FIRST_WORKER.as_posix(),source_bindings=expected_source_bindings(),views=list(VIEWS),
        scoring='unchanged_frozen_native_daily_SSE_counts_and_same_information_reference',
        owner_order='four_original_deterministic_orders_then_uniform_random_00_through_98',
        prerequisite='controller_requires_actual_first_and_referenced_direct_owner_acceptance_before_submission',
        owner_receipt_fields=['case','shard','task_id','node','output','schema','state','daily_columns','ledger_rows'],
        alias_rule='same_case_budget_sorted_physical_rows_first_direct_owner_no_chains_or_future_owners',
        alias_storage='owner_daily_source_and_columns_no_duplicate_arrays_keep_each_original_random_ID',
        random_reference='equal_mean_of_all_99_original_placement_losses_including_alias_multiplicity',
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,timeout_seconds=3600,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        output_policy='new_daily_arrays_and_metadata_server_only_complete_max32768B_last',
        primary_prediction_recomputed=False,retraining=False,random_redraw=False,future_read=False,
        inference_or_count_selection=False,scientific_acceptance=False)


def build_global_ledger(case,orders):
    return [dict(row,daily_source=output_for(case,row['owner_shard']).as_posix())
        for row in first.build_global_ledger(case,orders)]


def dependency_plan(case,orders):
    """Small plan from existing order metadata only; no loss or validation read."""
    ledger=build_global_ledger(case,orders);groups=[]
    for shard in SHARDS:
        rows=first.group_ledger(ledger,shard);external={};local=0;computed=0
        for row in rows:
            if row['status']=='computed':computed+=1
            elif row['owner_shard']==shard:local+=1
            else:external.setdefault(row['owner_shard'],set()).add(row['owner_key'])
        groups.append(dict(shard=shard,random_range=list(ALL_SHARDS[shard]),ledger_rows=len(rows),
            new_owner_coordinates=computed,local_alias_coordinates=local,
            external_alias_coordinates=len(rows)-computed-local,
            external_owner_keys={k:sorted(external[k]) for k in OWNER_ORDER if k in external}))
    return dict(case=case,original_random_orders=99,first_range=[0,11],remaining_ranges=groups,
        method='original_sorted_selected_sets_only',validation_or_future_read=False)


def receipt_map(case,shard,receipts):
    """Check original publication facts; scientific acceptance is the controller's gate."""
    if shard not in SHARDS or not isinstance(receipts,list):raise ValueError('fixed block and owner facts required')
    result={}
    for row in receipts:
        owner=row.get('shard')
        if owner not in OWNER_ORDER or OWNER_ORDER.index(owner)>=OWNER_ORDER.index(shard) or owner in result:
            raise ValueError('owner must be unique and from a strictly earlier original block')
        schema,state=(base.NAME,base.STATE) if owner=='deterministic' else (
            (first.NAME,first.STATE) if owner=='random00_10' else (NAME,STATE))
        count=(4 if owner=='deterministic' else 11)*len(CASES[case]['budgets'])
        if (row.get('case')!=case or row.get('output')!=output_for(case,owner).as_posix()
                or row.get('schema')!=schema or row.get('state')!=state or row.get('node') not in NODES
                or not re.fullmatch(r't\d+',str(row.get('task_id',''))) or row.get('ledger_rows')!=count
                or type(row.get('daily_columns')) is not int or not 0<=row['daily_columns']<=2*count
                or row['daily_columns']%2):raise ValueError('original accepted owner publication facts differ')
        result[owner]=row
    return result


def source_inputs(case,shard,receipts):
    sources={k:v for k,v in first.source_inputs(case).items() if not k.startswith('deterministic_')}
    for owner,row in receipt_map(case,shard,receipts).items():
        for filename,bound in METADATA_BOUNDS.items():
            role='owner_'+owner+'_'+filename[:-5]
            sources[role]=dict(path=(output_for(case,owner)/filename).as_posix(),max_bytes=bound)
    for role,path in expected_source_bindings().items():sources['source_'+role]=dict(path=path,max_bytes=131072)
    return sources


def load_owner_metadata(case,shard,global_ledger,receipts,*,reader=None):
    """Read only actually referenced predecessor metadata; no old daily arrays."""
    reader=reader or base.read_json;facts=receipt_map(case,shard,receipts)
    requested={}
    for row in first.group_ledger(global_ledger,shard):
        if row['owner_shard']!=shard:requested.setdefault(row['owner_shard'],set()).add(row['owner_key'])
    if set(facts)!=set(requested):raise ValueError('owner facts do not exactly cover actual external dependencies')
    expected={row['coordinate_key']:row for row in global_ledger};owners={}
    for owner_shard,keys in requested.items():
        fact=facts[owner_shard];out=output_for(case,owner_shard)
        complete=reader(out/'complete.json',32768)
        expected_complete=dict(fact,scheduler_task_id=fact['task_id']);expected_complete.pop('task_id')
        expected_complete.update(uid=1004,gid=1008,budgets=CASES[case]['budgets'],views=list(VIEWS),
            calendar_days=CASES[case]['days'],native_rows=CASES[case]['rows'],
            future_read=False,primary_prediction_recomputed=False)
        if any(complete.get(k)!=v for k,v in expected_complete.items()):raise ValueError('actual owner completion differs from accepted facts')
        ledger=reader(out/'ledger.json',METADATA_BOUNDS['ledger.json'])
        columns=reader(out/'columns.json',METADATA_BOUNDS['columns.json'])
        totals=reader(out/'point_totals.json',METADATA_BOUNDS['point_totals.json'])
        if len(ledger)!=fact['ledger_rows'] or len(columns)!=fact['daily_columns'] or len(totals)!=len(columns):
            raise ValueError('actual owner publication dimensions differ')
        selected={}
        for row in ledger:
            key=row.get('coordinate_key')
            if key in keys:
                if key in selected:raise ValueError('duplicate direct owner key')
                selected[key]=row
        if set(selected)!=keys:raise ValueError('referenced direct owner missing')
        for key,row in selected.items():
            want=expected[key]
            if (want['owner_key']!=key or want['owner_shard']!=owner_shard
                    or any(row.get(k)!=want[k] for k in ('case','order_name','budget','status','owner_key','selected_rows'))
                    or row['status']=='exact_set_alias'):raise ValueError('reference is not the original direct physical owner')
            if owner_shard!='deterministic' and (row.get('owner_shard')!=owner_shard or row.get('daily_source')!=out.as_posix()):
                raise ValueError('random direct owner source differs')
            inds=row.get('daily_columns',{});point={}
            if set(inds)!=set(VIEWS):raise ValueError('direct owner view columns differ')
            for view,col in inds.items():
                identity=dict(coordinate_key=key,view=view)
                if type(col) is not int or not 0<=col<len(columns) or columns[col]!=identity or any(
                        totals[col].get(k)!=v for k,v in identity.items()):raise ValueError('direct owner column or total key differs')
                point[view]=totals[col]
            owners[key]=dict(daily_source=out.as_posix(),daily_columns=dict(inds),point_totals=point)
    return owners


def run(case,*,shard,task,node,output,loaded,placement_complete,placement_orders,owner_receipts,
        kernel,scoring,helper,truth_loader,owner_reader=None):
    if shard not in SHARDS:raise ValueError('remaining original block required')
    started=time.monotonic();s=CASES[case];output=Path(output)
    orders=base.bind_orders(case,placement_complete,placement_orders,loaded.binding)
    global_ledger=build_global_ledger(case,orders);ledger=first.group_ledger(global_ledger,shard)
    owners=load_owner_metadata(case,shard,global_ledger,owner_receipts,reader=owner_reader)
    common_counts=first.common_day_counts(case,loaded);count_totals=common_counts.sum(axis=0)
    owner_count=sum(row['status']=='computed' for row in ledger)
    output.mkdir(parents=True,exist_ok=False)
    arrays={name:np.empty((s['days'],2*owner_count),dtype=np.int64 if name=='valid_count' else np.float64)
        for name in ('model_sse','matched_reference_sse','valid_count')}
    columns=[];totals=[];cursor=0;truth=None;external=set()
    for row in ledger:
        if row['status']=='exact_set_alias':
            if row['owner_key'] not in owners:raise ValueError('direct owner is not already available')
            owner=owners[row['owner_key']]
            if owner['daily_source']!=row['daily_source']:raise ValueError('direct owner source differs')
            for view,count in zip(VIEWS,count_totals):
                if owner['point_totals'][view]['valid_count']!=int(count):raise ValueError('alias raw-valid count differs')
            row['daily_columns']=dict(owner['daily_columns'])
            if row['owner_shard']!=shard:external.add(row['daily_source'])
            continue
        prediction,diagnostics=helper.predict_selected(loaded.binding,row['selected_rows'],loaded.model,loaded.mask,kernel)
        if truth is None:truth=truth_loader()
        daily,point=base.daily_statistics(case,truth,prediction,loaded.mask,loaded.binding.training_mean_original,
            row['selected_rows'],loaded.binding.sentinel_rows,loaded.timestamps,scoring)
        if not np.array_equal(daily['valid_count'],common_counts):raise ValueError('random block changed raw-valid day counts')
        row['daily_columns']=dict(zip(VIEWS,(cursor,cursor+1)));row['numerical_diagnostics']=diagnostics
        owners[row['owner_key']]=dict(daily_source=row['daily_source'],daily_columns=row['daily_columns'],point_totals=point)
        for name in arrays:arrays[name][:,cursor:cursor+2]=daily[name]
        for view in VIEWS:
            identity=dict(coordinate_key=row['coordinate_key'],view=view)
            columns.append(identity);totals.append(dict(identity,**point[view]))
        cursor+=2
        print(json.dumps(dict(state='RANDOM_REMAINING_COORDINATE_COMPLETE',case=case,
            order=row['order_name'],budget=row['budget'])),flush=True)
        del prediction,daily
    day_start=loaded.timestamps[::1440//s['step_minutes']]
    for name,array in list(arrays.items())+[('day_start_us',day_start)]:
        with (output/(name+'.npy')).open('xb') as stream:np.save(stream,array,allow_pickle=False)
    for filename,value in [('ledger.json',ledger),('columns.json',columns),('point_totals.json',totals)]:base._write_json(output/filename,value)
    counts={status:sum(row['status']==status for row in ledger) for status in ('computed','exact_set_alias')}
    start,stop=ALL_SHARDS[shard];peak=None
    if sys.platform.startswith('linux'):
        import resource
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report=dict(schema=NAME,state=STATE,case=case,shard=shard,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=output.as_posix(),placement_task=s['placement_task'],primary_task=s['primary_task'],fit_task=s['fit_task'],
        partition_task='t30932',random_range=[start,stop],order_names=['uniform_random_%02d'%i for i in range(start,stop)],
        budgets=s['budgets'],views=list(VIEWS),ledger_rows=len(ledger),status_counts=counts,daily_columns=cursor,
        calendar_days=s['days'],native_rows=s['rows'],native_step_minutes=s['step_minutes'],time_basis=s['time_basis'],unit=s['unit'],
        artifacts={name+'.npy':dict(shape=list(a.shape),dtype=str(a.dtype)) for name,a in list(arrays.items())+[('day_start_us',day_start)]},
        json_outputs=['ledger.json','columns.json','point_totals.json'],external_owner_sources=sorted(external),
        owner_publication_facts=owner_receipts,common_day_view_raw_mask_counts=True,exact_set_alias_owners_resolved=True,
        primary_prediction_recomputed=False,raw_valid_truth_only=True,matched_information_reference=True,
        original_primary_unchanged=True,predictions_archived=False,retraining=False,random_redraw=False,future_read=False,
        random_scoring_performed=True,inference_or_count_selection=False,scientific_acceptance=False,
        worker_self_peak_rss_kib=peak,elapsed_seconds=time.monotonic()-started)
    base._write_json(output/'complete.json',report,small=True)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=CASES,required=True)
    parser.add_argument('--shard',choices=SHARDS,required=True);parser.add_argument('--owner-receipts-json',required=True)
    parser.add_argument('--write',action='store_true');args=parser.parse_args(argv)
    facts=json.loads(args.owner_receipts_json);receipt_map(args.case,args.shard,facts)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',case=args.case,shard=args.shard)));return 0
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve() or sys.version.split()[0]!='3.10.14'
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('original Scheduleurm compute/runtime/BLAS1 context required')
    if base.read_json(SNAPSHOT/(NAME+'.json'),65536)!=definition():raise RuntimeError('fixed remaining definition differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    import scipy
    if (np.__version__,scipy.__version__)!=('2.1.3','1.13.1'):raise RuntimeError('accepted runtime differs')
    load_math();service,helper=base.modules(production=True);core=service._modules()
    loaded=service.load_case(args.case);sources=source_inputs(args.case,args.shard,facts)
    records={key:base.read_json(sources[key]['path'],sources[key]['max_bytes']) for key in ('placement_complete','placement_orders')}
    report=run(args.case,shard=args.shard,task=task,node=node,output=specification(args.case,args.shard)['output'],loaded=loaded,
        owner_receipts=facts,kernel=core['lmmse'],scoring=core['matched'],helper=helper,
        truth_loader=lambda:service._array(loaded.sources,'truth',loaded.truth_artifacts),**records)
    print(json.dumps(report,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())
