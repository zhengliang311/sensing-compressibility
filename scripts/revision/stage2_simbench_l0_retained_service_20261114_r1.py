"""First fixed-ranking SimBench sample-LMMSE curve; no selection or refit."""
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

NAME='stage2_simbench_l0_retained_service_20261114_r1'
CASE='simbench_l0'
STATE='SIMBENCH_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION'
ROOT=PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON=ROOT.parent/'conda_envs/scomp-py310/bin/python'
SNAPSHOT,OUTPUT=ROOT/'code_snapshots'/NAME,ROOT/'data'/NAME
NODES=tuple('node%03d'%i for i in range(1,7))
MEMORY_BYTES=4*1024**3
BOUNDARY_NAME='stage2_simbench_power_l0_boundary_v1'
BOUNDARY=ROOT/'data'/BOUNDARY_NAME
TRAINING=BOUNDARY/'training_graph_input'
VALIDATION=BOUNDARY/'validation_visible'
FIT_NAME='stage2_simbench_l0_train_only_covariance_20261111_r1'
IDS_NAME='stage2_simbench_l0_random_sentinel_ids_20261112_r1'
SHARED_NAME='stage2_three_mature_retained_service_20261112_r1'
SHARED_PATH=ROOT/'code_snapshots'/SHARED_NAME/(SHARED_NAME+'.py')
SERVICE_WORKER=SHARED_PATH
NUMERICAL_SNAPSHOT=ROOT/'code_snapshots/stage2_epa_88101_validation_service_20261109_r1'
MODULE_NAMES=dict(lmmse='stage2_train_only_sample_lmmse_validation',
    prefix='stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1',
    matched='stage2_epa_guideline_scoring_20261109_r1',metrics='stage2_retention_service_validation')
TRAINING_ID='700da34467c1e281ec17514dcc3ac05bc91b822e369752f53e121898758139a8'
VALIDATION_ID='b75c52070f737514ac128b3de0605a48fb6c39e8ce28434d0e24637de4742017'
PREPROCESSING=dict(fit_partition='training_only',source_signal='bus_voltage_magnitude_pu',
    location='per_bus_training_mean',scale='max(per_bus_training_population_std,1e-6)',
    transform='(voltage_pu-location)/scale',missing_value_imputation='none_all_source_values_finite')
BUDGETS=[39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359]
SPEC=dict(case=CASE,N=1942,K_op=81,rows=3514,train_rows=21082,unit='voltage_pu',
    sentinel_count=195,candidate_capacity=1747,budgets=BUDGETS,fit_task='t30930',partition_task='t30949',
    first_timestamp_us=1470580200000000,last_timestamp_us=1473741900000000,sampling_seconds=900,
    time_basis='original_simulated_calendar_no_timezone_conversion',inverse='identity',
    placement='accepted_stage1_ranking_excluding_fixed_sentinels')


def specification(case=CASE):
    if case!=CASE:raise ValueError('only the adopted SimBench L0 case')
    own=OUTPUT/case
    return dict(SPEC,method='sample_lmmse',output=own.as_posix(),complete=(own/'complete.json').as_posix())


def binding_definition():
    return dict(schema=NAME,cases={CASE:specification()},numerical_snapshot=NUMERICAL_SNAPSHOT.as_posix(),
        numerical_modules=MODULE_NAMES,shared_service_source=SHARED_PATH.as_posix(),
        training_manifest_identity=TRAINING_ID,validation_manifest_identity=VALIDATION_ID,
        preprocessing=PREPROCESSING,observation_semantics='accepted_all_finite_no_imputation; in_memory_all_true_mask_not_a_recovered_mask_file',
        fit_acceptance='logs/sensing_three_prerequisites_terminal_acceptance_20261111_r1.json',
        sentinel_acceptance='logs/stage2_simbench_l0_random_sentinel_ids_20261113_r1_terminal_acceptance.json',
        validation_record='logs/sensing_dependency_location_observation_20261017_r2.simbench_new_service_metadata_result.json',
        execution=dict(tasks=1,cpu_cores=1,ram_mib=4096,virtual_limit_bytes=MEMORY_BYTES,timeout_seconds=3600,
            blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False),
        primary_views=['all_network','fixed_sentinel'],secondary_views=['dynamic_unretained'],
        scoring='all_original_finite_pu_truth; matched_reference_uses_same_retained_observations_and_raw_training_mean',
        output_policy='predictions_and_site_scores_server_only; complete_json_max32768B_written_last',
        five_placement_comparison=False,count_selection=False,retraining=False,future_read=False)


def source_inputs(case=CASE):
    specification(case);fit=ROOT/'data'/FIT_NAME;partition=ROOT/'data'/IDS_NAME/CASE
    paths=dict(service_source=dict(path=SHARED_PATH.as_posix(),max_bytes=32768,read_phase='source'))
    for role,parent,file in [('validation_manifest',VALIDATION,'manifest.json'),('training_manifest',TRAINING,'manifest.json'),
            ('boundary_complete',BOUNDARY,'complete.json'),('fit_complete',fit,'complete.json'),('sentinel_complete',partition,'complete.json')]:
        paths[role]=dict(path=(parent/file).as_posix(),max_bytes=32768,read_phase='metadata')
    def add(role,parent,filename,shape,dtype,phase):
        paths[role]=dict(path=(parent/filename).as_posix(),filename=filename,shape=shape,dtype=dtype,
            max_bytes=int(np.prod(shape))*np.dtype(dtype).itemsize+512,read_phase=phase)
    for role,file,shape,dtype in [('timestamps','validation_timestamps_us.npy',[3514],'<i8'),
            ('model','validation_model_input_z.npy',[3514,1942],'<f8'),('truth','validation_voltage_pu.npy',[3514,1942],'<f8')]:
        add(role,VALIDATION,file,shape,dtype,'downstream_scoring_after_prediction' if role=='truth' else 'retained_input')
    for role,file,dtype in [('physical_ids','bus_ids.npy','<i8'),('center','train_center_voltage_pu.npy','<f8'),('scale','train_scale_voltage_pu.npy','<f8')]:
        add(role,TRAINING,file,[1942],dtype,'accepted_training_axis_and_inverse')
    for role,file,shape,dtype in [('mean_model','mean_model.npy',[1942],'float64'),('covariance','covariance.npy',[1942,1942],'float64'),
            ('fit_ids','physical_node_ids.npy',[1942],'int64'),('row_indices','row_indices.npy',[1942],'int64')]:
        add(role,fit,file,shape,dtype,'accepted_training_fit')
    for role,file,size in [('ranking','constrained_ranking_rows.npy',1942),('sentinel_rows','fixed_sentinel_row_positions.npy',195),
            ('sentinel_ids','fixed_sentinel_physical_ids.npy',195)]:
        add(role,partition,file,[size],'int64','accepted_fixed_partition')
    return paths


def shared_module():
    spec=importlib.util.spec_from_file_location('simbench_existing_service_core',Path(SHARED_PATH))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def load_math():
    module=shared_module();paths=module.load_math()
    return dict(paths,service_worker=str(Path(module.__file__).resolve()))


def _path(sources,role):
    item=sources[role];path=Path(item['path'])
    if not 0<path.stat().st_size<=item['max_bytes']:raise ValueError('asset size differs: '+role)
    return path


def _json(sources,role):
    return json.loads(_path(sources,role).read_text(encoding='utf-8'))


def _array(sources,role,artifacts):
    item=sources[role];record=artifacts.get(item['filename'],{})
    if record.get('shape')!=item['shape'] or np.dtype(record.get('dtype'))!=np.dtype(item['dtype']):
        raise ValueError('declared array differs: '+role)
    if 'path' in record and record['path']!=Path(item['path']).parent.name+'/'+item['filename']:
        raise ValueError('original partition path differs: '+role)
    value=np.load(_path(sources,role),mmap_mode='r',allow_pickle=False)
    if list(value.shape)!=item['shape'] or value.dtype!=np.dtype(item['dtype']):raise ValueError('actual array differs: '+role)
    return value


def load_case(case=CASE):
    s=specification(case);sources=source_inputs(case)
    valid,train,boundary,fit,partition=[_json(sources,role) for role in (
        'validation_manifest','training_manifest','boundary_complete','fit_complete','sentinel_complete')]
    if ((valid.get('schema'),valid.get('scale_id'),valid.get('manifest_sha256'),valid.get('training_graph_input_manifest_sha256'))!=
            (BOUNDARY_NAME+'_validation_visible','simbench_power_L0',VALIDATION_ID,TRAINING_ID)
            or train.get('manifest_sha256')!=TRAINING_ID or train.get('schema')!=BOUNDARY_NAME+'_training_graph_input'
            or valid.get('future_evaluation_permitted') is not False or valid.get('future_observation_identity_included') is not False
            or valid.get('validation_selection_permitted') is not True or train.get('split')!=valid.get('split')
            or train.get('preprocessing')!=valid.get('preprocessing')
            or any(valid.get('preprocessing',{}).get(k)!=v for k,v in PREPROCESSING.items())
            or boundary.get('schema')!=BOUNDARY_NAME+'_complete' or boundary.get('training_graph_input_manifest_sha256')!=TRAINING_ID
            or boundary.get('complete_manifest_published_last') is not True):
        raise ValueError('original training/validation boundary differs')
    if ((fit.get('schema'),fit.get('scheduler_task_id'),fit.get('case'),fit.get('state'),fit.get('training_rows'))!=
            (FIT_NAME,'t30930',CASE,'OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',21082)
            or fit.get('training_manifest_identity')!=TRAINING_ID or fit.get('preprocessing')!=PREPROCESSING
            or fit.get('shrinkage_policy')!='analytic_ledoit_wolf_spherical_tau_normalized_v1' or fit.get('validation_or_future_read') is not False
            or (partition.get('schema'),partition.get('scheduler_task_id'),partition.get('case'),partition.get('state'))!=
            (IDS_NAME,'t30949',CASE,'ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY')):
        raise ValueError('accepted own fit/partition identity differs')
    p=partition['summary']
    if (p['N'],p['K_op'],p['sentinel_count'],p['candidate_capacity'],p['budgets'],p['baseline_extra_mandatory_physical_ids'])!=(1942,81,195,1747,BUDGETS,[]):
        raise ValueError('adopted partition/budgets differ')
    arrays={}
    for artifacts,roles in [(valid['artifacts'],('timestamps','model')),(train['artifacts'],('physical_ids','center','scale')),
            (fit['artifacts'],('mean_model','covariance','fit_ids','row_indices')),
            (partition['artifacts'],('ranking','sentinel_rows','sentinel_ids'))]:
        for role in roles:arrays[role]=_array(sources,role,artifacts)
    ids,ranking,sentinels=arrays['physical_ids'],arrays['ranking'],arrays['sentinel_rows']
    ticks=np.arange(s['rows'],dtype=np.int64)*s['sampling_seconds']*1000000+s['first_timestamp_us']
    if (len(np.unique(ids))!=1942 or not np.array_equal(ids,arrays['fit_ids'])
            or not np.array_equal(arrays['row_indices'],np.arange(1942)) or not np.array_equal(np.sort(ranking),arrays['row_indices'])
            or not np.array_equal(arrays['timestamps'],ticks) or int(ticks[-1])!=s['last_timestamp_us']
            or sentinels.tolist()!=p['fixed_sentinel_row_positions'] or arrays['sentinel_ids'].tolist()!=p['fixed_sentinel_physical_ids']
            or not np.array_equal(ids[sentinels],arrays['sentinel_ids']) or not np.array_equal(np.sort(ranking[1747:]),sentinels)
            or any(not np.isfinite(arrays[key]).all() for key in ('model','center','scale','mean_model','covariance'))
            or np.any(arrays['scale']<1e-6)):
        raise ValueError('actual physical axis/calendar/partition or finite-model contract differs')
    module=shared_module();core=module._modules()['lmmse']
    fitted=core.ShrinkageCovarianceFit(mean_z=arrays['mean_model'],covariance=arrays['covariance'],**fit['fit_scalars'])
    binding=SimpleNamespace(case=case,spec=s,complete_ranking=ranking,physical_ids=ids,sentinel_rows=sentinels,fit=fitted,
        training_center_transformed=arrays['center'],training_scale_transformed=arrays['scale'],inverse_transform='identity',
        training_mean_original=arrays['center'])
    return SimpleNamespace(binding=binding,sources=sources,truth_artifacts=valid['artifacts'],model=arrays['model'],
        mask=np.ones(arrays['model'].shape,dtype=bool),timestamps=arrays['timestamps'])


def scoring_truth(loaded):
    truth=_array(loaded.sources,'truth',loaded.truth_artifacts)
    b=loaded.binding
    for start in range(0,len(truth),256):
        raw=truth[start:start+256]
        if (not np.isfinite(raw).all() or np.any(raw<=0)
                or not np.array_equal((raw-b.training_center_transformed)/b.training_scale_transformed,loaded.model[start:start+256])):
            raise ValueError('original finite positive truth or saved standardization differs')
    return truth


def publish(case=CASE,*,task,node,resources):
    s=specification(case);directory=Path(s['output']);directory.mkdir(parents=True,exist_ok=False)
    module=shared_module();loaded=load_case(case);results=[];truth=None
    for budget in s['budgets']:
        own=directory/('k%04d'%budget);own.mkdir()
        prediction,selected_ids,diagnostic=module.predict_coordinate(loaded,budget)
        with (own/'prediction_original.npy').open('xb') as stream:np.save(stream,prediction,allow_pickle=False)
        if truth is None:truth=scoring_truth(loaded)
        score=module.score_coordinate(loaded,budget,prediction,truth)
        module._write_json(own/'score.json',score)
        results.append(dict(budget=budget,views=module.summary_views(score['views']),numerical_diagnostics=diagnostic))
        print(json.dumps(dict(state='SERVICE_COORDINATE_PUBLISHED',case=case,budget=budget)),flush=True)
        del prediction,score
    report=dict(schema=NAME,state=STATE,case=case,method='sample_lmmse',placement=s['placement'],
        scheduler_task_id=task,node=node,uid=1004,gid=1008,expected_budgets=BUDGETS,results=results,
        validation_rows=3514,N=1942,unit='voltage_pu',validation_first_timestamp_us=s['first_timestamp_us'],
        validation_last_timestamp_us=s['last_timestamp_us'],sampling_seconds=900,time_basis=s['time_basis'],
        candidate_capacity=1747,sentinel_count=195,fit_task='t30930',partition_task='t30949',output=s['output'],
        prediction_and_site_scores='kNNNN/prediction_original.npy and kNNNN/score.json; server_only',
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),start_resources=resources,
        raw_valid_truth_only=True,all_finite_mask_from_original_boundary_semantics=True,raw_missingness_file_invented=False,
        same_information_reference=True,five_placement_comparison=False,formal_inference_or_count_selection=False,
        training_or_ID_redraw=False,future_read=False,scientific_acceptance=False)
    module._write_json(directory/'complete.json',report,small=True)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=[CASE],default=CASE)
    parser.add_argument('--write',action='store_true');args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',target=specification(args.case))));return 0
    task=os.environ.get('SCHEDULEURM_TASK_ID','');node=socket.gethostname().split('.',1)[0]
    if (json.loads(Path(SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=binding_definition()
            or node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or re.fullmatch(r't\d+',task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve() or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__)!=('3.10.14','2.1.3')
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('fixed SimBench Scheduleurm source/runtime/BLAS1 context required')
    memory=next(int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:'))
    affinity=len(os.sched_getaffinity(0))
    if memory<MEMORY_BYTES//1024 or affinity<1:raise RuntimeError('service requires1CPU and4GiB live memory')
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES));load_math()
    report=publish(args.case,task=task,node=node,resources=dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report['state'],complete=specification(args.case)['complete'])),flush=True);return 0


if __name__=='__main__':raise SystemExit(main())
