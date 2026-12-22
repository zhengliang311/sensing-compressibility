"""One new seq14 upper child, retaining its original method and adverse reference."""
from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1_v10k_seq14_upper2_20261112_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
WORKER_NAME = NAME + '.py'
ENTRY_NAME = 'stage1_v10k_seq14_upper2_counted_entry_20261112_r1.py'
SOLVER_NAME = ENTRY_NAME
SNAPSHOT = 'code_snapshots/' + NAME
KEY = 'seq14_upper2_09218750_09250000_20261112_r1'
RUN_PREFIX = 'seq14_upper2_interface_09218750_09250000_r3_scheduleurm_'
COUNT_REL = PurePosixPath('code_snapshots/stage1_v10k_role_separated_rights_20261106_r1__seq14_upper1/stage1_v10k_supported_count_solver_20261105_r1.py')
CORE_REL = PurePosixPath('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
RESOURCE_HELPER = PurePosixPath('code_snapshots/stage1_v10k_four_closure_verifiedfirst_20261030_r1__seq20_lower1/stage1_v10k_four_closure_verifiedfirst_20261030_r1.py')
RESOURCE_HELPER_BYTES, MEMORY_LIMIT = 14963, 68719476736
NODES = tuple('node%03d' % i for i in range(1, 7))
STARTUP_ORDER = ['verify_dependency_hashes', 'observe_cpu_placement', 'acquire_locks', 'fresh_target_admission', 'setaffinity', 'run_science']
BINDING = json.loads(r'''{"accepted_lower":{"task_id":"t30918","node":"node003","run_id":"seq14_lower2_09187500_09218750_r3_scheduleurm_20261110T091131Z","prefix":"all4_w10_09187500_09218750_recert_r3","interval":[0.91875,0.921875],"observed_count":43,"eigenvalue_max":0.9218595916072397,"main_record":"logs/stage1_v10k_t30918_scientific_child_acceptance_20261111_r1.json","independent_record":"logs/stage1_v10k_t30918_child_independent_qualification_20261111_r1.json","acceptance_repeated":false},"count_scope":{"absolute_endpoint_inertias_observed":false,"endpoint_factorization_nonsingularity_independently_observed":false,"endpoint_perturbation_stability_observed":false,"expected_count":null,"independent_of_nconv":false,"source_review":"logs/stage1_v10k_supported_count_solver_20261105_r1_source_independent_review.json"},"real_cut":{"boundary":0.921875,"accepted_left_max":0.9218595916072397,"historical_right_min":0.9219279644261584,"near_midpoint_count":0,"geometry_passed":true,"new_right_neighbor_observed":false,"expected_right_count":null,"source_record":"logs/stage1_v10k_seq14_cut0921875_scalar_20261111_r1_terminal_independent_qualification.json"},"diagnostic_cut":{"task_id":"t30929","node":"node006","cut":0.921875,"boundary_exclusion":1e-8,"accepted_lower_distance":0.00001540839276026329,"diagnostic_right_distance":0.000052964426158430555,"candidate_gap":0.00006837281891869385,"original":"logs/stage1_v10k_seq14_cut0921875_scalar_20261111_r1_originals/complete.json","main_record":"logs/sensing_three_prerequisites_terminal_acceptance_20261111_r1.json","independent_record":"logs/stage1_v10k_seq14_cut0921875_scalar_20261111_r1_terminal_independent_qualification.json","scope":"DIAGNOSTIC_CUT_SCALAR_ONLY"},"reference_role":{"authority":"logs/stage1_v10k_seq10_12_14_reference_role_human_authority_20261105_r1.json","failed_historical_parent_role":"DIAGNOSTIC_ONLY","historical_per_mode_reproducibility_claimed":false,"old_adverse_result_preserved":true,"old_modal_atol":0.000001,"old_modal_comparison_passed":false,"old_modal_match_max_abs":0.0000016428476135033065},"historical_scalar":{"independent_record":"logs/stage1_v10k_three_closure_scalars_independent_disposition_20261030_r1.json","main_record":"logs/stage1_v10k_three_closure_scalars_main_disposition_20261030_r1.json","modal_match_max_abs":0.0000016428476135033065,"old_adverse_result_preserved":true,"original_modal_atol":0.000001,"original_modal_comparison_passed":false,"spectral_match_max_abs":2.2013679767951544e-10,"task_id":"t23151"},"failed_parent":{"task_id":"t30639","node":"node002","run_id":"seq14_upper1_counted_20261106_r1_scheduleurm_20261107T004114Z","prefix":"all4_w10_09187500_09250000_recert_r3","interval":[0.91875,0.925],"maximum_relative_residual":2.326306519521382e-7,"observed_diagnostic_count":87,"solver_exit":1,"status":"quality_gate_failed","scientific_acceptance":false,"main_record":"logs/stage1_v10k_seq14_t30639_failure_main_20261107_r1.json","independent_record":"logs/stage1_v10k_seq14_t30639_terminal_failure_independent_qualification_20261107_r1.json"},"bisection":{"split":0.921875,"lower_interval":[0.91875,0.921875],"upper_interval":[0.921875,0.925],"lower_first":true,"lower_scientifically_accepted":true,"diagnostic_cut_observed":true,"actual_new_lower_upper_join_observed":false,"required_child_count":null,"parent_count_is_diagnostic_only":true,"upper_state":"NEW_UPPER_REQUIRES_SEPARATE_REVIEW_AND_FRESH_ADMISSION"}}''')
# The retained receipt calls this the preceding comparison, not the new cut.
BINDING['scalar'] = copy.deepcopy(BINDING['historical_scalar'])
INTERFACE_FAILURE = json.loads(r'''{"task_id":"t30933","node":"node002","run_id":"seq14_upper2_09218750_09250000_r3_scheduleurm_20261111T124951Z","prefix":"all4_w10_09218750_09250000_recert_r3","interval":[0.921875,0.925],"status":"CONFIRMED_PRE_SOLVER_METADATA_INTERFACE_FAILURE","exception":"KeyError: 'scalar'","solver_launched":false,"new_numerical_result":false,"scientific_acceptance":false,"receipt":"logs/stage1_v10k_seq14_upper2_20261111_r1.dispatch.receipt.json","interpretation":"logs/stage1_v10k_t30933_failure_interpretation_20261111_r1.json","round_status":"logs/sensing_stage1ab_round_status_20261111_r2.json"}''')
FAILED = BINDING['failed_parent']
TARGET = dict(json.loads(r'''{"sequence":14,"prefix":"all4_w10_09218750_09250000_recert_r3","interval":[0.921875,0.925],"parent_prefix":"all4_w10_09187500_09250000_recert_r3","child_index":2,"execution_role":"new_upper_child_after_accepted_seq14_lower2_and_diagnostic_cut","dependency_sequence":14,"dependency_prefix":"all4_w10_09187500_09218750_recert_r3"}'''), scientific_binding=BINDING)
TARGETS = {KEY: dict(TARGET, run_prefix=RUN_PREFIX)}


def definition(key):
    if key != KEY: raise RuntimeError('only one new seq14 upper child is released')
    value = copy.deepcopy(TARGET)
    value.update(schema=NAME, target_key=KEY, execution_protocol='scheduleurm_seq14_upper2_20261112_r1',
        requested_node=None, allowed_nodes=list(NODES), logical_cpu_list=None, scheduler_task_id=None,
        code_snapshot=SNAPSHOT, expected_count=None, startup_order=STARTUP_ORDER,
        resource_helper=RESOURCE_HELPER.as_posix(), counted_entry=ENTRY_NAME, counted_solver=COUNT_REL.as_posix(),
        failed_previous_attempt=INTERFACE_FAILURE,
        human_direction='logs/stage1_v10k_seq14_upper2_interface_continuation_authority_20261112_r1.json',workorder='logs/stage1_v10k_seq14_upper2_20261112_r1_workorder.json')
    return value


def validate_definition(manifest):
    key = manifest.get('target_key')
    if key not in TARGETS or any(manifest.get(k) != value for k, value in definition(key).items()):
        raise RuntimeError('only the fixed new seq14 upper identity and lineage are released')
    if (manifest['scientific_binding']['scalar'] != manifest['scientific_binding']['historical_scalar']
            or manifest['scientific_binding']['scalar']['task_id'] != 't23151'):
        raise RuntimeError('shared receipt must name the actual historical comparison t23151')
    left, cut, diagnostic = (manifest['scientific_binding'][k] for k in ('accepted_lower', 'real_cut', 'diagnostic_cut'))
    if not (left['interval'][1] == cut['boundary'] == diagnostic['cut'] == manifest['interval'][0]
            and cut['accepted_left_max'] == left['eigenvalue_max'] < cut['boundary']-1e-8
            and cut['historical_right_min'] > cut['boundary']+1e-8
            and cut['near_midpoint_count'] == 0 and diagnostic['boundary_exclusion'] == 1e-8
            and cut['new_right_neighbor_observed'] is False and cut['expected_right_count'] is None
            and manifest['scientific_binding']['bisection']['actual_new_lower_upper_join_observed'] is False):
        raise RuntimeError('accepted lower or diagnostic cut differs; new upper endpoint/count remain unobserved')


def resource_module():
    path = Path(ROOT / RESOURCE_HELPER)
    if not path.is_file() or path.stat().st_size != RESOURCE_HELPER_BYTES:
        raise RuntimeError('reviewed target-neutral resource helper not visible')
    spec = importlib.util.spec_from_file_location('right_count_resource_only', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def core_module(): return resource_module().core_module()


def imported_source_paths():
    core_module().imported_source_paths()
    path = Path(__file__).resolve().parent / ENTRY_NAME
    if not path.is_file() or not Path(ROOT / COUNT_REL).is_file():
        raise RuntimeError('new counted entry or original installed count segment is not visible')
    return path


def prepare_cpu_selection(root, node, manifest):
    return resource_module().prepare_cpu_selection(root, node, manifest)


def validate_work_order(manifest):
    validate_definition(manifest); core = core_module()
    if (any(manifest.get(key) != value for key, value in core.SETTINGS.items())
            or manifest.get('original_files') != core.ORIGINAL_FILES
            or manifest.get('scientific_dependencies') != {p.as_posix(): v for p, v in core.v3.EXPECTED_HASHES.items()}):
        raise RuntimeError('original numerical/resource/source settings differ')
    core.fresh.validate_preparation_binding(manifest.get('admission', {}))
    run_id = manifest.get('run_id', '')
    if re.fullmatch(TARGETS[manifest['target_key']]['run_prefix'] + r'\d{8}T\d{6}Z', run_id) is None:
        raise RuntimeError('new unique right-slice run identity differs')
    return run_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=tuple(TARGETS), required=True)
    parser.add_argument('--manifest', type=Path, required=True); parser.add_argument('--run-id', required=True)
    parser.add_argument('--scheduler-task-id', required=True); args = parser.parse_args(argv)
    helper = resource_module(); core = helper.core_module(); fresh, v3 = core.fresh, core.v3; root = Path(ROOT)
    node = fresh.validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id, os.environ)
    snapshot = SNAPSHOT
    if (Path.cwd().resolve() != root.resolve() or args.manifest.resolve() != (root/snapshot/'configs/target.json').resolve()
            or Path(__file__).resolve() != (root/snapshot/WORKER_NAME).resolve()
            or Path(sys.executable).resolve() != v3.PYTHON_BIN.resolve()):
        raise v3.DirectRunError('fixed new right worker/runtime/path differs')
    with args.manifest.open('rb') as stream: body = stream.read(65537)
    if not 0 < len(body) <= 65536: raise v3.DirectRunError('small right-slice manifest required')
    manifest = json.loads(body)
    if manifest.get('target_key') != args.target or validate_work_order(manifest) != args.run_id:
        raise v3.DirectRunError('new right manifest/run differs')
    solver = imported_source_paths()
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT)); v3.verify_dependency_hashes()
    logical, selected, placement = fresh.observe_cpu_placement(); locks = fresh.acquire_locks(root, node, selected)
    try:
        admitted = helper.fresh_target_admission(root, node, manifest, logical, selected, placement)
        os.sched_setaffinity(0, logical)
    except Exception: locks.close(); raise
    return core.run_science(root, solver, dict(manifest, admission=admitted), args.run_id, args.scheduler_task_id,
        node, selected, logical, locks)


if __name__ == '__main__': raise SystemExit(main())
