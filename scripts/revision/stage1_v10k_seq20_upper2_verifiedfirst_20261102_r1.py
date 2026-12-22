"""New seq20 upper2 after accepted lower46 and true midpoint1.0109375."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys

NAME='stage1_v10k_seq20_upper2_verifiedfirst_20261102_r1'
ROOT=Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
WORKER_NAME=NAME+'.py';SNAPSHOT='code_snapshots/'+NAME
KEY='seq20_upper2';RUN_PREFIX='seq20_upper2_verifiedfirst_10109375_10125000_r3_scheduleurm_'
CORE_REL=Path('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
RESOURCE_HELPER=Path('code_snapshots/stage1_v10k_four_closure_verifiedfirst_20261030_r1__seq20_lower1/stage1_v10k_four_closure_verifiedfirst_20261030_r1.py')
RESOURCE_HELPER_BYTES=14963;MEMORY_LIMIT=68719476736
NODES=tuple(f'node{i:03d}' for i in range(1,7))
STARTUP_ORDER=['verify_dependency_hashes','observe_cpu_placement','acquire_locks','fresh_target_admission','setaffinity','run_science']
BINDING=json.loads(r'''{"accepted_lower":{"task_id":"t26107","run_id":"seq20_lower2_verifiedfirst_10093750_10109375_r3_scheduleurm_20261101T014843Z","prefix":"all4_w10_10093750_10109375_recert_r3","interval":[1.009375,1.0109375],"observed_count":46,"eigenvalue_min":1.0093976698040044,"eigenvalue_max":1.0108673283946012,"maximum_relative_residual":3.5604020820402133e-9,"main_record":"logs/stage1_v10k_t26107_scientific_child_main_acceptance_20261102_r1.json","independent_record":"logs/stage1_v10k_t26107_scientific_child_independent_acceptance_20261102_r1.json"},"scalar":{"task_id":"t26956","spectral_match_max_abs":4.696509847690322e-11,"modal_match_max_abs":1.5849969514647455e-7,"main_record":"logs/stage1_v10k_seq20_midpoint2_t26956_main_scalar_acceptance_20261102_r1.json","independent_record":"logs/stage1_v10k_seq20_midpoint2_t26956_independent_scalar_acceptance_20261102_r1.json"},"real_cut":{"boundary":1.0109375,"accepted_left_max":1.0108673283946012,"diagnostic_left_neighbor":1.0108673283992176,"diagnostic_right_min":1.0109434486280962,"near_start_count":0,"near_midpoint_count":0,"actual_shared_gap":0.00007612023349490293},"failed_ancestor":{"task_id":"t22203","run_id":"seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z","prefix":"all4_w10_10062500_10125000_recert_r2","interval":[1.00625,1.0125],"scientific_acceptance":false},"failed_parent":{"task_id":"t24653","run_id":"seq20_upper1_verifiedfirst_10093750_10125000_r3_scheduleurm_20261031T090646Z","prefix":"all4_w10_10093750_10125000_recert_r3","interval":[1.009375,1.0125],"observed_diagnostic_count":95,"maximum_relative_residual":1.1981402390501624e-7,"scientific_acceptance":false,"main_record":"logs/sensing_stage1ab_round_status_20261101_r1.json","independent_record":"logs/sensing_t24653_failure_t24652_source_precursor_independent_disposition_20261101_r1.json"},"bisection":{"split":1.0109375,"lower_interval":[1.009375,1.0109375],"upper_interval":[1.0109375,1.0125],"lower_first":true,"shared_midpoint_observed":true,"upper_predecessor_accepted":true,"required_child_count":null,"parent_count_is_diagnostic_only":true}}''')
TARGET=dict(sequence=20,prefix='all4_w10_10109375_10125000_recert_r3',interval=[1.0109375,1.0125],
 parent_prefix='all4_w10_10093750_10125000_recert_r3',child_index=2,
 execution_role='failed_child_bisection_upper_after_actual_midpoint',dependency_sequence=20,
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
    exact=dict(TARGET,schema=NAME,target_key=KEY,execution_protocol='scheduleurm_seq20_upper2_verifiedfirst_20261102_r1',
        requested_node=None,allowed_nodes=list(NODES),logical_cpu_list=None,scheduler_task_id=None,code_snapshot=SNAPSHOT,
        expected_count=None,startup_order=STARTUP_ORDER,resource_helper=RESOURCE_HELPER.as_posix())
    if any(manifest.get(k)!=v for k,v in exact.items()):raise RuntimeError('new seq20 upper2 target/actual numerical predecessor differs')
    cut=BINDING['real_cut'];scalar=BINDING['scalar']
    if not (cut['accepted_left_max']<1.0109375-1e-8 and cut['diagnostic_right_min']>1.0109375+1e-8
            and scalar['spectral_match_max_abs']<=1e-8 and scalar['modal_match_max_abs']<=1e-6):raise RuntimeError('unchanged actual midpoint comparison limits differ')


def validate_work_order(manifest):
    validate_definition(manifest);core=core_module()
    if (any(manifest.get(k)!=v for k,v in core.SETTINGS.items()) or manifest.get('original_files')!=core.ORIGINAL_FILES
            or manifest.get('scientific_dependencies')!={p.as_posix():v for p,v in core.v3.EXPECTED_HASHES.items()}):raise RuntimeError('retained numerical/resource/source settings differ')
    core.fresh.validate_preparation_binding(manifest.get('admission',{}));run_id=manifest.get('run_id','')
    if re.fullmatch(RUN_PREFIX+r'\d{8}T\d{6}Z',run_id) is None:raise RuntimeError('new exclusive upper2 run identity differs')
    return run_id


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--target',choices=(KEY,),required=True)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--run-id',required=True);parser.add_argument('--scheduler-task-id',required=True);args=parser.parse_args(argv)
    resource_helper=resource_module();core=resource_helper.core_module();fresh,v3=core.fresh,core.v3
    node=fresh.validate_direct_context(socket.gethostname(),os.getuid(),os.getgid(),args.scheduler_task_id);fresh.validate_scheduler_context(args.scheduler_task_id,os.environ)
    if (Path.cwd().resolve()!=ROOT.resolve() or args.manifest.resolve()!=(ROOT/SNAPSHOT/'configs/target.json').resolve()
            or Path(__file__).resolve()!=(ROOT/SNAPSHOT/WORKER_NAME).resolve() or Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve()):raise v3.DirectRunError('fixed new upper2 worker/runtime/path differs')
    with args.manifest.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise v3.DirectRunError('small fixed upper1 manifest required')
    manifest=json.loads(body)
    if validate_work_order(manifest)!=args.run_id:raise v3.DirectRunError('new upper2 manifest/run differs')
    solver=core.imported_source_paths()
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT));v3.verify_dependency_hashes()
    logical,selected,placement=fresh.observe_cpu_placement();locks=fresh.acquire_locks(ROOT,node,selected)
    try:
        admitted=resource_helper.fresh_target_admission(ROOT,node,manifest,logical,selected,placement);os.sched_setaffinity(0,logical)
    except Exception:locks.close();raise
    return core.run_science(ROOT,solver,dict(manifest,admission=admitted),args.run_id,args.scheduler_task_id,node,selected,logical,locks)

if __name__=='__main__':raise SystemExit(main())
