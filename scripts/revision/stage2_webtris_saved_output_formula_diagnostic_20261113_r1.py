"""Sparse diagnosis of saved WebTRIS predictions; no fitting or new curve."""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = 'stage2_webtris_saved_output_formula_diagnostic_20261113_r1'
CASE = 'webtris_l0'
STATE = 'WEBTRIS_SAVED_OUTPUT_FORMULA_DIAGNOSTIC_PUBLISHED_NOT_MODEL_CHANGE'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent / 'conda_envs/scomp-py310/bin/python'
SNAPSHOT = ROOT / 'code_snapshots' / NAME
OUTPUT = ROOT / 'data' / NAME / CASE
NODES = tuple('node%03d' % i for i in range(1,7))
BUDGETS = (372,492,520)
TARGET = '5622'
OLD_SERVICE = 'stage2_three_mature_retained_service_20261112_r1'
MEMORY_BYTES = 4294967296


def specification(case=CASE):
    if case != CASE: raise ValueError('only the bound WebTRIS case')
    return dict(case=CASE, target_physical_id=TARGET, target_observed_count=1824, N=743,
        validation_rows=2016, budgets=list(BUDGETS), high_budgets=[492,520],
        top_times_per_high_budget=2, maximum_union_times=4, output=OUTPUT.as_posix(),
        complete=(OUTPUT/'complete.json').as_posix())


def binding_definition():
    return dict(schema=NAME, target=specification(), original_service_task='t30945',
        fit_task='t30921', partition_task='t30932', input_task='t28705', boundary_task='t7278',
        unit='vehicles_per_15_minute_reporting_interval',
        time_basis='original_report_calendar_no_timezone_conversion',
        diagnostic='existing_target_column_top_errors_then_sparse_direct_covariance_solve_and_single_expm1',
        execution=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600,virtual_limit_bytes=MEMORY_BYTES,
            blas_threads=1,max_auto_retry=0,result_sync=False,allowed_nodes=list(NODES)),
        model_refit=False,new_full_predictions=False,clipping=False,retuning=False,future_read=False,
        output_policy='new_exclusive_small_diagnostic_only_original_sources_read_only')


def load_math():
    return dict(numpy=np.__version__, diagnostic_worker=str(Path(__file__).resolve()))


def source_inputs(case=CASE):
    specification(case)
    data = ROOT/'data'
    inp = data/'stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1'/CASE
    fit = data/'stage2_three_mature_train_only_covariance_20261110_r1'/CASE
    partition = data/'stage2_three_mature_random_sentinel_ids_20261111_r1'/'three_cases'
    boundary = data/'stage1b_webtris_m25_training_boundary_20261017_r1'/'full_training'
    sources = {role:dict(path=(parent/filename).as_posix(),max_bytes=limit,kind='json')
        for role,parent,filename,limit in (
            ('input_complete',inp,'complete.json',32768),('fit_complete',fit,'complete.json',32768),
            ('partition_complete',partition,'complete.json',32768),('boundary_manifest',boundary,'manifest.json',65536))}
    def add(role,parent,filename,shape,dtype):
        sources[role]=dict(path=(parent/filename).as_posix(),filename=filename,shape=shape,dtype=dtype,
            max_bytes=math.prod(shape)*np.dtype(dtype).itemsize+512,kind='npy_header_and_sparse_reads')
    for role,filename,shape,dtype in (
        ('ids','node_ids.npy',[743],'<U5'),('timestamps','validation_timestamps_us.npy',[2016],'int64'),
        ('model','validation_model_input_centered_log1p.npy',[2016,743],'float64'),
        ('truth','validation_volume.npy',[2016,743],'float64'),('mask','validation_observed.npy',[2016,743],'bool')):
        add(role,inp,filename,shape,dtype)
    for role,filename,shape,dtype in (
        ('mean','mean_model.npy',[743],'float64'),('covariance','covariance.npy',[743,743],'float64'),
        ('fit_ids','physical_node_ids.npy',[743],'<U5')):
        add(role,fit,filename,shape,dtype)
    add('boundary_ids',boundary,'node_ids.npy',[743],'<U5')
    add('center',boundary,'train_center_log1p_volume.npy',[743],'float64')
    add('ranking',partition/CASE,'constrained_ranking_rows.npy',[743],'int64')
    add('sentinel_rows',partition/CASE,'fixed_sentinel_row_positions.npy',[75],'int64')
    add('sentinel_ids',partition/CASE,'fixed_sentinel_physical_ids.npy',[75],'<U5')
    for k in BUDGETS:
        add('prediction_'+str(k),data/OLD_SERVICE/CASE/('k%04d'%k),'prediction_original.npy',[2016,743],'float64')
    return sources


def _json(sources,role):
    path=Path(sources[role]['path'])
    with path.open('rb') as stream:body=stream.read(sources[role]['max_bytes']+1)
    if not 0<len(body)<=sources[role]['max_bytes']:raise ValueError('small metadata bound differs: '+role)
    return json.loads(body)


def _array(sources,role,declarations=None):
    spec=sources[role];path=Path(spec['path'])
    expected=dict(shape=spec['shape'],dtype=spec['dtype'])
    if declarations is not None and declarations.get(spec['filename'])!=expected:
        raise ValueError('original array declaration differs: '+role)
    if not 0<path.stat().st_size<=spec['max_bytes']:raise ValueError('array size exceeds declared shape: '+role)
    value=np.load(path,mmap_mode='r',allow_pickle=False)
    if list(value.shape)!=spec['shape'] or value.dtype!=np.dtype(spec['dtype']):
        raise ValueError('actual array shape/dtype differs: '+role)
    return value


def load_inputs():
    sources=source_inputs();inp=_json(sources,'input_complete');fit=_json(sources,'fit_complete')
    partition=_json(sources,'partition_complete');boundary=_json(sources,'boundary_manifest')
    if ((inp.get('scheduler_task_id'),inp.get('case'),inp.get('state'))!=('t28705',CASE,'FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY')
            or inp.get('future_numeric_values_read') is not False
            or (fit.get('scheduler_task_id'),fit.get('case'),fit.get('state'),fit.get('training_rows'))!=('t30921',CASE,'OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',4032)
            or fit.get('shrinkage_policy')!='analytic_ledoit_wolf_spherical_tau_normalized_v1'
            or fit.get('target',{}).get('boundary_task')!='t7278' or fit.get('validation_or_future_read') is not False
            or (partition.get('scheduler_task_id'),partition.get('state'))!=('t30932','ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY')
            or boundary.get('schema')!='stage1b_webtris_m25_training_boundary_20261017_r1'):
        raise ValueError('bound original input/fit/partition/boundary differs')
    parts=[r for r in partition['results'] if r['case']==CASE]
    if len(parts)!=1:raise ValueError('bound partition case not unique')
    part=parts[0]
    if (part['N'],part['fixed_sentinel_count'],part['candidate_capacity'])!=(743,75,668):
        raise ValueError('original physical population differs')
    arrays={}
    for declarations,roles in ((inp['artifacts'],('ids','timestamps','model','truth','mask')),
        (fit['artifacts'],('mean','covariance','fit_ids')),
        (boundary['artifacts'],('boundary_ids','center')),
        (part['artifacts'],('ranking','sentinel_rows','sentinel_ids'))):
        for role in roles:arrays[role]=_array(sources,role,declarations)
    for k in BUDGETS:arrays['prediction_'+str(k)]=_array(sources,'prediction_'+str(k))
    ids=arrays['ids'];ranking=arrays['ranking'];sentinels=arrays['sentinel_rows']
    ticks=np.arange(np.datetime64('2024-02-12T00:00:00','us'),np.datetime64('2024-03-04T00:00:00','us'),np.timedelta64(15,'m')).astype(np.int64)
    if (len(np.unique(ids))!=743 or not np.array_equal(ids,arrays['fit_ids']) or not np.array_equal(ids,arrays['boundary_ids'])
            or not np.array_equal(np.sort(ranking),np.arange(743,dtype=np.int64))
            or sentinels.tolist()!=part['fixed_sentinel_row_positions']
            or arrays['sentinel_ids'].tolist()!=part['fixed_sentinel_physical_ids']
            or not np.array_equal(ids[sentinels],arrays['sentinel_ids'])
            or not np.array_equal(np.sort(ranking[668:]),sentinels)
            or not np.array_equal(arrays['timestamps'],ticks)):
        raise ValueError('original physical axes, ranking or calendar differs')
    return arrays


def _ranges(values):
    return dict(minimum=float(np.min(values)),maximum=float(np.max(values)))


def diagnose(arrays):
    ids=arrays['ids'];matches=np.flatnonzero(ids==TARGET)
    if len(matches)!=1:raise ValueError('the one bound physical target is missing/ambiguous')
    target=int(matches[0]);ranking=arrays['ranking'];base372=set(int(x) for x in ranking[:372])
    if target in arrays['sentinel_rows'] or any(target in ranking[:k] for k in BUDGETS):
        raise ValueError('target no longer matches original nonretained/non-sentinel observation')
    valid_rows=np.flatnonzero(arrays['mask'][:,target])
    if len(valid_rows)!=1824:raise ValueError('target original observed count differs')
    truth=np.asarray(arrays['truth'][valid_rows,target],dtype=np.float64)
    predictions={k:np.asarray(arrays['prediction_'+str(k)][valid_rows,target],dtype=np.float64) for k in BUDGETS}
    if not np.isfinite(truth).all() or any(not np.isfinite(x).all() for x in predictions.values()):
        raise ValueError('saved target observed truth or prediction is nonfinite')
    top=[];chosen=set()
    for k in (492,520):
        error=np.abs(predictions[k]-truth);order=np.lexsort((valid_rows,-error))[:2]
        rows=[int(valid_rows[i]) for i in order];chosen.update(rows)
        top.append(dict(budget=k,top2=[dict(row_index=int(valid_rows[i]),timestamp_us=int(arrays['timestamps'][valid_rows[i]]),
            absolute_error=float(error[i]),truth=float(truth[i]),saved_prediction=float(predictions[k][i])) for i in order]))
    times=sorted(chosen)
    if not 1<=len(times)<=4:raise ValueError('top-two union exceeds bound')
    records=[];mean=np.asarray(arrays['mean']);center=np.asarray(arrays['center'])
    if not np.isfinite(mean).all() or not np.isfinite(center).all():raise ValueError('original saved parameter is nonfinite')
    for k in BUDGETS:
        prefix=ranking[:k]
        for t in times:
            available=prefix[np.asarray(arrays['mask'][t,prefix],dtype=bool)]
            if not len(available):raise ValueError('bound selected event has no available input')
            coefficient=np.asarray(arrays['covariance'][np.ix_(available,available)],dtype=np.float64)
            rhs=np.asarray(arrays['covariance'][available,target],dtype=np.float64)
            values=np.asarray(arrays['model'][t,available],dtype=np.float64)
            raw=np.asarray(arrays['truth'][t,available],dtype=np.float64)
            if not all(np.isfinite(x).all() for x in (coefficient,rhs,values,raw)):
                raise ValueError('sparse original formula inputs nonfinite')
            # Independent direct solve, not the production Cholesky-gain routine.
            gain=np.linalg.solve(coefficient,rhs);delta=values-mean[available];terms=delta*gain
            model_value=float(mean[target]+np.dot(delta,gain));inverse_argument=model_value+float(center[target])
            with np.errstate(over='ignore',invalid='ignore'):
                direct=float(np.expm1(inverse_argument));expected_input=np.log1p(raw)-center[available]
                expected_target=float(np.log1p(arrays['truth'][t,target])-center[target])
            if not math.isfinite(direct):raise ValueError('independent diagnostic inverse is nonfinite')
            finite_input=np.isfinite(expected_input)
            input_difference=float(np.max(np.abs(values[finite_input]-expected_input[finite_input]))) if finite_input.any() else None
            input_relative_difference=float(np.max(np.abs(values[finite_input]-expected_input[finite_input])/
                np.maximum(1.,np.maximum(np.abs(values[finite_input]),np.abs(expected_input[finite_input]))))) if finite_input.any() else None
            residual=coefficient@gain-rhs
            denominator=float(np.linalg.norm(coefficient,ord=np.inf)*np.linalg.norm(gain,ord=np.inf)+np.linalg.norm(rhs,ord=np.inf))
            stored=float(arrays['prediction_'+str(k)][t,target]);absolute=abs(direct-stored)
            top_terms=np.lexsort((available,-np.abs(terms)))[:3]
            added=np.asarray([int(x) not in base372 for x in available],dtype=bool)
            records.append(dict(budget=k,row_index=t,timestamp_us=int(arrays['timestamps'][t]),
                target_truth=float(arrays['truth'][t,target]),saved_prediction=stored,
                direct_formula_prediction=direct,absolute_difference=absolute,
                relative_difference=absolute/max(1.,abs(stored),abs(direct)),
                available_count=int(len(available)),added_after372_available_count=int(added.sum()),
                target_training_mean_model=float(mean[target]),target_training_center_log1p=float(center[target]),
                conditional_centered_log1p_prediction=model_value,single_expm1_argument=inverse_argument,
                log1p_saved_original_prediction=float(np.log1p(stored)) if stored>-1 else None,
                saved_model_input_transform_max_abs_difference=input_difference,
                saved_model_input_transform_max_relative_difference=input_relative_difference,
                expected_log1p_input_finite_count=int(finite_input.sum()),
                negative_raw_retained_value_count=int((raw<0).sum()),
                target_model_input_transform_abs_difference=(abs(float(arrays['model'][t,target])-expected_target) if math.isfinite(expected_target) else None),
                saved_target_centered_model_input=float(arrays['model'][t,target]),
                target_centered_model_input_from_raw=float(expected_target) if math.isfinite(expected_target) else None,
                gain_L1=float(np.sum(np.abs(gain))),gain_Linf=float(np.max(np.abs(gain))),
                linear_solve_normalized_residual_inf=float(np.linalg.norm(residual,ord=np.inf)/denominator) if denominator else 0.0,
                sum_signed_contributions_original372=float(math.fsum(terms[~added])),
                sum_signed_contributions_added_after372=float(math.fsum(terms[added])),
                top3_signed_contributions=[dict(physical_id=str(ids[available[i]]),gain=float(gain[i]),
                    input_delta_model=float(delta[i]),signed_contribution=float(terms[i]),raw_volume=float(raw[i]),
                    added_after372=bool(added[i])) for i in top_terms]))
    return dict(target_physical_id=TARGET,target_row_index=target,target_observed_count=len(valid_rows),
        target_not_selected_or_sentinel=True,target_observed_truth_range=_ranges(truth),
        saved_target_prediction_ranges=[dict(budget=k,**_ranges(predictions[k])) for k in BUDGETS],
        selected_top_errors=top,union_rows=times,diagnostic_coordinates=len(records),records=records,
        existing_source_parameters_only=True,full_prediction_recomputed=False,model_refit=False,
        clipping_or_retuning=False,future_read=False,comparisons_are_diagnostic_not_new_service_acceptance=True)


def _compute_context():
    node=socket.gethostname().split('.',1)[0]
    if node not in NODES or (os.getuid(),os.getgid())!=(1004,1008):raise RuntimeError('approved compute account/node required')
    return node


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=(CASE,),default=CASE);parser.add_argument('--write',action='store_true')
    args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',target=specification())));return 0
    node=_compute_context();task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (json.loads(Path(SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=binding_definition()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path.cwd().resolve()!=Path(ROOT).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__)!=('3.10.14','2.1.3')
            or re.fullmatch(r't\d+',task) is None or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or any(os.environ.get(key)!='1' for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed new diagnostic source/runtime/context required')
    memory=next(int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:'))
    affinity=len(os.sched_getaffinity(0))
    if memory<MEMORY_BYTES//1024 or affinity<1:raise RuntimeError('diagnostic1CPU/4GiB actual resource hold')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    directory=Path(OUTPUT);directory.mkdir(parents=True,exist_ok=False)
    report=diagnose(load_inputs())
    report.update(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        original_service_task='t30945',fit_task='t30921',partition_task='t30932',
        unit='vehicles_per_15_minute_reporting_interval',time_basis='original_report_calendar_no_timezone_conversion',
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),
        start_resources=dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES),
        original_files_modified=False,scientific_acceptance=False)
    body=(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>32768:raise RuntimeError('diagnostic complete exceeds original32KiB small-result bound')
    with (directory/'complete.json').open('xb') as stream:stream.write(body)
    print(json.dumps(dict(state=STATE,complete=(OUTPUT/'complete.json').as_posix())));return 0


if __name__=='__main__':raise SystemExit(main())
