"""Four fixed new targets; original verify-first numerical/publication math."""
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
NAME="stage1_v10k_released_targets_verifiedfirst_20261026_r1"
WORKER_NAME=NAME+".py"
NUMERICAL_SNAPSHOT=Path("code_snapshots/stage1_v10k_seq17_half1_direct_20261015")
RESOURCE_SNAPSHOT=Path("code_snapshots/stage1_v10k_seq17_half2_freshcore_20261016")
for snapshot in (NUMERICAL_SNAPSHOT,RESOURCE_SNAPSHOT):sys.path.insert(0,str(ROOT/snapshot/"scripts/revision"))
import stage1_v10k_seq17_half2_freshcore_worker_20261016 as fresh
engine,v3=fresh.engine,fresh.v3
MEMORY_LIMIT=68719476736
RESOURCE_POLICY=fresh.RESOURCE_POLICY
SETTINGS=dict(fresh.SETTINGS)
ORIGINAL_FILES=json.loads(r'''{"code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py":"450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390","code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_v10k_parallel_runner_v3.py":"79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f","code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_v10k_slurm_runner_v1.py":"380215ad0d828cef2bf01981e4bb888db32c08c768043ae5f578a2694e153167","code_snapshots/stage1_v10k_seq17_half2_freshcore_20261016/scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py":"75450c7057d1a9119a071218c589b422d134b9f9be5a8ed419ec5f13166e577a"}''')
TARGETS=json.loads(r'''{"seq18_lower2":{"sequence":18,"prefix":"all4_w10_09687500_09718750_recert_r2","interval":[0.96875,0.971875],"parent_prefix":"all4_w10_09687500_09750000_recert_r2","child_index":1,"execution_role":"failed_child_bisection_lower","dependency_sequence":18,"dependency_prefix":"all4_w10_09625000_09687500_recert_r2","run_prefix":"seq18_lower2_verifiedfirst_09687500_09718750_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"task_id":"t18549","node":"node002","run_id":"seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z","prefix":"all4_w10_09625000_09687500_recert_r2","interval":[0.9625,0.96875],"count":119,"eigenvalue_min":0.9625058426192565,"eigenvalue_max":0.9686627669865958,"max_relative_residual":7.561279756505327e-8,"main_record":"logs/stage1_v10k_seq18_lower1_t18549_scientific_child_acceptance_20261023_r1.json","independent_record":"logs/stage1_v10k_seq18_lower1_t18549_independent_scientific_child_acceptance_20261023_r1.json","main_state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","independent_state":"SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY","main":"PASS","independent":"PASS"},"scalar":{"task_id":"t19682","node":"node003","main_record":"logs/stage1_v10k_seq18_midpoint_t19682_main_scalar_acceptance_20261025_r1.json","independent_record":"logs/stage1_v10k_seq18_midpoint_t19682_independent_scalar_acceptance_20261025_r1.json","main_state":"ACCEPTED_SCALAR_PREDECESSOR_ONLY","independent_state":"PASS_SCALAR_PREDECESSOR_ONLY","main":"PASS","spectral_difference":2.368242268957488e-10,"modal_difference":3.043289604764965e-7,"diagnostic_partition":[219,119,124],"upper_expected_count":null,"independent_completeness_witness":false},"real_cut":{"boundary":0.96875,"accepted_lower_max":0.9686627669865958,"historical_left_neighbor":0.9686627669615401,"historical_right_min":0.9687598662728427,"left_margin":0.00008723301340418654,"right_margin":0.000009866272842717905,"shared_gap":0.00009709928624690445,"observed_lower_count":119,"observed_right_count":124,"geometry_passed":true,"near_start_and_midpoint_counts":[0,0],"diagnostic_count_is_completeness_evidence":false},"failure_observation_record":"logs/stage1_v10k_seq18_upper1_t19717_terminal_failure_observation_20261026_r1.json","failed_parent":{"task_id":"t19717","node":"node003","run_id":"seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z","prefix":"all4_w10_09687500_09750000_recert_r2","interval":[0.96875,0.975],"original_exit_code":1,"solver_returncode":1,"status":"quality_gate_failed","max_relative_residual":3.486538022683295e-7,"tol":1e-9,"residual_gate":1e-7,"diagnostic_n_eigenpairs":124,"scientific_acceptance":false},"bisection":{"split":0.971875,"lower_interval":[0.96875,0.971875],"upper_interval":[0.971875,0.975],"lower_first":true,"shared_midpoint_observed":false,"upper_state":"HOLD_UNTIL_NEW_LOWER_ACCEPTED_AND_REAL_MIDPOINT_REVIEWED","required_child_count":null,"parent_count_is_diagnostic_only":true}}},"seq14_right":{"sequence":14,"prefix":"all4_w10_09125000_09250000_recert_r2","interval":[0.9125,0.925],"parent_prefix":"all4_w10_0900_0925","child_index":2,"execution_role":"parallel_v3_sibling","dependency_sequence":13,"dependency_prefix":"all4_w10_09000000_09125000_recert_r2","run_prefix":"seq14_right_verifiedfirst_09125000_09250000_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"sequence":13,"original_id":"19376","run_id":"seq13_09000000_09125000_r2_slurm_20261010T041036Z","prefix":"all4_w10_09000000_09125000_recert_r2","interval":[0.9,0.9125],"n_eigenpairs":157,"eigenvalue_min":0.90003527866327,"eigenvalue_max":0.9124877295563378,"state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","acceptance_record":"logs/stage1_v10k_seq13_19376_scientific_child_acceptance_20261011_0035_r1.json","acceptance_or_copy_repeated":false},"scalar":{"task_id":"t19722","node":"node003","original_exit_code":0,"original_exit_token_matches":true,"original_complete":"logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq14.complete.json","remote_complete":"/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq14/complete.json","reported_comparison_passed":true,"spectral_match_max_abs":2.8325453094169006e-11,"modal_match_max_abs":1.9388405170239764e-7,"accepted_left_count":157,"focused_acceptance_pending":false,"main_and_independent_scalar_acceptance_available":true},"real_cut":{"boundary":0.9125,"accepted_left_max":0.9124877295563378,"historical_left_neighbor":0.9124877295846633,"historical_right_min":0.9125815357824978,"accepted_left_gap":0.000012270443662143471,"historical_right_gap":0.00008153578249781024,"actual_shared_gap":0.00009380622615995371,"near_start_count":0,"near_midpoint_count":0,"reported_geometry_passed":true,"diagnostic_upper_count":168,"expected_right_count":null,"diagnostic_count_is_completeness_evidence":false},"main_record":"logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json","independent_record":"logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json"}},"seq16_right":{"sequence":16,"prefix":"all4_w10_08125000_08250000_recert_r2","interval":[0.8125,0.825],"parent_prefix":"all4_w10_080_0825","child_index":2,"execution_role":"parallel_v3_sibling","dependency_sequence":15,"dependency_prefix":"all4_w10_08000000_08125000_recert_r2","run_prefix":"seq16_right_verifiedfirst_08125000_08250000_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"sequence":15,"original_id":"19391","run_id":"seq15_08000000_08125000_r2_slurm_20261010T170942Z","prefix":"all4_w10_08000000_08125000_recert_r2","interval":[0.8,0.8125],"n_eigenpairs":93,"eigenvalue_min":0.8001366405047114,"eigenvalue_max":0.8123392420851485,"state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","acceptance_record":"logs/stage1_v10k_seq15_19391_scientific_child_acceptance_20261015_r1.json","acceptance_or_copy_repeated":false},"scalar":{"task_id":"t19723","node":"node003","original_exit_code":0,"original_exit_token_matches":true,"original_complete":"logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq16.complete.json","remote_complete":"/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq16/complete.json","reported_comparison_passed":true,"spectral_match_max_abs":7.031586424233183e-11,"modal_match_max_abs":4.0146920032846367e-7,"accepted_left_count":93,"focused_acceptance_pending":false,"main_and_independent_scalar_acceptance_available":true},"real_cut":{"boundary":0.8125,"accepted_left_max":0.8123392420851485,"historical_left_neighbor":0.8123392420877943,"historical_right_min":0.8125130367996358,"accepted_left_gap":0.00016075791485148372,"historical_right_gap":0.000013036799635823826,"actual_shared_gap":0.00017379471448730754,"near_start_count":0,"near_midpoint_count":0,"reported_geometry_passed":true,"diagnostic_upper_count":104,"expected_right_count":null,"diagnostic_count_is_completeness_evidence":false},"main_record":"logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json","independent_record":"logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json"}},"seq20_right":{"sequence":20,"prefix":"all4_w10_10062500_10125000_recert_r2","interval":[1.00625,1.0125],"parent_prefix":"all4_w10_10000_10125","child_index":2,"execution_role":"parallel_v3_sibling","dependency_sequence":19,"dependency_prefix":"all4_w10_10000000_10062500_recert_r2","run_prefix":"seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_","scientific_binding":{"accepted_lower":{"sequence":19,"original_id":"t18093","run_id":"seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z","prefix":"all4_w10_10000000_10062500_recert_r2","interval":[1,1.00625],"n_eigenpairs":191,"eigenvalue_min":1.0000014067544718,"eigenvalue_max":1.0062419726425251,"state":"SCIENTIFICALLY_ACCEPTED_CHILD_ONLY","acceptance_record":"logs/stage1_v10k_seq19_scientific_child_acceptance_20261022_r1.json","acceptance_or_copy_repeated":false},"scalar":{"task_id":"t19724","node":"node003","original_exit_code":0,"original_exit_token_matches":true,"original_complete":"logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq20.complete.json","remote_complete":"/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq20/complete.json","reported_comparison_passed":true,"spectral_match_max_abs":1.871969246280969e-11,"modal_match_max_abs":1.8853172467636625e-7,"accepted_left_count":191,"focused_acceptance_pending":false,"main_and_independent_scalar_acceptance_available":true},"real_cut":{"boundary":1.00625,"accepted_left_max":1.0062419726425251,"historical_left_neighbor":1.0062419726375884,"historical_right_min":1.006268523809792,"accepted_left_gap":0.000008027357474960084,"historical_right_gap":0.00001852380979183721,"actual_shared_gap":0.000026551167266797293,"near_start_count":0,"near_midpoint_count":0,"reported_geometry_passed":true,"diagnostic_upper_count":190,"expected_right_count":null,"diagnostic_count_is_completeness_evidence":false},"main_record":"logs/stage1_v10k_five_parent_scalar_main_disposition_20261025_r1.json","independent_record":"logs/stage1_v10k_five_parent_scalar_independent_disposition_20261025_r1.json"}}}''')
STARTUP_ORDER=["verify_dependency_hashes","observe_cpu_placement","acquire_locks","fresh_target_admission","setaffinity","run_science"]


def validate_scientific_dependency(manifest,target):
    binding=manifest.get("scientific_binding")
    if binding!=target["scientific_binding"] or manifest.get("expected_count") is not None or manifest.get("startup_order")!=STARTUP_ORDER:
        raise v3.DirectRunError("fixed actual scientific predecessor/startup/nullcount binding differs")
    cut=binding["real_cut"];left=manifest["interval"][0]
    if manifest["target_key"]=="seq18_lower2":
        if (binding["failed_parent"]["max_relative_residual"]<=1e-7 or binding["failed_parent"]["scientific_acceptance"] is not False
                or binding["bisection"]["split"]!=sum(binding["failed_parent"]["interval"])/2
                or binding["bisection"]["shared_midpoint_observed"] is not False):
            raise v3.DirectRunError("observed failed-child-only midpoint/lower-first route differs")
        accepted_left=cut["accepted_lower_max"];right=cut["historical_right_min"]
        spectral,modal=binding["scalar"]["spectral_difference"],binding["scalar"]["modal_difference"]
    else:
        accepted_left=cut["accepted_left_max"];right=cut["historical_right_min"]
        spectral,modal=binding["scalar"]["spectral_match_max_abs"],binding["scalar"]["modal_match_max_abs"]
        if not cut["reported_geometry_passed"] or cut["expected_right_count"] is not None:
            raise v3.DirectRunError("actual accepted right-predecessor geometry/nullcount differs")
    if not (accepted_left<left-1e-8 and right>left+1e-8 and spectral<=1e-8 and modal<=1e-6):
        raise v3.DirectRunError("unchanged real-left-cut/spectral/modal requirements differ")


def validate_work_order(manifest):
    key=manifest.get("target_key")
    if key not in TARGETS:raise v3.DirectRunError("only four new released target identities are supported")
    target=TARGETS[key]
    exact={k:v for k,v in target.items() if k not in ("run_prefix","scientific_binding")}
    exact.update(schema=NAME,target_key=key,execution_protocol="scheduleurm_"+key+"_verifiedfirst_20261026_r1",
        requested_node=None,allowed_nodes=list(engine.CPU_NODES),logical_cpu_list=None,
        code_snapshot="code_snapshots/"+NAME+"__"+key,scheduler_task_id=None)
    if any(manifest.get(k)!=v for k,v in exact.items()) or any(manifest.get(k)!=v for k,v in SETTINGS.items()):
        raise v3.DirectRunError("fixed new target or unchanged numerical/resource settings differ")
    if manifest.get("original_files")!=ORIGINAL_FILES or manifest.get("scientific_dependencies")!={p.as_posix():value for p,value in v3.EXPECTED_HASHES.items()}:
        raise v3.DirectRunError("original installed source/input bindings differ")
    validate_scientific_dependency(manifest,target)
    fresh.validate_preparation_binding(manifest.get("admission",{}))
    run_id=manifest.get("run_id","")
    if re.fullmatch(target["run_prefix"]+r"\d{8}T\d{6}Z",run_id) is None:raise v3.DirectRunError("sole fresh target run identity differs")
    return run_id


def imported_source_paths():
    for module,snapshot in ((engine,NUMERICAL_SNAPSHOT),(v3,NUMERICAL_SNAPSHOT),(fresh,RESOURCE_SNAPSHOT)):
        if Path(module.__file__).resolve()!=(ROOT/snapshot/"scripts/revision"/Path(module.__file__).name).resolve():raise v3.DirectRunError("original installed numerical/resource module path differs")
    return ROOT/NUMERICAL_SNAPSHOT/"scripts/revision"/v3.SOLVER_BUNDLE_NAME


def fresh_target_admission(root,node,manifest,logical,selected,placement):
    fresh.validate_cpu_binding(tuple(os.sched_getaffinity(0)),logical,engine.topology_for(logical))
    live=fresh.measured_resource_snapshot(selected)
    if live["mem_available_kib"]<100663296:raise v3.DirectRunError("original live96GiB memory admission held")
    prefix,run_id=manifest["prefix"],manifest["run_id"]
    engine.ensure_absent(root/v3.RESULT_DIR_REL/prefix)
    for relative in (".scheduleurm_claims/stage1_v10k/"+prefix,".scheduleurm_runs/stage1_v10k/"+run_id):
        if (root/relative).exists():raise v3.DirectRunError("sole target coordinate/run already occupied")
    coordinate=prefix.removeprefix("all4_w10_").removesuffix("_recert_r2")
    for family in (".slurm_runs/stage1_v10k",".direct_runs/stage1_v10k",".direct_dispatches/stage1_v10k",
            ".slurm_claims/stage1_v10k",".slurm_submit_intents/stage1_v10k",".slurm_submit_receipts/stage1_v10k",
            ".direct_claims/stage1_v10k",".direct_launch_intents/stage1_v10k",
            ".direct_transition_claims/stage1_v10k_by_prefix",".scheduleurm_runs/stage1_v10k",
            ".scheduleurm_claims/stage1_v10k",".scheduleurm_launch_intents/stage1_v10k"):
        if any((root/family).glob("*"+coordinate+"*")):raise v3.DirectRunError("target coordinate-family record already exists: "+family)
    return dict(cpu_resource_policy=RESOURCE_POLICY,parallel_interval_limit=6,load_is_independent_veto=False,
        captured_at_epoch=time.time(),node=node,live_target_complete=True,
        actual_target_admission="COMPUTE_NODE_IMMEDIATELY_BEFORE_SCIENCE",resources=live,placement=placement)


def prepare_cpu_selection(root,node,manifest):
    logical,selected,placement=fresh.observe_cpu_placement();locks=fresh.acquire_locks(root,node,selected)
    try:report=fresh_target_admission(root,node,manifest,logical,selected,placement)
    finally:locks.close()
    report.update(actual_target_admission="PREPARATION_ONLY_REOBSERVE_AT_WORKER",scientific_execution=False,logical_cpus=list(logical),scientific_cpus=list(selected))
    return report


def solver_command(root,solver,staged_prefix,selected,interval):
    return ["taskset","-c",",".join(map(str,selected)),"/usr/bin/time","-v","-o",str(staged_prefix)+".time.txt",
        str(v3.PYTHON_BIN),"-u",str(solver),"--registry","configs/fullscale_systems_registry.csv",
        "--scale-id","tamu_voltage_N10000","--subset","L1+L2+L3+L4","--omega","10",
        f"--lower={interval[0]:.17g}",f"--upper={interval[1]:.17g}","--tol","1e-9","--max-relative-residual","1e-7",
        "--out-prefix",str(staged_prefix.relative_to(root))]

solver_environment=fresh.solver_environment
discover_solver=fresh.discover_solver
validate_compute_chain=fresh.validate_compute_chain
terminate_science=fresh.terminate_science

def run_science(root, solver, manifest, run_id, task_id, node, selected, logical, locks):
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
        command = solver_command(root, solver, staged_prefix, selected, interval)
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
    parser.add_argument("--target",choices=tuple(TARGETS),required=True)
    parser.add_argument("--manifest",type=Path,required=True);parser.add_argument("--run-id",required=True);parser.add_argument("--scheduler-task-id",required=True)
    args=parser.parse_args(argv)
    node=fresh.validate_direct_context(socket.gethostname(),os.getuid(),os.getgid(),args.scheduler_task_id)
    fresh.validate_scheduler_context(args.scheduler_task_id,os.environ)
    snapshot=Path("code_snapshots")/(NAME+"__"+args.target);manifest_relative=snapshot/"configs/target.json"
    if (Path.cwd().resolve()!=ROOT.resolve() or args.manifest.resolve()!=(ROOT/manifest_relative).resolve()
            or Path(__file__).resolve()!=(ROOT/snapshot/WORKER_NAME).resolve() or Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve()):
        raise v3.DirectRunError("fixed new worker/cwd/runtime/manifest differs")
    with args.manifest.open("rb") as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise v3.DirectRunError("small fixed new target manifest required")
    manifest=json.loads(body)
    if manifest.get("target_key")!=args.target or validate_work_order(manifest)!=args.run_id:raise v3.DirectRunError("new target manifest/run differs")
    solver=imported_source_paths()
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT))
    v3.verify_dependency_hashes()
    logical,selected,placement=fresh.observe_cpu_placement();locks=fresh.acquire_locks(ROOT,node,selected)
    try:
        admission=fresh_target_admission(ROOT,node,manifest,logical,selected,placement)
        os.sched_setaffinity(0,logical)
    except Exception:locks.close();raise
    return run_science(ROOT,solver,dict(manifest,admission=admission),args.run_id,args.scheduler_task_id,node,selected,logical,locks)

if __name__=="__main__":raise SystemExit(main())
