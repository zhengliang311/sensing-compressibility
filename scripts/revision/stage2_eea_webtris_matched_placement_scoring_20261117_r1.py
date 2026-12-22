"""First deterministic placement losses on the two fixed validation cohorts."""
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

NAME = 'stage2_eea_webtris_matched_placement_scoring_20261117_r1'
STATE = 'EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
SERVICE_NAME = 'stage2_three_mature_retained_service_20261112_r1'
SERVICE_WORKER = ROOT/'code_snapshots'/SERVICE_NAME/(SERVICE_NAME+'.py')
HELPER_NAME = 'stage2_epa_matched_placement_scoring_20261115_r1'
PLACEMENT_SCORING_WORKER = ROOT/'code_snapshots'/HELPER_NAME/(HELPER_NAME+'.py')
PLACEMENT_NAME = 'stage2_eea_webtris_training_placement_ids_20261115_r1'
NUMERICAL_SNAPSHOT = ROOT/'code_snapshots/stage2_epa_88101_validation_service_20261109_r1'
MODULE_NAMES = dict(lmmse='stage2_train_only_sample_lmmse_validation',
    prefix='stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1',
    matched='stage2_epa_guideline_scoring_20261109_r1', metrics='stage2_retention_service_validation')
NODES = tuple('node%03d'%i for i in range(1,7))
PRIMARY = 'multilayer_informed_primary'
DETERMINISTIC = (PRIMARY,'physical_degree','spatial_coverage','physical_only_QR')
ALL_ORDERS = DETERMINISTIC+tuple('uniform_random_%02d'%i for i in range(99))
SHARDS = ('deterministic',)
VIEWS = ('all_network','fixed_sentinel')
MEMORY_BYTES = 4*1024**3
DAY_US = 86400*1000000
CASES = {
    'eea_l0': dict(N=146,K=103,candidate_count=131,sentinel_count=15,rows=8760,days=365,
        step_minutes=60,start='2022-01-01T00:00:00',stop='2023-01-01T00:00:00',time_basis='UTC',unit='ug/m3',
        budgets=[3,7,15,22,29,44,52,73,77,102,103,129],above_capacity_requests=4,
        placement_task='t30979',placement_node='node005',graph_task='t7273',
        fit_task='t30920',primary_task='t30944',primary_node='node002'),
    'webtris_l0': dict(N=743,K=123,candidate_count=668,sentinel_count=75,rows=2016,days=21,
        step_minutes=15,start='2024-02-12T00:00:00',stop='2024-03-04T00:00:00',
        time_basis='original_report_calendar_no_timezone_conversion',unit='vehicles_per_15_minute_reporting_interval',
        budgets=[15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520],above_capacity_requests=0,
        placement_task='t30980',placement_node='node006',graph_task='t8397',
        fit_task='t30921',primary_task='t30945',primary_node='node004')}


def specification(case):
    s=CASES[case]
    return dict(s,case=case,shard='deterministic',output=(OUTPUT/case/'deterministic').as_posix(),
        complete=(OUTPUT/case/'deterministic'/'complete.json').as_posix())


def definition():
    return dict(schema=NAME,cases=CASES,shards=list(SHARDS),order_names=list(DETERMINISTIC),views=list(VIEWS),
        root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),output=OUTPUT.as_posix(),
        service_worker=SERVICE_WORKER.as_posix(),placement_scoring_worker=PLACEMENT_SCORING_WORKER.as_posix(),
        numerical_snapshot=NUMERICAL_SNAPSHOT.as_posix(),numerical_modules=MODULE_NAMES,
        primary='aggregate_original_accepted_saved_predictions_only_then_close_to_original_pooled_totals',
        scoring='raw_valid_native_interval_losses; identical_retained_observations_for_model_and_training_mean',
        daily_grain='sum_native_interval_SSE_and_valid_counts_by_original_calendar_day_not_error_of_daily_means',
        alias_rule='same_case_and_budget_exact_sorted_selected_row_set_first_in_frozen_deterministic_order',
        numerical_block_rows=256,primary_closure_rtol=1e-12,primary_closure_atol=1e-8,
        execution=dict(cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,timeout_seconds=3600,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        output_policy='daily_arrays_ledger_columns_point_totals_server_only_complete_json_max32768B_last',
        primary_prediction_recomputed=False,old_primary_results_unchanged=True,random_scoring_released=False,
        retraining=False,future_read=False,inference_or_count_selection=False,scientific_acceptance=False)


def _module(name,path):
    spec=importlib.util.spec_from_file_location(name,str(path));module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module)
    return module


def modules(*,production=None):
    if production is None:production=Path(__file__).resolve()==Path(SNAPSHOT/(NAME+'.py')).resolve()
    if production:
        service=_module('accepted_three_mature_service',SERVICE_WORKER)
        helper=_module('accepted_epa_selected_rows_scoring',PLACEMENT_SCORING_WORKER)
        service.load_math()
    else:
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
        service=importlib.import_module('scripts.revision.'+SERVICE_NAME)
        helper=importlib.import_module('scripts.revision.'+HELPER_NAME)
    return service,helper


def expected_source_bindings():
    return dict({key:(NUMERICAL_SNAPSHOT/'scripts/revision'/(name+'.py')).as_posix()
        for key,name in MODULE_NAMES.items()},service_worker=SERVICE_WORKER.as_posix(),
        placement_scoring_worker=PLACEMENT_SCORING_WORKER.as_posix())


def load_math():
    service,helper=modules(production=True)
    paths=dict(service.load_math(),service_worker=str(Path(service.__file__).resolve()),
        placement_scoring_worker=str(Path(helper.__file__).resolve()))
    if paths!=expected_source_bindings():raise RuntimeError('accepted numerical source paths differ')
    return paths


def source_inputs(case):
    service,_=modules()
    sources=service.source_inputs(case);s=CASES[case]
    placement=ROOT/'data'/PLACEMENT_NAME/case;primary=ROOT/'data'/SERVICE_NAME/case
    sources.update(placement_complete=dict(path=(placement/'complete.json').as_posix(),max_bytes=32768),
        placement_orders=dict(path=(placement/'placement_orders.json').as_posix(),max_bytes=512*1024),
        primary_complete=dict(path=(primary/'complete.json').as_posix(),max_bytes=32768))
    for budget in s['budgets']:
        sources['primary_prediction_%04d'%budget]=dict(path=(primary/('k%04d'%budget)/'prediction_original.npy').as_posix(),
            max_bytes=s['rows']*s['N']*8+512,shape=[s['rows'],s['N']],dtype='float64')
        sources['primary_score_%04d'%budget]=dict(path=(primary/('k%04d'%budget)/'score.json').as_posix(),max_bytes=512*1024)
    for role,path in expected_source_bindings().items():
        sources['source_'+role]=dict(path=path,max_bytes=131072)
    return sources


def read_json(path,limit):
    with Path(path).open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise ValueError('bounded metadata absent or oversized')
    return json.loads(body)


def bind_orders(case,complete,record,binding):
    s=CASES[case];candidates=binding.complete_ranking[:s['candidate_count']];sentinels=binding.sentinel_rows
    expected=dict(schema=PLACEMENT_NAME,state='TRAINING_GEOGRAPHIC_PLACEMENT_IDS_CREATED_ONLY',case=case,
        scheduler_task_id=s['placement_task'],node=s['placement_node'],uid=1004,gid=1008,N=s['N'],K=s['K'],
        candidate_count=s['candidate_count'],sentinel_count=s['sentinel_count'],budgets=s['budgets'],
        graph_task=s['graph_task'],partition_task='t30932',order_count=103,random_replicates=99,
        primary_order_reused=True,five_arm_family_complete=True,validation_or_future_read=False,score_or_fit_read=False)
    if any(complete.get(k)!=v for k,v in expected.items()):raise ValueError('accepted placement metadata differs')
    if (record.get('schema')!=PLACEMENT_NAME or record.get('case')!=case or record.get('budgets')!=s['budgets']
            or record.get('physical_node_ids')!=binding.physical_ids.tolist()
            or record.get('candidate_rows')!=candidates.tolist() or record.get('fixed_sentinel_rows')!=sentinels.tolist()
            or record.get('primary_order_recomputed') is not False or record.get('validation_or_future_read') is not False
            or record.get('physical_only_QR')!=complete.get('physical_only_QR')
            or complete.get('physical_only_QR',{}).get('state')!='FIXED_K_PHYSICAL_ORDER_CREATED'
            or set(record.get('orders',{}))!=set(ALL_ORDERS)
            or record['orders'][PRIMARY]!=candidates.tolist()):
        raise ValueError('placement physical axis, fixed partition, primary or arm family differs')
    for name,rows in record['orders'].items():
        if len(rows)!=len(candidates) or any(type(x) is not int for x in rows) or sorted(rows)!=sorted(candidates.tolist()):
            raise ValueError('placement is not an exact candidate permutation: '+name)
    return record['orders']


def bind_primary(case,report):
    s=CASES[case]
    expected=dict(schema=SERVICE_NAME,state='THREE_MATURE_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION',
        case=case,scheduler_task_id=s['primary_task'],node=s['primary_node'],uid=1004,gid=1008,N=s['N'],
        fit_task=s['fit_task'],partition_task='t30932',expected_budgets=s['budgets'],validation_rows=s['rows'],
        unit=s['unit'],time_basis=s['time_basis'],validation_interval=[s['start'],s['stop']],
        candidate_capacity=s['candidate_count'],sentinel_count=s['sentinel_count'],
        raw_valid_truth_only=True,same_information_reference=True,training_or_ID_redraw=False,future_read=False)
    if any(report.get(k)!=v for k,v in expected.items()) or [r.get('budget') for r in report.get('results',[])]!=s['budgets']:
        raise ValueError('accepted original primary publication differs')
    return {row['budget']:row['views'] for row in report['results']}


def build_ledger(case,orders):
    ledger=[];owners={}
    for name in DETERMINISTIC:
        for budget in CASES[case]['budgets']:
            key='%s/%s/k%d'%(case,name,budget);selected=orders[name][:budget]
            set_key=(budget,tuple(sorted(selected)))
            if set_key in owners:status='exact_set_alias';owner=owners[set_key]
            else:
                status='primary_saved_prediction' if name==PRIMARY else 'computed';owner=key;owners[set_key]=key
            ledger.append(dict(coordinate_key=key,case=case,order_name=name,budget=budget,status=status,
                owner_key=owner,selected_rows=selected,daily_columns=None))
    return ledger


def bind_primary_score(case,budget,score,binding,original):
    if (score.get('case')!=case or score.get('budget')!=budget or score.get('unit')!=CASES[case]['unit']
            or score.get('selected_physical_ids')!=binding.physical_ids[binding.complete_ranking[:budget]].tolist()
            or score.get('fixed_sentinel_physical_ids')!=binding.physical_ids[binding.sentinel_rows].tolist()):
        raise ValueError('saved primary score case, budget or physical IDs differ')
    point={view:dict(model_sse=score['views'][view]['sum_squared_error'],
        matched_reference_sse=score['views'][view]['matched_reference_sum_squared_error'],
        valid_count=score['views'][view]['target_observation_count']) for view in VIEWS}
    compare_primary(point,original)


def daily_statistics(case,truth,prediction,mask,reference,selected,sentinels,timestamps,scoring):
    s=CASES[case];steps=1440//s['step_minutes'];days=s['days']
    ticks=np.arange(np.datetime64(s['start'],'us'),np.datetime64(s['stop'],'us'),
        np.timedelta64(s['step_minutes'],'m')).astype(np.int64)
    if (truth.shape!=prediction.shape or truth.shape!=mask.shape or truth.shape!=(s['rows'],s['N'])
            or truth.dtype!=np.float64 or prediction.dtype!=np.float64 or mask.dtype!=np.bool_
            or timestamps.dtype!=np.int64 or not np.array_equal(timestamps,ticks)
            or not np.array_equal(mask,np.isfinite(truth)) or not np.isfinite(prediction).all()):
        raise ValueError('native validation calendar, truth mask or prediction differs')
    model,ref=scoring.matched_information_arrays(truth,prediction,mask,reference,np.asarray(selected,dtype=np.int64))
    arrays={name:np.empty((days,2),dtype=np.int64 if name=='valid_count' else np.float64)
        for name in ('model_sse','matched_reference_sse','valid_count')};totals={}
    for col,(view,nodes) in enumerate(zip(VIEWS,(np.arange(s['N']),np.asarray(sentinels,dtype=np.int64)))):
        observed=mask[:,nodes];error=np.where(observed,model[:,nodes]-truth[:,nodes],0.)
        ref_error=np.where(observed,ref[:,nodes]-truth[:,nodes],0.)
        arrays['model_sse'][:,col]=np.sum(error.reshape(days,steps,-1)**2,axis=(1,2))
        arrays['matched_reference_sse'][:,col]=np.sum(ref_error.reshape(days,steps,-1)**2,axis=(1,2))
        arrays['valid_count'][:,col]=np.sum(observed.reshape(days,steps,-1),axis=(1,2),dtype=np.int64)
        point=scoring.hourly_matched_score(truth,model,ref,mask,nodes);count=point['target_observation_count']
        totals[view]=dict(model_sse=point['sum_squared_error'] if count else 0.,
            matched_reference_sse=point['matched_reference_sum_squared_error'] if count else 0.,valid_count=count)
        for name in arrays:
            if not np.isfinite(arrays[name][:,col]).all() or not np.isclose(arrays[name][:,col].sum(),totals[view][name],
                    rtol=1e-12 if name!='valid_count' else 0.,atol=1e-8 if name!='valid_count' else 0.):
                raise ValueError('daily sufficient statistics do not close to pooled raw-valid losses')
    return arrays,totals


def compare_primary(point,original):
    for view in VIEWS:
        new,old=point[view],original[view]
        if new['valid_count']!=old['target_observation_count'] or old['prediction_coverage_given_observed_truth']!=1.:
            raise ValueError('saved primary original raw-valid count differs')
        for key,old_key in (('model_sse','sum_squared_error'),('matched_reference_sse','matched_reference_sum_squared_error')):
            if not np.isfinite(old[old_key]) or not np.isclose(new[key],old[old_key],rtol=1e-12,atol=1e-8):
                raise ValueError('saved primary daily aggregation differs from accepted pooled totals')


def _write_json(path,value,*,small=False):
    body=(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if small and len(body)>32768:raise RuntimeError('compact publication exceeds original limit')
    with path.open('xb') as stream:stream.write(body)


def run(case,*,task,node,output,loaded,placement_complete,placement_orders,primary_complete,
        kernel,scoring,helper,truth_loader,primary_loader):
    started=time.monotonic();s=CASES[case]
    orders=bind_orders(case,placement_complete,placement_orders,loaded.binding)
    old=bind_primary(case,primary_complete);ledger=build_ledger(case,orders)
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    owner_count=sum(row['status']!='exact_set_alias' for row in ledger)
    arrays={name:np.empty((s['days'],2*owner_count),dtype=np.int64 if name=='valid_count' else np.float64)
        for name in ('model_sse','matched_reference_sse','valid_count')}
    columns=[];totals=[];owners={};cursor=0;truth=None;common_counts=None
    for row in ledger:
        if row['status']=='exact_set_alias':
            row['daily_columns']=dict(owners[row['owner_key']]);continue
        if row['status']=='primary_saved_prediction':prediction=primary_loader(row['budget']);diagnostics=None
        else:
            prediction,diagnostics=helper.predict_selected(loaded.binding,row['selected_rows'],loaded.model,loaded.mask,kernel)
        if truth is None:truth=truth_loader()
        daily,point=daily_statistics(case,truth,prediction,loaded.mask,loaded.binding.training_mean_original,
            row['selected_rows'],loaded.binding.sentinel_rows,loaded.timestamps,scoring)
        if common_counts is None:common_counts=daily['valid_count'].copy()
        elif not np.array_equal(common_counts,daily['valid_count']):
            raise ValueError('placement changed the common day/view raw-valid mask counts')
        if row['status']=='primary_saved_prediction':compare_primary(point,old[row['budget']])
        row['daily_columns']=dict(zip(VIEWS,(cursor,cursor+1)));owners[row['owner_key']]=row['daily_columns']
        if diagnostics is not None:row['numerical_diagnostics']=diagnostics
        for name in arrays:arrays[name][:,cursor:cursor+2]=daily[name]
        for view in VIEWS:
            columns.append(dict(coordinate_key=row['coordinate_key'],view=view))
            totals.append(dict(coordinate_key=row['coordinate_key'],view=view,**point[view]))
        cursor+=2
        print(json.dumps(dict(state='DETERMINISTIC_DAILY_COORDINATE_COMPLETE',case=case,
            order=row['order_name'],budget=row['budget'],status=row['status'])),flush=True)
        del prediction,daily
    day_start=int(np.datetime64(s['start'],'us').astype(np.int64))+np.arange(s['days'],dtype=np.int64)*DAY_US
    for name,array in list(arrays.items())+[('day_start_us',day_start)]:
        with (output/(name+'.npy')).open('xb') as stream:np.save(stream,array,allow_pickle=False)
    for filename,value in (('ledger.json',ledger),('columns.json',columns),('point_totals.json',totals)):
        _write_json(output/filename,value)
    status_counts={status:sum(row['status']==status for row in ledger)
        for status in ('primary_saved_prediction','computed','exact_set_alias')}
    if len({row['coordinate_key'] for row in ledger})!=len(ledger) or any(
            row['owner_key'] not in owners or row['daily_columns']!=owners[row['owner_key']] for row in ledger):
        raise ValueError('nominal coordinates or direct alias owner columns differ')
    peak_rss=None
    if sys.platform.startswith('linux'):
        import resource
        peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    report=dict(schema=NAME,state=STATE,case=case,shard='deterministic',scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=output.as_posix(),placement_task=s['placement_task'],primary_task=s['primary_task'],fit_task=s['fit_task'],
        partition_task='t30932',order_names=list(DETERMINISTIC),budgets=s['budgets'],ledger_rows=len(ledger),
        status_counts=status_counts,views=list(VIEWS),daily_columns=cursor,calendar_days=s['days'],
        native_rows=s['rows'],native_step_minutes=s['step_minutes'],time_basis=s['time_basis'],unit=s['unit'],
        artifacts={name+'.npy':dict(shape=list(array.shape),dtype=str(array.dtype))
            for name,array in list(arrays.items())+[('day_start_us',day_start)]},
        json_outputs=['ledger.json','columns.json','point_totals.json'],primary_original_totals_checked=True,
        common_day_view_raw_mask_counts=True,exact_set_alias_owners_resolved=True,worker_self_peak_rss_kib=peak_rss,
        primary_prediction_recomputed=False,raw_valid_truth_only=True,matched_information_reference=True,
        original_primary_unchanged=True,predictions_archived=False,retraining=False,future_read=False,
        random_scoring_performed=False,inference_or_count_selection=False,scientific_acceptance=False,
        elapsed_seconds=time.monotonic()-started)
    _write_json(output/'complete.json',report,small=True)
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
    if read_json(SNAPSHOT/(NAME+'.json'),65536)!=definition():raise RuntimeError('fixed first deterministic definition differs')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    import scipy
    if (np.__version__,scipy.__version__)!=('2.1.3','1.13.1'):raise RuntimeError('accepted numerical runtime differs')
    load_math();service,helper=modules(production=True);core=service._modules()
    loaded=service.load_case(args.case);sources=source_inputs(args.case)
    records={key:read_json(sources[key]['path'],sources[key]['max_bytes'])
        for key in ('placement_complete','placement_orders','primary_complete')}
    original_primary=bind_primary(args.case,records['primary_complete'])
    def primary_loader(budget):
        score_item=sources['primary_score_%04d'%budget]
        score=read_json(score_item['path'],score_item['max_bytes'])
        bind_primary_score(args.case,budget,score,loaded.binding,original_primary[budget])
        item=sources['primary_prediction_%04d'%budget];path=Path(item['path'])
        if not 0<path.stat().st_size<=item['max_bytes']:raise ValueError('original saved prediction size differs')
        value=np.load(path,mmap_mode='r',allow_pickle=False)
        if list(value.shape)!=item['shape'] or value.dtype!=np.float64:raise ValueError('saved primary prediction shape/dtype differs')
        return value
    report=run(args.case,task=task,node=node,output=specification(args.case)['output'],loaded=loaded,
        kernel=core['lmmse'],scoring=core['matched'],helper=helper,primary_loader=primary_loader,
        truth_loader=lambda:service._array(loaded.sources,'truth',loaded.truth_artifacts),**records)
    print(json.dumps(report,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())
