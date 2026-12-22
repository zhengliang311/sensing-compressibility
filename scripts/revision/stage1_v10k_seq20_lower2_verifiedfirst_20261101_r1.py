"""New lower2 of failed t24653; its future midpoint is not yet observed."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys

NAME='stage1_v10k_seq20_lower2_verifiedfirst_20261101_r1'
ROOT=Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
WORKER_NAME=NAME+'.py';SNAPSHOT='code_snapshots/'+NAME
KEY='seq20_lower2';RUN_PREFIX='seq20_lower2_verifiedfirst_10093750_10109375_r3_scheduleurm_'
CORE_REL=Path('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
RESOURCE_HELPER=Path('code_snapshots/stage1_v10k_four_closure_verifiedfirst_20261030_r1__seq20_lower1/stage1_v10k_four_closure_verifiedfirst_20261030_r1.py')
RESOURCE_HELPER_BYTES=14963;MEMORY_LIMIT=68719476736
NODES=tuple(f'node{i:03d}' for i in range(1,7))
STARTUP_ORDER=['verify_dependency_hashes','observe_cpu_placement','acquire_locks','fresh_target_admission','setaffinity','run_science']
BINDING=dict(
 accepted_lower=dict(task_id='t23150',run_id='seq20_lower1_verifiedfirst_10062500_10093750_r3_scheduleurm_20261030T122828Z',
  prefix='all4_w10_10062500_10093750_recert_r3',interval=[1.00625,1.009375],observed_count=95,
  eigenvalue_min=1.0062685238093287,eigenvalue_max=1.009332228729279,maximum_relative_residual=1.455311877147041e-9,
  independent_record='logs/stage1_v10k_seq20lower_seq16upper_terminal_independent_acceptance_20261031_r1.json'),
 scalar=dict(task_id='t24650',spectral_match_max_abs=2.460209813648362e-11,modal_match_max_abs=2.341725180432519e-7,
  main_record='logs/stage1_v10k_four_followup_scalars_main_disposition_20261031_r1.json',
  independent_record='logs/stage1_v10k_four_followup_scalars_independent_disposition_20261031_r1.json'),
 real_cut=dict(boundary=1.009375,accepted_left_max=1.009332228729279,diagnostic_left_neighbor=1.0093322287279467,
  diagnostic_right_min=1.0093976698099987,near_midpoint_count=0,actual_shared_gap=6.544108071970811e-5),
 failed_ancestor=dict(task_id='t22203',run_id='seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z',
  prefix='all4_w10_10062500_10125000_recert_r2',interval=[1.00625,1.0125],scientific_acceptance=False),
 failed_parent=dict(task_id='t24653',run_id='seq20_upper1_verifiedfirst_10093750_10125000_r3_scheduleurm_20261031T090646Z',
  prefix='all4_w10_10093750_10125000_recert_r3',interval=[1.009375,1.0125],observed_diagnostic_count=95,
  maximum_relative_residual=1.1981402390501624e-7,scientific_acceptance=False,
  main_record='logs/sensing_stage1ab_round_status_20261101_r1.json',
  independent_record='logs/sensing_t24653_failure_t24652_source_precursor_independent_disposition_20261101_r1.json'),
 bisection=dict(split=1.0109375,lower_interval=[1.009375,1.0109375],upper_interval=[1.0109375,1.0125],lower_first=True,
  shared_midpoint_observed=False,upper_state='HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED',
  required_child_count=None,parent_count_is_diagnostic_only=True))
TARGET=dict(sequence=20,prefix='all4_w10_10093750_10109375_recert_r3',interval=[1.009375,1.0109375],
 parent_prefix='all4_w10_10093750_10125000_recert_r3',child_index=1,
 execution_role='failed_child_bisection_lower',dependency_sequence=20,
 dependency_prefix=BINDING['accepted_lower']['prefix'],scientific_binding=BINDING)


def resource_module():
    path=ROOT/RESOURCE_HELPER
    if not path.is_file() or path.stat().st_size!=RESOURCE_HELPER_BYTES:raise RuntimeError('reviewed target-neutral resource helper not visible')
    spec=importlib.util.spec_from_file_location('retained_target_neutral_resource',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def core_module():return resource_module().core_module()
def imported_source_paths():return core_module().imported_source_paths()
def prepare_cpu_selection(root,node,manifest):return resource_module().prepare_cpu_selection(root,node,manifest)


def validate_definition(manifest):
    exact=dict(TARGET,schema=NAME,target_key=KEY,execution_protocol='scheduleurm_seq20_lower2_verifiedfirst_20261101_r1',
        requested_node=None,allowed_nodes=list(NODES),logical_cpu_list=None,scheduler_task_id=None,code_snapshot=SNAPSHOT,
        expected_count=None,startup_order=STARTUP_ORDER,resource_helper=RESOURCE_HELPER.as_posix())
    if any(manifest.get(k)!=v for k,v in exact.items()):raise RuntimeError('new seq20 lower2 target/actual numerical predecessor differs')
    cut=BINDING['real_cut'];scalar=BINDING['scalar']
    if not (cut['accepted_left_max']<1.009375-1e-8 and cut['diagnostic_right_min']>1.009375+1e-8
            and scalar['spectral_match_max_abs']<=1e-8 and scalar['modal_match_max_abs']<=1e-6):raise RuntimeError('unchanged actual midpoint comparison limits differ')
    failed,bisection=BINDING['failed_parent'],BINDING['bisection']
    if (failed['scientific_acceptance'] is not False or failed['maximum_relative_residual']<=1e-7
            or abs(bisection['split']-sum(failed['interval'])/2)>=1e-15 or manifest['interval']!=bisection['lower_interval']
            or manifest['interval'][0]!=failed['interval'][0] or not bisection['lower_first']
            or bisection['shared_midpoint_observed'] or bisection['required_child_count'] is not None):
        raise RuntimeError('only exact failed-child midpoint lower-first with unknown count is released')


def validate_work_order(manifest):
    validate_definition(manifest);core=core_module()
    if (any(manifest.get(k)!=v for k,v in core.SETTINGS.items()) or manifest.get('original_files')!=core.ORIGINAL_FILES
            or manifest.get('scientific_dependencies')!={p.as_posix():v for p,v in core.v3.EXPECTED_HASHES.items()}):raise RuntimeError('retained numerical/resource/source settings differ')
    core.fresh.validate_preparation_binding(manifest.get('admission',{}));run_id=manifest.get('run_id','')
    if re.fullmatch(RUN_PREFIX+r'\d{8}T\d{6}Z',run_id) is None:raise RuntimeError('new exclusive lower2 run identity differs')
    return run_id


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--target',choices=(KEY,),required=True)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--run-id',required=True);parser.add_argument('--scheduler-task-id',required=True);args=parser.parse_args(argv)
    resource_helper=resource_module();core=resource_helper.core_module();fresh,v3=core.fresh,core.v3
    node=fresh.validate_direct_context(socket.gethostname(),os.getuid(),os.getgid(),args.scheduler_task_id);fresh.validate_scheduler_context(args.scheduler_task_id,os.environ)
    if (Path.cwd().resolve()!=ROOT.resolve() or args.manifest.resolve()!=(ROOT/SNAPSHOT/'configs/target.json').resolve()
            or Path(__file__).resolve()!=(ROOT/SNAPSHOT/WORKER_NAME).resolve() or Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve()):raise v3.DirectRunError('fixed new lower2 worker/runtime/path differs')
    with args.manifest.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise v3.DirectRunError('small fixed lower2 manifest required')
    manifest=json.loads(body)
    if validate_work_order(manifest)!=args.run_id:raise v3.DirectRunError('new lower2 manifest/run differs')
    solver=core.imported_source_paths()
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT));v3.verify_dependency_hashes()
    logical,selected,placement=fresh.observe_cpu_placement();locks=fresh.acquire_locks(ROOT,node,selected)
    try:
        admitted=resource_helper.fresh_target_admission(ROOT,node,manifest,logical,selected,placement);os.sched_setaffinity(0,logical)
    except Exception:locks.close();raise
    return core.run_science(ROOT,solver,dict(manifest,admission=admitted),args.run_id,args.scheduler_task_id,node,selected,logical,locks)

if __name__=='__main__':raise SystemExit(main())
