"""New scalar consistency comparison at0.959375; no failed modes are accepted."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys
import time

ROOT = Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
SNAPSHOT = ROOT / 'code_snapshots/stage1_t4124_lower_shared_boundary_20261018_r1'
OUTPUT = ROOT / 'logs/stage1_t4124_lower_shared_boundary_20261018_r1'
BISECT = ROOT / 'code_snapshots/stage1_t4124_bisect_20261018_r1'
LOWER = ROOT / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/all4_w10_09562500_09593750_recert_r3'
REFERENCE = ROOT / '.scheduleurm_runs/stage1_v10k_reference/t4124_reference_postsolve_20261017_20261017T064059Z/staging/t4124_reference_postsolve_20261017_r2'
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CUT = .959375


def compare(lower_values, lower_energy, reference_values, reference_energy):
    import numpy as np
    av, ae, rv, re = [np.asarray(item, dtype=np.float64) for item in
                      (lower_values, lower_energy, reference_values, reference_energy)]
    for values, energy, count, bounds in ((av, ae, 55, (.95625, CUT)),
                                          (rv, re, 114, (.95625, .9625))):
        if (values.shape != (count,) or energy.shape != values.shape
                or not np.isfinite(values).all() or not np.isfinite(energy).all()
                or np.any(energy < 0) or np.any(np.diff(values) <= 0)
                or values[0] <= bounds[0] + 1e-8 or values[-1] >= bounds[1] - 1e-8):
            raise ValueError('fixed scalar count/finite/order/endpoints differ')
    left, right = rv < CUT, rv > CUT
    if (left.sum(), right.sum()) != (55, 59) or np.min(np.abs(rv-CUT)) <= 1e-8:
        raise ValueError('reference-only conditional split or cut exclusion differs')
    spectral = float(np.max(np.abs(av-rv[left])))
    modal = float(np.max(np.abs(ae-re[left])))
    passed = spectral <= 1e-8 and modal <= 1e-6
    return dict(state='SHARED_BOUNDARY_SCALAR_COMPARISON_PASS_ONLY' if passed else
        'SHARED_BOUNDARY_SCALAR_DISAGREEMENT_HOLD', boundary_review_passed=bool(passed),
        boundary=CUT, accepted_lower_count=55, diagnostic_reference_count=114,
        conditional_reference_upper_count=59, spectral_match_max_abs=spectral,
        modal_match_max_abs=modal, spectral_atol=1e-8, modal_atol=1e-6,
        accepted_lower_max=float(av[-1]), diagnostic_upper_min=float(rv[right][0]),
        shared_gap=float(rv[right][0]-av[-1]), real_lower_child_accepted=True,
        reference_is_failed_diagnostic_not_gold_standard=True,
        failed_reference_or_parent_accepted=False, independent_completeness_witness=False,
        upper_submitted=False, accepted_lower_revalidated=False,
        interpretation='New scalar consistency only. A disagreement holds the upper dependency, '
          'not the already accepted lower. Failed reference modes and parent energy remain unaccepted.')


def write(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False) + '\n'
    if len(body.encode()) > 65536:
        raise RuntimeError('small scalar comparison record required')
    with path.open('x', encoding='utf-8') as stream:
        stream.write(body)


def run():
    import resource
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in tuple('node%03d'%i for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not task.startswith('t') or not task[1:].isdigit() or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or Path.cwd().resolve() != ROOT or Path(__file__).resolve() != SNAPSHOT / Path(__file__).name
            or sys.executable != PYTHON):
        raise RuntimeError('actual fixed Scheduleurm compute-node context required')
    binding = json.loads((SNAPSHOT / 'binding.json').read_text())
    acceptance = binding['lower_acceptance']
    expected = dict(state='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY', task_id='t8405',
        prefix=LOWER.name, interval=[.95625, CUT], tol=1e-9, residual_gate=1e-7)
    if any(acceptance.get(key) != value for key, value in expected.items()):
        raise RuntimeError('real accepted lower binding differs')
    OUTPUT.mkdir()
    base = dict(task_id=task, node=node, uid=1004, gid=1008, source_reference_task='t7322',
        lower_task='t8405', lower_prefix=LOWER.name, boundary=CUT, scientific_acceptance=False,
        matrix_or_vectors_or_future_read=False, output=str(OUTPUT))
    write(OUTPUT / 'intent.json', dict(base, state='CONSUMED_BEFORE_NEW_SCALAR_COMPARISON'))
    lock, code = None, 1
    try:
        sys.path.insert(0, str(BISECT))
        import stage1_t4124_bisect_midpoint_20261018 as original_resources
        lock, facts = original_resources._one_core(ROOT, node)
        os.sched_setaffinity(0, [facts['scientific_cpu']])
        resource.setrlimit(resource.RLIMIT_AS, (1073741824, 1073741824))
        import numpy as np
        if (sys.version.split()[0], np.__version__) != ('3.10.14', '2.1.3'):
            raise RuntimeError('original scalar runtime differs')
        def metadata(prefix):
            path = prefix.with_suffix('.json')
            if not 0 < path.stat().st_size <= 65536:
                raise RuntimeError('original scalar metadata size differs')
            return json.loads(path.read_text())
        lower, reference = metadata(LOWER), metadata(REFERENCE)
        common = dict(scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', omega=10.,
            tol=1e-9, max_relative_residual_allowed=1e-7,
            spectral_contract='parseval_full_lifted_projector_v2', matrix_shape=[40000,40000])
        if any(record.get(key) != value for record in (lower, reference) for key, value in common.items()):
            raise RuntimeError('common scientific scalar identities differ')
        if (lower.get('status'), lower.get('interval'), lower.get('n_eigenpairs')) != ('complete', [.95625,CUT], 55):
            raise RuntimeError('accepted lower scalar summary differs')
        if (reference.get('status'), reference.get('reference_only'), reference.get('interval'),
                reference.get('n_eigenpairs')) != ('reference_residual_failed', True, [.95625,.9625],114):
            raise RuntimeError('fixed failed-reference diagnostic identity differs')
        for prefix in (LOWER, REFERENCE):
            if not 0 < prefix.with_suffix('.npz').stat().st_size <= 262144:
                raise RuntimeError('scalar-only archive size differs')
        with np.load(LOWER.with_suffix('.npz'), allow_pickle=False) as archive:
            av, ae = archive['eigenvalues'].copy(), archive['modal_energy'].copy()
        with np.load(REFERENCE.with_suffix('.npz'), allow_pickle=False) as archive:
            rv, re = archive['raw_eigenvalues'].copy(), archive['raw_modal_energy'].copy()
        if (not np.isclose(ae.sum(), lower['modal_energy_sum'], rtol=1e-12, atol=1e-9)
                or not np.isclose(re.sum(), reference['diagnostics']['raw_modal_energy_sum'], rtol=1e-12, atol=1e-9)):
            raise RuntimeError('original scalar energy sums differ from published summaries')
        result = dict(base, **compare(av, ae, rv, re), resources=facts,
            scalar_fields_read=['lower.eigenvalues', 'lower.modal_energy',
                                'reference.raw_eigenvalues', 'reference.raw_modal_energy'],
            runtime=dict(python=sys.version.split()[0], numpy=np.__version__))
        code = 0 if result['boundary_review_passed'] else 1
    except Exception as exc:
        result = dict(base, state='NEW_SHARED_BOUNDARY_COMPARISON_HOLD', boundary_review_passed=False,
            error_type=type(exc).__name__, error=str(exc))
    finally:
        if lock is not None:
            lock.close()
    write(OUTPUT / 'result.json', result)
    write(OUTPUT / 'exit.json', dict(base, exit_code=code, finished_epoch=time.time()))
    print(json.dumps(result, sort_keys=True), flush=True)
    return code


if __name__ == '__main__':
    sys.exit(run())
