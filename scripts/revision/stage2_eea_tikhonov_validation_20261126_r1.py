"""Frozen EEA Tikhonov validation, one budget; reuse saved sample-LMMSE losses."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
from types import SimpleNamespace

import numpy as np

NAME = 'stage2_eea_tikhonov_validation_20261126_r1'
STATE = 'EEA_FIXED_LAMBDA_VALIDATION_DAILY_SCORES_PUBLISHED_NOT_INFERENCE'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
CASE, N, DAYS, ROWS = 'eea_l0', 146, 365, 8760
BUDGETS = (3,7,15,22,29,44,52,73,77,102,103,129)
CALIBRATION_TASKS = ('t38208','t38234','t38235','t38236','t38237','t38403','t38393','t38404','t38405','t38406','t38407','t38408')
VIEWS, COUNTS = ('all_network','fixed_sentinel'), (1259446,129892)
NODES = tuple(f'node{i:03d}' for i in range(1,7))
MEMORY_BYTES = 4*1024**3
SERVICE_NAME = 'stage2_three_mature_retained_service_20261112_r1'
DAILY_NAME = 'stage2_eea_webtris_matched_placement_scoring_20261117_r1'
CALIBRATION_NAME = 'stage2_eea_train_only_tikhonov_calibration_20261125_r1'
SERVICE = ROOT/'code_snapshots'/SERVICE_NAME/(SERVICE_NAME+'.py')
DAILY = ROOT/'code_snapshots'/DAILY_NAME/(DAILY_NAME+'.py')
CALIBRATION = ROOT/'code_snapshots'/CALIBRATION_NAME/(CALIBRATION_NAME+'.py')
CORE = ROOT/'code_snapshots/stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1/stage2_train_only_graph_signal_validation.py'
SAMPLE = ROOT/'data'/DAILY_NAME/CASE/'deterministic'
GRAPH = ROOT/'data/stage1b_eea_air_graph_20261017_r1__full_training'
PRIMARY = 'multilayer_informed_primary'


def binding_definition():
    return dict(schema=NAME,case=CASE,N=N,K_op=103,candidate_capacity=131,fixed_sentinel_count=15,
        budgets=list(BUDGETS),budget_parameters=[dict(budget=b,lambda_value=0.0001,calibration_task=t)
            for b,t in zip(BUDGETS,CALIBRATION_TASKS)],
        calibration_role='fixed_full_training_graph_parameter_calibration_not_independent_cross_validation',
        training_window_utc=['2018-01-01T00:00:00Z','2022-01-01T00:00:00Z'],
        validation_window_utc=['2022-01-01T00:00:00','2023-01-01T00:00:00'],
        rows=ROWS,calendar_days=DAYS,time_basis='UTC',unit='ug/m3',views=list(VIEWS),expected_valid_counts=list(COUNTS),
        selected_placement='original_constrained_training_prefix',graph_task='t7273',partition_task='t30932',
        validation_input_task='t28704',sample_daily_task='t30981',sample_service_task='t30944',sample_fit_task='t30920',
        sample_source=SAMPLE.as_posix(),sample_reuse='original_primary_daily_SSE_counts_and_matched_reference_only',
        scoring='original_raw_valid_truth; same_observed_retained_values_inserted_into_both_models_and_training_mean',
        contrast='sample_LMMSE_minus_Tikhonov_hourly_MSE_in_(ug/m3)^2',
        execution=dict(natural_shards=12,pilot_budget=3,cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=3600,blas_threads=1,max_auto_retry=0,result_sync=False),
        original_availability_pattern_limit=4096,original_solve_backward_error_limit=1e-9,
        output_policy='new_Tikhonov_daily_arrays_and_small_complete_only; sample_daily_arrays_referenced_not_recomputed',
        parameter_selection=False,graph_or_ranking_refit=False,sample_prediction_recomputed=False,
        inference_performed=False,future_read=False,deployment_selection=False)


def specification(budget):
    if budget not in BUDGETS:raise ValueError('one original EEA budget required')
    return dict(case=CASE,budget=budget,lambda_value=0.0001,calibration_task=CALIBRATION_TASKS[BUDGETS.index(budget)],
        output=(OUTPUT/('k%04d'%budget)).as_posix())


def import_source(name,path):
    spec=importlib.util.spec_from_file_location(name,str(path));m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m;spec.loader.exec_module(m);return m


def modules(*,production=None):
    if production is None:production=Path(__file__).resolve()==Path(SNAPSHOT/(NAME+'.py')).resolve()
    paths=dict(service=SERVICE,daily=DAILY,calibration=CALIBRATION,core=CORE)
    if not production:
        local=Path(__file__).resolve().parent
        paths={k:local/Path(str(p)).name for k,p in paths.items()}
    return {k:import_source('eea_validation_'+k,p) for k,p in paths.items()}


def source_bindings_expected():
    numerical=ROOT/'code_snapshots/stage2_epa_88101_validation_service_20261109_r1/scripts/revision'
    return dict(service=SERVICE.as_posix(),daily=DAILY.as_posix(),calibration=CALIBRATION.as_posix(),core=CORE.as_posix(),
        **{k:(numerical/(n+'.py')).as_posix() for k,n in dict(lmmse='stage2_train_only_sample_lmmse_validation',
            prefix='stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1',matched='stage2_epa_guideline_scoring_20261109_r1',
            metrics='stage2_retention_service_validation').items()})


def load_math():
    m=modules(production=True);paths={k:str(Path(v.__file__).resolve()) for k,v in m.items()}
    paths.update(m['service'].load_math())
    if paths!=source_bindings_expected():raise RuntimeError('original numerical source closure differs')
    if m['daily'].CASES[CASE]['budgets']!=list(BUDGETS) or m['core'].MAX_UNIQUE_AVAILABILITY_PATTERNS!=4096:
        raise RuntimeError('original EEA scoring or availability interface differs')
    return paths


def source_inputs(budget):
    s=specification(budget);m=modules();paths=m['service'].source_inputs(CASE)
    paths.update(graph_complete=dict(path=(GRAPH/'complete.json').as_posix(),max_bytes=65536),
        graph_ids=dict(path=(GRAPH/'node_ids.npy').as_posix(),max_bytes=N*28+512),
        graph_operator=dict(path=(GRAPH/'normalized_node_operator.npz').as_posix(),max_bytes=8*1024**2),
        calibration_complete=dict(path=(ROOT/'data'/CALIBRATION_NAME/('k%04d'%budget)/'complete.json').as_posix(),max_bytes=32768))
    for name,bound in (('complete.json',32768),('ledger.json',512*1024),('columns.json',65536),('point_totals.json',131072),
                       ('day_start_us.npy',DAYS*8+512),('model_sse.npy',DAYS*96*8+512),
                       ('matched_reference_sse.npy',DAYS*96*8+512),('valid_count.npy',DAYS*96*8+512)):
        paths['sample_'+name]=dict(path=(SAMPLE/name).as_posix(),max_bytes=bound)
    for role,path in source_bindings_expected().items():paths['source_'+role]=dict(path=path,max_bytes=262144)
    return paths


def bounded(inputs,role):
    r=inputs[role];p=Path(r['path'])
    if not 0<p.stat().st_size<=r['max_bytes']:raise ValueError('input absent or oversized: '+role)
    return p


def bind_parameter(report,budget,calibration):
    s=specification(budget)
    expected=dict(schema=CALIBRATION_NAME,state='EEA_TRAIN_ONLY_LAMBDA_PUBLISHED_NOT_SERVICE_ACCEPTANCE',case=CASE,
        budget=budget,scheduler_task_id=s['calibration_task'],selected_lambda=s['lambda_value'],
        definition=calibration.binding_definition(),lambda_coordinates=7,training_block_coordinates=28,
        validation_or_future_read=False,graph_preprocessing_or_ranking_refit=False,count_or_deployment_selected=False)
    if any(report.get(k)!=v for k,v in expected.items()):raise ValueError('accepted own-budget training lambda identity differs')
    return s['lambda_value']


def read_context(budget,loaded,m,inputs):
    import scipy.sparse as sp
    report=json.loads(bounded(inputs,'calibration_complete').read_text(encoding='utf-8'))
    lam=bind_parameter(report,budget,m['calibration'])
    graph=json.loads(bounded(inputs,'graph_complete').read_text(encoding='utf-8'));m['calibration'].bind_graph(graph)
    ids=np.load(bounded(inputs,'graph_ids'),mmap_mode='r',allow_pickle=False)
    if not np.array_equal(ids,loaded.binding.physical_ids):raise ValueError('original graph and service physical axes differ')
    lap=sp.load_npz(bounded(inputs,'graph_operator'))
    if (not sp.isspmatrix_csr(lap) or lap.shape!=(N,N) or lap.dtype!=np.float64 or not np.isfinite(lap.data).all()
            or graph['artifacts'].get('normalized_node_operator.npz')!=dict(format='scipy_csr_npz',shape=[N,N],dtype='float64',nnz=lap.nnz)):
        raise ValueError('original EEA operator differs')
    b=loaded.binding
    return SimpleNamespace(node_ids=b.physical_ids,complete_ranking=b.complete_ranking,laplacian=lap,
        training_scale_transformed=b.training_scale_transformed,training_center_transformed=b.training_center_transformed,
        inverse_transform='identity'),lam


def bind_sample(budget,selected,report,ledger,columns,points,arrays):
    expected=dict(schema=DAILY_NAME,state='EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
        case=CASE,shard='deterministic',scheduler_task_id='t30981',node='node003',uid=1004,gid=1008,
        output=SAMPLE.as_posix(),budgets=list(BUDGETS),views=list(VIEWS),calendar_days=DAYS,daily_columns=96,
        primary_task='t30944',fit_task='t30920',partition_task='t30932',primary_prediction_recomputed=False,future_read=False)
    if any(report.get(k)!=v for k,v in expected.items()):raise ValueError('accepted sample daily publication differs')
    key=f'{CASE}/{PRIMARY}/k{budget}';rows=[r for r in ledger if r.get('coordinate_key')==key]
    if len(rows)!=1:raise ValueError('saved sample own-budget coordinate missing or duplicated')
    row=rows[0]
    if (row.get('case'),row.get('budget'),row.get('order_name'),row.get('owner_key'),row.get('status'),row.get('selected_rows'))!=(
            CASE,budget,PRIMARY,key,'primary_saved_prediction',list(selected)):
        raise ValueError('saved sample does not use the same fixed physical placement')
    expected_days=np.arange(np.datetime64('2022-01-01'),np.datetime64('2023-01-01')).astype('datetime64[us]').astype(np.int64)
    if arrays['day_start_us'].dtype!=np.int64 or not np.array_equal(arrays['day_start_us'],expected_days):raise ValueError('saved sample calendar differs')
    indices=[row['daily_columns'][v] for v in VIEWS]
    if len(set(indices))!=2:raise ValueError('saved sample views share an invalid column')
    output={}
    for name,dtype in (('model_sse',np.float64),('matched_reference_sse',np.float64),('valid_count',np.int64)):
        a=arrays[name]
        if a.shape!=(DAYS,96) or a.dtype!=dtype:raise ValueError('saved sample array shape/dtype differs')
        value=a[:,indices].copy()
        if not np.isfinite(value).all() or np.any(value<0):raise ValueError('saved sample own-budget daily values invalid')
        output[name]=value
    for j,(view,c) in enumerate(zip(VIEWS,indices)):
        ident=dict(coordinate_key=key,view=view)
        if columns[c]!=ident or any(points[c].get(k)!=v for k,v in ident.items()):raise ValueError('saved sample view ownership differs')
        if output['valid_count'][:,j].sum()!=COUNTS[j] or points[c]['valid_count']!=COUNTS[j]:raise ValueError('saved raw-valid count differs')
        for name in ('model_sse','matched_reference_sse'):
            if (not np.isclose(output[name][:,j].sum(),points[c][name],rtol=1e-12,atol=1e-8)
                    or np.any((output['valid_count'][:,j]==0)&(output[name][:,j]!=0))):raise ValueError('saved sample point/daily sum differs')
    return output,indices


def read_sample(budget,selected,inputs):
    js=[json.loads(bounded(inputs,'sample_'+n+'.json').read_text(encoding='utf-8')) for n in ('complete','ledger','columns','point_totals')]
    arrays={n:np.load(bounded(inputs,'sample_'+n+'.npy'),mmap_mode='r',allow_pickle=False)
        for n in ('day_start_us','model_sse','matched_reference_sse','valid_count')}
    return bind_sample(budget,selected,*js,arrays)


def evaluate(budget,loaded,context,lam,core,daily,scoring,truth_loader,saved):
    b=loaded.binding;selected=b.complete_ranking[:budget]
    z=np.asarray(loaded.model[:,selected]);mask=np.asarray(loaded.mask[:,selected])
    centered,diagnostic=core._tikhonov_z(context,z,mask,lam=lam)
    prediction=core._inverse_to_original(context,centered)
    truth=truth_loader()
    arrays,points=daily.daily_statistics(CASE,truth,prediction,loaded.mask,b.training_mean_original,
        selected,b.sentinel_rows,loaded.timestamps,scoring)
    if not np.array_equal(arrays['valid_count'],saved['valid_count']):raise ValueError('paired methods daily raw-valid counts differ')
    if not np.allclose(arrays['matched_reference_sse'],saved['matched_reference_sse'],rtol=1e-12,atol=1e-8):
        raise ValueError('same-placement matched-information reference differs')
    results={}
    for j,view in enumerate(VIEWS):
        count=int(arrays['valid_count'][:,j].sum());tik=float(arrays['model_sse'][:,j].sum());sample=float(saved['model_sse'][:,j].sum())
        if count!=COUNTS[j]:raise ValueError('new Tikhonov original truth count differs')
        results[view]=dict(valid_count=count,tikhonov_sse=tik,sample_lmmse_sse=sample,
            matched_reference_sse=float(arrays['matched_reference_sse'][:,j].sum()),
            tikhonov_mse=tik/count,sample_lmmse_mse=sample/count,mse_sample_minus_tikhonov=(sample-tik)/count)
    return arrays,results,diagnostic


def write_json(path,value):
    body=(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>32768:raise ValueError('small publication exceeds32768 bytes')
    with path.open('xb') as f:f.write(body)


def run(budget,task,node):
    started=time.monotonic();m=modules(production=True);m['service'].load_math()
    inputs=source_inputs(budget);loaded=m['service'].load_case(CASE)
    context,lam=read_context(budget,loaded,m,inputs);selected=loaded.binding.complete_ranking[:budget]
    saved,indices=read_sample(budget,selected,inputs)
    arrays,views,diagnostic=evaluate(budget,loaded,context,lam,m['core'],m['daily'],m['service']._modules()['matched'],
        lambda:m['service']._array(loaded.sources,'truth',loaded.truth_artifacts),saved)
    out=Path(specification(budget)['output']);out.mkdir(parents=True,exist_ok=False)
    arrays['day_start_us']=loaded.timestamps[::24].copy()
    for name,array in arrays.items():
        with (out/(name+'.npy')).open('xb') as f:np.save(f,array,allow_pickle=False)
    import resource
    report=dict(schema=NAME,state=STATE,case=CASE,budget=budget,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=out.as_posix(),calibration_task=specification(budget)['calibration_task'],selected_lambda=lam,
        sample_daily_task='t30981',sample_daily_source=SAMPLE.as_posix(),sample_daily_columns=dict(zip(VIEWS,indices)),
        selected_physical_ids=loaded.binding.physical_ids[selected].tolist(),
        fixed_sentinel_physical_ids=loaded.binding.physical_ids[loaded.binding.sentinel_rows].tolist(),
        calendar_days=DAYS,validation_rows=ROWS,views=views,numerical_diagnostics=diagnostic,
        artifacts={n+'.npy':dict(shape=list(a.shape),dtype=str(a.dtype)) for n,a in arrays.items()},
        paired_daily_counts_equal=True,matched_reference_equal=True,raw_valid_truth_only=True,
        sample_prediction_read=False,sample_prediction_recomputed=False,parameter_selection=False,
        graph_or_ranking_refit=False,inference_performed=False,future_read=False,deployment_selection=False,
        elapsed_seconds=time.monotonic()-started,worker_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    write_json(out/'complete.json',report);return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--budget',type=int,choices=BUDGETS,required=True);p.add_argument('--write',action='store_true')
    a=p.parse_args(argv)
    if not a.write:p.error('only fixed Scheduleurm worker execution is supported')
    import scipy,resource
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1')
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('original Scheduleurm compute/runtime/BLAS1 identity required')
    if json.loads(Path(SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=binding_definition():raise RuntimeError('fixed validation definition differs')
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES));load_math()
    report=run(a.budget,task,node);print(json.dumps(dict(state=report['state'],budget=a.budget,output=report['output'])));return 0


if __name__=='__main__':raise SystemExit(main())
