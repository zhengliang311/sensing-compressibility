"""Scheduler-budgeted compute-node comparison for the accepted t0264 midpoint.

Read only eigenvalue/modal-energy vectors, not residuals or the matrix.  A
successful comparison supplies midpoint evidence, not parent acceptance or a
half2 dispatch.  This entry belongs to its real Scheduleurm direct task.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import sys
import time

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
BASE = ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
PARENT_PREFIX = "all4_w10_0950_0975"
ACCEPTED_PREFIX = "all4_w10_09500000_09562500_recert_r2"
PARENT_NPZ = BASE / "v10k_slepc_slices" / (PARENT_PREFIX + ".npz")
ACCEPTED_NPZ = BASE / "v10k_slepc_slices_r2" / (ACCEPTED_PREFIX + ".npz")
PARENT_JSON = PARENT_NPZ.with_suffix(".json")
PARENT_JSON_SHA256 = "8d7b50301ad8f0467a12fbd72acdb784e0a986a58e2e68f6342e2753868e2c8a"
# Current bounded server-side FILE observation, not a recovered historical pin.
PARENT_SHA256 = "d88aa8ac10325e3833b87dc0dcfe07c927a7ec4f1082291ed2e2b2c01fd734b1"
ACCEPTED_SHA256 = "f40b0441fd9c6d6b5805edd0cfe9009d901be0b1989069eea3dfaec031d3c97a"
ACCEPTED_RUN = "seq17_09500000_09562500_r2_direct_control3_20261015T140138Z"
OUTPUT_DIRECTORY = ROOT / "logs/stage1_seq17_half1_midpoint_compare_capacity_20261016_r3"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
RUNTIME = dict(python_executable=PYTHON, python_version="3.10.14", numpy_version="2.1.3")
BOUNDARY = 0.95625
MEMORY_LIMIT = 1073741824
WALL_SECONDS = 300
IDENTITY = dict(scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", omega=10.0,
    matrix_sha256="ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
    spectral_contract="parseval_full_lifted_projector_v2", tol=1e-9)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(record, expected, label):
    require(isinstance(record, dict) and all(record.get(k) == v for k, v in expected.items()),
            label + " differs")


def close(actual, expected, label, absolute=1e-14):
    require(math.isfinite(float(actual)) and math.isfinite(float(expected))
            and math.isclose(float(actual), float(expected), rel_tol=1e-12, abs_tol=absolute),
            label + " differs")


def compare_scalar_arrays(parent_values, parent_energy, accepted_values, accepted_energy,
                          parent_summary, accepted_summary):
    """Pure fixed-target comparison; callers may supply small synthetic vectors."""
    import numpy as np
    pv, pe, av, ae = [np.asarray(x, dtype=np.float64) for x in
                     (parent_values, parent_energy, accepted_values, accepted_energy)]
    for values, energy, summary, count, interval in (
            (pv, pe, parent_summary, 462, [.95, .975]),
            (av, ae, accepted_summary, 105, [.95, BOUNDARY])):
        same(summary, dict(IDENTITY, status="complete", interval=interval, n_eigenpairs=count),
             "scalar summary identity")
        require(values.shape == energy.shape == (count,) and np.all(np.isfinite(values))
                and np.all(np.isfinite(energy)) and np.all(energy >= 0)
                and np.all(np.diff(values) > 0), "scalar finite/order/count contract differs")
        require(values[0] > interval[0] + 1e-8 and values[-1] < interval[1] - 1e-8,
                "scalar spectrum intersects declared interval boundary")
        close(summary["eigenvalue_min"], values[0], "spectrum minimum")
        close(summary["eigenvalue_max"], values[-1], "spectrum maximum")
        close(summary["modal_energy_sum"], np.sum(energy, dtype=np.float64), "modal energy sum", 1e-9)
        close(summary["parseval_total_energy"], 15915.344416774478, "Parseval total", 1e-9)
    lower, upper = pv < BOUNDARY, pv > BOUNDARY
    require(int(lower.sum()) == 105 and int(upper.sum()) == 357,
            "historical parent midpoint split differs")
    left, right = float(av[-1]), float(pv[upper][0])
    require(left < BOUNDARY - 1e-8 and right > BOUNDARY + 1e-8
            and pv[lower][-1] < BOUNDARY - 1e-8,
            "midpoint intersects the parent or accepted spectrum")
    spectral = float(np.max(np.abs(av - pv[lower])))
    modal = float(np.max(np.abs(ae - pe[lower])))
    require(spectral <= 1e-8 and modal <= 1e-6,
            "accepted child and historical parent scalar modes disagree: "
            f"spectral_match_max_abs={spectral:.17g}, spectral_atol={1e-8:.17g}; "
            f"modal_match_max_abs={modal:.17g}, modal_atol={1e-6:.17g}")
    return dict(sequence=17, half=1, parent_prefix=PARENT_PREFIX, boundary=BOUNDARY,
        accepted_leaf_prefixes=[ACCEPTED_PREFIX], accepted_count=105,
        parent_diagnostic_count=462, diagnostic_lower_count=105, diagnostic_upper_count=357,
        left_max=left, right_min=right, gap=right-left, spectral_match_max_abs=spectral,
        modal_match_max_abs=modal, boundary_review_passed=True)


def write_exclusive(path, payload):
    body = (json.dumps(payload, sort_keys=True, allow_nan=False) + "\n").encode()
    require(len(body) <= 65536, "small comparison record required")
    with path.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())


def binding_identity(binding):
    same(binding, dict(root=str(ROOT), parent_json_sha256=PARENT_JSON_SHA256,
        parent_npz_sha256=PARENT_SHA256, parent_npz_binding_kind="CURRENT_OBSERVED_DIAGNOSTIC_FILE",
        accepted_npz_sha256=ACCEPTED_SHA256, runtime=RUNTIME,
        output_directory=str(OUTPUT_DIRECTORY)), "fixed binding")
    same(binding["parent_summary"], dict(IDENTITY, status="complete", interval=[.95, .975],
        n_eigenpairs=462), "historical diagnostic summary")
    same(binding["accepted_summary"], dict(IDENTITY, status="complete",
        interval=[.95, BOUNDARY], n_eigenpairs=105), "accepted summary")
    same(binding["accepted_acceptance"], dict(state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY",
        task_id="t0264", node="node005", sequence=17, half=1, run_id=ACCEPTED_RUN,
        prefix=ACCEPTED_PREFIX, interval=[.95, BOUNDARY], n_eigenpairs=105,
        tol=1e-9, residual_gate=1e-7, npz_published_original_sha256=ACCEPTED_SHA256,
        root_focused_acceptance="PASS"), "settled child acceptance")


def cpu_pair(binding):
    logical = binding["logical_cpus"]
    require(isinstance(logical, list) and len(logical) == 2
            and all(type(cpu) is int and cpu >= 0 for cpu in logical)
            and logical == sorted(set(logical))
            and set(logical).issubset(os.sched_getaffinity(0)), "one available SMT pair required")
    topology = []
    for cpu in logical:
        directory = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        topology.append(tuple(int((directory / name).read_text()) for name in
                              ("physical_package_id", "core_id")))
        siblings = (directory / "thread_siblings_list").read_text().strip()
        observed = set()
        for term in siblings.split(","):
            bounds = [int(x) for x in term.split("-")]
            observed.update(range(bounds[0], bounds[-1]+1))
        require(observed == set(logical), "actual SMT siblings differ from reserved pair")
    require(topology[0] == topology[1], "logical CPUs are not one physical core")
    return logical


def cpu_ticks(logical):
    rows = {}
    for line in Path("/proc/stat").read_text().splitlines():
        if not line.startswith("cpu") or not line.split()[0][3:].isdigit():
            continue
        cpu = int(line.split()[0][3:])
        if cpu in logical:
            ticks = list(map(int, line.split()[1:9]))
            rows[cpu] = (sum(ticks), ticks[3] + ticks[4])
    require(set(rows) == set(logical), "selected-core kernel observation incomplete")
    return rows


def resource_admission(logical):
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                  if line.startswith("MemAvailable:"))
    load = float(Path("/proc/loadavg").read_text().split()[0])
    allowed_cpu_set = set(os.sched_getaffinity(0))
    require(memory >= 2097152,
            f"live2GiB memory admission held: MemAvailableKiB={memory}, load1m={load}")
    ignored, pid = {os.getpid()}, os.getppid()
    while pid > 1:
        ignored.add(pid)
        pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
    for directory in Path("/proc").iterdir():
        if not directory.name.isdigit() or int(directory.name) in ignored:
            continue
        try:
            if directory.stat().st_uid != 1004:
                continue
            stat = (directory / "stat").read_text()
            fields = stat.rsplit(")", 1)[1].split()
            if fields[0] == "Z":
                continue
            comm = stat.split("(", 1)[1].rsplit(")", 1)[0].lower()
            seconds = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
            if comm.startswith(("python", "julia", "rscript", "java", "matlab")) or (
                    seconds > 10 and comm not in {"sshd", "bash", "sh", "sleep", "tmux"}):
                for thread in (directory / "task").iterdir():
                    mask = set(os.sched_getaffinity(int(thread.name)))
                    # A default full-CPU affinity is eligibility, not a core lease.
                    if allowed_cpu_set.issubset(mask):
                        continue
                    require(not (mask & set(logical)),
                            "selected core overlaps another explicitly pinned compute process")
        except (FileNotFoundError, ProcessLookupError):
            if directory.exists():
                raise ValueError("selected-core competing process observation incomplete")
    before = cpu_ticks(logical)
    time.sleep(.5)
    after = cpu_ticks(logical)
    busy = {}
    for cpu in logical:
        total, idle = after[cpu][0] - before[cpu][0], after[cpu][1] - before[cpu][1]
        require(total > 0, "selected-core kernel interval incomplete")
        busy[str(cpu)] = 1 - idle/total
    require(max(busy.values()) <= .20, "selected physical core currently busy")
    return dict(mem_available_kib=memory, load_1m=load, selected_pair_busy_fraction=busy,
                explicit_pinned_core_overlap=False, unbound_peers_may_share_cpu=True,
                observed_at_epoch=time.time())


def original_bytes(path, expected_sha):
    body = path.read_bytes()
    require(0 < len(body) <= 65536 and hashlib.sha256(body).hexdigest() == expected_sha,
            "original file bytes differ: " + str(path))
    return body


def scalar_vectors(np, path, expected_sha):
    body = original_bytes(path, expected_sha)
    with np.load(io.BytesIO(body), allow_pickle=False) as archive:
        return archive["eigenvalues"].copy(), archive["modal_energy"].copy()


def run(binding, task_id):
    node = socket.gethostname().split(".", 1)[0]
    require(node in {f"node{i:03d}" for i in range(1, 7)}
            and (os.getuid(), os.getgid()) == (1004, 1008)
            and binding.get("node") == node, "matching approved CPU node/UID/GID required")
    require(re.fullmatch(r"t\d+", task_id) is not None
            and os.environ.get("SCHEDULEURM_TASK_ID") == task_id
            and os.environ.get("SCHEDULEURM_LAUNCH_TOKEN"), "real Scheduleurm direct task required")
    require(Path.cwd().resolve() == ROOT and sys.executable == PYTHON,
            "fixed shared working directory and Python required")
    binding_identity(binding)
    OUTPUT_DIRECTORY.mkdir()
    started = time.monotonic()
    base = dict(task_id=task_id, node=node, uid=1004, gid=1008,
        execution_manager="scheduleurm_direct_process", scope="NEW_SEQ17_HALF1_MIDPOINT_SCALAR_COMPARISON",
        scientific_residual_revalidation=False, parent_acceptance=False, half2_dispatch_authorized=False)
    write_exclusive(OUTPUT_DIRECTORY / "intent.json", dict(base, state="CONSUMED_BEFORE_ARRAY_READ",
        parent_json_sha256=PARENT_JSON_SHA256, parent_npz_sha256=PARENT_SHA256,
        parent_npz_binding_kind="CURRENT_OBSERVED_DIAGNOSTIC_FILE", accepted_npz_sha256=ACCEPTED_SHA256,
        accepted_task_id="t0264", boundary=BOUNDARY))
    lock = None
    try:
        def timeout(_signum, _frame):
            raise TimeoutError("fixed300s comparison duration exceeded")
        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(WALL_SECONDS)
        logical = cpu_pair(binding)
        import fcntl
        lock = (ROOT / ".direct_locks/resources" / f"{node}.cpu{min(logical):03d}.lock").open("ab", buffering=0)
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        admission = resource_admission(logical)
        os.sched_setaffinity(0, {min(logical)})
        for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[name] = "1"
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
        import numpy as np
        runtime = dict(python_executable=sys.executable, python_version=sys.version.split()[0],
                       numpy_version=np.__version__)
        write_exclusive(OUTPUT_DIRECTORY / "runtime.json", dict(base, runtime=runtime,
            sys_version=sys.version, admission=admission, logical_cpus=logical,
            affinity=list(os.sched_getaffinity(0)), physical_cores=1,
            virtual_address_limit_bytes=MEMORY_LIMIT, wall_seconds=WALL_SECONDS,
            scalar_arrays_loaded=False))
        require(runtime == RUNTIME, "observed Python/NumPy runtime differs from reviewed binding")
        require(json.loads(original_bytes(PARENT_JSON, PARENT_JSON_SHA256)) == binding["parent_summary"],
                "original parent JSON differs from bound diagnostic summary")
        pv, pe = scalar_vectors(np, PARENT_NPZ, PARENT_SHA256)
        av, ae = scalar_vectors(np, ACCEPTED_NPZ, ACCEPTED_SHA256)
        comparison = compare_scalar_arrays(pv, pe, av, ae,
            binding["parent_summary"], binding["accepted_summary"])
        report = dict(base, state="MIDPOINT_SCALAR_COMPARISON_COMPLETE", comparison=comparison,
                      elapsed_seconds=time.monotonic()-started)
        write_exclusive(OUTPUT_DIRECTORY / "result.json", report)
        return report
    except Exception as exc:
        report = dict(base, state="MIDPOINT_SCALAR_COMPARISON_FAILED", error_type=type(exc).__name__,
                      error=str(exc), elapsed_seconds=time.monotonic()-started)
        write_exclusive(OUTPUT_DIRECTORY / "result.json", report)
        raise
    finally:
        signal.alarm(0)
        if lock is not None:
            lock.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding-json", type=Path, required=True)
    parser.add_argument("--scheduler-task-id", required=True)
    args = parser.parse_args(argv)
    body = args.binding_json.read_bytes()
    require(0 < len(body) <= 65536, "small fixed binding JSON required")
    print(json.dumps(run(json.loads(body), args.scheduler_task_id), sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
