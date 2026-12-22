"""Run the distinct supported-count reference for only the failed t4124 interval.

The installed numerical and resource libraries are reused unchanged.  This
worker never publishes a Stage 1 slice or accepts the failed source result.
"""
from __future__ import annotations

import argparse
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
SNAPSHOT_REL = Path("code_snapshots/stage1_t4124_reference_postsolve_20261017_r2")
WORKER_NAME = "stage1_t4124_reference_postsolve_worker_20261017.py"
SOLVER_NAME = "stage1_t4124_reference_postsolve_solver_20261017.py"
DIAGNOSTICS_NAME = "stage1_interval_reference_diagnostics_postsolve_20261017.py"
MANIFEST_REL = SNAPSHOT_REL / "direct_execution.json"
PROTOCOL = "scheduleurm_t4124_reference_postsolve_v2"
PREFIX = "t4124_reference_postsolve_20261017_r2"
RUN_ID_PREFIX = "t4124_reference_postsolve_20261017_"
INTERVAL = [0.95625, 0.9625]
RUNS_REL = Path(".scheduleurm_runs/stage1_v10k_reference")
CLAIMS_REL = Path(".scheduleurm_claims/stage1_v10k_reference")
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


def validate_supported_fixture(fixture):
    expected = dict(state="SOFTWARE_ONLY_ACCEPTED_POSTSOLVE_COUNT_FIXTURE", task_id="t7156",
        node="node004", original_exit_code=0, original_exit_identity_matches=True,
        fixture_only=True, scientific_acceptance=False, project_scientific_data_read=False,
        absolute_endpoint_inertias_observed=False)
    result = fixture.get("fixture_result", {})
    fields = dict(state="NEW_POSTSOLVE_COUNT_FIXTURE_PASS", task_id="t7156",
        expected_count=12, n_eigenpairs=12, conditional_inertia_derived_interval_count=12,
        count_captured_after_solve_before_extraction=True, count_captured_before_solve=False,
        returned_count_vector_destroyed=True, final_nconv_is_not_an_independent_count_witness=True,
        absolute_endpoint_inertias_observed=False, tol=1e-9, residual_limit=1e-7)
    if (any(fixture.get(key) != value for key, value in expected.items())
            or any(result.get(key) != value for key, value in fields.items())):
        raise v3.DirectRunError("actual software-only postsolve count fixture provenance differs")


def check_manifest(root, manifest, node, run_id, task_id):
    exact = dict(execution_protocol=PROTOCOL, source_task="t4124",
        source_diagnostic_task="t6241", scope="NUMERICAL_REFERENCE_POSTSOLVE_COUNT_ONLY",
        prefix=PREFIX, interval=INTERVAL, requested_node=None,
        allowed_nodes=list(engine.CPU_NODES), logical_cpu_list=None,
        code_snapshot=SNAPSHOT_REL.as_posix(), run_id=run_id, noncanonical=True,
        scientific_acceptance_or_merge_performed=False, **SETTINGS)
    if (any(manifest.get(key) != value for key, value in exact.items())
            or node not in engine.CPU_NODES
            or manifest.get("scheduler_task_id") not in (None, task_id)
            or re.fullmatch(RUN_ID_PREFIX + r"\d{8}T\d{6}Z", run_id) is None):
        raise v3.DirectRunError("reference manifest differs from the fixed diagnostic work order")
    failure, diagnostic = manifest.get("failure_provenance", {}), manifest.get("diagnostic_provenance", {})
    if (failure.get("state") != "TERMINAL_NUMERICAL_SCIENTIFIC_FAILURE_NOT_ACCEPTED"
            or failure.get("task_id") != "t4124" or failure.get("interval") != INTERVAL
            or failure.get("run_id") != "seq17_09562500_09625000_r2_freshcore_20261016T064331Z"
            or failure.get("prefix") != "all4_w10_09562500_09625000_recert_r2"
            or failure.get("scientific_child_acceptance") is not False
            or diagnostic.get("scheduler_task_id") != "t6241"
            or diagnostic.get("source_task") != "t4124"
            or diagnostic.get("source_run") != failure.get("run_id")
            or diagnostic.get("source_prefix") != failure.get("prefix")
            or diagnostic.get("interval") != INTERVAL
            or diagnostic.get("offending_mode_count") != 13
            or diagnostic.get("scientific_acceptance_or_merge_performed") is not False):
        raise v3.DirectRunError("recorded numerical failure and scalar diagnosis provenance differs")
    validate_supported_fixture(manifest.get("software_fixture_provenance", {}))
    expected_new = {(SNAPSHOT_REL / name).as_posix()
                    for name in (WORKER_NAME, SOLVER_NAME, DIAGNOSTICS_NAME)}
    files = manifest.get("files", {})
    if set(files) != set(ORIGINAL_FILES) | expected_new:
        raise v3.DirectRunError("reference and original source members differ")
    for relative, expected in ORIGINAL_FILES.items():
        if files[relative] != expected:
            raise v3.DirectRunError("original numerical/resource source binding differs")
    for relative, expected in files.items():
        if v3.sha256_file(root / relative) != expected:
            raise v3.DirectRunError("installed reference/source bytes differ: " + relative)
    for module, snapshot in ((engine, NUMERICAL_SNAPSHOT), (v3, NUMERICAL_SNAPSHOT),
                             (fresh, RESOURCE_SNAPSHOT)):
        expected = root / snapshot / "scripts/revision" / Path(module.__file__).name
        if Path(module.__file__).resolve() != expected.resolve():
            raise v3.DirectRunError("original installed numerical/resource module location differs")
    expected_dependencies = {path.as_posix(): digest for path, digest in v3.EXPECTED_HASHES.items()}
    if manifest.get("scientific_dependencies") != expected_dependencies:
        raise v3.DirectRunError("frozen scientific dependencies differ")
    fresh.validate_preparation_binding(manifest.get("admission", {}))
    return root / SNAPSHOT_REL / SOLVER_NAME


def fresh_target_admission(root, node, run_id, logical, selected, placement):
    fresh.validate_cpu_binding(tuple(os.sched_getaffinity(0)), logical, engine.topology_for(logical))
    live = fresh.measured_resource_snapshot(selected)
    if live["mem_available_kib"] < 100663296:
        raise v3.DirectRunError("reference live target96GiB memory admission held")
    if (root / CLAIMS_REL / PREFIX).exists() or (root / RUNS_REL / run_id).exists():
        raise v3.DirectRunError("sole reference coordinate or run already consumed")
    return dict(cpu_resource_policy=fresh.RESOURCE_POLICY, parallel_interval_limit=6,
        captured_at_epoch=time.time(), node=node, live_target_complete=True,
        actual_target_admission="COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE",
        resources=live, placement=placement, scientific_acceptance_or_merge_performed=False)


def prepare_cpu_selection(root, node, run_id):
    """Preparation-only observation; the actual worker repeats fresh admission."""
    if fresh.validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), "t0") != node:
        raise v3.DirectRunError("preparation host differs")
    logical, selected, placement = fresh.observe_cpu_placement()
    locks = fresh.acquire_locks(root, node, selected)
    try:
        facts = fresh_target_admission(root, node, run_id, logical, selected, placement)
    finally:
        locks.close()
    facts.update(actual_target_admission="PREPARATION_ONLY_REOBSERVE_AT_WORKER", scientific_execution=False)
    return logical, selected, facts


def solver_command(root, solver, staged_prefix, selected):
    original = root / NUMERICAL_SNAPSHOT / "scripts/revision/stage1_slepc_spectrum_slice.py"
    return ["taskset", "-c", ",".join(map(str, selected)), "/usr/bin/time", "-v", "-o",
        str(staged_prefix) + ".time.txt", str(v3.PYTHON_BIN), "-u", str(solver),
        "--original-solver", str(original), "--out-prefix", str(staged_prefix)]


def validate_candidate(path):
    if not path.is_file() or not 0 < path.stat().st_size <= 65536:
        raise v3.DirectRunError("small reference summary missing or oversized")
    report = json.loads(path.read_text(encoding="utf-8"))
    exact = dict(status="reference_completed", reference_only=True,
        scientific_acceptance_or_merge_performed=False, scale_id="tamu_voltage_N10000",
        subset="L1+L2+L3+L4", omega=10.0, interval=INTERVAL, tol=1e-9,
        max_relative_residual_allowed=1e-7)
    if any(report.get(key) != value for key, value in exact.items()):
        raise v3.DirectRunError("reference candidate summary differs from fixed numerical settings")
    for key in ("raw_true_relative_residual_max", "corrected_true_relative_residual_max"):
        value = float(report.get(key, math.nan))
        if not math.isfinite(value) or value < 0:
            raise v3.DirectRunError("reference candidate true residual is invalid")
    if float(report["corrected_true_relative_residual_max"]) > 1e-7:
        raise v3.DirectRunError("corrected reference candidate fails unchanged residual limit")
    if report.get("diagnostics", {}).get("unchanged_boundary_exclusion_satisfied") is not True:
        raise v3.DirectRunError("corrected reference candidate fails unchanged boundary exclusion")
    if int(report.get("eps_converged_reason", 0)) <= 0 or int(report.get("n_eigenpairs", 0)) <= 0:
        raise v3.DirectRunError("reference solver has no positively converged eigenpairs")
    witness, diagnostics = report.get("conditional_interval_count_witness", {}), report.get("diagnostics", {})
    if (witness.get("kind") != "source_bound_conditional_postsolve_interval_count"
            or witness.get("count") != report["n_eigenpairs"] or witness.get("partition") != 0
            or witness.get("read_after_solve") is not True
            or witness.get("independent_of_nconv") is not False
            or report.get("count_captured_before_solve") is not False
            or report.get("absolute_endpoint_inertias_observed") is not False
            or report.get("returned_count_vector_destroyed") is not True
            or diagnostics.get("diagnostics_complete") is not True
            or diagnostics.get("interval_count", {}).get("conditional") is not True
            or diagnostics.get("projector_estimate", {}).get("conditional") is not True):
        raise v3.DirectRunError("conditional postsolve count/reference diagnostics binding differs")
    archive = path.with_suffix(".npz")
    scalar_fields = {"raw_eigenvalues", "raw_modal_energy", "raw_reported_relative_residual",
        "raw_true_relative_residual", "raw_true_absolute_residual", "raw_vector_norm",
        "eigenvalues", "modal_energy", "relative_residual", "absolute_residual"}
    if (report.get("reference_scalar_archive") != str(archive)
            or report.get("reference_scalar_archive_reference_only") is not True
            or report.get("reference_scalar_archive_has_corrected") is not True
            or set(report.get("reference_scalar_archive_fields", [])) != scalar_fields
            or not archive.is_file() or not 0 < archive.stat().st_size <= 262144):
        raise v3.DirectRunError("reference-only small scalar archive missing or differs")
    return report


def run_reference(root, solver, manifest, run_id, task_id, node, logical, selected, locks):
    run_dir, claim_dir = root / RUNS_REL / run_id, root / CLAIMS_REL / PREFIX
    receipt = dict(state="RUNNING_REFERENCE_ONLY", execution_protocol=PROTOCOL,
        scheduler_task_id=task_id, run_id=run_id, node=node, prefix=PREFIX,
        source_task="t4124", source_diagnostic_task="t6241", software_fixture_task="t7156", interval=INTERVAL,
        manifest=MANIFEST_REL.as_posix(), allocated_logical_cpus=list(logical),
        scientific_physical_cpus=list(selected), admission=manifest["admission"],
        virtual_address_limit_bytes=fresh.MEMORY_LIMIT, heartbeat_seconds=300,
        watchdog_seconds=82800, tol=1e-9, residual_gate=1e-7,
        reference_only=True, scientific_acceptance_or_merge_performed=False,
        started_at=engine.utc_now())
    signals, streams, process, solver_pid, created = [], [], None, None, False
    status, reason, code = "reference_failed", "worker_exception", 1
    previous = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)}
    for number in previous:
        signal.signal(number, lambda value, _frame: signals.append(value))
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
        created = True
        claim_dir.mkdir(parents=True, exist_ok=False)
        v3.atomic_json_no_replace(run_dir / "intent.json", dict(receipt, state="CONSUMED_BEFORE_REFERENCE_SOLVER"))
        v3.atomic_json_no_replace(run_dir / "receipt.json", receipt)
        v3.atomic_json_no_replace(claim_dir / "claim.json", receipt)
        staging = run_dir / "staging"
        staging.mkdir()
        prefix = staging / PREFIX
        command = solver_command(root, solver, prefix, selected)
        streams = [(run_dir / name).open("xb", buffering=0) for name in ("solver.stdout.log", "solver.stderr.log")]
        engine.check_interrupted(signals, "before_reference_solver_start")
        process = subprocess.Popen(command, cwd=root, env=fresh.solver_environment(root),
            stdin=subprocess.DEVNULL, stdout=streams[0], stderr=streams[1],
            start_new_session=False, pass_fds=locks.fds)
        ticks = v3.process_start_ticks(process.pid)
        solver_pid, solver_ticks = fresh.discover_solver(process, tuple(command[7:]))
        v3.atomic_json_no_replace(run_dir / "solver.json", dict(receipt, pid=process.pid, command=command))
        start, next_heartbeat, index = time.monotonic(), 0, 0
        while process.poll() is None:
            now = time.monotonic()
            if signals or now - start >= 82800:
                reason = f"signal_{signals[0]}" if signals else "watchdog_timeout"
                code = 128 + signals[0] if signals else 124
                fresh.terminate_science(process, solver_pid, reason)
                break
            if now >= next_heartbeat:
                chain = fresh.validate_compute_chain(process, ticks, solver_pid, solver_ticks, command, selected, locks)
                v3.atomic_json_no_replace(run_dir / f"heartbeat_{index:06d}.json",
                    dict(receipt, pid=process.pid, elapsed_seconds=now-start, at=engine.utc_now(), compute_chain=chain))
                index, next_heartbeat = index + 1, now + 300
            time.sleep(2)
        result = process.wait(timeout=180)
        if signals:
            status, reason, code = "reference_terminated", f"signal_{signals[0]}", 128 + signals[0]
        elif reason == "watchdog_timeout":
            status = "reference_terminated"
        elif result:
            status, reason, code = "reference_failed", f"solver_returncode_{result}", result if 0 < result < 256 else 1
        else:
            engine.check_interrupted(signals, "before_reference_candidate_record")
            report = validate_candidate(prefix.with_suffix(".json"))
            time_record = Path(str(prefix) + ".time.txt").read_text(encoding="utf-8")
            if "Exit status: 0" not in time_record:
                raise v3.DirectRunError("reference GNU time exit differs")
            candidate = dict(receipt, state="REFERENCE_CANDIDATE_ONLY", summary=str(prefix.with_suffix(".json")),
                reference_scalar_archive=report["reference_scalar_archive"],
                n_eigenpairs=report["n_eigenpairs"], completed_at=engine.utc_now())
            v3.atomic_json_no_replace(run_dir / "reference_candidate.json", candidate)
            v3.atomic_json_no_replace(claim_dir / "reference_candidate.json", candidate)
            status, reason, code = "reference_candidate_only", "diagnostic_result_retained_without_publication", 0
    except engine.RunInterruptedError as exc:
        status, reason, code = "reference_terminated", str(exc), 128 + exc.signum
    except Exception as exc:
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
                if created:
                    v3.atomic_json_no_replace(run_dir / "exit.json", dict(receipt, status=status, reason=reason,
                        exit_code=code, solver_returncode=process.returncode if process else None,
                        cleanup_error=cleanup_error, finished_at=engine.utc_now()))
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--scheduler-task-id", required=True)
    args = parser.parse_args(argv)
    node = fresh.validate_direct_context(socket.gethostname(), os.getuid(), os.getgid(), args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id, os.environ)
    root = ROOT.resolve()
    if (Path.cwd().resolve() != root or args.manifest.resolve() != (root / MANIFEST_REL).resolve()
            or Path(__file__).resolve() != (root / SNAPSHOT_REL / WORKER_NAME).resolve()):
        raise v3.DirectRunError("reference worker/cwd/manifest must use the new exclusive snapshot")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (fresh.MEMORY_LIMIT, fresh.MEMORY_LIMIT))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    solver = check_manifest(root, manifest, node, args.run_id, args.scheduler_task_id)
    # Original source/input verification precedes the short live placement window.
    v3.verify_dependency_hashes()
    logical, selected, placement = fresh.observe_cpu_placement()
    locks = fresh.acquire_locks(root, node, selected)
    try:
        admission = fresh_target_admission(root, node, args.run_id, logical, selected, placement)
        os.sched_setaffinity(0, logical)
    except Exception:
        locks.close()
        raise
    return run_reference(root, solver, dict(manifest, admission=admission), args.run_id,
                         args.scheduler_task_id, node, logical, selected, locks)


if __name__ == "__main__":
    raise SystemExit(main())
