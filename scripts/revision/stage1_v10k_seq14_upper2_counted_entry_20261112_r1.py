"""The new seq14 upper child with its original reviewed same-solve count."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np

ORIGINAL_REL = 'code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py'
COUNT_REL = 'code_snapshots/stage1_v10k_role_separated_rights_20261106_r1__seq14_upper1/stage1_v10k_supported_count_solver_20261105_r1.py'
WORKER_NAME = 'stage1_v10k_seq14_upper2_20261112_r1.py'


def module_at(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_count_metadata(fields, count):
    witness = fields.get('conditional_interval_count_witness', {})
    expected = dict(kind='source_bound_conditional_postsolve_interval_count', partition=0,
        count=count, read_after_solve=True, independent_of_nconv=False,
        absolute_endpoint_inertias_observed=False, endpoint_perturbation_stability_observed=False,
        endpoint_factorization_nonsingularity_independently_observed=False)
    if (any(witness.get(key) != value for key, value in expected.items())
            or fields.get('count_captured_after_solve_before_extraction') is not True
            or fields.get('count_captured_before_solve') is not False
            or fields.get('returned_count_vector_destroyed') is not True
            or fields.get('final_nconv_is_not_an_independent_count_witness') is not True):
        raise RuntimeError('new same-solve conditional count or its truthful scope differs')


def execute(args, manifest, original, counted):
    if (args.scale_id != 'tamu_voltage_N10000' or args.subset != 'L1+L2+L3+L4'
            or args.omega != 10 or args.tol != 1e-9 or args.max_relative_residual != 1e-7
            or [args.lower, args.upper] != manifest['interval']
            or args.out_prefix.name != manifest['prefix']):
        raise RuntimeError('fixed right-slice operator/interval/precision/output differs')
    subset = tuple(args.subset.split('+'))
    row, cache = original.load_scale(args.scale_id, args.registry)
    signal = np.asarray(cache['X'], dtype=np.float64)
    centered = signal - signal.mean(axis=0, keepdims=True)
    operator = original.build_operator(cache, subset, args.omega)
    operator_hash = original.matrix_sha256(operator)
    expected = dict(status='complete', scale_id=args.scale_id, subset=args.subset,
        omega=args.omega, interval=manifest['interval'], tol=args.tol,
        max_relative_residual_allowed=args.max_relative_residual,
        matrix_sha256=operator_hash, spectral_contract=original.SPECTRAL_CONTRACT)
    npz_path, json_path = args.out_prefix.with_suffix('.npz'), args.out_prefix.with_suffix('.json')
    _, checkpoint_reason = original.validate_checkpoint(npz_path, json_path, expected)
    if checkpoint_reason != 'absent':
        raise RuntimeError('new right-slice staging already occupied; no checkpoint replay')
    print('SLEPc slice scale=%s subset=%s omega=%g shape=%s nnz=%s interval=[%g,%g]' %
        (args.scale_id, args.subset, args.omega, operator.shape, operator.nnz, args.lower, args.upper), flush=True)
    started = original.utc_timestamp()
    (evals, vectors, errors, setup_time_s, solve_time_s, reason, iterations,
        count_fields) = counted.solve_interval(operator, args.lower, args.upper, args.tol, original=original)
    count = len(evals)
    validate_count_metadata(count_fields, count)
    modal, total = original.modal_energy(centered, vectors, len(subset))
    residual_max = float(errors.max()) if len(errors) else None
    residual_ok = residual_max is None or (np.isfinite(residual_max) and residual_max <= 1e-7)
    cut = manifest['scientific_binding']['real_cut']
    new_min, new_max = (float(evals[0]), float(evals[-1])) if count else (None, None)
    boundary_ok = (count > 0 and new_min > args.lower + 1e-8 and new_max < args.upper - 1e-8
        and cut['accepted_left_max'] < args.lower - 1e-8)
    status = 'quality_gate_failed' if not residual_ok else ('complete' if boundary_ok else 'boundary_gate_failed')
    metadata = dict(status=status, scale_id=args.scale_id, system=row['system'], cache_path=row['cache_path'],
        subset=args.subset, layer_count=len(subset), omega=args.omega, interval=manifest['interval'], tol=args.tol,
        max_relative_residual_allowed=1e-7, matrix_shape=list(operator.shape), matrix_nnz=int(operator.nnz),
        matrix_sha256=operator_hash, n_eigenpairs=count, eigenvalue_min=new_min, eigenvalue_max=new_max,
        relative_residual_max=residual_max, relative_residual_median=float(np.median(errors)) if len(errors) else None,
        modal_energy_sum=float(modal.sum()), parseval_total_energy=total, captured_energy_fraction=float(modal.sum()/total),
        setup_time_s=setup_time_s, solve_time_s=solve_time_s, eps_converged_reason=reason,
        eps_iteration_count=iterations, run_started_utc=started, run_finished_utc=original.utc_timestamp(),
        spectral_contract=original.SPECTRAL_CONTRACT, backend='slepc-3.14.2-krylovschur-spectrum-slicing',
        validation=dict(performed=False, reason='not requested'), **count_fields)
    metadata['reference_role_separation'] = manifest['scientific_binding']['reference_role']
    metadata['real_accepted_left_join'] = dict(boundary=args.lower, accepted_left_max=cut['accepted_left_max'],
        new_right_min=new_min, actual_shared_gap=None if not count else new_min-cut['accepted_left_max'],
        boundary_exclusion=1e-8, passed=bool(boundary_ok), original_boundary_record=cut['source_record'])
    metadata['conditional_count_matches_extracted_pairs'] = True
    original.atomic_save_npz(npz_path, eigenvalues=evals, modal_energy=modal, relative_residual=errors)
    original.atomic_write_json(json_path, metadata)
    print(json.dumps(metadata, indent=2, sort_keys=True), flush=True)
    if not residual_ok:
        raise RuntimeError('relative residual quality gate failed: %.6e > %.6e' % (residual_max, 1e-7))
    if not boundary_ok:
        raise RuntimeError('new right slice lacks nonempty boundary-excluded accepted-left coverage')
    return metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registry', type=Path, required=True)
    parser.add_argument('--scale-id', required=True); parser.add_argument('--subset', required=True)
    for name in ('omega', 'lower', 'upper', 'tol', 'max-relative-residual'):
        parser.add_argument('--' + name, type=float, required=True)
    parser.add_argument('--out-prefix', type=Path, required=True)
    args = parser.parse_args(argv)
    directory = Path(__file__).resolve().parent
    worker = module_at('new_role_separated_right_worker', directory / WORKER_NAME)
    root = Path(worker.ROOT)
    manifest = json.loads((directory / 'configs/target.json').read_text(encoding='utf-8'))
    worker.validate_definition(manifest)
    if Path.cwd().resolve() != root.resolve(): raise RuntimeError('fixed scientific cwd differs')
    original = module_at('retained_original_slice_math', root / ORIGINAL_REL)
    counted = module_at('reviewed_conditional_count_segment', root / COUNT_REL)
    execute(args, manifest, original, counted)
    return 0


if __name__ == '__main__': raise SystemExit(main())
