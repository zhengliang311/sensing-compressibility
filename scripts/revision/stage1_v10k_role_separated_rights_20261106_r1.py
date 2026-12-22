"""Only seq10/12/14 new right slices; adverse historical references stay adverse."""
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

NAME = 'stage1_v10k_role_separated_rights_20261106_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
WORKER_NAME = NAME + '.py'
ENTRY_NAME = 'stage1_v10k_counted_slice_entry_20261106_r1.py'
COUNT_NAME = 'stage1_v10k_supported_count_solver_20261105_r1.py'
CORE_REL = PurePosixPath('code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py')
RESOURCE_HELPER = PurePosixPath('code_snapshots/stage1_v10k_four_closure_verifiedfirst_20261030_r1__seq20_lower1/stage1_v10k_four_closure_verifiedfirst_20261030_r1.py')
RESOURCE_HELPER_BYTES, MEMORY_LIMIT = 14963, 68719476736
NODES = tuple('node%03d' % i for i in range(1, 7))
STARTUP_ORDER = ['verify_dependency_hashes', 'observe_cpu_placement', 'acquire_locks', 'fresh_target_admission', 'setaffinity', 'run_science']
ROLE_AUTHORITY = 'logs/stage1_v10k_seq10_12_14_reference_role_human_authority_20261105_r1.json'
COUNT_REVIEW = 'logs/stage1_v10k_supported_count_solver_20261105_r1_source_independent_review.json'
WORKORDER = 'logs/stage1_v10k_seq10_12_14_supported_count_integration_workorder_20261105_r1.json'
SCALAR_MAIN = 'logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json'
SCALAR_INDEPENDENT = 'logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json'
MIDPOINT_MAIN = 'logs/stage1_v10k_three_closure_scalars_main_disposition_20261030_r1.json'
MIDPOINT_INDEPENDENT = 'logs/stage1_v10k_three_closure_scalars_independent_disposition_20261030_r1.json'


def target(sequence, key, coordinate, interval, parent, left_id, left_prefix, left_interval,
        count, left_max, scalar_task, historical_right, spectral, modal, scalar_main, scalar_independent):
    binding = dict(accepted_lower=dict(task_id=left_id, prefix=left_prefix, interval=left_interval,
        observed_count=count, eigenvalue_max=left_max, source_record=WORKORDER, acceptance_repeated=False),
        scalar=dict(task_id=scalar_task, spectral_match_max_abs=spectral, modal_match_max_abs=modal,
            original_modal_atol=1e-6, original_modal_comparison_passed=False,
            old_adverse_result_preserved=True, main_record=scalar_main, independent_record=scalar_independent),
        real_cut=dict(boundary=interval[0], accepted_left_max=left_max, historical_right_min=historical_right,
            near_start_count=0, near_midpoint_count=0, geometry_passed=True, source_record=scalar_main,
            new_right_neighbor_observed=False, expected_right_count=None),
        reference_role=dict(authority=ROLE_AUTHORITY, failed_historical_parent_role='DIAGNOSTIC_ONLY',
            historical_per_mode_reproducibility_claimed=False, old_modal_atol=1e-6,
            old_modal_match_max_abs=modal, old_modal_comparison_passed=False, old_adverse_result_preserved=True),
        count_scope=dict(source_review=COUNT_REVIEW, expected_count=None, independent_of_nconv=False,
            absolute_endpoint_inertias_observed=False, endpoint_perturbation_stability_observed=False,
            endpoint_factorization_nonsingularity_independently_observed=False))
    return dict(sequence=sequence, prefix='all4_w10_' + coordinate + '_recert_r3', interval=interval,
        parent_prefix=parent, child_index=2, execution_role='new_right_with_authorized_diagnostic_reference_and_conditional_count',
        dependency_sequence=sequence-1 if sequence != 14 else 14, dependency_prefix=left_prefix,
        run_prefix=key + '_counted_20261106_r1_scheduleurm_', scientific_binding=binding)


TARGETS = {
 'seq10_right': target(10, 'seq10_right', '10187500_10250000', [1.01875, 1.025], 'all4_w10_10125_10250',
    '19347', 'all4_w10_10125000_10187500_recert_r2', [1.0125, 1.01875], 202, 1.0187479148360024,
    't19720', 1.0187659519458199, 6.676637021030274e-11, 1.4509664816308998e-6, SCALAR_MAIN, SCALAR_INDEPENDENT),
 'seq12_right': target(12, 'seq12_right', '10312500_10375000', [1.03125, 1.0375], 'all4_w10_10250_10375',
    '19372', 'all4_w10_10250000_10312500_recert_r2', [1.025, 1.03125], 246, 1.0312483840855275,
    't19721', 1.0312725156697309, 3.554097016689184e-10, 1.1865298037427863e-6, SCALAR_MAIN, SCALAR_INDEPENDENT),
 'seq14_upper1': target(14, 'seq14_upper1', '09187500_09250000', [.91875, .925], 'all4_w10_09125000_09250000_recert_r2',
    't23093', 'all4_w10_09125000_09187500_recert_r3', [.9125, .91875], 81, .9187147461382162,
    't23151', .9187835661290077, 2.2013679767951544e-10, 1.6428476135033065e-6, MIDPOINT_MAIN, MIDPOINT_INDEPENDENT),
}


def definition(key):
    value = copy.deepcopy(TARGETS[key]); value.pop('run_prefix')
    value.update(schema=NAME, target_key=key, execution_protocol='scheduleurm_' + key + '_conditional_count_20261106_r1',
        requested_node=None, allowed_nodes=list(NODES), logical_cpu_list=None, scheduler_task_id=None,
        code_snapshot='code_snapshots/' + NAME + '__' + key, expected_count=None, startup_order=STARTUP_ORDER,
        resource_helper=RESOURCE_HELPER.as_posix(), counted_entry=ENTRY_NAME, counted_solver=COUNT_NAME)
    return value


def validate_definition(manifest):
    key = manifest.get('target_key')
    if key not in TARGETS or any(manifest.get(k) != value for k, value in definition(key).items()):
        raise RuntimeError('only the three exact new role-separated right targets are released')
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
    if not path.is_file() or not (path.parent / COUNT_NAME).is_file():
        raise RuntimeError('new counted entry or reviewed solver segment is not installed')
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
    snapshot = 'code_snapshots/' + NAME + '__' + args.target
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
