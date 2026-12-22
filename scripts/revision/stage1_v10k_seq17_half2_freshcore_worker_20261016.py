"""Continue the unstarted seq17 second half with fresh compute-node placement.

The original installed numerical libraries, solver, all-record validation and
publication functions are reused without changing their scientific settings.
The accepted first half and real midpoint comparison are scalar prerequisites;
they are not rerun and do not make the diagnostic historical parent accepted.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

NUMERICAL_SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_seq17_half1_direct_20261015")
CANONICAL_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
sys.path.insert(0, str(CANONICAL_ROOT / NUMERICAL_SNAPSHOT_REL / "scripts/revision"))
import stage1_v10k_slurm_runner_v1 as engine
import stage1_v10k_parallel_runner_v3 as v3

ROOT = engine.CANONICAL_ROOT
WORKER_REL = Path("scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py")
SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_seq17_half2_freshcore_20261016")
MANIFEST_REL = SNAPSHOT_REL / "configs/direct_execution.json"
BUNDLE_FILES = tuple(Path("scripts/revision") / name for name in (
    WORKER_REL.name, "stage1_v10k_slurm_runner_v1.py",
    "stage1_v10k_parallel_runner_v3.py", "stage1_slepc_spectrum_slice.py"))
PROTOCOL = "scheduleurm_direct_seq17_half2_freshcore_v1"
PREFIX = "all4_w10_09562500_09625000_recert_r2"
INTERVAL = [0.95625, 0.9625]
RUN_ID_PREFIX = "seq17_09562500_09625000_r2_freshcore_"
MEMORY_LIMIT = 68719476736
RESOURCE_POLICY = "human_authorized_measured_cpu_pool_20261016_r3"
SETTINGS = dict(allocated_logical_cpus=24, scientific_physical_cores=12,
    memory_gib=64, minimum_live_available_memory_gib=96,
    load_is_independent_veto=False, walltime_seconds=86400, watchdog_seconds=82800,
    heartbeat_seconds=300, tol=1e-9, residual_gate=1e-7,
    cpu_resource_policy=RESOURCE_POLICY, max_parallel_jobs=6, max_jobs_per_node=1)


def validate_direct_context(hostname, uid, gid, task_id):
    node = hostname.split(".", 1)[0]
    if node not in engine.CPU_NODES or (uid, gid) != (1004, 1008):
        raise v3.DirectRunError("direct science requires node001-006 and UID1004/GID1008")
    if re.fullmatch(r"t\d+", task_id) is None:
        raise v3.DirectRunError("a real scheduleurm task identity is required")
    return node


def validate_scheduler_context(task_id, environment):
    if (environment.get("SCHEDULEURM_TASK_ID") != task_id
            or not environment.get("SCHEDULEURM_LAUNCH_TOKEN")):
        raise v3.DirectRunError("the direct worker must belong to its actual scheduleurm launch")


def validate_cpu_binding(allowed, logical, topology):
    logical = tuple(logical)
    if (len(logical) != 24 or len(set(logical)) != 24
            or not set(logical).issubset(allowed)):
        raise v3.DirectRunError("worker must reserve 24 available logical CPUs")
    by_core = {}
    for cpu in logical:
        by_core.setdefault(tuple(topology[cpu]), []).append(cpu)
    if len(by_core) != 12 or any(len(group) != 2 for group in by_core.values()):
        raise v3.DirectRunError("24 logical CPUs must map to 12 complete two-thread cores")
    return tuple(min(by_core[key]) for key in sorted(by_core))


def validate_preparation_binding(admission):
    if (admission.get("cpu_resource_policy") != RESOURCE_POLICY
            or admission.get("parallel_interval_limit") != 6
            or admission.get("actual_target_admission") != "AT_WORKER_BEFORE_SCIENCE"):
        raise v3.DirectRunError("fixed worker-side CPU resource admission binding differs")


def validate_scientific_prerequisites(manifest):
    preceding = manifest.get("preceding_child_acceptance", {})
    expected = dict(state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY", task_id="t0264",
        node="node005", sequence=17, half=1,
        run_id="seq17_09500000_09562500_r2_direct_control3_20261015T140138Z",
        prefix="all4_w10_09500000_09562500_recert_r2", interval=[0.95, 0.95625],
        n_eigenpairs=105, tol=1e-9, residual_gate=1e-7,
        npz_published_original_sha256="f40b0441fd9c6d6b5805edd0cfe9009d901be0b1989069eea3dfaec031d3c97a",
        root_focused_acceptance="PASS")
    if any(preceding.get(key) != value for key, value in expected.items()):
        raise v3.DirectRunError("the actual accepted first-half prerequisite differs")
    midpoint = manifest.get("midpoint_acceptance", {})
    expected = dict(state="SCIENTIFICALLY_ACCEPTED_MIDPOINT_ONLY", task_id="t4112",
        node="node006", scheduler_state="done", scheduler_exit_code=0,
        independent_disposition="PASS_SCIENTIFIC_MIDPOINT_ONLY", parent_acceptance=False,
        full_stage1_or_energy_promotion=False)
    if any(midpoint.get(key) != value for key, value in expected.items()):
        raise v3.DirectRunError("the actual accepted midpoint prerequisite differs")
    comparison = midpoint.get("comparison", {})
    expected = dict(sequence=17, half=1, parent_prefix="all4_w10_0950_0975",
        accepted_leaf_prefixes=["all4_w10_09500000_09562500_recert_r2"],
        accepted_child_original_task="t0264", accepted_child_original_node="node005",
        boundary=0.95625, accepted_count=105, left_max=0.956191224430094,
        right_min=0.9562746058257933, gap=8.338139569930014e-5,
        spectral_match_max_abs=2.3544166616318307e-11, spectral_atol=1e-8,
        modal_match_max_abs=4.1840899411837995e-8, modal_atol=1e-6,
        boundary_exclusion=1e-8, both_boundary_distances_exceed_exclusion=True,
        boundary_review_passed=True)
    if any(comparison.get(key) != value for key, value in expected.items()):
        raise v3.DirectRunError("the real midpoint comparison differs")
    # The diagnostic upper-parent count covers [.95625,.975], not this half.
    # No expected half2 count or invented .9625 boundary evidence is supplied.
    proof = manifest.get("pre_science_failure_proof", {})
    expected = dict(state="PASS_ORIGINAL_LOG_PRE_SCIENCE_RESOURCE_REJECTION",
        task_id="t4123", node="node006",
        run_id="seq17_09562500_09625000_r2_direct_20261016T051219Z",
        prefix=PREFIX, interval=INTERVAL, scientific_solver_started=False,
        exact_run_claim_canonical_absent=True,
        source_record="logs/stage1_t4123_prescience_failure_observation_20261016_r1.qualification.json")
    if any(proof.get(key) != value for key, value in expected.items()):
        raise v3.DirectRunError("the original half2 pre-science rejection proof differs")


def check_manifest(root, manifest, node, run_id, task_id):
    if (manifest.get("execution_protocol") != PROTOCOL or manifest.get("half") != 2
            or manifest.get("sequence") != 17 or manifest.get("prefix") != PREFIX
            or manifest.get("interval") != INTERVAL or manifest.get("requested_node") is not None
            or manifest.get("allowed_nodes") != list(engine.CPU_NODES)
            or node not in manifest["allowed_nodes"]
            or manifest.get("logical_cpu_list") is not None
            or manifest.get("code_snapshot") != SNAPSHOT_REL.as_posix()
            or manifest.get("run_id") != run_id
            or manifest.get("scheduler_task_id") not in (None, task_id)
            or any(manifest.get(key) != value for key, value in SETTINGS.items())):
        raise v3.DirectRunError("new direct half2 manifest differs from the fixed work order")
    suffix = run_id[len(RUN_ID_PREFIX):] if run_id.startswith(RUN_ID_PREFIX) else ""
    if not suffix or not suffix.replace("_", "").isalnum() or len(run_id) > 127:
        raise v3.DirectRunError("new direct run identity differs")
    validate_scientific_prerequisites(manifest)
    expected = {(SNAPSHOT_REL / WORKER_REL).as_posix()} | {
        (NUMERICAL_SNAPSHOT_REL / relative).as_posix() for relative in BUNDLE_FILES[1:]}
    if set(manifest.get("files", {})) != expected:
        raise v3.DirectRunError("the four required worker/solver source members differ")
    control = SNAPSHOT_REL / WORKER_REL
    if v3.sha256_file(root / control) != manifest["files"][control.as_posix()]:
        raise v3.DirectRunError("new control source differs")
    for module in (engine, v3):
        expected_module = root / NUMERICAL_SNAPSHOT_REL / "scripts/revision" / Path(module.__file__).name
        if Path(module.__file__).resolve() != expected_module.resolve():
            raise v3.DirectRunError("numerical library must reuse the original installed snapshot")
    scientific = {path.as_posix(): digest for path, digest in v3.EXPECTED_HASHES.items()}
    if manifest.get("scientific_dependencies") != scientific:
        raise v3.DirectRunError("accepted scientific dependency binding differs")
    solver = root / NUMERICAL_SNAPSHOT_REL / "scripts/revision" / v3.SOLVER_BUNDLE_NAME
    if manifest["files"][solver.relative_to(root).as_posix()] != v3.EXPECTED_SOLVER_SHA256:
        raise v3.DirectRunError("accepted scientific solver differs")
    return solver


def explicit_pinned_cpus(allowed, thread_masks):
    """Full-domain affinity permits execution; it is not a physical-core lease."""
    occupied = set()
    for mask in thread_masks:
        if not set(allowed).issubset(mask):
            occupied.update(mask)
    return occupied


def select_idle_pairs(pairs, occupied, per_cpu_busy):
    eligible = [tuple(pair) for pair in pairs if len(pair) == 2
        and not set(pair).intersection(occupied)
        and max(per_cpu_busy[cpu] for cpu in pair) <= .20]
    eligible.sort(key=lambda pair: (max(per_cpu_busy[cpu] for cpu in pair), min(pair)))
    if len(eligible) < 12:
        raise v3.DirectRunError("fewer than12 live idle complete SMT pairs without explicit pinned peers")
    return tuple(sorted(cpu for pair in eligible[:12] for cpu in pair))


def observe_cpu_placement():
    allowed = tuple(sorted(os.sched_getaffinity(0)))
    topology = engine.topology_for(allowed)
    groups = {}
    for cpu in allowed:
        groups.setdefault(topology[cpu], []).append(cpu)
    pairs = []
    for pair in groups.values():
        if len(pair) != 2:
            continue
        for cpu in pair:
            siblings = set()
            for term in Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list").read_text().strip().split(","):
                ends = [int(value) for value in term.split("-")]
                siblings.update(range(ends[0], ends[-1] + 1))
            if siblings != set(pair):
                raise v3.DirectRunError("actual complete SMT siblings differ from topology")
        pairs.append(tuple(pair))
    ignored, parent = {os.getpid()}, os.getppid()
    while parent > 1:
        ignored.add(parent)
        parent = int(Path("/proc", str(parent), "stat").read_text().rsplit(")", 1)[1].split()[1])
    masks, peer_pids = [], []
    for directory in Path("/proc").iterdir():
        if not directory.name.isdigit() or int(directory.name) in ignored:
            continue
        try:
            if directory.stat().st_uid != 1004:
                continue
            status = (directory / "stat").read_text()
            fields = status.rsplit(")", 1)[1].split()
            if fields[0] == "Z":
                continue
            comm = status.split("(", 1)[1].rsplit(")", 1)[0].lower()
            seconds = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
            if comm.startswith(("python", "julia", "rscript", "java", "matlab")) or (
                    seconds > 10 and comm not in {"sshd", "bash", "sh", "sleep", "tmux"}):
                argv = (directory / "cmdline").read_bytes().split(b"\0")
                if any(b"stage1_v10k" in token or b"stage1_slepc_spectrum_slice.py" in token for token in argv):
                    raise v3.DirectRunError("another own-user V10k process is live on this node")
                masks.extend(set(os.sched_getaffinity(int(thread.name))) for thread in (directory / "task").iterdir())
                peer_pids.append(int(directory.name))
        except (FileNotFoundError, ProcessLookupError):
            if directory.exists():
                raise v3.DirectRunError("live target thread-affinity observation became incomplete")
    occupied = explicit_pinned_cpus(allowed, masks)
    per_cpu_busy = v3.selected_cpu_busy(allowed)
    logical = select_idle_pairs(pairs, occupied, per_cpu_busy)
    selected = validate_cpu_binding(allowed, logical, topology)
    return logical, selected, dict(allowed_logical_cpus=len(allowed),
        complete_smt_pairs=len(pairs), selected_logical_cpu_busy={str(cpu): per_cpu_busy[cpu] for cpu in logical},
        own_compute_peer_pids=peer_pids, explicit_pinned_core_overlap=False,
        unbound_peers_may_share_cpu=True, full_domain_affinity_is_not_reservation=True)


def measured_resource_snapshot(selected):
    """Retain real core/memory/disk observations without a whole-node load veto."""
    load = float(Path("/proc/loadavg").read_text().split()[0])
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in {"MemAvailable", "MemTotal"}:
            memory[key] = int(value.strip().split()[0])
    disk = os.statvfs(CANONICAL_ROOT)
    free_disk_kib = int(disk.f_bavail * disk.f_frsize // 1024)
    per_cpu_busy = v3.selected_cpu_busy(selected)
    mean_busy = sum(per_cpu_busy.values()) / len(per_cpu_busy)
    max_busy = max(per_cpu_busy.values())
    snapshot = dict(logical_cpus=os.cpu_count() or 0, load_1m=load,
        load_is_independent_veto=False, mem_available_kib=memory.get("MemAvailable", -1),
        mem_total_kib=memory.get("MemTotal", -1), free_disk_kib=free_disk_kib,
        selected_cpu_busy={str(cpu): value for cpu, value in per_cpu_busy.items()},
        selected_cpu_mean_busy=mean_busy, selected_cpu_max_busy=max_busy)
    if mean_busy > .35 or max_busy > .90:
        raise v3.DirectRunError(f"selected CPUs are too busy: {snapshot}")
    if free_disk_kib < v3.MIN_FREE_DISK_KIB:
        raise v3.DirectRunError(f"insufficient shared-storage free space: {snapshot}")
    return snapshot


def fresh_target_admission(root, node, logical, selected, placement):
    """Observe the selected compute node after queue waiting, before any science."""
    validate_cpu_binding(tuple(os.sched_getaffinity(0)), logical, engine.topology_for(logical))
    live = measured_resource_snapshot(selected)
    if live["mem_available_kib"] < 100663296:
        raise v3.DirectRunError("live target96GiB memory admission held")
    engine.ensure_absent(root / v3.RESULT_DIR_REL / PREFIX)
    if (root / ".scheduleurm_claims/stage1_v10k" / PREFIX).exists():
        raise v3.DirectRunError("the sole scientific coordinate is already claimed")
    return dict(cpu_resource_policy=RESOURCE_POLICY, parallel_interval_limit=6,
        load_is_independent_veto=False,
        captured_at_epoch=time.time(), node=node, live_target_complete=True,
        actual_target_admission="COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE", resources=live,
        placement=placement)


def prepare_cpu_selection(root, node):
    """Small preparation-only observation; actual worker admission remains mandatory."""
    if validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), "t0") != node:
        raise v3.DirectRunError("preparation node differs from the actual CPU host")
    logical, selected, placement = observe_cpu_placement()
    locks = acquire_locks(root, node, selected)
    try:
        facts = fresh_target_admission(root, node, logical, selected, placement)
    finally:
        locks.close()
    facts["actual_target_admission"] = "PREPARATION_ONLY_REOBSERVE_AT_WORKER"
    facts["scientific_execution"] = False
    return logical, selected, facts


class Locks:
    def __init__(self, streams, paths):
        self.streams, self.paths = streams, paths

    @property
    def fds(self):
        return tuple(stream.fileno() for stream in self.streams)

    @property
    def resource_identities(self):
        # The original verifier checks exactly node+12 CPU locks; the shared
        # guard and one of six interval slots remain inherited separately.
        return tuple(dict(fd=stream.fileno(), path=str(path),
            device=os.fstat(stream.fileno()).st_dev, inode=os.fstat(stream.fileno()).st_ino)
            for stream, path in zip(self.streams[2:], self.paths[2:]))

    def close(self):
        while self.streams:
            self.streams.pop().close()


def acquire_locks(root, node, selected):
    """Share the original guard; retain node/12-core and one of six intervals."""
    import fcntl
    streams, paths = [], []
    resources = root / ".direct_locks/resources"
    try:
        guard = root / ".direct_locks/stage1_v10k.lock"
        guard.parent.mkdir(parents=True, exist_ok=True)
        streams.append(guard.open("ab", buffering=0))
        paths.append(guard)
        fcntl.flock(streams[-1].fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        admission = v3.acquire_lock(resources / "scheduleurm_v10k_interval_admission.lock")
        try:
            for index in range(6):
                path = resources / f"scheduleurm_v10k_interval_slot{index}.lock"
                try:
                    stream = v3.acquire_lock(path)
                except v3.DirectRunError:
                    continue
                streams.append(stream)
                paths.append(path)
                break
            else:
                raise v3.DirectRunError("all six original interval slots are occupied")
            for name in (node + ".v10k.lock", *(f"{node}.cpu{cpu:03d}.lock" for cpu in selected)):
                path = resources / name
                streams.append(v3.acquire_lock(path))
                paths.append(path)
        finally:
            admission.close()
        return Locks(streams, paths)
    except Exception:
        Locks(streams, paths).close()
        raise


def solver_command(root, solver, staged_prefix, selected):
    return ["taskset", "-c", ",".join(map(str, selected)), "/usr/bin/time", "-v", "-o",
        str(staged_prefix) + ".time.txt", str(v3.PYTHON_BIN), "-u", str(solver),
        "--registry", "configs/fullscale_systems_registry.csv", "--scale-id", "tamu_voltage_N10000",
        "--subset", "L1+L2+L3+L4", "--omega", "10", f"--lower={INTERVAL[0]:.17g}",
        f"--upper={INTERVAL[1]:.17g}", "--tol", "1e-9", "--max-relative-residual", "1e-7",
        "--out-prefix", str(staged_prefix.relative_to(root))]


def solver_environment(root):
    environment = os.environ.copy()
    for key in ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD"):
        environment.pop(key, None)
    environment.update(PETSC_DIR=v3.PETSC_DIR, PETSC_ARCH=v3.PETSC_ARCH, SLEPC_DIR=v3.SLEPC_DIR,
        PYTHONPATH=v3.SLEPC_PYTHON + (":" + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""),
        PATH=f"{v3.PETSC_DIR}/{v3.PETSC_ARCH}/bin:" + environment.get("PATH", ""),
        LD_LIBRARY_PATH=f"{v3.SLEPC_DIR}/{v3.PETSC_ARCH}/lib:{v3.PETSC_DIR}/{v3.PETSC_ARCH}/lib:"
            + environment.get("LD_LIBRARY_PATH", ""),
        MPICH_CC="/usr/bin/gcc", MPICH_CXX="/usr/bin/g++", MPICH_FC="/usr/bin/gfortran",
        OMP_NUM_THREADS="12", MKL_NUM_THREADS="12", OPENBLAS_NUM_THREADS="12", PYTHONOPTIMIZE="0",
        SENSINGCOMPRESS_REPO_ROOT=str(root), LC_ALL="C", LANG="C")
    return environment


def scientific_members(wrapper_pid, solver_pid=None):
    """Return only this worker's scientific subtree in the scheduler group."""
    members = v3.process_group_members(os.getpgrp())
    owned = {wrapper_pid}
    if solver_pid is not None:
        owned.add(solver_pid)
    while True:
        expanded = owned | {int(item["pid"]) for item in members if int(item["ppid"]) in owned}
        if expanded == owned:
            return [item for item in members if int(item["pid"]) in owned]
        owned = expanded


def discover_solver(process, solver_argv, timeout_seconds=30):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        matches = [item for item in scientific_members(process.pid)
            if item["ppid"] == process.pid and tuple(item["argv"]) == solver_argv]
        if len(matches) == 1:
            return int(matches[0]["pid"]), int(matches[0]["start_ticks"])
        if len(matches) > 1:
            raise v3.DirectRunError("multiple exact direct solver processes")
        if process.poll() is not None:
            break
        time.sleep(0.1)
    raise v3.DirectRunError("cannot identify the direct worker's exact Python solver")


def validate_compute_chain(process, wrapper_ticks, solver_pid, solver_ticks, command, selected, locks):
    wrapper, solver = v3.process_identity(process.pid), v3.process_identity(solver_pid)
    for identity, ticks, parent, argv in (
            (wrapper, wrapper_ticks, os.getpid(), tuple(command[3:])),
            (solver, solver_ticks, process.pid, tuple(command[7:]))):
        if (identity["start_ticks"] != ticks or identity["ppid"] != parent
                or identity["pgid"] != os.getpgrp() or identity["sid"] != os.getsid(0)
                or identity["affinity"] != list(selected) or tuple(identity["argv"]) != argv
                or "--force" in identity["argv"]):
            raise v3.DirectRunError("direct compute chain identity/affinity/scheduler group differs")
    members = scientific_members(process.pid, solver_pid)
    if {item["pid"] for item in members} != {process.pid, solver_pid}:
        raise v3.DirectRunError("unexpected direct scientific subtree members")
    return dict(time_wrapper=wrapper, python_solver=solver, group_members=members,
        time_wrapper_lock_fds=v3.verify_inherited_lock_fds(process.pid, locks.resource_identities),
        python_solver_lock_fds=v3.verify_inherited_lock_fds(solver_pid, locks.resource_identities))


def terminate_science(process, solver_pid, reason):
    """Stop the scientific subtree without signalling the scheduler's shell."""
    if process is None:
        return
    members = scientific_members(process.pid, solver_pid)
    if members:
        v3.emit("runner_terminate", reason=reason, members=members)
    for item in reversed(members):
        try:
            os.kill(item["pid"], signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + v3.TERMINATION_GRACE_SECONDS
    while scientific_members(process.pid, solver_pid) and time.monotonic() < deadline:
        process.poll()
        time.sleep(1)
    for item in scientific_members(process.pid, solver_pid):
        try:
            os.kill(item["pid"], signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait(timeout=30)
    if scientific_members(process.pid, solver_pid):
        raise v3.DirectRunError("direct scientific processes remain live; resource locks retained")


def run_science(root, solver, manifest, run_id, task_id, node, selected, logical, locks):
    run_dir = root / ".scheduleurm_runs/stage1_v10k" / run_id
    claim_dir = root / ".scheduleurm_claims/stage1_v10k" / PREFIX
    canonical = root / v3.RESULT_DIR_REL / PREFIX
    process, solver_pid, created_run = None, None, False
    signals, streams = [], []
    status, reason, exit_code = "runner_failed", "runner_exception", 1
    receipt = dict(state="RUNNING", execution_protocol=PROTOCOL, run_id=run_id,
        scheduler_task_id=task_id, node=node, sequence=17, half=2, prefix=PREFIX, interval=INTERVAL,
        failed_child_job_id="19395", failed_child_prefix="all4_w10_09500000_09625000_recert_r2",
        preceding_accepted_task_id="t0264", accepted_midpoint_task_id="t4112", boundary=0.95625,
        manifest=MANIFEST_REL.as_posix(), allocated_logical_cpus=list(logical),
        scientific_physical_cpus=list(selected), resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1",
        parallel_interval_limit=6, cpu_resource_policy=RESOURCE_POLICY, admission=manifest["admission"],
        heartbeat_seconds=300, watchdog_seconds=82800, tol=1e-9, residual_gate=1e-7,
        dependency_sha256=manifest["scientific_dependencies"], virtual_address_limit_bytes=MEMORY_LIMIT,
        started_at=engine.utc_now())
    previous = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)}
    for number in previous:
        signal.signal(number, lambda value, _frame: signals.append(value))
    try:
        engine.ensure_absent(canonical)
        run_dir.mkdir(parents=True, exist_ok=False)
        created_run = True
        claim_dir.mkdir(parents=True, exist_ok=False)
        v3.atomic_json_no_replace(run_dir / "intent.json", dict(receipt, state="CONSUMED_BEFORE_SOLVER"))
        v3.atomic_json_no_replace(run_dir / "receipt.json", receipt)
        v3.atomic_json_no_replace(claim_dir / "claim.json", receipt)
        staging = run_dir / "staging"
        staging.mkdir()
        staged_prefix = staging / PREFIX
        command = solver_command(root, solver, staged_prefix, selected)
        for name in ("solver.stdout.log", "solver.stderr.log"):
            streams.append((run_dir / name).open("xb", buffering=0))
        engine.check_interrupted(signals, "before_solver_start")
        process = subprocess.Popen(command, cwd=root, env=solver_environment(root), stdin=subprocess.DEVNULL,
            stdout=streams[0], stderr=streams[1], start_new_session=False, pass_fds=locks.fds)
        wrapper_ticks = v3.process_start_ticks(process.pid)
        solver_pid, solver_ticks = discover_solver(process, tuple(command[7:]))
        v3.atomic_json_no_replace(run_dir / "solver.json", dict(receipt, pid=process.pid, command=command))
        start, next_heartbeat, index = time.monotonic(), 0, 0
        while process.poll() is None:
            now = time.monotonic()
            if signals or now - start >= 82800:
                reason = f"signal_{signals[0]}" if signals else "watchdog_timeout"
                exit_code = 128 + signals[0] if signals else 124
                terminate_science(process, solver_pid, reason)
                break
            if now >= next_heartbeat:
                chain = validate_compute_chain(process, wrapper_ticks, solver_pid, solver_ticks,
                    command, selected, locks)
                v3.atomic_json_no_replace(run_dir / f"heartbeat_{index:06d}.json",
                    dict(receipt, pid=process.pid, elapsed_seconds=now-start, at=engine.utc_now(), compute_chain=chain))
                index += 1
                next_heartbeat = now + 300
            time.sleep(2)
        returncode = process.wait(timeout=180)
        if signals:
            reason, exit_code = f"signal_{signals[0]}", 128 + signals[0]
        if reason == "watchdog_timeout" or reason.startswith("signal_"):
            status = "terminated"
        elif returncode:
            status, reason = "solver_failed", f"solver_returncode_{returncode}"
            exit_code = returncode if 0 < returncode < 256 else 1
        else:
            engine.check_interrupted(signals, "before_result_validation")
            for stream in streams:
                stream.flush()
                os.fsync(stream.fileno())
            staged = dict(json=staged_prefix.with_suffix(".json"), npz=staged_prefix.with_suffix(".npz"),
                time=Path(str(staged_prefix) + ".time.txt"))
            validation = v3.validate_staged_result(staged["json"], staged["npz"], staged["time"], *INTERVAL)
            def record_publication(hashes, paths):
                published = dict(receipt, state="COMPLETED", validation=validation, canonical=paths,
                    sha256=hashes, json_published_last=True, completed_at=engine.utc_now())
                v3.atomic_json_no_replace(run_dir / "published.json", published)
                v3.atomic_json_no_replace(claim_dir / "complete.json", published)
            engine.publish_with_signal_barrier(staged, canonical, signals, after_publish=record_publication)
            status, reason, exit_code = "complete", "scientific_result_published", 0
    except engine.RunInterruptedError as exc:
        status, reason, exit_code = "terminated", str(exc), 128 + exc.signum
    except Exception as exc:
        if signals:
            status, reason, exit_code = ("terminated",
                f"signal_{signals[0]}_during_{type(exc).__name__}: {exc}", 128 + signals[0])
        else:
            reason = f"{type(exc).__name__}: {exc}"
            raise
    finally:
        for stream in streams:
            stream.close()
        cleanup_error = None
        try:
            terminate_science(process, solver_pid, reason)
            locks.close()
        except Exception as exc:
            cleanup_error = str(exc)
            raise
        finally:
            try:
                if created_run:
                    v3.atomic_json_no_replace(run_dir / "exit.json", dict(receipt, status=status, reason=reason,
                        exit_code=exit_code, solver_returncode=process.returncode if process else None,
                        cleanup_error=cleanup_error, finished_at=engine.utc_now()))
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)
    return exit_code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--half", type=int, choices=(2,), required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--scheduler-task-id", required=True)
    args = parser.parse_args(argv)
    node = validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), args.scheduler_task_id)
    validate_scheduler_context(args.scheduler_task_id, os.environ)
    root = ROOT.resolve()
    if (Path.cwd().resolve() != root or args.manifest.resolve() != (root / MANIFEST_REL).resolve()
            or Path(__file__).resolve() != (root / SNAPSHOT_REL / WORKER_REL).resolve()):
        raise v3.DirectRunError("worker/cwd/manifest must use the new exclusive half2 snapshot")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    solver = check_manifest(root, manifest, node, args.run_id, args.scheduler_task_id)
    validate_preparation_binding(manifest.get("admission", {}))
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
    # Verify the fixed original inputs before the short placement/admission sequence.
    v3.verify_dependency_hashes()
    logical, selected, placement = observe_cpu_placement()
    locks = acquire_locks(root, node, selected)
    try:
        live_admission = fresh_target_admission(root, node, logical, selected, placement)
        os.sched_setaffinity(0, logical)
    except Exception:
        locks.close()
        raise
    return run_science(root, solver, dict(manifest, admission=live_admission), args.run_id,
                       args.scheduler_task_id, node, selected, logical, locks)


if __name__ == "__main__":
    raise SystemExit(main())
