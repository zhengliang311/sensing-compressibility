"""New-cut scalar readiness only; failed reference modes remain unaccepted."""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import socket
import sys
import time

import stage1_v10k_seq17_half2_freshcore_worker_20261016 as fresh

PARENT_INTERVAL = [.95625, .9625]
CUT = .959375
REFERENCE_RUN = 't4124_reference_postsolve_20261017_20261017T064059Z'
REFERENCE_PREFIX = 't4124_reference_postsolve_20261017_r2'
MIDPOINT_PREFIX = 't4124_cut09593750_midpoint_20261018_r1'
MIDPOINT_RUNS_REL = Path('.scheduleurm_runs/stage1_v10k_bisect_midpoint')
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'


def review_boundary(values, absolute_residuals, conditional_count):
    """Describe only this new cut; no mode or interval scientific acceptance."""
    import numpy as np
    values, radii = np.asarray(values, dtype=float), np.asarray(absolute_residuals, dtype=float)
    if (values.ndim != 1 or values.shape != radii.shape or len(values) != conditional_count
            or not len(values) or not np.isfinite(values).all() or not np.isfinite(radii).all()
            or np.any(radii < 0) or np.any(np.diff(values) < 0)):
        raise ValueError('new-cut scalar finite/order/conditional count differs')
    if not (values[0] > PARENT_INTERVAL[0] + 1e-8 and values[-1] < PARENT_INTERVAL[1] - 1e-8):
        raise ValueError('failed-reference scalar endpoints violate unchanged boundary exclusion')
    lower, upper = values < CUT, values > CUT
    touching = np.abs(values - CUT) <= 1e-8
    crossing = (values - radii <= CUT) & (values + radii >= CUT)
    lower_count, upper_count = int(lower.sum()), int(upper.sum())
    passed = bool(lower_count > 0 and upper_count > 0 and not touching.any() and not crossing.any())
    left, right = float(values[lower][-1]) if lower_count else None, float(values[upper][0]) if upper_count else None
    return dict(state='CONDITIONAL_MIDPOINT_SCALAR_BOUNDARY_READY' if passed else 'MIDPOINT_SCALAR_BOUNDARY_HOLD',
        cut=CUT, parent_interval=PARENT_INTERVAL, source_reference_task='t7322',
        source_conditional_count=int(conditional_count), conditional_lower_count=lower_count,
        conditional_upper_count=upper_count, boundary_exclusion=1e-8,
        boundary_exclusion_violation_count=int(touching.sum()), residual_enclosure_crossing_or_touch_count=int(crossing.sum()),
        minimum_observed_mode_distance_to_cut=float(np.min(np.abs(values - CUT))),
        minimum_residual_enclosure_distance_to_cut=float(np.min(np.abs(values - CUT) - radii)),
        left_max=left, right_min=right, observed_gap=right-left if left is not None and right is not None else None,
        boundary_passed=passed, independent_completeness_witness=False,
        source_count_independent_of_nconv=False, scientific_child_acceptance=False,
        parent_or_full_stage1_energy_promotion=False,
        interpretation='Conditional floating-point boundary readiness from failed-reference raw Ritz values and independently recomputed absolute residuals; not distinct-mode assignment, independent completeness, or acceptance of failed modes')


def _one_core(root, node):
    if socket.gethostname().split('.', 1)[0] != node or (os.getuid(), os.getgid()) != (1004, 1008):
        raise RuntimeError('new midpoint actual CPU node/account differs')
    allowed = tuple(sorted(os.sched_getaffinity(0)))
    topology = fresh.engine.topology_for(allowed)
    groups = {}
    for cpu in allowed:
        groups.setdefault(topology[cpu], []).append(cpu)
    ignored, parent = {os.getpid()}, os.getppid()
    while parent > 1:
        ignored.add(parent)
        parent = int(Path('/proc', str(parent), 'stat').read_text().rsplit(')', 1)[1].split()[1])
    masks = []
    for directory in Path('/proc').iterdir():
        if not directory.name.isdigit() or int(directory.name) in ignored:
            continue
        try:
            if directory.stat().st_uid != 1004:
                continue
            stat = (directory / 'stat').read_text()
            fields = stat.rsplit(')', 1)[1].split()
            if fields[0] == 'Z':
                continue
            comm = stat.split('(', 1)[1].rsplit(')', 1)[0].lower()
            seconds = (int(fields[11]) + int(fields[12])) / os.sysconf('SC_CLK_TCK')
            if comm.startswith(('python', 'julia', 'rscript', 'java', 'matlab')) or (
                    seconds > 10 and comm not in {'sshd', 'bash', 'sh', 'sleep', 'tmux'}):
                masks.extend(set(os.sched_getaffinity(int(thread.name))) for thread in (directory / 'task').iterdir())
        except (FileNotFoundError, ProcessLookupError):
            if directory.exists():
                raise RuntimeError('new midpoint competing-thread metadata incomplete')
    occupied = fresh.explicit_pinned_cpus(allowed, masks)
    busy = fresh.v3.selected_cpu_busy(allowed)
    pairs = [tuple(sorted(pair)) for pair in groups.values() if len(pair) == 2
             and not set(pair).intersection(occupied) and max(busy[cpu] for cpu in pair) <= .20]
    if not pairs:
        raise fresh.v3.DirectRunError('no measured idle unpinned physical core for new scalar cut')
    pair = min(pairs, key=lambda item: (max(busy[cpu] for cpu in item), min(item)))
    memory = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                  if line.startswith('MemAvailable:'))
    if memory < 1048576:
        raise fresh.v3.DirectRunError('new midpoint1GiB available memory admission held')
    lock = fresh.v3.acquire_lock(root / '.direct_locks/resources' / (node + '.cpu' + format(min(pair), '03d') + '.lock'))
    return lock, dict(logical_pair=list(pair), scientific_cpu=min(pair), physical_cores=1,
        mem_available_kib=memory, pair_busy={str(cpu): busy[cpu] for cpu in pair},
        explicit_pinned_core_overlap=False, unbound_peers_may_share_cpu=True)


def prepare_midpoint_resources(root, node):
    lock, facts = _one_core(root, node)
    lock.close()
    return dict(facts, state='READY_NEW_MIDPOINT_RESOURCES_ONLY', scientific_execution=False)


def _write(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False) + '\n'
    if len(body.encode()) > 65536:
        raise RuntimeError('new midpoint small-record bound exceeded')
    with path.open('x', encoding='utf-8') as stream:
        stream.write(body)


def run_midpoint(root, manifest, run_id, task_id, node):
    import resource
    output = root / MIDPOINT_RUNS_REL / run_id
    output.mkdir(parents=True, exist_ok=False)
    base = dict(scheduler_task_id=task_id, run_id=run_id, node=node, uid=1004, gid=1008,
        phase='midpoint', prefix=MIDPOINT_PREFIX, parent_interval=PARENT_INTERVAL, cut=CUT,
        source_task='t4124', source_reference_task='t7322', scientific_child_acceptance=False,
        accepted_children_read=False, reference_recomputed=False)
    _write(output / 'intent.json', dict(base, state='CONSUMED_BEFORE_NEW_CUT_SCALAR_READ'))
    started, lock = time.monotonic(), None
    try:
        def timeout(_signum, _frame):
            raise TimeoutError('new midpoint scalar300s duration exceeded')
        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(300)
        lock, facts = _one_core(root, node)
        os.sched_setaffinity(0, [facts['scientific_cpu']])
        resource.setrlimit(resource.RLIMIT_AS, (1073741824, 1073741824))
        import numpy as np
        runtime = dict(python=sys.version.split()[0], numpy=np.__version__, executable=sys.executable)
        if runtime != dict(python='3.10.14', numpy='2.1.3', executable=PYTHON):
            raise RuntimeError('new midpoint fixed existing scalar runtime differs')
        _write(output / 'runtime.json', dict(base, resources=facts, runtime=runtime,
            affinity=sorted(os.sched_getaffinity(0)), address_space_limit_bytes=1073741824,
            scientific_arrays_loaded=False))
        prefix = root / '.scheduleurm_runs/stage1_v10k_reference' / REFERENCE_RUN / 'staging' / REFERENCE_PREFIX
        metadata_path, archive_path = prefix.with_suffix('.json'), prefix.with_suffix('.npz')
        if not 0 < metadata_path.stat().st_size <= 65536 or not 0 < archive_path.stat().st_size <= 262144:
            raise RuntimeError('fixed failed-reference scalar source exceeds existing small bounds')
        metadata = json.loads(metadata_path.read_text())
        exact = dict(status='reference_residual_failed', reference_only=True,
            scientific_acceptance_or_merge_performed=False, accepted_children_read=False,
            interval=PARENT_INTERVAL, tol=1e-9, max_relative_residual_allowed=1e-7,
            scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', omega=10.0,
            spectral_contract='parseval_full_lifted_projector_v2', n_eigenpairs=114)
        witness = metadata.get('conditional_interval_count_witness', {})
        if (any(metadata.get(key) != value for key, value in exact.items())
                or witness.get('count') != 114 or witness.get('independent_of_nconv') is not False
                or witness.get('read_after_solve') is not True):
            raise RuntimeError('fixed failed-reference metadata or conditional count differs')
        with np.load(archive_path, allow_pickle=False) as archive:
            values = archive['raw_eigenvalues'].copy()
            radii = archive['raw_true_absolute_residual'].copy()
        if float(np.max(radii)) != metadata['diagnostics']['raw_true_absolute_residual']['max']:
            raise RuntimeError('raw true absolute residual scalar/source summary differs')
        review = review_boundary(values, radii, metadata['n_eigenpairs'])
        result = dict(base, **review, scalar_fields_read=['raw_eigenvalues', 'raw_true_absolute_residual'],
            source_reference_run=REFERENCE_RUN, source_reference_prefix=REFERENCE_PREFIX,
            elapsed_seconds=time.monotonic()-started)
        _write(output / 'result.json', result)
        print(json.dumps(result, sort_keys=True), flush=True)
        return 0 if review['boundary_passed'] else 1
    except Exception as exc:
        result = dict(base, state='MIDPOINT_SCALAR_BOUNDARY_HOLD', boundary_passed=False,
                      error_type=type(exc).__name__, error=str(exc), elapsed_seconds=time.monotonic()-started)
        _write(output / 'result.json', result)
        print(json.dumps(result, sort_keys=True), flush=True)
        return 1
    finally:
        signal.alarm(0)
        if lock is not None:
            lock.close()
