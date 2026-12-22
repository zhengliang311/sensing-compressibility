"""Read-only attribution of the recorded EPA pre-worker directory timeouts.

These launches have different scientific contracts. This check concerns only
their scheduler histories, not collection, worker exit evidence or acceptance.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOGS = ROOT / "logs"
OFFSET = 944705158  # t46141 original intent; its first failure predates t46142 submission
L2_OFFSET = 945210986  # t46143 original intent
FIRST = {
    "t46141": ("node002", 1797172523.0897698, 1797182693.861776, 1797182693.9620445,
               "stage2_epa_scenario_t46141_prelaunch_attempt1_20261214_0119_r1.json"),
    "t46142": ("node005", 1797184343.355257, 1797185577.3526387, 1797185577.4481258,
               "stage2_epa_edge_t46142_prelaunch_attempt1_20261214_0219_r1.json"),
    "t46143": ("node001", 1797186557.4081798, 1797189954.9915679, 1797189955.0827725,
               "stage2_epa_scenario_t46143_prelaunch_attempt1_20261214_0319_r1.json"),
    "t46148": ("node005", 1797190743.7765152, 1797191187.815418, 1797191187.911049,
               "stage2_epa_edge_check_t46148_prelaunch_attempt1_20261214_0349_r1.json"),
}


def task_events(stream, task):
    """Require the original segment, including its first attempts, not just a success suffix."""
    stream.seek(L2_OFFSET if task == "t46143" else OFFSET)
    needle = task.encode()
    for line in stream:
        if needle not in line:
            continue
        event = json.loads(line)
        p = event["payload"]
        if task in (p.get("task_id"), p.get("id"), (p.get("task") or {}).get("id")):
            yield event


def reconcile(row, receipt, intent, events):
    task = row["id"]
    node, submitted, first, retry, _ = FIRST[task]
    if (receipt["task_id"] != task or row["submitted_at"] != submitted
            or receipt["node"] != node or intent["node"] != node
            or row["allowed_nodes"] != [node] or row.get("launch_ack_uncertain")
            or row.get("terminal_transition_deferred") or not row["no_auto_requeue"]
            or any(row[k] != receipt[k] or row[k] != intent[k]
                   for k in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "no_auto_requeue"))):
        raise ValueError("different submission or uncertain transition")

    expected = ["pre_launch_snapshot", "task_launch_retry", "pre_launch_snapshot",
                "task_launched", "post_launch_snapshot", "task_done"]
    if [e["type"] for e in events] != expected:
        raise ValueError("need exactly one known failed probe followed by one completed launch")
    times = [e["ts"] for e in events]
    if times[:2] != [first, retry] or times != sorted(times):
        raise ValueError("different first attempt or event order")

    for i, stage in ((0, "pre_launch"), (2, "pre_launch"), (4, "post_launch_estimated")):
        p = events[i]["payload"]
        if (p["stage"], p["target_node"], p["task"]["id"], p["task"]["node"]) != (stage, node, task, node):
            raise ValueError("different placement")
    err = (f"cwd probe failed on {node}: {intent['cwd']}; attempt 1: rc=124 err=timeout after 10s; "
           "attempt 2: rc=124 err=timeout after 20s")
    failure = events[1]["payload"]
    if (failure["task_id"], failure["attempt"], failure["error"]) != (task, 1, err):
        raise ValueError("not the original pre-worker probe failure")

    if (row["node"] != node or row["status"] != "done" or type(row["exit_code"]) is not int
            or row["exit_code"] != 0 or not row["exit_status_token"]
            or not row["exit_status_path"].startswith(f"/tmp/scheduleurm_exit_{task}_")
            or row["log_path"] != f"/tmp/sched_{task}.log"
            or not retry < row["started_at"] <= row["finished_at"] <= times[-1]):
        raise ValueError("no stable successful scheduler exit")
    for i, status in ((3, "running"), (5, "done")):
        p = events[i]["payload"]
        if (p["status"] != status or any(p[k] != row[k] for k in (
                "id", "node", "submitted_at", "started_at", "log_path", "cmd", "cwd", "signature"))
                or (i == 5 and p["finished_at"] != row["finished_at"])):
            raise ValueError("launch and finish do not identify the same worker")
    return dict(task_id=task, node=node, state="SINGLE_LAUNCH_AFTER_IDENTIFIED_CWD_FAILURE_ONLY",
                events=expected, epochs=times, submitted_at=submitted,
                started_at=row["started_at"], finished_at=row["finished_at"],
                worker_exit_observed=False, scientific_acceptance=False)


def original(row, watcher):
    """Caller supplies the original fresh task row and Scheduleurm watcher path."""
    task = row["id"]
    proof = json.loads((LOGS / FIRST[task][-1]).read_text(encoding="utf-8"))
    if (proof["task"] != task or proof["main"] != "ATTEMPT_1_PRE_LAUNCH_CWD_PROBE_TIMED_OUT"
            or proof["original_worker_launched_on_attempt_1"] is not False or not proof["independent"]["finding"]):
        raise ValueError("first attempt not resolved")
    receipt, intent = (json.loads((ROOT / proof[k]).read_text(encoding="utf-8")) for k in ("receipt", "intent"))
    if ((task == "t46141" and intent["watch_start"] != OFFSET)
            or (task == "t46143" and intent["watch_start"] != L2_OFFSET)):
        raise ValueError("original log offset changed")
    with watcher.open("rb") as stream:
        return reconcile(row, receipt, intent, list(task_events(stream, task)))
