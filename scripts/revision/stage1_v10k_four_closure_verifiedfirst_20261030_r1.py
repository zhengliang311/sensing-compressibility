"""Four new fixed children; retain the reviewed numerical/publication implementation."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

ROOT=Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
NAME='stage1_v10k_four_closure_verifiedfirst_20261030_r1'
WORKER_NAME=NAME+'.py'
CORE_REL=Path('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
CORE_BYTES=26148
STARTUP_ORDER=['verify_dependency_hashes','observe_cpu_placement','acquire_locks','fresh_target_admission','setaffinity','run_science']
MEMORY_LIMIT=68719476736
RESOURCE_POLICY='human_authorized_measured_cpu_pool_20261016_r3'
NODES=tuple(f'node{i:03d}' for i in range(1,7))
TERMINAL_MAIN='logs/stage1_three_v10k_terminal_main_disposition_20261029_r1.json'
TERMINAL_INDEPENDENT='logs/stage1_three_v10k_terminal_independent_disposition_20261029_r1.json'
SCALAR_MAIN='logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json'
SCALAR_INDEPENDENT='logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json'


def target(sequence,coordinate,interval,parent,role,left,scalar,cut,failed,bisection=None):
    key=f'seq{sequence}_'+('upper2' if sequence==18 else 'lower1')
    return dict(sequence=sequence,prefix='all4_w10_'+coordinate+'_recert_r3',interval=interval,
        parent_prefix=parent,child_index=2 if sequence==18 else 1,execution_role=role,
        dependency_sequence=18 if sequence==18 else sequence-1,dependency_prefix=left['prefix'],
        run_prefix=key+'_verifiedfirst_'+coordinate+'_r3_scheduleurm_',
        scientific_binding=dict(accepted_lower=left,scalar=scalar,real_cut=cut,failed_parent=failed,bisection=bisection))


TARGETS={
 'seq18_upper2':target(18,'09718750_09750000',[.971875,.975],
  'all4_w10_09687500_09750000_recert_r2','failed_child_bisection_upper_after_actual_midpoint',
  dict(task_id='t21122',run_id='seq18_lower2_verifiedfirst_09687500_09718750_r2_scheduleurm_20261026T032314Z',
   prefix='all4_w10_09687500_09718750_recert_r2',interval=[.96875,.971875],count=62,
   eigenvalue_max=.9718305147260997,main_record=TERMINAL_MAIN,independent_record=TERMINAL_INDEPENDENT),
  dict(task_id='t22204',spectral_match_max_abs=7.313527561336741e-11,modal_match_max_abs=4.2845899761445594e-7,
   main_record='logs/stage1_v10k_seq18_midpoint2_main_scalar_acceptance_20261029_r1.json',
   independent_record='logs/stage1_v10k_seq18_midpoint2_independent_scalar_acceptance_20261029_r1.json'),
  dict(boundary=.971875,accepted_left_max=.9718305147260997,historical_left_neighbor=.9718305147258891,
   historical_right_min=.9718950808123351,near_start_count=0,near_midpoint_count=0),
  dict(task_id='t19717',run_id='seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z',
   prefix='all4_w10_09687500_09750000_recert_r2',interval=[.96875,.975],max_relative_residual=3.486538022683295e-7,
   observed_diagnostic_count=124,scientific_acceptance=False),
  dict(split=.971875,lower_interval=[.96875,.971875],upper_interval=[.971875,.975],lower_first=True,
   shared_midpoint_observed=True,upper_predecessor_accepted=True,required_child_count=None,parent_count_is_diagnostic_only=True)),
 'seq14_lower1':target(14,'09125000_09187500',[.9125,.91875],
  'all4_w10_09125000_09250000_recert_r2','failed_child_bisection_lower',
  dict(task_id='19376',run_id='seq13_09000000_09125000_r2_slurm_20261010T041036Z',
   prefix='all4_w10_09000000_09125000_recert_r2',interval=[.9,.9125],count=157,eigenvalue_max=.9124877295563378,
   main_record='logs/stage1_v10k_seq13_19376_scientific_child_acceptance_20261011_0035_r1.json'),
  dict(task_id='t19722',spectral_match_max_abs=2.8325453094169006e-11,modal_match_max_abs=1.9388405170239764e-7,
   main_record=SCALAR_MAIN,independent_record=SCALAR_INDEPENDENT),
  dict(boundary=.9125,accepted_left_max=.9124877295563378,historical_left_neighbor=.9124877295846633,
   historical_right_min=.9125815357824978,near_start_count=0,near_midpoint_count=0),
  dict(task_id='t21124',run_id='seq14_right_verifiedfirst_09125000_09250000_r2_scheduleurm_20261028T005350Z',
   prefix='all4_w10_09125000_09250000_recert_r2',interval=[.9125,.925],max_relative_residual=3.5605861753788846e-7,
   observed_diagnostic_count=168,scientific_acceptance=False,main_record=TERMINAL_MAIN,independent_record=TERMINAL_INDEPENDENT),
  dict(split=.91875,lower_interval=[.9125,.91875],upper_interval=[.91875,.925],lower_first=True,
   shared_midpoint_observed=False,upper_state='HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED',
   required_child_count=None,parent_count_is_diagnostic_only=True)),
 'seq16_lower1':target(16,'08125000_08187500',[.8125,.81875],
  'all4_w10_08125000_08250000_recert_r2','failed_child_bisection_lower',
  dict(task_id='19391',run_id='seq15_08000000_08125000_r2_slurm_20261010T170942Z',
   prefix='all4_w10_08000000_08125000_recert_r2',interval=[.8,.8125],count=93,eigenvalue_max=.8123392420851485,
   main_record='logs/stage1_v10k_seq15_19391_scientific_child_acceptance_20261015_r1.json'),
  dict(task_id='t19723',spectral_match_max_abs=7.031586424233183e-11,modal_match_max_abs=4.0146920032846367e-7,
   main_record=SCALAR_MAIN,independent_record=SCALAR_INDEPENDENT),
  dict(boundary=.8125,accepted_left_max=.8123392420851485,historical_left_neighbor=.8123392420877943,
   historical_right_min=.8125130367996358,near_start_count=0,near_midpoint_count=0),
  dict(task_id='t21125',run_id='seq16_right_verifiedfirst_08125000_08250000_r2_scheduleurm_20261028T005446Z',
   prefix='all4_w10_08125000_08250000_recert_r2',interval=[.8125,.825],max_relative_residual=1.4057788950456582e-7,
   observed_diagnostic_count=104,scientific_acceptance=False,main_record=TERMINAL_MAIN,independent_record=TERMINAL_INDEPENDENT),
  dict(split=.81875,lower_interval=[.8125,.81875],upper_interval=[.81875,.825],lower_first=True,
   shared_midpoint_observed=False,upper_state='HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED',
   required_child_count=None,parent_count_is_diagnostic_only=True)),
 'seq20_lower1':target(20,'10062500_10093750',[1.00625,1.009375],
  'all4_w10_10062500_10125000_recert_r2','failed_child_bisection_lower',
  dict(task_id='t18093',run_id='seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z',
   prefix='all4_w10_10000000_10062500_recert_r2',interval=[1.,1.00625],count=191,eigenvalue_max=1.0062419726425251,
   main_record='logs/stage1_v10k_seq19_scientific_child_acceptance_20261022_r1.json'),
  dict(task_id='t19724',spectral_match_max_abs=1.871969246280969e-11,modal_match_max_abs=1.8853172467636625e-7,
   main_record=SCALAR_MAIN,independent_record=SCALAR_INDEPENDENT),
  dict(boundary=1.00625,accepted_left_max=1.0062419726425251,historical_left_neighbor=1.0062419726375884,
   historical_right_min=1.006268523809792,near_start_count=0,near_midpoint_count=0),
  dict(task_id='t22203',run_id='seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z',
   prefix='all4_w10_10062500_10125000_recert_r2',interval=[1.00625,1.0125],max_relative_residual=1.1981402390501624e-7,
   observed_diagnostic_count=190,scientific_acceptance=False,
   main_record='logs/stage1_v10k_seq20_t22203_terminal_failure_disposition_20261030_r1.json'),
  dict(split=1.009375,lower_interval=[1.00625,1.009375],upper_interval=[1.009375,1.0125],lower_first=True,
   shared_midpoint_observed=False,upper_state='HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED',
   required_child_count=None,parent_count_is_diagnostic_only=True))}


def core_module():
    path=ROOT/CORE_REL
    if not path.is_file() or path.stat().st_size!=CORE_BYTES:raise RuntimeError('reviewed numerical/publication library not visible')
    spec=importlib.util.spec_from_file_location('retained_v10k_publication_core',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def validate_scientific_dependency(manifest):
    t=TARGETS[manifest['target_key']];binding=manifest.get('scientific_binding')
    if binding!=t['scientific_binding'] or manifest.get('expected_count') is not None:raise RuntimeError('fixed child predecessor or null expected count differs')
    cut,scalar,bisection=binding['real_cut'],binding['scalar'],binding['bisection'];left=manifest['interval'][0]
    if not (cut['boundary']==left and cut['accepted_left_max']<left-1e-8 and cut['historical_right_min']>left+1e-8
            and scalar['spectral_match_max_abs']<=1e-8 and scalar['modal_match_max_abs']<=1e-6
            and cut['near_start_count']==cut['near_midpoint_count']==0):raise RuntimeError('actual cut or unchanged comparison rule differs')
    failed=binding['failed_parent']
    if failed['scientific_acceptance'] is not False or failed['max_relative_residual']<=1e-7:raise RuntimeError('failed-parent bisection trigger differs')
    if not abs(bisection['split']-sum(failed['interval'])/2)<1e-15:raise RuntimeError('only exact midpoint bisection is released')
    if manifest['target_key']=='seq18_upper2':
        if not bisection['shared_midpoint_observed'] or not bisection['upper_predecessor_accepted'] or manifest['interval']!=bisection['upper_interval']:raise RuntimeError('upper needs accepted real midpoint')
    elif bisection['shared_midpoint_observed'] or manifest['interval']!=bisection['lower_interval'] or not bisection['lower_first']:
        raise RuntimeError('only lower-first new failed-child solve is released')


def validate_work_order(manifest):
    key=manifest.get('target_key')
    if key not in TARGETS:raise RuntimeError('only four new closure children are released')
    t=TARGETS[key];exact={k:v for k,v in t.items() if k!='run_prefix'}
    exact.update(schema=NAME,target_key=key,execution_protocol='scheduleurm_'+key+'_verifiedfirst_20261030_r1',
        requested_node=None,allowed_nodes=list(NODES),logical_cpu_list=None,scheduler_task_id=None,
        code_snapshot='code_snapshots/'+NAME+'__'+key,startup_order=STARTUP_ORDER)
    if any(manifest.get(k)!=v for k,v in exact.items()):raise RuntimeError('new target identity or startup differs')
    core=core_module()
    if any(manifest.get(k)!=v for k,v in core.SETTINGS.items()) or manifest.get('original_files')!=core.ORIGINAL_FILES:
        raise RuntimeError('retained science/resource/source settings differ')
    if manifest.get('scientific_dependencies')!={p.as_posix():v for p,v in core.v3.EXPECTED_HASHES.items()}:raise RuntimeError('retained original input bindings differ')
    core.fresh.validate_preparation_binding(manifest.get('admission',{}));validate_scientific_dependency(manifest)
    run_id=manifest.get('run_id','')
    if re.fullmatch(t['run_prefix']+r'\d{8}T\d{6}Z',run_id) is None:raise RuntimeError('fresh run identity differs')
    return run_id


def imported_source_paths():return core_module().imported_source_paths()


def fresh_target_admission(root,node,manifest,logical,selected,placement):
    core=core_module();fresh,engine,v3=core.fresh,core.engine,core.v3
    fresh.validate_cpu_binding(tuple(os.sched_getaffinity(0)),logical,engine.topology_for(logical))
    live=fresh.measured_resource_snapshot(selected)
    if live['mem_available_kib']<100663296:raise v3.DirectRunError('original live96GiB memory admission held')
    engine.ensure_absent(root/v3.RESULT_DIR_REL/manifest['prefix'])
    if (root/'.scheduleurm_runs/stage1_v10k'/manifest['run_id']).exists():raise v3.DirectRunError('sole run occupied')
    coordinate=re.fullmatch(r'all4_w10_(\d+_\d+)_recert_r3',manifest['prefix']).group(1)
    families=('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
        '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
        '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k','.direct_transition_claims/stage1_v10k_by_prefix',
        '.scheduleurm_runs/stage1_v10k','.scheduleurm_claims/stage1_v10k','.scheduleurm_launch_intents/stage1_v10k')
    for family in families:
        if any((root/family).glob('*'+coordinate+'*')):raise v3.DirectRunError('target coordinate-family occupied: '+family)
    return dict(cpu_resource_policy=RESOURCE_POLICY,parallel_interval_limit=6,load_is_independent_veto=False,
        captured_at_epoch=time.time(),node=node,live_target_complete=True,
        actual_target_admission='COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE',resources=live,placement=placement)


def prepare_cpu_selection(root,node,manifest):
    core=core_module();logical,selected,placement=core.fresh.observe_cpu_placement();locks=core.fresh.acquire_locks(root,node,selected)
    try:report=fresh_target_admission(root,node,manifest,logical,selected,placement)
    finally:locks.close()
    report.update(actual_target_admission='PREPARATION_ONLY_REOBSERVE_AT_WORKER',scientific_execution=False,
        logical_cpus=list(logical),scientific_cpus=list(selected));return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--target',choices=tuple(TARGETS),required=True)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--run-id',required=True);parser.add_argument('--scheduler-task-id',required=True)
    args=parser.parse_args(argv);core=core_module();fresh,v3=core.fresh,core.v3
    node=fresh.validate_direct_context(socket.gethostname(),os.getuid(),os.getgid(),args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id,os.environ)
    snapshot=Path('code_snapshots')/(NAME+'__'+args.target)
    if (Path.cwd().resolve()!=ROOT.resolve() or args.manifest.resolve()!=(ROOT/snapshot/'configs/target.json').resolve()
            or Path(__file__).resolve()!=(ROOT/snapshot/WORKER_NAME).resolve() or Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve()):raise v3.DirectRunError('fixed new worker/runtime/path differs')
    with args.manifest.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise v3.DirectRunError('small new child manifest required')
    manifest=json.loads(body)
    if manifest.get('target_key')!=args.target or validate_work_order(manifest)!=args.run_id:raise v3.DirectRunError('new manifest/run differs')
    solver=imported_source_paths()
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT));v3.verify_dependency_hashes()
    logical,selected,placement=fresh.observe_cpu_placement();locks=fresh.acquire_locks(ROOT,node,selected)
    try:
        admitted=fresh_target_admission(ROOT,node,manifest,logical,selected,placement);os.sched_setaffinity(0,logical)
    except Exception:locks.close();raise
    return core.run_science(ROOT,solver,dict(manifest,admission=admitted),args.run_id,args.scheduler_task_id,node,selected,logical,locks)

if __name__=='__main__':raise SystemExit(main())
