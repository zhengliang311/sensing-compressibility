"""Three new seq20 replacement-tree scalar relationships, on compute nodes only."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1_v10k_seq20_replacement_tree_scalar_20261103_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
SNAPSHOT = ROOT / 'code_snapshots' / NAME
BINDING = SNAPSHOT / (NAME + '.json')
OUTPUT = ROOT / 'logs' / NAME
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
ORIGINAL = ROOT / 'code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py'
TREE = ROOT / 'code_snapshots/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3/stage1_v10k_seq17_replacement_tree_scalar_20261020_r3.py'
NODES = tuple('node%03d' % i for i in range(1, 7))
MEMORY_BYTES = 1024**3
RULES = dict(boundary_exclusion=1e-8, spectral_atol=1e-8, modal_atol=1e-6,
    residual_gate_unchanged_not_recomputed=1e-7)
SOURCES = {
    'first': dict(kind='accepted', task_id='t18093', prefix='all4_w10_10000000_10062500_recert_r2',
        interval=[1.0, 1.00625], count=191, eigenvalue_min=1.0000014067544718,
        eigenvalue_max=1.0062419726425251, relative_residual_max=6.91403914519394e-8),
    'outer_lower': dict(kind='accepted', task_id='t23150', prefix='all4_w10_10062500_10093750_recert_r3',
        interval=[1.00625, 1.009375], count=95, eigenvalue_min=1.0062685238093287,
        eigenvalue_max=1.009332228729279, relative_residual_max=1.455311877147041e-9),
    'inner_lower': dict(kind='accepted', task_id='t26107', prefix='all4_w10_10093750_10109375_recert_r3',
        interval=[1.009375, 1.0109375], count=46, eigenvalue_min=1.0093976698040044,
        eigenvalue_max=1.0108673283946012, relative_residual_max=3.5604020820402133e-9),
    'inner_upper': dict(kind='accepted', task_id='t26965', prefix='all4_w10_10109375_10125000_recert_r3',
        interval=[1.0109375, 1.0125], count=49, eigenvalue_min=1.0109434486280962,
        eigenvalue_max=1.0124817190073736, relative_residual_max=4.6472475363853825e-8),
    'failed_parent': dict(kind='failed', task_id='t24653', prefix='all4_w10_10093750_10125000_recert_r3',
        run_id='seq20_upper1_verifiedfirst_10093750_10125000_r3_scheduleurm_20261031T090646Z',
        interval=[1.009375, 1.0125], count=95, relative_residual_max=1.1981402390501624e-7),
    'failed_ancestor': dict(kind='failed', task_id='t22203', prefix='all4_w10_10062500_10125000_recert_r2',
        run_id='seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z',
        interval=[1.00625, 1.0125], count=190, relative_residual_max=1.1981402390501624e-7),
    'history': dict(kind='historical', prefix='all4_w10_10000_10125', interval=[1.0, 1.0125])}
SETTLED = {
    'inner_lower': dict(task_id='t26956', spectral=4.696509847690322e-11, modal=1.5849969514647455e-7,
        boundary=1.0109375, accepted_count=46),
    'outer_lower': dict(task_id='t24650', spectral=2.460209813648362e-11, modal=2.341725180432519e-7,
        boundary=1.009375, accepted_count=95),
    'first': dict(task_id='t19724', spectral=1.871969246280969e-11, modal=1.8853172467636625e-7,
        boundary=1.00625, accepted_count=191)}


def source_files():
    result = {}
    base = ROOT / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714'
    for role, item in SOURCES.items():
        if item['kind'] == 'failed':
            prefix = ROOT / '.scheduleurm_runs/stage1_v10k' / item['run_id'] / 'staging' / item['prefix']
        else:
            prefix = base / ('v10k_slepc_slices' if item['kind'] == 'historical' else 'v10k_slepc_slices_r2') / item['prefix']
        for ext in (('json',) if role == 'first' else ('json', 'npz')):
            result[role + '_' + ext] = dict(path=str(prefix) + '.' + ext, max_bytes=65536 if ext == 'json' else 262144)
    return result


def binding_definition():
    return dict(schema=NAME, root=str(ROOT), sequence=20, sources=SOURCES, files=source_files(),
        settled=SETTLED, rules=RULES, parseval_total_energy=15915.344416774478,
        common_identity=dict(scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', omega=10.0,
            matrix_sha256='ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1',
            spectral_contract='parseval_full_lifted_projector_v2', tol=1e-9),
        runtime=dict(python_executable=str(PYTHON), python_version='3.10.14', numpy_version='2.1.3'),
        helpers=dict(comparator=str(ORIGINAL), tree=str(TREE), tree_existing_observed_bytes=18217),
        execution=dict(cpu_cores=1, ram_mib=1024, timeout_seconds=300, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        expected_count=None, independent_completeness_witness=False)


def validate_binding(binding, original):
    original.require(binding == binding_definition(), 'new seq20 replacement-tree binding differs')
    original.require(binding['common_identity'] == dict(original.IDENTITY, tol=1e-9), 'original operator differs')
    original.close(binding['parseval_total_energy'], original.PARSEVAL_TOTAL, 'common Parseval denominator', 1e-9)


def source_inputs():
    return dict(source_files(), python=dict(path=str(PYTHON), kind='runtime'),
        comparator=dict(path=str(ORIGINAL), max_bytes=65536),
        tree=dict(path=str(TREE), max_bytes=65536, existing_observed_size=18217))


def read_sources(binding, *, original, tree, read=None):
    """Read only original scalar summaries and necessary eigenvalue/modal arrays on compute."""
    read = tree.read_small if read is None else read
    arrays, summaries = {}, {}
    for role, item in SOURCES.items():
        summary = json.loads(read(binding['files'][role + '_json']))
        original.same(summary, dict(binding['common_identity'], interval=item['interval']), role + ' source identity')
        if item['kind'] != 'historical':
            original.same(summary, dict(status='complete' if item['kind'] == 'accepted' else 'quality_gate_failed',
                n_eigenpairs=item['count'], relative_residual_max=item['relative_residual_max'],
                max_relative_residual_allowed=1e-7), role + ' retained identity')
        if item['kind'] == 'accepted':
            original.same(summary, dict(eigenvalue_min=item['eigenvalue_min'], eigenvalue_max=item['eigenvalue_max']), role + ' retained endpoints')
        original.close(original.scalar(summary, 'parseval_total_energy'), original.PARSEVAL_TOTAL, 'common denominator', 1e-9)
        original.require(original.scalar(summary, 'modal_energy_sum') >= 0, 'negative modal energy')
        if role != 'first':
            scalar = tree.scalar_arrays(read(binding['files'][role + '_npz']), value_key='eigenvalues', energy_key='modal_energy', np=original.np)
            arrays[role] = tree.check_arrays(*scalar, summary, item['interval'], original=original,
                count=item.get('count'))
        summaries[role] = summary
    return arrays, summaries


def geometry(left_max, right_min, cut, reference, *, original):
    near = int(original.np.count_nonzero(original.np.abs(reference - cut) <= original.BOUNDARY_ATOL))
    return dict(boundary=cut, accepted_left_max=float(left_max), accepted_right_min=float(right_min),
        actual_shared_gap=float(right_min - left_max), near_boundary_count=near,
        passed=bool(near == 0 and left_max < cut - original.BOUNDARY_ATOL and right_min > cut + original.BOUNDARY_ATOL))


def compare_tree(arrays, summaries, *, original, tree):
    np = original.np
    lv, le = arrays['inner_lower']; uv, ue = arrays['inner_upper']; av, ae = arrays['outer_lower']
    fv, fe = arrays['failed_parent']; rv, re = arrays['failed_ancestor']; pv, pe = arrays['history']
    inner_v, inner_e = np.r_[lv, uv], np.r_[le, ue]
    right_v, right_e = np.r_[av, inner_v], np.r_[ae, inner_e]
    mask1, mask2, mask3 = fv > 1.0109375, rv > 1.009375, pv > 1.00625
    relations = dict(
        upper_to_failed_parent_right=tree.mode_match(uv, ue, fv[mask1], fe[mask1], original=original),
        inner_union_to_failed_ancestor_right=tree.mode_match(inner_v, inner_e, rv[mask2], re[mask2], original=original),
        right_union_to_historical_parent_right=tree.mode_match(right_v, right_e, pv[mask3], pe[mask3], original=original))
    joins = dict(
        inner=geometry(lv[-1], uv[0], 1.0109375, fv, original=original),
        outer=geometry(av[-1], inner_v[0], 1.009375, rv, original=original),
        first=geometry(summaries['first']['eigenvalue_max'], right_v[0], 1.00625, pv, original=original))
    retained_counts = dict(
        t26956=int(np.count_nonzero(fv < 1.0109375)) == SETTLED['inner_lower']['accepted_count'],
        t24650=int(np.count_nonzero(rv < 1.009375)) == SETTLED['outer_lower']['accepted_count'],
        t19724=int(np.count_nonzero(pv < 1.00625)) == SETTLED['first']['accepted_count'])
    order = bool(np.all(np.diff(right_v) > 0))
    passed = bool(all(item['comparison_passed'] for item in relations.values())
        and all(item['passed'] for item in joins.values()) and all(retained_counts.values()) and order)
    leaves = [dict(task_id=SOURCES[role]['task_id'], prefix=SOURCES[role]['prefix'], interval=SOURCES[role]['interval'],
        observed_count=summaries[role]['n_eigenpairs'], modal_energy_sum=original.scalar(summaries[role], 'modal_energy_sum'),
        parseval_total_energy=original.scalar(summaries[role], 'parseval_total_energy'))
        for role in ('first', 'outer_lower', 'inner_lower', 'inner_upper')]
    unique_sum = sum(item['modal_energy_sum'] for item in leaves)
    return dict(comparison_passed=passed, new_per_mode_comparisons=3, new_relations=relations,
        actual_accepted_leaf_joins=joins, settled_partition_counts_bound=retained_counts,
        settled_comparisons_reused=SETTLED, settled_per_mode_comparisons_recomputed=False,
        unique_active_leaves=leaves, unique_leaf_count_sum=sum(item['observed_count'] for item in leaves),
        unique_leaf_modal_energy_sum=unique_sum, common_parseval_total_energy=original.PARSEVAL_TOTAL,
        unique_leaf_energy_fraction=unique_sum / original.PARSEVAL_TOTAL,
        failed_parent_ancestor_or_historical_energy_included=False, independent_completeness_witness=False,
        accepted_child_revalidation_or_eigensolve=False, parent_or_full_stage1_or_global_energy_promoted=False,
        disposition='NEW_REPLACEMENT_TREE_SCALAR_PASS_PENDING_INDEPENDENT_ACCEPTANCE' if passed else 'SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD')


def load_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + '\n').encode()
    if len(body) > 32768: raise RuntimeError('new scalar JSON exceeds32KiB')
    with path.open('xb') as stream: stream.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--write', action='store_true')
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state='NEW_SEQ20_TREE_NOT_EXECUTED', output=str(OUTPUT)))); return 0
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
    identity = dict(schema=NAME, sequence=20, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_leaf_task_ids=[SOURCES[role]['task_id'] for role in ('first', 'outer_lower', 'inner_lower', 'inner_upper')],
        reused_comparison_task_ids=['t26956', 't24650', 't19724'], original_sources=binding['helpers'],
        runtime=dict(python=sys.version.split()[0], numpy=original.np.__version__),
        start_resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(target / 'intent.json', dict(identity, state='CONSUMED_BEFORE_NEW_SEQ20_TREE_COMPARISON'))
    arrays, summaries = read_sources(binding, original=original, tree=tree)
    comparison = compare_tree(arrays, summaries, original=original, tree=tree)
    report = dict(identity, state='NEW_SEQ20_REPLACEMENT_TREE_SCALAR_COMPARISON_FINISHED', comparison=comparison,
        comparison_passed=comparison['comparison_passed'], original_scalar_files=binding['files'],
        scalar_fields_read=['eigenvalues', 'modal_energy'], first_leaf_npz_read=False,
        arrays_returned_to_local=False, residual_validator_eigensolver_or_accepted_leaf_revalidation=False,
        new_hashes_computed=False, scientific_acceptance=False, full_stage1_or_global_energy_promoted=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    write_new(target / 'complete.json', report); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == '__main__': raise SystemExit(main())
