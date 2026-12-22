"""New pre-science successor: verify first, then fresh placement/locks/recheck."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import time

ROOT=Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
NAME="stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1"
SNAPSHOT_REL=Path("code_snapshots")/NAME
WORKER_NAME=NAME+".py"
MANIFEST_REL=SNAPSHOT_REL/"configs/seq18.json"
NUMERICAL_SNAPSHOT=Path("code_snapshots/stage1_v10k_seq17_half1_direct_20261015")
RESOURCE_SNAPSHOT=Path("code_snapshots/stage1_v10k_seq17_half2_freshcore_20261016")
for snapshot in (NUMERICAL_SNAPSHOT,RESOURCE_SNAPSHOT):
    sys.path.insert(0,str(ROOT/snapshot/"scripts/revision"))
import stage1_v10k_seq17_half2_freshcore_worker_20261016 as fresh
engine,v3=fresh.engine,fresh.v3
PROTOCOL="scheduleurm_seq18_failed_child_lower1_verifiedfirst_20261022_r1"
PREFIX="all4_w10_09625000_09687500_recert_r2"
INTERVAL=[0.9625,0.96875]
RUN_ID_PREFIX="seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_"
MEMORY_LIMIT=68719476736
RESOURCE_POLICY=fresh.RESOURCE_POLICY
SETTINGS=dict(fresh.SETTINGS)
ORIGINAL_FILES={
    (NUMERICAL_SNAPSHOT/"scripts/revision/stage1_v10k_slurm_runner_v1.py").as_posix():"380215ad0d828cef2bf01981e4bb888db32c08c768043ae5f578a2694e153167",
    (NUMERICAL_SNAPSHOT/"scripts/revision/stage1_v10k_parallel_runner_v3.py").as_posix():"79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f",
    (NUMERICAL_SNAPSHOT/"scripts/revision/stage1_slepc_spectrum_slice.py").as_posix():"450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390",
    (RESOURCE_SNAPSHOT/"scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py").as_posix():"75450c7057d1a9119a071218c589b422d134b9f9be5a8ed419ec5f13166e577a",
}


FAILED_PARENT_RUN="seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z"
FAILED_PARENT_PREFIX="all4_w10_09625000_09750000_recert_r2"
FAILED_PARENT=dict(task_id="t13492",node="node004",run_id=FAILED_PARENT_RUN,prefix=FAILED_PARENT_PREFIX,
    interval=[0.9625,0.975],solver_returncode=1,original_exit_code=1,status="quality_gate_failed",
    max_relative_residual=1.2468685920143873e-7,tol=1e-9,residual_gate=1e-7,
    scientific_acceptance=False,diagnostic_n_eigenpairs=243,
    original_submission_consumed=True)
BISECTION=dict(split=0.96875,child_index=1,lower_interval=INTERVAL,upper_interval=[0.96875,0.975],
    lower_first=True,upper_state="HOLD_UNTIL_LOWER_ACCEPTED_AND_REAL_BOUNDARY_REVIEWED",
    shared_midpoint_observed=False,required_child_count=None,parent_count_is_diagnostic_only=True)


PRESCIENCE_PREDECESSOR=dict(task_id="t18098",node="node002",
    run_id="seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z",
    prefix=PREFIX,interval=INTERVAL,original_exit_code=1,
    exit_status_path="/tmp/scheduleurm_exit_t18098_6eeab7ad57f4488a41bf7405.status",
    exit_status_token="1792578017968083500:45308:52228",scientific_solver_started=False,
    worker_receipt=None,worker_exit=None,heartbeat_count=0,solver_stdout_present=False,solver_stderr_present=False,
    failure_kind="PRE_SCIENCE_SELECTED_CPU_RESOURCE_RECHECK",selected_cpu44_busy=1.0,
    unchanged_max_busy_limit=.9,old_actual_identity_consumed=True,
    qualification_record="logs/stage1_seq18_lower1_t18098_prescience_resource_failure_qualification_20261021_r1.json")
STARTUP_ORDER=["verify_dependency_hashes","observe_cpu_placement","acquire_locks","fresh_target_admission","setaffinity","run_science"]


def validate_predecessor(manifest):
    if manifest.get("prescience_predecessor")!=PRESCIENCE_PREDECESSOR or manifest.get("startup_order")!=STARTUP_ORDER:
        raise v3.DirectRunError("new authorized pre-science successor or verify-before-placement order differs")


def validate_bisection(manifest):
    if manifest.get("failed_parent")!=FAILED_PARENT or manifest.get("bisection")!=BISECTION:
        raise v3.DirectRunError("new lower-first seq18 bisection lineage or upper hold differs")


def validate_parent_terminal(root):
    path=root/".scheduleurm_runs/stage1_v10k"/FAILED_PARENT_RUN/"exit.json"
    with path.open("rb") as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise v3.DirectRunError("original failed parent exit metadata invalid")
    item=json.loads(body)
    expected=dict(run_id=FAILED_PARENT_RUN,scheduler_task_id="t13492",sequence=18,
        prefix=FAILED_PARENT_PREFIX,interval=[0.9625,0.975],node="node004",
        status="solver_failed",exit_code=1,solver_returncode=1,tol=1e-9,residual_gate=1e-7)
    if any(item.get(key)!=value for key,value in expected.items()):
        raise v3.DirectRunError("original parent is not the matched terminal solver-quality failure")


def validate_scientific_dependency(manifest):
    accepted=manifest.get("preceding_replacement_acceptance",{})
    expected=dict(state="SCIENTIFICALLY_ACCEPTED_SEQ17_REPLACEMENT_TREE_AND_REAL_BOUNDARY_ONLY",
        main="PASS",task_id="t13261",original_exit_and_token="MATCHED_ZERO",
        replacement_interval=[0.95,0.9625],accepted_leaf_counts=[105,55,59],replacement_count=219,
        new_per_mode_comparisons=2,failed_reference_or_462_mode_parent_accepted=False,
        independent_spectral_completeness_witness=False,full_Stage1_or_provisional_energy_promoted=False)
    if any(accepted.get(key)!=value for key,value in expected.items()):
        raise v3.DirectRunError("accepted219-mode replacement dependency differs")
    boundary=manifest.get("real_boundary",{})
    expected=dict(boundary=0.9625,accepted_lower_max=0.9624254309057182,
        historical_right_min=0.9625058426148624,observed_lower_count=219,observed_right_count=243,
        geometry_passed=True)
    if any(boundary.get(key)!=value for key,value in expected.items()):
        raise v3.DirectRunError("actual219/243 shared boundary differs")
    if not (boundary["accepted_lower_max"]<INTERVAL[0]-1e-8
            and boundary["historical_right_min"]>INTERVAL[0]+1e-8
            and abs(boundary["shared_gap"]-(boundary["historical_right_min"]-boundary["accepted_lower_max"]))<=1e-14):
        raise v3.DirectRunError("unchanged1e-8 shared-boundary exclusion differs")
    if manifest.get("dependency_acceptance_record")!="logs/stage1_v10k_seq17_replacement_tree_scientific_acceptance_20261020_r4.json":
        raise v3.DirectRunError("actual accepted replacement record differs")
    # The observed243 is an adverse historical-parent diagnostic, not an
    # invented required return count for the new independent sibling solve.


def validate_work_order(manifest):
    exact=dict(schema=NAME,execution_protocol=PROTOCOL,sequence=18,prefix=PREFIX,interval=INTERVAL,
        parent_prefix="all4_w10_09625000_09750000_recert_r2",child_index=1,execution_role="failed_child_bisection_lower",
        dependency_sequence=17,dependency_prefix="all4_w10_09500000_09625000_recert_r2",requested_node=None,allowed_nodes=list(engine.CPU_NODES),
        logical_cpu_list=None,code_snapshot=SNAPSHOT_REL.as_posix(),scheduler_task_id=None)
    if any(manifest.get(key)!=value for key,value in exact.items()):
        raise v3.DirectRunError("fixed new seq18 lower-bisection work order differs")
    if any(manifest.get(key)!=value for key,value in SETTINGS.items()):
        raise v3.DirectRunError("unchanged seq18 lower-bisection numerical/resources settings differ")
    if manifest.get("original_files")!=ORIGINAL_FILES:
        raise v3.DirectRunError("accepted numerical/resource source bindings differ")
    if manifest.get("scientific_dependencies")!={p.as_posix():value for p,value in v3.EXPECTED_HASHES.items()}:
        raise v3.DirectRunError("original scientific dependencies differ")
    validate_scientific_dependency(manifest)
    validate_bisection(manifest)
    validate_predecessor(manifest)
    fresh.validate_preparation_binding(manifest.get("admission",{}))
    run_id=manifest.get("run_id","")
    if re.fullmatch(RUN_ID_PREFIX+r"\d{8}T\d{6}Z",run_id) is None:
        raise v3.DirectRunError("sole new seq18 run identity differs")
    return run_id


def imported_source_paths():
    for module,snapshot in ((engine,NUMERICAL_SNAPSHOT),(v3,NUMERICAL_SNAPSHOT),(fresh,RESOURCE_SNAPSHOT)):
        if Path(module.__file__).resolve()!=(ROOT/snapshot/"scripts/revision"/Path(module.__file__).name).resolve():
            raise v3.DirectRunError("original installed numerical/resource module path differs")
    return ROOT/NUMERICAL_SNAPSHOT/"scripts/revision"/v3.SOLVER_BUNDLE_NAME


def fresh_target_admission(root,node,run_id,logical,selected,placement):
    validate_parent_terminal(root)
    fresh.validate_cpu_binding(tuple(os.sched_getaffinity(0)),logical,engine.topology_for(logical))
    live=fresh.measured_resource_snapshot(selected)
    if live["mem_available_kib"]<100663296:raise v3.DirectRunError("seq18 live96GiB memory admission held")
    engine.ensure_absent(root/v3.RESULT_DIR_REL/PREFIX)
    for relative in (".scheduleurm_claims/stage1_v10k/"+PREFIX,".scheduleurm_runs/stage1_v10k/"+run_id):
        if (root/relative).exists():raise v3.DirectRunError("sole seq18 coordinate/run already occupied")
    coordinate="09625000_09687500"
    for family in (".slurm_runs/stage1_v10k",".direct_runs/stage1_v10k",".direct_dispatches/stage1_v10k",
            ".slurm_claims/stage1_v10k",".slurm_submit_intents/stage1_v10k",".slurm_submit_receipts/stage1_v10k",
            ".direct_claims/stage1_v10k",".direct_launch_intents/stage1_v10k",
            ".direct_transition_claims/stage1_v10k_by_prefix",".scheduleurm_runs/stage1_v10k",
            ".scheduleurm_claims/stage1_v10k",".scheduleurm_launch_intents/stage1_v10k"):
        if any((root/family).glob("*"+coordinate+"*")):
            raise v3.DirectRunError("seq18 coordinate-family record already exists: "+family)
    return dict(cpu_resource_policy=RESOURCE_POLICY,parallel_interval_limit=6,load_is_independent_veto=False,
        captured_at_epoch=time.time(),node=node,live_target_complete=True,
        actual_target_admission="COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE",resources=live,placement=placement)


def prepare_cpu_selection(root,node,run_id):
    logical,selected,placement=fresh.observe_cpu_placement()
    locks=fresh.acquire_locks(root,node,selected)
    try:report=fresh_target_admission(root,node,run_id,logical,selected,placement)
    finally:locks.close()
    report.update(actual_target_admission="PREPARATION_ONLY_REOBSERVE_AT_WORKER",scientific_execution=False,
        logical_cpus=list(logical),scientific_cpus=list(selected))
    return report


def solver_command(root,solver,staged_prefix,selected):
    return ["taskset","-c",",".join(map(str,selected)),"/usr/bin/time","-v","-o",str(staged_prefix)+".time.txt",
        str(v3.PYTHON_BIN),"-u",str(solver),"--registry","configs/fullscale_systems_registry.csv",
        "--scale-id","tamu_voltage_N10000","--subset","L1+L2+L3+L4","--omega","10",
        f"--lower={INTERVAL[0]:.17g}",f"--upper={INTERVAL[1]:.17g}","--tol","1e-9","--max-relative-residual","1e-7",
        "--out-prefix",str(staged_prefix.relative_to(root))]


solver_environment=fresh.solver_environment
discover_solver=fresh.discover_solver
validate_compute_chain=fresh.validate_compute_chain
terminate_science=fresh.terminate_science

def run_science(root, solver, manifest, run_id, task_id, node, selected, logical, locks):
    run_dir = root / ".scheduleurm_runs/stage1_v10k" / run_id
    claim_dir = root / ".scheduleurm_claims/stage1_v10k" / PREFIX
    canonical = root / v3.RESULT_DIR_REL / PREFIX
    process, solver_pid, created_run = None, None, False
    signals, streams = [], []
    status, reason, exit_code = "runner_failed", "runner_exception", 1
    receipt = dict(state="RUNNING", execution_protocol=PROTOCOL, run_id=run_id,
        scheduler_task_id=task_id, node=node, sequence=18, child_index=1, prefix=PREFIX, interval=INTERVAL,
        parent_prefix="all4_w10_09625000_09750000_recert_r2", dependency_role="new_failed_child_bisection_lower_after_terminal_quality_failure",
        bisection=manifest["bisection"], failed_parent=manifest["failed_parent"],
        prescience_predecessor=manifest["prescience_predecessor"], startup_order=STARTUP_ORDER,
        preceding_comparison_task="t13261", dependency_binding=manifest["preceding_replacement_acceptance"],
        real_boundary=manifest["real_boundary"],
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
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--scheduler-task-id",required=True)
    args=parser.parse_args(argv)
    node=fresh.validate_direct_context(socket.gethostname(),os.getuid(),os.getgid(),args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id,os.environ)
    if (Path.cwd().resolve()!=ROOT.resolve() or args.manifest.resolve()!=(ROOT/MANIFEST_REL).resolve()
            or Path(__file__).resolve()!=(ROOT/SNAPSHOT_REL/WORKER_NAME).resolve()
            or Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve()):
        raise v3.DirectRunError("fixed seq18 worker/cwd/runtime/manifest differs")
    with args.manifest.open("rb") as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise v3.DirectRunError("small seq18 manifest required")
    manifest=json.loads(body)
    if validate_work_order(manifest)!=args.run_id:raise v3.DirectRunError("seq18 manifest/run differs")
    solver=imported_source_paths()
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT))
    v3.verify_dependency_hashes()
    logical,selected,placement=fresh.observe_cpu_placement()
    locks=fresh.acquire_locks(ROOT,node,selected)
    try:
        admission=fresh_target_admission(ROOT,node,args.run_id,logical,selected,placement)
        os.sched_setaffinity(0,logical)
    except Exception:
        locks.close();raise
    return run_science(ROOT,solver,dict(manifest,admission=admission),args.run_id,args.scheduler_task_id,
        node,selected,logical,locks)


if __name__=="__main__":raise SystemExit(main())
