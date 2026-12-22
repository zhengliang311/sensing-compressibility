"""One new seq14 lower child, retaining its original method and adverse reference."""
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

NAME = 'stage1_v10k_seq14_lower2_20261110_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
WORKER_NAME = NAME + '.py'
ENTRY_NAME = 'stage1_v10k_seq14_lower2_counted_entry_20261110_r1.py'
SOLVER_NAME = ENTRY_NAME
SNAPSHOT = 'code_snapshots/' + NAME
KEY = 'seq14_lower2_09187500_09218750_20261110_r1'
RUN_PREFIX = 'seq14_lower2_09187500_09218750_r3_scheduleurm_'
COUNT_REL = PurePosixPath('code_snapshots/stage1_v10k_role_separated_rights_20261106_r1__seq14_upper1/stage1_v10k_supported_count_solver_20261105_r1.py')
CORE_REL = PurePosixPath('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
RESOURCE_HELPER = PurePosixPath('code_snapshots/stage1_v10k_four_closure_verifiedfirst_20261030_r1__seq20_lower1/stage1_v10k_four_closure_verifiedfirst_20261030_r1.py')
RESOURCE_HELPER_BYTES, MEMORY_LIMIT = 14963, 68719476736
NODES = tuple('node%03d' % i for i in range(1, 7))
STARTUP_ORDER = ['verify_dependency_hashes', 'observe_cpu_placement', 'acquire_locks', 'fresh_target_admission', 'setaffinity', 'run_science']
BINDING = json.loads(r'''{"accepted_lower":{"acceptance_repeated":false,"eigenvalue_max":0.9187147461382162,"interval":[0.9125,0.91875],"observed_count":81,"prefix":"all4_w10_09125000_09187500_recert_r3","source_record":"logs/stage1_v10k_seq10_12_14_supported_count_integration_workorder_20261105_r1.json","task_id":"t23093"},"count_scope":{"absolute_endpoint_inertias_observed":false,"endpoint_factorization_nonsingularity_independently_observed":false,"endpoint_perturbation_stability_observed":false,"expected_count":null,"independent_of_nconv":false,"source_review":"logs/stage1_v10k_supported_count_solver_20261105_r1_source_independent_review.json"},"real_cut":{"accepted_left_max":0.9187147461382162,"boundary":0.91875,"expected_right_count":null,"geometry_passed":true,"historical_right_min":0.9187835661290077,"near_midpoint_count":0,"near_start_count":0,"new_right_neighbor_observed":false,"source_record":"logs/stage1_v10k_three_closure_scalars_main_disposition_20261030_r1.json"},"reference_role":{"authority":"logs/stage1_v10k_seq10_12_14_reference_role_human_authority_20261105_r1.json","failed_historical_parent_role":"DIAGNOSTIC_ONLY","historical_per_mode_reproducibility_claimed":false,"old_adverse_result_preserved":true,"old_modal_atol":0.000001,"old_modal_comparison_passed":false,"old_modal_match_max_abs":0.0000016428476135033065},"scalar":{"independent_record":"logs/stage1_v10k_three_closure_scalars_independent_disposition_20261030_r1.json","main_record":"logs/stage1_v10k_three_closure_scalars_main_disposition_20261030_r1.json","modal_match_max_abs":0.0000016428476135033065,"old_adverse_result_preserved":true,"original_modal_atol":0.000001,"original_modal_comparison_passed":false,"spectral_match_max_abs":2.2013679767951544e-10,"task_id":"t23151"},"failed_parent":{"task_id":"t30639","node":"node002","run_id":"seq14_upper1_counted_20261106_r1_scheduleurm_20261107T004114Z","prefix":"all4_w10_09187500_09250000_recert_r3","interval":[0.91875,0.925],"maximum_relative_residual":2.326306519521382e-7,"observed_diagnostic_count":87,"solver_exit":1,"status":"quality_gate_failed","scientific_acceptance":false,"main_record":"logs/stage1_v10k_seq14_t30639_failure_main_20261107_r1.json","independent_record":"logs/stage1_v10k_seq14_t30639_terminal_failure_independent_qualification_20261107_r1.json"},"bisection":{"split":0.921875,"lower_interval":[0.91875,0.921875],"upper_interval":[0.921875,0.925],"lower_first":true,"shared_midpoint_observed":false,"required_child_count":null,"parent_count_is_diagnostic_only":true,"upper_state":"HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED"}}''')
FAILED = BINDING['failed_parent']
TARGET = json.loads(r'''{"sequence":14,"prefix":"all4_w10_09187500_09218750_recert_r3","interval":[0.91875,0.921875],"parent_prefix":"all4_w10_09187500_09250000_recert_r3","child_index":1,"execution_role":"new_lower_child_of_residual_failed_seq14_upper1","dependency_sequence":14,"dependency_prefix":"all4_w10_09125000_09187500_recert_r3","scientific_binding":{"accepted_lower":{"acceptance_repeated":false,"eigenvalue_max":0.9187147461382162,"interval":[0.9125,0.91875],"observed_count":81,"prefix":"all4_w10_09125000_09187500_recert_r3","source_record":"logs/stage1_v10k_seq10_12_14_supported_count_integration_workorder_20261105_r1.json","task_id":"t23093"},"count_scope":{"absolute_endpoint_inertias_observed":false,"endpoint_factorization_nonsingularity_independently_observed":false,"endpoint_perturbation_stability_observed":false,"expected_count":null,"independent_of_nconv":false,"source_review":"logs/stage1_v10k_supported_count_solver_20261105_r1_source_independent_review.json"},"real_cut":{"accepted_left_max":0.9187147461382162,"boundary":0.91875,"expected_right_count":null,"geometry_passed":true,"historical_right_min":0.9187835661290077,"near_midpoint_count":0,"near_start_count":0,"new_right_neighbor_observed":false,"source_record":"logs/stage1_v10k_three_closure_scalars_main_disposition_20261030_r1.json"},"reference_role":{"authority":"logs/stage1_v10k_seq10_12_14_reference_role_human_authority_20261105_r1.json","failed_historical_parent_role":"DIAGNOSTIC_ONLY","historical_per_mode_reproducibility_claimed":false,"old_adverse_result_preserved":true,"old_modal_atol":0.000001,"old_modal_comparison_passed":false,"old_modal_match_max_abs":0.0000016428476135033065},"scalar":{"independent_record":"logs/stage1_v10k_three_closure_scalars_independent_disposition_20261030_r1.json","main_record":"logs/stage1_v10k_three_closure_scalars_main_disposition_20261030_r1.json","modal_match_max_abs":0.0000016428476135033065,"old_adverse_result_preserved":true,"original_modal_atol":0.000001,"original_modal_comparison_passed":false,"spectral_match_max_abs":2.2013679767951544e-10,"task_id":"t23151"},"failed_parent":{"task_id":"t30639","node":"node002","run_id":"seq14_upper1_counted_20261106_r1_scheduleurm_20261107T004114Z","prefix":"all4_w10_09187500_09250000_recert_r3","interval":[0.91875,0.925],"maximum_relative_residual":2.326306519521382e-7,"observed_diagnostic_count":87,"solver_exit":1,"status":"quality_gate_failed","scientific_acceptance":false,"main_record":"logs/stage1_v10k_seq14_t30639_failure_main_20261107_r1.json","independent_record":"logs/stage1_v10k_seq14_t30639_terminal_failure_independent_qualification_20261107_r1.json"},"bisection":{"split":0.921875,"lower_interval":[0.91875,0.921875],"upper_interval":[0.921875,0.925],"lower_first":true,"shared_midpoint_observed":false,"required_child_count":null,"parent_count_is_diagnostic_only":true,"upper_state":"HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED"}}}''')
TARGETS = {KEY: dict(TARGET, run_prefix=RUN_PREFIX)}


def definition(key):
    if key != KEY: raise RuntimeError('only one new seq14 lower child is released')
    value = copy.deepcopy(TARGET)
    value.update(schema=NAME, target_key=KEY, execution_protocol='scheduleurm_seq14_lower2_20261110_r1',
        requested_node=None, allowed_nodes=list(NODES), logical_cpu_list=None, scheduler_task_id=None,
        code_snapshot=SNAPSHOT, expected_count=None, startup_order=STARTUP_ORDER,
        resource_helper=RESOURCE_HELPER.as_posix(), counted_entry=ENTRY_NAME, counted_solver=COUNT_REL.as_posix(),
        failed_previous_attempt=FAILED,
        human_direction='logs/sensing_stage1ab_parallel_continuation_20261110_r2.json',workorder='logs/stage1_v10k_two_lower_workorder_20261110_r1.json')
    return value


def validate_definition(manifest):
    key = manifest.get('target_key')
    if key not in TARGETS or any(manifest.get(k) != value for k, value in definition(key).items()):
        raise RuntimeError('only the fixed new seq14 lower identity and lineage are released')
    left, cut, scalar = (manifest['scientific_binding'][k] for k in ('accepted_lower', 'real_cut', 'scalar'))
    if not (left['interval'][1] == cut['boundary'] == manifest['interval'][0]
            and cut['accepted_left_max'] < cut['boundary']-1e-8
            and cut['historical_right_min'] > cut['boundary']+1e-8
            and scalar['spectral_match_max_abs'] <= 1e-8
            and scalar['modal_match_max_abs'] > 1e-6 and scalar['original_modal_comparison_passed'] is False):
        raise RuntimeError('actual accepted-left cut or retained adverse comparison differs')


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
