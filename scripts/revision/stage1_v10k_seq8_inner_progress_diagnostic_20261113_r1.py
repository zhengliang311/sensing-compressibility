"""One bounded seq8 diagnostic."""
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

NAME = "stage1_v10k_seq8_inner_progress_diagnostic_20261113_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
WORKER_NAME = NAME + ".py"
SOLVER_NAME = "stage1_v10k_seq8_inner_progress_diagnostic_solve_20261113_r1.py"
SNAPSHOT = "code_snapshots/" + NAME
KEY = "seq8_inner_progress_diagnostic_09875000_09890625_20261113_r1"
RUN_PREFIX = "seq8_inner_progress_diagnostic_09875000_09890625_r4_scheduleurm_"
CORE_REL = Path("code_snapshots/stage1_v10k_released_targets_verifiedfirst_20261026_r1__seq20_right/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py")
NEW_SOURCE = Path("/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1/src")
NEW_LIBRARY = NEW_SOURCE / "test/lib/libslepc.so.3.14.2"
PETSC_LIBRARY = Path("/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0")
MARKER = "SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1"
METHOD = "accepted_inner_true_residual_with_bounded_progress_20261113_r1"
MEMORY_LIMIT = 68719476736
RESOURCE_POLICY = "human_authorized_measured_cpu_pool_20261016_r3"
NODES = tuple("node%03d" % n for n in range(1, 7))
STARTUP_ORDER = ["verify_dependency_hashes","observe_cpu_placement","acquire_locks","fresh_target_admission","setaffinity","run_science"]
BINDING = json.loads(r'''{"accepted_lower":{"sequence":7,"interval":[0.975,0.9875],"observed_count":267,"leaf_prefixes":["all4_w10_09750000_09781250_recert_r5","all4_w10_09781250_09812500_recert_r5","all4_w10_09812500_09875000_recert_r4"],"source_record":"logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json","role":"accepted_three_leaf_replacement_of_seq7_lower_child_not_full_historical_parent"},"adjacent_leaf":{"job_id":"19194","run_id":"slot3_09812500_09875000_r4_slurm_20260926T173133Z","prefix":"all4_w10_09812500_09875000_recert_r4","interval":[0.98125,0.9875],"observed_count":138,"eigenvalue_max":0.9874919969004644,"source_record":"logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json"},"scalar":{"task_id":null,"source_record":"logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json","sequence":7,"historical_parent_prefix":"all4_w10_0975_1000","spectral_match_max_abs":3.707824047793906e-10,"modal_match_max_abs":7.026588233483011e-7,"boundary_review_passed":true},"real_cut":{"boundary":0.9875,"accepted_left_max":0.9874919969004644,"historical_diagnostic_right_min":0.9875264937955898,"actual_shared_gap":0.000034496895125357696,"right_neighbor_role":"historical_diagnostic_not_new_lower_eigenvalue_or_independent_count"},"failed_parent":{"task_id":"t30819","node":"node002","run_id":"seq8_inner_true_residual_09875000_09906250_r4_scheduleurm_20261109T033917Z","prefix":"all4_w10_09875000_09906250_recert_r4","interval":[0.9875,0.990625],"state":"terminated","reason":"watchdog_timeout","worker_exit_code":124,"solver_returncode":-15,"final_residual_observed":false,"scientific_acceptance":false,"main_record":"logs/stage1_v10k_t30819_watchdog_failure_disposition_20261110_r1.json","independent_record":"logs/stage1_v10k_t30819_watchdog_failure_independent_qualification_20261110_r1.json"},"bisection":{"split":0.9890625,"lower_interval":[0.9875,0.9890625],"upper_interval":[0.9890625,0.990625],"lower_first":true,"shared_midpoint_observed":false,"required_child_count":null,"parent_count_is_diagnostic_only":true,"upper_state":"HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED"},"failed_ancestor":{"job_id":"19337","node":"node004","run_id":"seq8_09875000_10000000_r2_slurm_20261009T105808Z","prefix":"all4_w10_09875000_10000000_recert_r2","interval":[0.9875,1],"observed_diagnostic_count":326,"maximum_relative_residual":5.348962100441869e-7,"solver_exit":1,"status":"quality_gate_failed","scientific_acceptance":false,"main_record":"logs/sensing_stage1_new_seq8_failure_observation_20261010_1034_r1.json","independent_record":"logs/stage1_v10k_seq8_19337_new_failure_independent_qualification_20261010_r1.json"},"outer_upper":{"interval":[0.99375,1],"state":"HOLD_UNTIL_INNER_REPLACEMENT_SUBTREE_ACCEPTED_AND_REAL_OUTER_MIDPOINT_REVIEWED"},"failed_leaf":{"task_id":"t28740","node":"node002","run_id":"seq8_lower2_verifiedfirst_09875000_09906250_r3_scheduleurm_20261105T024832Z","prefix":"all4_w10_09875000_09906250_recert_r3","interval":[0.9875,0.990625],"maximum_relative_residual":3.1792012737253024e-7,"diagnostic_pairs":73,"scientific_acceptance":false,"failure_record":"logs/stage1_v10k_t28740_numerical_failure_disposition_20261105_r1.json","independent_record":"logs/stage1_v10k_t28740_numerical_failure_independent_qualification_20261105_r1.json"},"numerical_method":"accepted_inner_true_residual_with_bounded_progress_20261113_r1","retained_failed_parent":{"task_id":"t28714","node":"node002","run_id":"seq8_lower1_scalar_metadata_continuation_09875000_09937500_r3_scheduleurm_20261104T080638Z","prefix":"all4_w10_09875000_09937500_recert_r3","interval":[0.9875,0.99375],"observed_diagnostic_count":150,"maximum_relative_residual":1.0121092259244494e-7,"solver_exit":1,"status":"quality_gate_failed","scientific_acceptance":false,"main_and_independent_disposition_record":"logs/stage1_v10k_t28714_numerical_failure_disposition_20261105_r1.json"},"retained_parent_bisection":{"split":0.990625,"lower_interval":[0.9875,0.990625],"upper_interval":[0.990625,0.99375],"lower_first":true,"shared_midpoint_observed":false,"required_child_count":null,"parent_count_is_diagnostic_only":true,"upper_state":"HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED"}}''')
FAILED = json.loads(r'''{"task_id":"t30917","node":"node002","run_id":"seq8_inner_lower3_09875000_09890625_r3_scheduleurm_20261110T090930Z","prefix":"all4_w10_09875000_09890625_recert_r3","interval":[0.9875,0.9890625],"state":"terminated","reason":"watchdog_timeout","worker_exit_code":124,"solver_returncode":-15,"final_residual_observed":false,"scientific_acceptance":false,"main_record":"logs/stage1_v10k_t30917_watchdog_failure_disposition_20261111_r1.json","independent_record":"logs/stage1_v10k_t30917_failure_independent_qualification_20261111_r1.json"}''')
TARGET = dict(sequence=8, prefix="all4_w10_09875000_09890625_recert_r4", interval=[.9875,.9890625],
    parent_prefix=BINDING["failed_parent"]["prefix"], child_index=1,
    execution_role="single_bounded_inner_progress_diagnostic_of_failed_leaf", dependency_sequence=7,
    dependency_prefix=BINDING["adjacent_leaf"]["prefix"], scientific_binding=BINDING)
FAMILIES = (".slurm_runs/stage1_v10k",".direct_runs/stage1_v10k",".direct_dispatches/stage1_v10k",
    ".slurm_claims/stage1_v10k",".slurm_submit_intents/stage1_v10k",".slurm_submit_receipts/stage1_v10k",
    ".direct_claims/stage1_v10k",".direct_launch_intents/stage1_v10k",
    ".direct_transition_claims/stage1_v10k_by_prefix",".scheduleurm_runs/stage1_v10k",
    ".scheduleurm_claims/stage1_v10k",".scheduleurm_launch_intents/stage1_v10k")
RESULT_REL = Path("figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2")


def core_module():
    spec = importlib.util.spec_from_file_location("retained_scientific_publication", ROOT / CORE_REL)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def imported_source_paths():
    core_module().imported_source_paths()
    return ROOT / SNAPSHOT / SOLVER_NAME


def small_json(path):
    with path.open("rb") as stream:
        body = stream.read(65537)
    if not 0 < len(body) <= 65536:
        raise RuntimeError("small original lineage metadata required")
    return json.loads(body)


def reconcile_coordinate(root, installed):
    coordinate = "09875000_09890625"
    known_run = ".scheduleurm_runs/stage1_v10k/" + FAILED["run_id"]
    known_claim = ".scheduleurm_claims/stage1_v10k/" + FAILED["prefix"]
    known = {known_run, known_claim}
    observed = {str(path.relative_to(root)) for family in FAMILIES
                for path in (root/family).glob("*"+coordinate+"*")}
    for parent in (root/RESULT_REL, root/"logs", root/"code_snapshots"):
        observed.update(str(path.relative_to(root)) for path in parent.glob("*"+coordinate+"*"))
    if observed != known:
        raise RuntimeError("unknown or missing same-coordinate history: " + repr(sorted(observed ^ known)))
    identity = dict(scheduler_task_id=FAILED["task_id"],run_id=FAILED["run_id"],
        prefix=FAILED["prefix"],node=FAILED["node"],interval=FAILED["interval"],sequence=8)
    exit_record = small_json(root/known_run/"exit.json")
    receipt = small_json(root/known_run/"receipt.json")
    claim = small_json(root/known_claim/"claim.json")
    if any(exit_record.get(k)!=v or receipt.get(k)!=v or claim.get(k)!=v for k,v in identity.items()):
        raise RuntimeError("known failed coordinate identity no longer agrees")
    if (exit_record.get("status")!="terminated" or exit_record.get("exit_code")!=124
            or exit_record.get("reason")!="watchdog_timeout"
            or exit_record.get("solver_returncode")!=-15 or exit_record.get("cleanup_error") is not None
            or (root/known_run/"published.json").exists() or (root/known_claim/"complete.json").exists()):
        raise RuntimeError("historical failed leaf is not the confirmed unpublished terminal failure")
    if (root/SNAPSHOT).exists() != installed:
        raise RuntimeError("new source installation state differs")
    if ((root/".direct_locks/stage1_v10k_orphan_block.json").exists()
            or any((root/".direct_locks/stage1_v10k_orphans").glob("*.json"))):
        raise RuntimeError("retained unresolved orphan hold")
    return dict(known_failed_paths=sorted(known),unknown_coordinate_paths=[],
        original_failure_retained=True,scientific_execution=False)


def validate_definition(manifest):
    exact = dict(TARGET,schema=NAME,target_key=KEY,
        execution_protocol="scheduleurm_seq8_inner_progress_diagnostic_20261113_r1",
        requested_node=None,allowed_nodes=list(NODES),logical_cpu_list=None,scheduler_task_id=None,
        code_snapshot=SNAPSHOT,expected_count=None,startup_order=STARTUP_ORDER,
        failed_previous_attempt=FAILED,numerical_solver=SOLVER_NAME,
        new_slepc_library=NEW_LIBRARY.as_posix(),original_petsc_library=PETSC_LIBRARY.as_posix(),
        human_direction="logs/stage1_v10k_seq8_inner_diagnostic_human_authority_20261112_r1.json",workorder="logs/stage1_v10k_seq8_inner_progress_diagnostic_20261113_r1_workorder.json")
    if any(manifest.get(k)!=v for k,v in exact.items()):
        raise RuntimeError("one new failed-leaf identity/method/lineage differs")
    if (BINDING["real_cut"]["accepted_left_max"] >= .9875-1e-8
            or BINDING["real_cut"]["historical_diagnostic_right_min"] <= .9875+1e-8
            or BINDING["scalar"]["spectral_match_max_abs"] > 1e-8
            or BINDING["scalar"]["modal_match_max_abs"] > 1e-6):
        raise RuntimeError("original accepted seq7 start boundary differs")


def validate_work_order(manifest):
    validate_definition(manifest)
    core = core_module()
    if (any(manifest.get(k)!=v for k,v in core.SETTINGS.items())
            or manifest.get("original_files")!=core.ORIGINAL_FILES
            or manifest.get("scientific_dependencies")!={p.as_posix():v for p,v in core.v3.EXPECTED_HASHES.items()}):
        raise RuntimeError("retained numerical/resource/source definition differs")
    core.fresh.validate_preparation_binding(manifest.get("admission",{}))
    run_id = manifest.get("run_id","")
    if re.fullmatch(RUN_PREFIX+r"\d{8}T\d{6}Z",run_id) is None:
        raise RuntimeError("new once-only run identity differs")
    return run_id


def fresh_target_admission(root,node,manifest,logical,selected,placement):
    core = core_module(); fresh, engine, v3 = core.fresh, core.engine, core.v3
    fresh.validate_cpu_binding(tuple(os.sched_getaffinity(0)),logical,engine.topology_for(logical))
    live = fresh.measured_resource_snapshot(selected)
    if live["mem_available_kib"] < 100663296:
        raise v3.DirectRunError("original live96GiB memory admission held")
    history = reconcile_coordinate(root,True)
    engine.ensure_absent(root/v3.RESULT_DIR_REL/manifest["prefix"])
    if (root/".scheduleurm_runs/stage1_v10k"/manifest["run_id"]).exists():
        raise v3.DirectRunError("new run already occupied")
    return dict(cpu_resource_policy=RESOURCE_POLICY,parallel_interval_limit=6,load_is_independent_veto=False,
        captured_at_epoch=time.time(),node=node,live_target_complete=True,
        actual_target_admission="COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE",
        resources=live,placement=placement,coordinate_history=history)


def prepare_cpu_selection(root,node,manifest):
    core=core_module()
    logical,selected,placement=core.fresh.observe_cpu_placement()
    locks=core.fresh.acquire_locks(root,node,selected)
    try:
        report=fresh_target_admission(root,node,manifest,logical,selected,placement)
    finally:
        locks.close()
    report.update(actual_target_admission="PREPARATION_ONLY_REOBSERVE_AT_WORKER",
        scientific_execution=False,logical_cpus=list(logical),scientific_cpus=list(selected))
    return report


def solver_environment(root):
    env=core_module().fresh.solver_environment(root)
    env["SLEPC_DIR"]=NEW_SOURCE.as_posix()
    env["LD_LIBRARY_PATH"]=NEW_LIBRARY.parent.as_posix()+":"+PETSC_LIBRARY.parent.as_posix()+":"+env.get("LD_LIBRARY_PATH","")
    return env

PROGRESS_MARKER = "SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1"


def read_method_stdout(path):
    starts, ends, marker_positions = [], [], []
    true_marker_valid = True
    progress = dict(marker=PROGRESS_MARKER, state="NOT_OBSERVED", line_count=0,
        enter_count=0, return_count=0, unmatched_call=None, last_entry=None,
        last_return=None, process_exit_summary=None, issue=None)
    pending = None
    with path.open("rb") as stream:
        number = 0
        while True:
            raw = stream.readline(65537)
            if not raw:
                break
            number += 1
            if len(raw) == 65537 and not raw.endswith(b"\n"):
                while raw and not raw.endswith(b"\n"):
                    raw = stream.readline(65537)
                progress["issue"] = "overlong_scalar_line"
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if '"event": "slepc_setup_start"' in line:
                starts.append(number)
            if '"event": "slepc_solve_complete"' in line:
                ends.append(number)
            if line.startswith(MARKER):
                marker_positions.append(number)
                true_marker_valid = true_marker_valid and line == MARKER+" outer=1 inner=1"
            if not line.startswith(PROGRESS_MARKER+" "):
                continue
            progress["line_count"] += 1
            if len(raw)>1024 or progress["line_count"]>561:
                progress["issue"] = "progress_volume_bound"
                continue
            try:
                fields = dict(piece.split("=",1) for piece in line.split()[1:])
                event = fields["event"]
                if event in ("enter","return"):
                    ordinal, sample = int(fields["call"]), int(fields["sample"])
                    clock = float(fields["monotonic"])
                    if ordinal<1 or not 1<=sample<=280 or not math.isfinite(clock):
                        raise ValueError("sample_identity")
                    if event == "enter":
                        if pending is not None or sample != progress["enter_count"]+1:
                            raise ValueError("entry_pairing")
                        previous = progress["last_entry"]
                        if previous is not None and clock-float(previous["monotonic"])<300.0:
                            raise ValueError("entry_spacing")
                        pending = (ordinal,sample)
                        progress["enter_count"] += 1
                        progress["last_entry"] = fields
                    else:
                        if pending != (ordinal,sample):
                            raise ValueError("return_pairing")
                        for key in ("call_seconds","cumulative_call_seconds","maximum_call_seconds"):
                            value=float(fields[key])
                            if not math.isfinite(value) or value<0:
                                raise ValueError("return_timing")
                        pending = None
                        progress["return_count"] += 1
                        progress["last_return"] = fields
                elif event == "process_exit_summary":
                    if progress["process_exit_summary"] is not None:
                        raise ValueError("duplicate_exit_summary")
                    progress["process_exit_summary"] = fields
                else:
                    raise ValueError("unknown_event")
            except (KeyError, ValueError):
                progress["issue"] = "malformed_progress_scalar"
    progress["unmatched_call"] = pending[0] if pending else None
    if progress["issue"]:
        progress["state"] = "INVALID_DIAGNOSTIC_ONLY"
    elif progress["line_count"]:
        progress["state"] = "OBSERVED_CENSORED_CALL" if pending else "OBSERVED_BOUNDED_PROGRESS"
    valid = (len(starts)==1 and len(ends)==1 and bool(marker_positions)
             and true_marker_valid and all(starts[0]<i<ends[0] for i in marker_positions))
    return dict(true_marker_valid=valid, true_marker_count=len(marker_positions),
                progress=progress)


def qualify_scientific_method(stdout_path,metadata):
    observed=read_method_stdout(stdout_path)
    marker_count=observed["true_marker_count"]
    runtime=metadata.get("scientific_runtime_binding",{})
    inner=metadata.get("inner_true_residual_observation",{})
    if (metadata.get("numerical_method")!=METHOD
            or runtime.get("method")!=METHOD
            or runtime.get("new_slepc_mapped")!=NEW_LIBRARY.as_posix()
            or runtime.get("original_petsc_mapped")!=PETSC_LIBRARY.as_posix()
            or runtime.get("mapped_before_scientific_cache_and_matrix") is not True
            or runtime.get("numpy_imported_first") is not True
            or runtime.get("python")!="3.10.14" or runtime.get("numpy")!="2.1.3"
            or runtime.get("petsc")!=[3,14,0] or runtime.get("slepc")!=[3,14,2]
            or not observed["true_marker_valid"]
            or inner!=dict(marker=MARKER,outer=1,inner=1,occurrences=marker_count,
                observed_in_this_scientific_process_stdout=True,synthetic_evidence_reused=False)):
        raise RuntimeError("new actual scientific method/library/inner state unconfirmed")
    return dict(numerical_method=METHOD,scientific_runtime_binding=runtime,
        inner_true_residual_observation=inner, inner_progress_observation=observed["progress"])


def run_science(root, solver, manifest, run_id, task_id, node, selected, logical, locks):
    core = core_module()
    engine, v3 = core.engine, core.v3
    discover_solver, validate_compute_chain, terminate_science = core.discover_solver, core.validate_compute_chain, core.terminate_science
    prefix, interval = manifest['prefix'], manifest['interval']
    protocol, binding = manifest['execution_protocol'], manifest['scientific_binding']
    manifest_relative = Path(manifest['code_snapshot']) / 'configs/target.json'
    run_dir = root / ".scheduleurm_runs/stage1_v10k" / run_id
    claim_dir = root / ".scheduleurm_claims/stage1_v10k" / prefix
    canonical = root / v3.RESULT_DIR_REL / prefix
    process, solver_pid, created_run = None, None, False
    signals, streams = [], []
    status, reason, exit_code = "runner_failed", "runner_exception", 1
    receipt = dict(state="RUNNING", execution_protocol=protocol, run_id=run_id,
        scheduler_task_id=task_id, node=node, sequence=manifest['sequence'], child_index=manifest['child_index'], prefix=prefix, interval=interval,
        parent_prefix=manifest["parent_prefix"], dependency_role=manifest["execution_role"],
        bisection=binding.get("bisection"), failed_parent=binding.get("failed_parent"),
        scientific_binding=binding, startup_order=STARTUP_ORDER,
        preceding_comparison_task=binding["scalar"]["task_id"], dependency_binding=binding,
        real_boundary=binding["real_cut"],
        manifest=manifest_relative.as_posix(), allocated_logical_cpus=list(logical),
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
        staged_prefix = staging / prefix
        command = core.solver_command(root, solver, staged_prefix, selected, interval)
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
            method = qualify_scientific_method(run_dir / "solver.stdout.log", small_json(staged["json"]))
            validation = v3.validate_staged_result(staged["json"], staged["npz"], staged["time"], *interval)
            def record_publication(hashes, paths):
                published = dict(receipt, state="COMPLETED", validation=validation, canonical=paths, **method,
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
                    try:
                        diagnostic=read_method_stdout(run_dir/"solver.stdout.log")["progress"]
                    except (OSError, ValueError) as exc:
                        diagnostic=dict(state="UNAVAILABLE_DIAGNOSTIC_ONLY",reason=type(exc).__name__)
                    v3.atomic_json_no_replace(run_dir / "exit.json", dict(receipt, status=status, reason=reason,
                        exit_code=exit_code, solver_returncode=process.returncode if process else None,
                        cleanup_error=cleanup_error, inner_progress_observation=diagnostic, finished_at=engine.utc_now()))
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)
    return exit_code
def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",choices=(KEY,),required=True)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--run-id",required=True); parser.add_argument("--scheduler-task-id",required=True)
    args=parser.parse_args(argv); core=core_module(); fresh,v3=core.fresh,core.v3
    node=fresh.validate_direct_context(socket.gethostname(),os.getuid(),os.getgid(),args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id,os.environ)
    if (Path.cwd().resolve()!=ROOT.resolve()
            or args.manifest.resolve()!=(ROOT/SNAPSHOT/"configs/target.json").resolve()
            or Path(__file__).resolve()!=(ROOT/SNAPSHOT/WORKER_NAME).resolve()
            or Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve()):
        raise v3.DirectRunError("fixed new scientific worker/runtime/path differs")
    manifest=small_json(args.manifest)
    if validate_work_order(manifest)!=args.run_id:
        raise v3.DirectRunError("new scientific run differs")
    solver=imported_source_paths()
    if not NEW_LIBRARY.is_file() or not PETSC_LIBRARY.is_file():
        raise v3.DirectRunError("accepted separate SLEPc/original PETSc not visible")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT))
    v3.verify_dependency_hashes()
    logical,selected,placement=fresh.observe_cpu_placement()
    locks=fresh.acquire_locks(ROOT,node,selected)
    try:
        admitted=fresh_target_admission(ROOT,node,manifest,logical,selected,placement)
        os.sched_setaffinity(0,logical)
    except Exception:
        locks.close(); raise
    return run_science(ROOT,solver,dict(manifest,admission=admitted),
        args.run_id,args.scheduler_task_id,node,selected,logical,locks)


if __name__=="__main__":
    raise SystemExit(main())
