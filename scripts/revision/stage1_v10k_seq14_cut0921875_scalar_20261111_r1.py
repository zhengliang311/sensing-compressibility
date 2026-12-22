"""One diagnostic-parent cut query; no eigensolve or accepted-array reread."""
import argparse
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1_v10k_seq14_cut0921875_scalar_20261111_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'logs' / NAME
NODES = tuple('node%03d' % n for n in range(1, 7))
CUT, ATOL = .921875, 1e-8
PARENT = dict(task_id='t30639', run_id='seq14_upper1_counted_20261106_r1_scheduleurm_20261107T004114Z',
    prefix='all4_w10_09187500_09250000_recert_r3', interval=[.91875, .925], observed_diagnostic_count=87,
    maximum_relative_residual=2.326306519521382e-7, scientific_acceptance=False)
LOWER = dict(task_id='t30918', run_id='seq14_lower2_09187500_09218750_r3_scheduleurm_20261110T091131Z',
    prefix='all4_w10_09187500_09218750_recert_r3', interval=[.91875, .921875],
    eigenvalue_max=.9218595916072397,
    acceptance='logs/stage1_v10k_t30918_scientific_child_acceptance_20261111_r1.json',
    independent='logs/stage1_v10k_t30918_child_independent_qualification_20261111_r1.json')
FAILURE = 'logs/stage1_v10k_seq14_t30639_failure_main_20261107_r1.json'
PARENT_PREFIX = ROOT / '.scheduleurm_runs/stage1_v10k' / PARENT['run_id'] / 'staging' / PARENT['prefix']
EXPECTED_METADATA = dict(status='quality_gate_failed', scale_id='tamu_voltage_N10000', system='power',
    subset='L1+L2+L3+L4', layer_count=4, omega=10.0, interval=PARENT['interval'], tol=1e-9,
    max_relative_residual_allowed=1e-7, matrix_shape=[40000, 40000], matrix_nnz=67942238,
    n_eigenpairs=87, relative_residual_max=PARENT['maximum_relative_residual'],
    eigenvalue_min=.9187835661290077, eigenvalue_max=.9249754428095376,
    spectral_contract='parseval_full_lifted_projector_v2',
    backend='slepc-3.14.2-krylovschur-spectrum-slicing', run_finished_utc='2026-11-07T11:09:32Z')


def source_inputs():
    return dict(parent_json=dict(path=str(PARENT_PREFIX) + '.json', max_bytes=65536),
        parent_npz=dict(path=str(PARENT_PREFIX) + '.npz', max_bytes=262144),
        runtime=dict(path=PYTHON.as_posix(), kind='runtime'))


def binding_definition():
    return dict(schema=NAME, root=ROOT.as_posix(), cut=CUT, boundary_exclusion=ATOL,
        failed_diagnostic_parent=PARENT, accepted_lower_reference=LOWER, failure_record=FAILURE,
        files=source_inputs(), expected_parent_metadata=EXPECTED_METADATA,
        runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
        execution=dict(cpu_cores=1, ram_mib=1024, timeout_seconds=300, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        role='DIAGNOSTIC_CUT_GEOMETRY_ONLY', new_upper_expected_count=None,
        new_upper_interval=[CUT, .925], upper_execution_released=False,
        accepted_arrays_read=False, modal_comparison_or_residual_validation=False)


def read_small(row):
    with Path(row['path']).open('rb') as stream:
        body = stream.read(row['max_bytes'] + 1)
    if not 0 < len(body) <= row['max_bytes']:
        raise RuntimeError('fixed original scalar file missing or beyond bound')
    return body


def cut_summary(metadata, eigenvalues, np):
    if any(metadata.get(k) != v for k, v in EXPECTED_METADATA.items()):
        raise RuntimeError('specific failed-parent metadata differs')
    values = np.asarray(eigenvalues)
    if (values.ndim != 1 or len(values) != PARENT['observed_diagnostic_count']
            or values.dtype.kind != 'f' or not np.isfinite(values).all()
            or not np.all(np.diff(values) >= 0)
            or float(values[0]) != metadata['eigenvalue_min']
            or float(values[-1]) != metadata['eigenvalue_max']
            or not (values[0] > PARENT['interval'][0] + ATOL and values[-1] < PARENT['interval'][1] - ATOL)):
        raise RuntimeError('diagnostic parent eigenvalue field differs from its original summary')
    left, right = values[values < CUT], values[values > CUT]
    lower = float(left[-1]) if len(left) else None
    upper = float(right[0]) if len(right) else None
    near = int(np.count_nonzero(np.abs(values - CUT) <= ATOL))
    accepted_max = LOWER['eigenvalue_max']
    geometry = bool(lower is not None and upper is not None and near == 0
        and lower < CUT - ATOL and upper > CUT + ATOL and accepted_max < CUT - ATOL)
    return dict(boundary=CUT, boundary_exclusion=ATOL, failed_parent_left_neighbor=lower,
        failed_parent_right_neighbor=upper, failed_parent_near_cut_count=near,
        failed_parent_minimum_distance_to_cut=float(np.min(np.abs(values - CUT))),
        accepted_lower_max_referenced_not_reread=accepted_max,
        accepted_lower_distance_to_cut=CUT - accepted_max,
        candidate_gap_from_accepted_lower_to_diagnostic_right=None if upper is None else upper - accepted_max,
        diagnostic_parent_left_minus_accepted_lower_max=None if lower is None else lower - accepted_max,
        diagnostic_cut_geometry_passed=geometry, new_upper_expected_count=None,
        actual_new_upper_min=None, actual_new_lower_upper_join_observed=False,
        independent_interval_completeness=False, failed_parent_accepted=False,
        upper_execution_released=False, parent_or_global_energy_promoted=False)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + '\n').encode('utf-8')
    if len(body) > 16384:
        raise RuntimeError('fixed cut report exceeds16KiB')
    with path.open('xb') as stream:
        stream.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true'); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state='FIXED_SEQ14_CUT_PREPARATION_ONLY', cut=CUT))); return 0
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r't\d+', task) is None or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve()
            or any(os.environ.get(k) != '1' for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('fixed Scheduleurm compute-node scalar context required')
    memory = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
    if memory < 1048576 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError('oneCPU/1GiB scalar resources unavailable')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (1024 ** 3, 1024 ** 3))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ('3.10.14', '2.1.3'):
        raise RuntimeError('original scalar runtime differs')
    binding = json.loads(read_small(dict(path=str(SNAPSHOT / (NAME + '.json')), max_bytes=65536)))
    if binding != binding_definition(): raise RuntimeError('fixed installed cut binding differs')
    output = Path(OUTPUT); output.mkdir()
    identity = dict(schema=NAME, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        failed_diagnostic_parent=PARENT, accepted_lower_reference=LOWER, cut=CUT)
    write_new(output / 'intent.json', dict(identity, state='CONSUMED_BEFORE_ONE_DIAGNOSTIC_CUT_READ'))
    inputs = source_inputs(); metadata = json.loads(read_small(inputs['parent_json']))
    with np.load(io.BytesIO(read_small(inputs['parent_npz'])), allow_pickle=False) as archive:
        summary = cut_summary(metadata, archive['eigenvalues'], np)
    report = dict(identity, state='DIAGNOSTIC_CUT_SCALAR_PUBLISHED_NOT_UPPER_RELEASE', summary=summary,
        original_scalar_files={k: v for k, v in inputs.items() if k != 'runtime'},
        array_fields_read=['eigenvalues'], accepted_arrays_read=False, arrays_returned_to_local=False,
        eigensolve_or_residual_validation_or_modal_comparison=False,
        scientific_acceptance=False, independent_review_required=True,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        exit_zero_means_scalar_extraction_completed_not_geometry_or_scientific_acceptance=True)
    write_new(output / 'complete.json', report); print(json.dumps(report, sort_keys=True, allow_nan=False)); return 0


if __name__ == '__main__': raise SystemExit(main())
