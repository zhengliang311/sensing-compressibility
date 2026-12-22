"""One new lower-child/failed-parent scalar comparison at 1.0109375."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1_v10k_seq20_midpoint2_20261102_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
SNAPSHOT = ROOT / 'code_snapshots' / NAME
BINDING = SNAPSHOT / (NAME + '.json')
OUTPUT = ROOT / 'logs' / NAME
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
ORIGINAL = ROOT / 'code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py'
TREE = ROOT / 'code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py'
NODES = tuple('node%03d' % i for i in range(1, 7))
SPLIT = 1.0109375
MEMORY_BYTES = 1024**3
LOWER = dict(task_id='t26107', run_id='seq20_lower2_verifiedfirst_10093750_10109375_r3_scheduleurm_20261101T014843Z',
    prefix='all4_w10_10093750_10109375_recert_r3', interval=[1.009375, SPLIT], observed_count=46,
    eigenvalue_min=1.0093976698040044, eigenvalue_max=1.0108673283946012,
    maximum_relative_residual=3.5604020820402133e-9, expected_count=None)
PARENT = dict(task_id='t24653', run_id='seq20_upper1_verifiedfirst_10093750_10125000_r3_scheduleurm_20261031T090646Z',
    prefix='all4_w10_10093750_10125000_recert_r3', interval=[1.009375, 1.0125], observed_diagnostic_count=95,
    eigenvalue_min=1.0093976698099987, eigenvalue_max=1.0124817190073736,
    maximum_relative_residual=1.1981402390501624e-7, scientific_acceptance=False)
RULES = dict(boundary_exclusion=1e-8, spectral_atol=1e-8, modal_atol=1e-6,
    residual_gate_unchanged_not_recomputed=1e-7)


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module


def source_files():
    lower = ROOT / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2' / LOWER['prefix']
    parent = ROOT / '.scheduleurm_runs/stage1_v10k' / PARENT['run_id'] / 'staging' / PARENT['prefix']
    return {role + '_' + kind: dict(path=str(prefix) + '.' + kind, max_bytes=65536 if kind == 'json' else 262144)
        for role, prefix in (('lower', lower), ('parent', parent)) for kind in ('json', 'npz')}


def validate_binding(binding, original):
    original.same(binding, dict(schema=NAME, root=str(ROOT), sequence=20, split=SPLIT,
        accepted_lower=LOWER, failed_parent=PARENT, files=source_files(), numerical_rules=RULES), 'new midpoint2 scientific sources')
    original.require(binding['common_identity'] == dict(original.IDENTITY, tol=1e-9), 'original operator/settings differ')
    original.require(binding['runtime'] == dict(python_executable=str(PYTHON), python_version='3.10.14', numpy_version='2.1.3'), 'original scalar runtime differs')
    original.require(binding['original_sources'] == dict(comparator=str(ORIGINAL), tree=str(TREE), tree_existing_observed_bytes=18217), 'installed pure helpers differ')
    original.close(float(binding['parseval_total_energy']), original.PARSEVAL_TOTAL, 'original Parseval total', 1e-9)


def read_scalar_sources(binding, *, original, tree, read=None):
    """Compute node only: existing mode scalars, never eigenvectors or new residuals."""
    read = tree.read_small if read is None else read
    arrays, summaries = {}, {}
    for role, item in (('lower', LOWER), ('parent', PARENT)):
        summary = json.loads(read(binding['files'][role + '_json']))
        original.same(summary, dict(binding['common_identity'], interval=item['interval'],
            status='complete' if role == 'lower' else 'quality_gate_failed',
            n_eigenpairs=item['observed_count' if role == 'lower' else 'observed_diagnostic_count'],
            eigenvalue_min=item['eigenvalue_min'], eigenvalue_max=item['eigenvalue_max'],
            relative_residual_max=item['maximum_relative_residual'], max_relative_residual_allowed=1e-7), role + ' retained scalar identity')
        original.close(original.scalar(summary, 'parseval_total_energy'), original.PARSEVAL_TOTAL, 'original Parseval total', 1e-9)
        data = tree.scalar_arrays(read(binding['files'][role + '_npz']), value_key='eigenvalues', energy_key='modal_energy', np=original.np)
        arrays[role] = tree.check_arrays(*data, summary, item['interval'], original=original, count=None)
        summaries[role] = summary
    return arrays, summaries


def compare_midpoint(arrays, summaries, *, original, tree):
    np = original.np; lv, le = arrays['lower']; pv, pe = arrays['parent']
    start, cut, end = PARENT['interval'][0], SPLIT, PARENT['interval'][1]
    left_mask, right_mask = pv < cut, pv > cut
    match = tree.mode_match(lv, le, pv[left_mask], pe[left_mask], original=original)
    left = float(pv[left_mask][-1]) if np.any(left_mask) else None
    right = float(pv[right_mask][0]) if np.any(right_mask) else None
    near_start = int(np.count_nonzero(np.abs(pv - start) <= original.BOUNDARY_ATOL))
    near_cut = int(np.count_nonzero(np.abs(pv - cut) <= original.BOUNDARY_ATOL))
    geometry = bool(left is not None and right is not None and near_start == near_cut == 0
        and lv[0] > start + original.BOUNDARY_ATOL and lv[-1] < cut - original.BOUNDARY_ATOL
        and left < cut - original.BOUNDARY_ATOL and right > cut + original.BOUNDARY_ATOL
        and pv[-1] < end - original.BOUNDARY_ATOL)
    passed = bool(match['comparison_passed'] and geometry)
    return dict(comparison_passed=passed,
        disposition='NEW_MIDPOINT2_SCALAR_BOUNDARY_PASS_PENDING_INDEPENDENT_ACCEPTANCE' if passed else 'SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD',
        lower_to_failed_parent_subset=match,
        diagnostic_partition=dict(observed_parent_count=len(pv), lower_subset_count=int(np.count_nonzero(left_mask)),
            upper_subset_count=int(np.count_nonzero(right_mask)), failed_parent_residual_max=summaries['parent']['relative_residual_max'],
            independent_completeness_witness=False),
        midpoint=dict(boundary=cut, boundary_exclusion=original.BOUNDARY_ATOL, accepted_lower_max=float(lv[-1]),
            failed_parent_left_neighbor=left, failed_parent_right_neighbor=right, accepted_left_gap=float(cut - lv[-1]),
            failed_parent_left_gap=None if left is None else float(cut - left),
            failed_parent_right_gap=None if right is None else float(right - cut),
            actual_shared_gap=None if right is None else float(right - lv[-1]), near_start_count=near_start,
            near_midpoint_count=near_cut, geometry_passed=geometry),
        accepted_lower_observed_count=len(lv), new_per_mode_comparisons=1, upper_expected_count=None,
        diagnostic_counts_are_completeness_witnesses=False, upper_boundary_numerically_eligible=passed,
        upper_interval=[cut, end], upper_ready_or_submitted=False, failed_parent_accepted=False,
        full_stage1_or_energy_promoted=False)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + '\n').encode()
    if len(body) > 16384: raise RuntimeError('new midpoint2 scalar JSON exceeds16KiB')
    with path.open('xb') as stream: stream.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--write', action='store_true')
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state='NEW_SEQ20_MIDPOINT2_NOT_EXECUTED', output=str(OUTPUT)))); return 0
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve()
            or any(os.environ.get(k) != '1' for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('new Scheduleurm compute-node/account/source/runtime required')
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
    affinity = len(os.sched_getaffinity(0))
    if available < 1048576 or affinity < 1: raise RuntimeError('one CPU/1GiB live scalar resources required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    original = load_source('retained_scalar_contract', ORIGINAL); tree = load_source('retained_scalar_helpers', TREE)
    binding = json.loads(tree.read_small(dict(path=str(BINDING), max_bytes=65536))); validate_binding(binding, original)
    if (sys.version.split()[0], original.np.__version__) != ('3.10.14', '2.1.3'): raise RuntimeError('original scalar runtime differs')
    target = Path(OUTPUT); target.mkdir()
    identity = dict(schema=NAME, sequence=20, split=SPLIT, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_lower_task=LOWER['task_id'], accepted_lower_run_id=LOWER['run_id'], failed_parent_task=PARENT['task_id'],
        failed_parent_run_id=PARENT['run_id'], original_sources=binding['original_sources'],
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(target / 'intent.json', dict(identity, state='CONSUMED_BEFORE_NEW_SEQ20_MIDPOINT2_COMPARISON'))
    arrays, summaries = read_scalar_sources(binding, original=original, tree=tree)
    comparison = compare_midpoint(arrays, summaries, original=original, tree=tree)
    report = dict(identity, state='NEW_SEQ20_MIDPOINT2_SCALAR_COMPARISON_FINISHED', comparison=comparison,
        comparison_passed=comparison['comparison_passed'], original_scalar_files=binding['files'],
        scalar_fields_read=['eigenvalues', 'modal_energy'], relative_residual_source='original_summary_maximum_not_recomputed',
        arrays_returned_to_local=False, residual_validator_eigensolver_or_accepted_leaf_revalidation=False,
        new_hashes_computed=False, other_accepted_or_failed_arrays_read=False, scientific_acceptance=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(target / 'complete.json', report); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == '__main__': raise SystemExit(main())
