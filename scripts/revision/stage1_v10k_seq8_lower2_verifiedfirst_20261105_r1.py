"""One new lower-first child of failed t28714; consumed routes are not replayed."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1_v10k_seq8_lower2_verifiedfirst_20261105_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
WORKER_NAME, SNAPSHOT = NAME + '.py', 'code_snapshots/' + NAME
KEY = 'seq8_lower2_verifiedfirst_09875000_09906250_20261105_r1'
RUN_PREFIX = 'seq8_lower2_verifiedfirst_09875000_09906250_r3_scheduleurm_'
CORE_REL = PurePosixPath('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
RESOURCE_HELPER = PurePosixPath('code_snapshots/stage1_v10k_four_closure_verifiedfirst_20261030_r1__seq20_lower1/stage1_v10k_four_closure_verifiedfirst_20261030_r1.py')
RESOURCE_HELPER_BYTES, MEMORY_LIMIT = 14963, 68719476736
NODES = tuple('node%03d' % i for i in range(1, 7))
STARTUP_ORDER = ['verify_dependency_hashes', 'observe_cpu_placement', 'acquire_locks', 'fresh_target_admission', 'setaffinity', 'run_science']
RELEASE = 'logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json'
PREVIOUS_ATTEMPT = {'task_id': 't28714', 'node': 'node002', 'run_id': 'seq8_lower1_scalar_metadata_continuation_09875000_09937500_r3_scheduleurm_20261104T080638Z', 'failure_record': 'logs/stage1_v10k_t28714_numerical_failure_disposition_20261105_r1.json', 'state': 'CONFIRMED_SOLVE_COMPLETED_BUT_NUMERICAL_RESIDUAL_REJECTED_NOT_ACCEPTED'}
BINDING = {'accepted_lower': {'sequence': 7, 'interval': [0.975, 0.9875], 'observed_count': 267, 'leaf_prefixes': ['all4_w10_09750000_09781250_recert_r5', 'all4_w10_09781250_09812500_recert_r5', 'all4_w10_09812500_09875000_recert_r4'], 'source_record': 'logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json', 'role': 'accepted_three_leaf_replacement_of_seq7_lower_child_not_full_historical_parent'}, 'adjacent_leaf': {'job_id': '19194', 'run_id': 'slot3_09812500_09875000_r4_slurm_20260926T173133Z', 'prefix': 'all4_w10_09812500_09875000_recert_r4', 'interval': [0.98125, 0.9875], 'observed_count': 138, 'eigenvalue_max': 0.9874919969004644, 'source_record': 'logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json'}, 'scalar': {'task_id': None, 'source_record': 'logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json', 'sequence': 7, 'historical_parent_prefix': 'all4_w10_0975_1000', 'spectral_match_max_abs': 3.707824047793906e-10, 'modal_match_max_abs': 7.026588233483011e-7, 'boundary_review_passed': True}, 'real_cut': {'boundary': 0.9875, 'accepted_left_max': 0.9874919969004644, 'historical_diagnostic_right_min': 0.9875264937955898, 'actual_shared_gap': 0.000034496895125357696, 'right_neighbor_role': 'historical_diagnostic_not_new_lower_eigenvalue_or_independent_count'}, 'failed_parent': {'task_id': 't28714', 'node': 'node002', 'run_id': 'seq8_lower1_scalar_metadata_continuation_09875000_09937500_r3_scheduleurm_20261104T080638Z', 'prefix': 'all4_w10_09875000_09937500_recert_r3', 'interval': [0.9875, 0.99375], 'observed_diagnostic_count': 150, 'maximum_relative_residual': 1.0121092259244494e-7, 'solver_exit': 1, 'status': 'quality_gate_failed', 'scientific_acceptance': False, 'main_and_independent_disposition_record': 'logs/stage1_v10k_t28714_numerical_failure_disposition_20261105_r1.json'}, 'bisection': {'split': 0.990625, 'lower_interval': [0.9875, 0.990625], 'upper_interval': [0.990625, 0.99375], 'lower_first': True, 'shared_midpoint_observed': False, 'required_child_count': None, 'parent_count_is_diagnostic_only': True, 'upper_state': 'HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED'}, 'failed_ancestor': {'job_id': '19337', 'node': 'node004', 'run_id': 'seq8_09875000_10000000_r2_slurm_20261009T105808Z', 'prefix': 'all4_w10_09875000_10000000_recert_r2', 'interval': [0.9875, 1], 'observed_diagnostic_count': 326, 'maximum_relative_residual': 5.348962100441869e-7, 'solver_exit': 1, 'status': 'quality_gate_failed', 'scientific_acceptance': False, 'main_record': 'logs/sensing_stage1_new_seq8_failure_observation_20261010_1034_r1.json', 'independent_record': 'logs/stage1_v10k_seq8_19337_new_failure_independent_qualification_20261010_r1.json'}, 'outer_upper': {'interval': [0.99375, 1], 'state': 'HOLD_UNTIL_INNER_REPLACEMENT_SUBTREE_ACCEPTED_AND_REAL_OUTER_MIDPOINT_REVIEWED'}}
TARGET = dict(sequence=8, prefix='all4_w10_09875000_09906250_recert_r3', interval=[.9875, .990625],
    parent_prefix=BINDING['failed_parent']['prefix'], child_index=1, execution_role='failed_child_bisection_lower',
    dependency_sequence=7, dependency_prefix=BINDING['adjacent_leaf']['prefix'], scientific_binding=BINDING)


def resource_module():
    path = Path(ROOT / RESOURCE_HELPER)
    if not path.is_file() or path.stat().st_size != RESOURCE_HELPER_BYTES:
        raise RuntimeError('reviewed target-neutral resource helper not visible')
    spec = importlib.util.spec_from_file_location('seq8_retained_resource_only', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def core_module(): return resource_module().core_module()
def imported_source_paths(): return core_module().imported_source_paths()
def prepare_cpu_selection(root, node, manifest): return resource_module().prepare_cpu_selection(root, node, manifest)


def validate_definition(manifest):
    exact = dict(TARGET, schema=NAME, target_key=KEY, execution_protocol='scheduleurm_seq8_lower2_verifiedfirst_20261105_r1',
        requested_node=None, allowed_nodes=list(NODES), logical_cpu_list=None, scheduler_task_id=None,
        code_snapshot=SNAPSHOT, expected_count=None, startup_order=STARTUP_ORDER, resource_helper=RESOURCE_HELPER.as_posix(),
        failed_previous_attempt=PREVIOUS_ATTEMPT)
    if any(manifest.get(key) != value for key, value in exact.items()):
        raise RuntimeError('new seq8 lower target/own starting predecessor differs')
    cut, scalar, split, failed = (BINDING[key] for key in ('real_cut', 'scalar', 'bisection', 'failed_parent'))
    if not (cut['accepted_left_max'] < .9875 - 1e-8 and cut['historical_diagnostic_right_min'] > .9875 + 1e-8
            and scalar['spectral_match_max_abs'] <= 1e-8 and scalar['modal_match_max_abs'] <= 1e-6
            and scalar['boundary_review_passed']):
        raise RuntimeError('original seq7 start cut or unchanged spectral/modal limits differ')
    if (failed['scientific_acceptance'] is not False or failed['maximum_relative_residual'] <= 1e-7
            or abs(split['split'] - sum(failed['interval']) / 2) >= 1e-15
            or manifest['interval'] != split['lower_interval'] or manifest['interval'][0] != failed['interval'][0]
            or not split['lower_first'] or split['shared_midpoint_observed'] or split['required_child_count'] is not None):
        raise RuntimeError('only the exact failed t28714 lower-first midpoint child is released')


def validate_work_order(manifest):
    validate_definition(manifest); core = core_module()
    if (any(manifest.get(key) != value for key, value in core.SETTINGS.items())
            or manifest.get('original_files') != core.ORIGINAL_FILES
            or manifest.get('scientific_dependencies') != {p.as_posix(): value for p, value in core.v3.EXPECTED_HASHES.items()}):
        raise RuntimeError('retained numerical/resource/source settings differ')
    core.fresh.validate_preparation_binding(manifest.get('admission', {}))
    run_id = manifest.get('run_id', '')
    if re.fullmatch(RUN_PREFIX + r'\d{8}T\d{6}Z', run_id) is None:
        raise RuntimeError('new exclusive seq8 lower run identity differs')
    return run_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=(KEY,), required=True); parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--run-id', required=True); parser.add_argument('--scheduler-task-id', required=True); args = parser.parse_args(argv)
    helper = resource_module(); core = helper.core_module(); fresh, v3 = core.fresh, core.v3; root = Path(ROOT)
    node = fresh.validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id, os.environ)
    if (Path.cwd().resolve() != root.resolve() or args.manifest.resolve() != (root / SNAPSHOT / 'configs/target.json').resolve()
            or Path(__file__).resolve() != (root / SNAPSHOT / WORKER_NAME).resolve()
            or Path(sys.executable).resolve() != v3.PYTHON_BIN.resolve()):
        raise v3.DirectRunError('fixed new seq8 lower worker/runtime/path differs')
    with args.manifest.open('rb') as stream: body = stream.read(65537)
    if not 0 < len(body) <= 65536: raise v3.DirectRunError('small fixed seq8 lower manifest required')
    manifest = json.loads(body)
    if validate_work_order(manifest) != args.run_id: raise v3.DirectRunError('new seq8 lower manifest/run differs')
    solver = core.imported_source_paths()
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
