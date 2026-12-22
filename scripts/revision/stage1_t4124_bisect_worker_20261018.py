"""Run one explicitly chosen phase of the newly authorized failed-half bisection.

The scalar midpoint plan, lower child and upper child have distinct one-shot
identities.  A successful phase does not launch another phase.  Installed
numerical, resource and all-record validation functions are reused unchanged.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import time

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
NUMERICAL_SNAPSHOT = Path("code_snapshots/stage1_v10k_seq17_half1_direct_20261015")
RESOURCE_SNAPSHOT = Path("code_snapshots/stage1_v10k_seq17_half2_freshcore_20261016")
for snapshot in (NUMERICAL_SNAPSHOT, RESOURCE_SNAPSHOT):
    sys.path.insert(0, str(ROOT / snapshot / "scripts/revision"))
import stage1_v10k_seq17_half2_freshcore_worker_20261016 as fresh

engine, v3 = fresh.engine, fresh.v3
SNAPSHOT_REL = Path("code_snapshots/stage1_t4124_bisect_20261018_r1")
PROTOCOL = "scheduleurm_t4124_bisect_v1"
WORKER_NAME = "stage1_t4124_bisect_worker_20261018.py"
MIDPOINT_HELPER_NAME = "stage1_t4124_bisect_midpoint_20261018.py"
PARENT_INTERVAL = [0.95625, 0.9625]
CUT = 0.959375
CHILDREN = {
    "lower": dict(prefix="all4_w10_09562500_09593750_recert_r3",
                  interval=[0.95625, 0.959375]),
    "upper": dict(prefix="all4_w10_09593750_09625000_recert_r3",
                  interval=[0.959375, 0.9625]),
}
MIDPOINT_PREFIX = "t4124_cut09593750_midpoint_20261018_r1"
MIDPOINT_RUNS_REL = Path(".scheduleurm_runs/stage1_v10k_bisect_midpoint")
CHILD_RUNS_REL = Path(".scheduleurm_runs/stage1_v10k")
SETTINGS = dict(fresh.SETTINGS)
ORIGINAL_FILES = {
    (NUMERICAL_SNAPSHOT / "scripts/revision/stage1_v10k_slurm_runner_v1.py").as_posix():
        "380215ad0d828cef2bf01981e4bb888db32c08c768043ae5f578a2694e153167",
    (NUMERICAL_SNAPSHOT / "scripts/revision/stage1_v10k_parallel_runner_v3.py").as_posix():
        "79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f",
    (NUMERICAL_SNAPSHOT / "scripts/revision/stage1_slepc_spectrum_slice.py").as_posix():
        "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390",
    (RESOURCE_SNAPSHOT / "scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py").as_posix():
        "75450c7057d1a9119a071218c589b422d134b9f9be5a8ed419ec5f13166e577a",
}


def run_id_prefix(phase):
    if phase not in ("midpoint", "lower", "upper"):
        raise v3.DirectRunError("only the three fixed bisection phases are supported")
    return "t4124_cut09593750_" + phase + "_20261018_"


def manifest_relative(phase):
    run_id_prefix(phase)
    return SNAPSHOT_REL / "configs" / (phase + ".json")


def phase_target(phase):
    if phase == "midpoint":
        return dict(prefix=MIDPOINT_PREFIX, interval=PARENT_INTERVAL)
    run_id_prefix(phase)
    return CHILDREN[phase]


def validate_failure_provenance(failure):
    expected = dict(state="COMPLETE_REFERENCE_DIAGNOSIS_NUMERICAL_RESIDUAL_FAILED_NOT_ACCEPTED",
        task_id="t7322", interval=PARENT_INTERVAL, residual_gate_unchanged=1e-7,
        raw_over_gate=13, qr_ritz_over_gate=13)
    if any(failure.get(key) != value for key, value in expected.items()):
        raise v3.DirectRunError("actual failed-half reference diagnosis differs")


def validate_phase_prerequisites(manifest, phase):
    validate_failure_provenance(manifest.get("failure_provenance", {}))
    if phase == "midpoint":
        return
    midpoint = manifest.get("midpoint_acceptance", {})
    exact = dict(state="ACCEPTED_NEW_FAILED_HALF_MIDPOINT_PLAN_ONLY", cut=CUT,
        parent_interval=PARENT_INTERVAL, boundary_passed=True, source_task="t4124",
        source_reference_task="t7322", scientific_child_acceptance=False)
    if (any(midpoint.get(key) != value for key, value in exact.items())
            or re.fullmatch(r"t\d+", str(midpoint.get("midpoint_task_id", ""))) is None):
        raise v3.DirectRunError("actual newly accepted midpoint plan is required")
    if phase == "lower":
        return
    preceding = manifest.get("preceding_child_acceptance", {})
    expected = dict(state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY",
        prefix=CHILDREN["lower"]["prefix"], interval=CHILDREN["lower"]["interval"],
        tol=1e-9, residual_gate=1e-7)
    if (any(preceding.get(key) != value for key, value in expected.items())
            or re.fullmatch(r"t\d+", str(preceding.get("task_id", ""))) is None):
        raise v3.DirectRunError("the real accepted lower bisection child is required")
    boundary = manifest.get("shared_boundary_acceptance", {})
    exact = dict(state="ACCEPTED_REAL_SHARED_BOUNDARY_FOR_UPPER_CHILD",
        boundary=CUT, lower_prefix=CHILDREN["lower"]["prefix"],
        source_reference_task="t7322", real_lower_child_accepted=True)
    if any(boundary.get(key) != value for key, value in exact.items()):
        raise v3.DirectRunError("actual new lower-child shared-boundary evidence is required")
    for key, limit in (("spectral_match_max_abs", 1e-8), ("modal_match_max_abs", 1e-6)):
        value = boundary.get(key)
        if (type(value) not in (int, float) or not math.isfinite(value)
                or not 0 <= value <= limit):
            raise v3.DirectRunError("actual shared-boundary comparison exceeds " + key)


def check_manifest(root, manifest, node, run_id, task_id, phase):
    target = phase_target(phase)
    exact = dict(execution_protocol=PROTOCOL, phase=phase, source_task="t4124",
        source_reference_task="t7322", parent_interval=PARENT_INTERVAL, cut=CUT,
        prefix=target["prefix"], interval=target["interval"], requested_node=None,
        allowed_nodes=list(engine.CPU_NODES), logical_cpu_list=None,
        code_snapshot=SNAPSHOT_REL.as_posix(), run_id=run_id)
    if (any(manifest.get(key) != value for key, value in exact.items())
            or node not in engine.CPU_NODES
            or manifest.get("scheduler_task_id") not in (None, task_id)
            or re.fullmatch(run_id_prefix(phase) + r"\d{8}T\d{6}Z", run_id) is None):
        raise v3.DirectRunError("manifest differs from this single fixed bisection phase")
    validate_phase_prerequisites(manifest, phase)
    new_files = {(SNAPSHOT_REL / name).as_posix()
                 for name in (WORKER_NAME, MIDPOINT_HELPER_NAME)}
    files = manifest.get("files", {})
    if set(files) != set(ORIGINAL_FILES) | new_files:
        raise v3.DirectRunError("the two new and four original source bindings differ")
    for relative, expected in ORIGINAL_FILES.items():
        if files[relative] != expected:
            raise v3.DirectRunError("an original installed source binding differs")
    for relative, expected in files.items():
        if v3.sha256_file(root / relative) != expected:
            raise v3.DirectRunError("installed source bytes differ: " + relative)
    for module, snapshot in ((engine, NUMERICAL_SNAPSHOT), (v3, NUMERICAL_SNAPSHOT),
                             (fresh, RESOURCE_SNAPSHOT)):
        expected = root / snapshot / "scripts/revision" / Path(module.__file__).name
        if Path(module.__file__).resolve() != expected.resolve():
            raise v3.DirectRunError("original installed module location differs")
    dependencies = {path.as_posix(): digest for path, digest in v3.EXPECTED_HASHES.items()}
    if manifest.get("scientific_dependencies") != dependencies:
        raise v3.DirectRunError("frozen scientific dependency bindings differ")
    if phase != "midpoint":
        if any(manifest.get(key) != value for key, value in SETTINGS.items()):
            raise v3.DirectRunError("child numerical/resource settings differ")
        fresh.validate_preparation_binding(manifest.get("admission", {}))
    return root / NUMERICAL_SNAPSHOT / "scripts/revision" / v3.SOLVER_BUNDLE_NAME


def fresh_target_admission(root, node, run_id, phase, logical, selected, placement):
    if phase not in CHILDREN:
        raise v3.DirectRunError("this resource admission is only for a fixed child")
    target = CHILDREN[phase]
    fresh.validate_cpu_binding(tuple(os.sched_getaffinity(0)), logical, engine.topology_for(logical))
    live = fresh.measured_resource_snapshot(selected)
    if live["mem_available_kib"] < 100663296:
        raise v3.DirectRunError("new child live target96GiB memory admission held")
    engine.ensure_absent(root / v3.RESULT_DIR_REL / target["prefix"])
    if ((root / ".scheduleurm_claims/stage1_v10k" / target["prefix"]).exists()
            or (root / CHILD_RUNS_REL / run_id).exists()):
        raise v3.DirectRunError("the new child coordinate or run is already consumed")
    return dict(cpu_resource_policy=fresh.RESOURCE_POLICY, parallel_interval_limit=6,
        load_is_independent_veto=False, captured_at_epoch=time.time(), node=node,
        live_target_complete=True,
        actual_target_admission="COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE",
        resources=live, placement=placement)


def prepare_cpu_selection(root, node, run_id, phase):
    if fresh.validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), "t0") != node:
        raise v3.DirectRunError("preparation target differs from the actual CPU host")
    logical, selected, placement = fresh.observe_cpu_placement()
    locks = fresh.acquire_locks(root, node, selected)
    try:
        facts = fresh_target_admission(root, node, run_id, phase, logical, selected, placement)
    finally:
        locks.close()
    facts.update(actual_target_admission="PREPARATION_ONLY_REOBSERVE_AT_WORKER",
                 scientific_execution=False)
    return logical, selected, facts


def solver_command(root, solver, staged_prefix, selected, interval):
    return ["taskset", "-c", ",".join(map(str, selected)), "/usr/bin/time", "-v", "-o",
        str(staged_prefix) + ".time.txt", str(v3.PYTHON_BIN), "-u", str(solver),
        "--registry", "configs/fullscale_systems_registry.csv", "--scale-id", "tamu_voltage_N10000",
        "--subset", "L1+L2+L3+L4", "--omega", "10", f"--lower={interval[0]:.17g}",
        f"--upper={interval[1]:.17g}", "--tol", "1e-9", "--max-relative-residual", "1e-7",
        "--out-prefix", str(staged_prefix.relative_to(root))]


def run_child(root, solver, manifest, run_id, task_id, node, phase, selected, logical, locks):
    target = CHILDREN[phase]
    prefix, interval = target["prefix"], target["interval"]
    run_dir = root / CHILD_RUNS_REL / run_id
    claim_dir = root / ".scheduleurm_claims/stage1_v10k" / prefix
    canonical = root / v3.RESULT_DIR_REL / prefix
    process, solver_pid, created_run = None, None, False
    signals, streams = [], []
    status, reason, exit_code = "runner_failed", "runner_exception", 1
    receipt = dict(state="RUNNING", execution_protocol=PROTOCOL, run_id=run_id,
        scheduler_task_id=task_id, node=node, sequence=17, half=2, prefix=prefix, interval=interval,
        failed_source_task_id="t4124", reference_diagnostic_task_id="t7322",
        recovery_parent_interval=PARENT_INTERVAL, boundary=CUT,
        accepted_midpoint_task_id=manifest["midpoint_acceptance"]["midpoint_task_id"],
        manifest=manifest_relative(phase).as_posix(), phase=phase, allocated_logical_cpus=list(logical),
        scientific_physical_cpus=list(selected), resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1",
        parallel_interval_limit=6, cpu_resource_policy=fresh.RESOURCE_POLICY, admission=manifest["admission"],
        heartbeat_seconds=300, watchdog_seconds=82800, tol=1e-9, residual_gate=1e-7,
        dependency_sha256=manifest["scientific_dependencies"], virtual_address_limit_bytes=fresh.MEMORY_LIMIT,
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
        staged_prefix = staging / prefix
        command = solver_command(root, solver, staged_prefix, selected, interval)
        for name in ("solver.stdout.log", "solver.stderr.log"):
            streams.append((run_dir / name).open("xb", buffering=0))
        engine.check_interrupted(signals, "before_solver_start")
        process = subprocess.Popen(command, cwd=root, env=fresh.solver_environment(root), stdin=subprocess.DEVNULL,
            stdout=streams[0], stderr=streams[1], start_new_session=False, pass_fds=locks.fds)
        wrapper_ticks = v3.process_start_ticks(process.pid)
        solver_pid, solver_ticks = fresh.discover_solver(process, tuple(command[7:]))
        v3.atomic_json_no_replace(run_dir / "solver.json", dict(receipt, pid=process.pid, command=command))
        start, next_heartbeat, index = time.monotonic(), 0, 0
        while process.poll() is None:
            now = time.monotonic()
            if signals or now - start >= 82800:
                reason = f"signal_{signals[0]}" if signals else "watchdog_timeout"
                exit_code = 128 + signals[0] if signals else 124
                fresh.terminate_science(process, solver_pid, reason)
                break
            if now >= next_heartbeat:
                chain = fresh.validate_compute_chain(process, wrapper_ticks, solver_pid, solver_ticks,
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
            validation = v3.validate_staged_result(staged["json"], staged["npz"], staged["time"], *interval)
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
            fresh.terminate_science(process, solver_pid, reason)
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
    parser.add_argument("--phase", choices=("midpoint", "lower", "upper"), required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--scheduler-task-id", required=True)
    args = parser.parse_args(argv)
    node = fresh.validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id, os.environ)
    root = ROOT.resolve()
    if (Path.cwd().resolve() != root
            or args.manifest.resolve() != (root / manifest_relative(args.phase)).resolve()
            or Path(__file__).resolve() != (root / SNAPSHOT_REL / WORKER_NAME).resolve()):
        raise v3.DirectRunError("bisection worker/cwd/phase manifest differs")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    solver = check_manifest(root, manifest, node, args.run_id, args.scheduler_task_id, args.phase)
    if args.phase == "midpoint":
        helper_path = root / SNAPSHOT_REL / MIDPOINT_HELPER_NAME
        spec = importlib.util.spec_from_file_location("new_t4124_bisect_midpoint", helper_path)
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        return helper.run_midpoint(root, manifest, args.run_id, args.scheduler_task_id, node)
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (fresh.MEMORY_LIMIT, fresh.MEMORY_LIMIT))
    v3.verify_dependency_hashes()
    logical, selected, placement = fresh.observe_cpu_placement()
    locks = fresh.acquire_locks(root, node, selected)
    try:
        admission = fresh_target_admission(root, node, args.run_id, args.phase,
                                           logical, selected, placement)
        os.sched_setaffinity(0, logical)
    except Exception:
        locks.close()
        raise
    return run_child(root, solver, dict(manifest, admission=admission), args.run_id,
                     args.scheduler_task_id, node, args.phase, selected, logical, locks)


if __name__ == "__main__":
    raise SystemExit(main())
