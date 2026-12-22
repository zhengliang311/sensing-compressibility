"""Atomically adjust only unstarted t4112 through installed Scheduleurm state APIs."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
BASE = "logs/stage1_midpoint_t4112_pool_edit_20261016_r1"
os.environ["SCHEDULEURM_STATE_DIR"] = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state"
os.environ["SCHEDULEURM_NODES_FILE"] = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\nodes.json"


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True)
        f.write("\n")


def assert_unstarted(task):
    markers = ("remote_pids", "started_at", "finished_at", "node", "last_node", "launch_token",
               "launching_started_at", "claim_intent_nodes", "exit_status_path", "process_group")
    if task.get("status") != "queued" or any(task.get(key) for key in markers):
        raise RuntimeError("task has launch or completion evidence; do not edit")
    if (task.get("id") != "t4112" or task.get("require_node") != "node001"
            or task.get("signature") != "sensing-compressibility/seq17-half1-midpoint-compare-capacity-20261016-r3"
            or task.get("cpu_cores") != 1 or task.get("ram_mb") != 1024
            or task.get("max_auto_retry") != 0 or not task.get("protect_from_auto_eviction")):
        raise RuntimeError("original queued task identity/resources differ")


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from project root")
    report = json.loads((ROOT / "logs/stage1_midpoint_scheduler_pool_preparation_20261016_r2.receipt.json").read_text())
    nodes = report["eligible_nodes"]
    if not nodes or any(node not in tuple(f"node{i:03d}" for i in range(1, 7)) for node in nodes):
        raise RuntimeError("no verified approved node pool")
    previous = json.loads((ROOT / "logs/stage1_seq17_midpoint_capacity_installed_continuation_20261016_r1.actual_submit_intent.json").read_text())
    command = ("env PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
        "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python -u " + report["launcher"])
    save("intent", dict(state="CONSUMED_BEFORE_ATOMIC_QUEUED_EDIT", task_id="t4112", allowed_nodes=nodes,
                        old_command=previous["command"], new_command=command, cancel_or_resubmit=False))
    import scheduleurm.skill.scheduler as scheduler
    from scheduler_commands.edit import EDIT_FIELDS, apply_edit_to_task
    from scheduler_commands.wiring import build_edit_command_deps
    deps = build_edit_command_deps(vars(scheduler))
    args = SimpleNamespace(**{name: None for name in EDIT_FIELDS})
    args.require_node = ""
    args.allowed_nodes = nodes
    with scheduler.state_lock(purpose="queued:t4112:cpu-pool"):
        state = scheduler.load_state()
        task = next(t for t in state["tasks"] if t["id"] == "t4112")
        assert_unstarted(task)
        if task["cmd"] != previous["command"]:
            raise RuntimeError("queued command changed; leave task untouched")
        before = dict(task)
        changes, _ = apply_edit_to_task(task, args, deps=deps)
        task["cmd"] = command
        scheduler.save_state(state)
        save("receipt", dict(state="SAME_QUEUED_TASK_UPDATED_TO_VERIFIED_CPU_POOL", task_id="t4112",
            allowed_nodes=nodes, require_node=task.get("require_node"), changes=changes,
            original_attempt_count=before.get("dispatch_attempt_count"), signature=task["signature"],
            cpu_cores=task["cpu_cores"], ram_mb=task["ram_mb"], max_auto_retry=task["max_auto_retry"],
            cancel_or_resubmit=False, scientific_acceptance=False))
    return dict(state="QUEUED_TASK_UPDATED_NOT_RESUBMITTED", task_id="t4112", allowed_nodes=nodes)


if __name__ == "__main__":
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_QUEUED_EDIT_NO_REPLAY", error_type=type(exc).__name__, error=str(exc)), sort_keys=True))
    finally:
        for name in ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD"):
            os.environ.pop(name, None)
    raise SystemExit(code)
