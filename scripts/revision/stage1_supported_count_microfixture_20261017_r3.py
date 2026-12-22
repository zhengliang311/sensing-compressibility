"""Tiny post-solve fixture of the installed SLEPc3.14 count interface.

Uses a known diagonal spectrum only.  The getter is called after solve because
the installed binding also creates a Vec from a BV unavailable before solve.
This distinct fixture does not replay t7135 or authorize the long reference.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import resource
import socket
import sys


def prepare_resources():
    """Use only this tiny fixture's one CPU and 1 GiB address space."""
    memory_kib = next(int(line.split()[1])
        for line in Path('/proc/meminfo').read_text().splitlines()
        if line.startswith('MemAvailable:'))
    allowed = sorted(os.sched_getaffinity(0))
    if memory_kib < 1048576 or not allowed:
        raise RuntimeError('tiny fixture requires one allowed CPU and 1GiB available memory')
    os.sched_setaffinity(0, [allowed[0]])
    resource.setrlimit(resource.RLIMIT_AS, (1073741824, 1073741824))
    return dict(mem_available_kib=memory_kib, affinity=sorted(os.sched_getaffinity(0)),
                address_space_limit_bytes=resource.getrlimit(resource.RLIMIT_AS)[0],
                physical_cpu_request=1, shared_cpu_scheduling=True)


def fixture():
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in tuple(f'node{i:03d}' for i in range(1, 7))
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')):
        raise RuntimeError('new fixture requires its actual Scheduleurm CPU-node launch')
    resources = prepare_resources()
    import numpy as np
    import slepc4py
    slepc4py.init([])
    from petsc4py import PETSc
    from slepc4py import SLEPc

    runtime = dict(python=sys.version.split()[0], numpy=np.__version__,
                   petsc=list(PETSc.Sys.getVersion()), slepc=list(SLEPc.Sys.getVersion()))
    if runtime != dict(python='3.10.14', numpy='2.1.3', petsc=[3, 14, 0], slepc=[3, 14, 2]):
        raise RuntimeError('fixed existing numerical runtime differs')
    if not hasattr(SLEPc.EPS, 'getKrylovSchurSubcommInfo'):
        raise RuntimeError('supported interval-count API absent; no EPS constructed')
    if PETSc.COMM_WORLD.getSize() != 1:
        raise RuntimeError('tiny fixture requires one MPI rank')

    diagonal = np.arange(1, 257, dtype=float) / 256.0
    expected = np.arange(103, 115, dtype=float) / 256.0
    lower, upper, tol, residual_limit = .401, .449, 1e-9, 1e-7
    matrix = PETSc.Mat().createAIJ(size=(256, 256),
        csr=(np.arange(257, dtype=PETSc.IntType), np.arange(256, dtype=PETSc.IntType), diagonal),
        comm=PETSc.COMM_SELF)
    eps = None
    try:
        eps = SLEPc.EPS().create(comm=PETSc.COMM_SELF)
        eps.setOperators(matrix)
        eps.setFromOptions()
        eps.setProblemType(SLEPc.EPS.ProblemType.HEP)
        eps.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
        eps.setWhichEigenpairs(SLEPc.EPS.Which.ALL)
        eps.setKrylovSchurPartitions(1)
        eps.setInterval(lower, upper)
        eps.setTolerances(tol=tol, max_it=100000)
        transform = eps.getST()
        transform.setType(SLEPc.ST.Type.SINVERT)
        ksp = transform.getKSP()
        ksp.setType(PETSc.KSP.Type.PREONLY)
        ksp.getPC().setType(PETSc.PC.Type.CHOLESKY)
        eps.setUp()
        eps.solve()
        # The installed Python binding always requests a Vec.  After solve its
        # BV exists; the count still needs the reviewed sr.numEigs provenance.
        partition, interval_count, count_vector = eps.getKrylovSchurSubcommInfo()
        try:
            partition, interval_count = int(partition), int(interval_count)
        finally:
            count_vector.destroy()
        print(json.dumps(dict(event='new_count_fixture_postsolve_before_extraction',
            partition=partition, conditional_inertia_derived_interval_count=interval_count,
            analytically_known_expected_count=len(expected)), sort_keys=True), flush=True)
        if partition != 0 or interval_count != len(expected):
            raise RuntimeError('postsolve interval count disagrees with known diagonal spectrum')
        count, reason = int(eps.getConverged()), int(eps.getConvergedReason())
        if count != interval_count or reason <= 0:
            raise RuntimeError('solver output count/reason disagrees with interval count')
        values, reported, computed = [], [], []
        vector = matrix.createVecRight()
        try:
            for index in range(count):
                value = float(np.real(eps.getEigenpair(index, vector)))
                u = np.asarray(vector.getArray(readonly=True))
                values.append(value)
                reported.append(float(eps.computeError(index, SLEPc.EPS.ErrorType.RELATIVE)))
                computed.append(float(np.linalg.norm(diagonal * u - value * u)
                                      / (abs(value) * np.linalg.norm(u))))
        finally:
            vector.destroy()
        difference = float(np.max(np.abs(np.sort(values) - expected)))
        passed = (difference <= tol and max(reported) <= residual_limit
                  and max(computed) <= residual_limit
                  and np.all(np.isfinite(values + reported + computed)))
        return dict(state='NEW_POSTSOLVE_COUNT_FIXTURE_PASS' if passed else 'NEW_POSTSOLVE_COUNT_FIXTURE_FAILED',
            fixture_only=True, project_scientific_data_read=False, scientific_acceptance=False,
            task_id=task, node=node, uid=1004, gid=1008, runtime=runtime, resources=resources,
            interval=[lower, upper], expected_count=len(expected),
            conditional_inertia_derived_interval_count=interval_count,
            count_captured_after_solve_before_extraction=True,
            count_captured_before_solve=False,
            count_source='Installed SLEPc3.14.2 EPS_SR.numEigs; inertia-derived only under the reviewed retained-field semantics',
            count_source_provenance_record='logs/sensing_parallel_prerequisites_observation_20261017_r1.supported_count_semantics_result.json',
            count_semantics_review_record='logs/stage1_supported_count_postsolve_fixture_independent_review_20261017_r3.json',
            absolute_endpoint_inertias_observed=False, returned_count_vector_destroyed=True,
            n_eigenpairs=count, converged_reason=reason,
            eigenvalue_max_abs_difference=difference,
            reported_relative_residual_max=max(reported), recomputed_relative_residual_max=max(computed),
            tol=tol, residual_limit=residual_limit,
            final_nconv_is_not_an_independent_count_witness=True), (0 if passed else 1)
    finally:
        if eps is not None:
            eps.destroy()
        matrix.destroy()


if __name__ == '__main__':
    try:
        report, code = fixture()
    except Exception as exc:
        report, code = dict(state='NEW_POSTSOLVE_COUNT_FIXTURE_FAILED', fixture_only=True,
            project_scientific_data_read=False, scientific_acceptance=False,
            error_type=type(exc).__name__, error=str(exc)), 1
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    raise SystemExit(code)
