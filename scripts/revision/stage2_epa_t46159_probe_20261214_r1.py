"""Local history check only, after the wave caller binds the receipt and intent."""
import re
from ipaddress import IPv4Address

TASK, NODE = "t46159", "node003"
CASE, SHARD = "L1__full_training", "k0053_0048_0168"
OFFSET, SUBMITTED = 946086880, 1797200526.8075671
STARTED, FINISHED = 1797201789.1564238, 1797201856.767157
HISTORY = [
    ("pre_launch_snapshot", 1797201455.0254753),
    ("task_launch_retry", 1797201455.1217144),
    ("pre_launch_snapshot", 1797201789.8658862),
    ("task_launched", 1797201789.8721273),
    ("post_launch_snapshot", 1797201789.879164),
    ("task_done", 1797201951.7707753),
]


def validate(row, item, offset, events, decision):
    """Consume the original watcher suffix once; do not accept a success-only suffix."""
    signature = f"sensing-compressibility/stage2_epa_placement_fault_shard_worker_20261213_r1/{CASE}/{SHARD}"
    if (offset != OFFSET or (item["case"], item["shard"], item["node"], item["map_task_id"],
                            item["budget"], item["start"], item["stop"], item["signature"])
            != (CASE, SHARD, NODE, "t46136", 53, 48, 168, signature)
            or (row["id"], row["node"], row["submitted_at"], row["started_at"], row["finished_at"])
            != (TASK, NODE, SUBMITTED, STARTED, FINISHED)
            or row["allowed_nodes"] != [NODE] or not row["no_auto_requeue"]
            or any(row[k] != item[k] for k in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb",
                                                "allowed_nodes", "no_auto_requeue"))
            or row["status"] != "done" or type(row["exit_code"]) is not int or row["exit_code"] != 0
            or row.get("launch_ack_uncertain") or row.get("launch_fail_count")
            or row.get("terminal_transition_deferred") or not row["exit_status_token"]
            or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_t46159_")
            or row["log_path"] != "/tmp/sched_t46159.log"):
        raise ValueError("different score range, submission or terminal identity")

    proof, queue = decision["probe"], decision["queue"]
    if ((decision["task"], decision["node"], decision["shard"]) != (TASK, NODE, SHARD)
            or decision["main"] != "ATTEMPT_1_PRE_LAUNCH_CWD_PROBE_ONLY"
            or decision["independent"]["decision"] != "PASS_PREWORKER_ONLY_THEN_SINGLE_LAUNCH"
            or decision["actual_first_worker_started"] is not False
            or (proof["task"], proof["node"], proof["time"], proof["start"], proof["attempt"])
            != (TASK, NODE, SUBMITTED, OFFSET, 1)
            or not proof["matching"] or proof["ack"] or proof["marker"]
            or (queue["id"], queue["node"], queue["target"], queue["state"], queue["exit"],
                queue["from"], queue["till"]) != (TASK, NODE, NODE, "done", 0, STARTED, FINISHED)
            or not queue["original"] or queue["deferred"] or queue["launch_failures"]
            or [(e["kind"], e["time"]) for e in decision["events"]] != HISTORY
            or any(e["id"] != TASK or e["unknown"] for e in decision["events"])):
        raise ValueError("different reviewed pre-launch disposition")

    own = []
    for event in events:
        p = event["payload"]
        nested = p.get("task")
        if (TASK in (p.get("id"), p.get("task_id"))
                or isinstance(nested, dict) and nested.get("id") == TASK):
            own.append(event)
    if [(e["type"], e["ts"]) for e in own] != HISTORY:
        raise ValueError("expected all six original events and no other attempt")
    payloads = [e["payload"] for e in own]
    for index, stage in ((0, "pre_launch"), (2, "pre_launch"), (4, "post_launch_estimated")):
        p = payloads[index]
        if (p["stage"], p["target_node"], p["task"]["node"], p["task"]["id"]) != (stage, NODE, NODE, TASK):
            raise ValueError("different launch snapshot")
    failed = payloads[1]
    prefix = (f"cwd probe failed on {NODE}: {item['cwd']}; attempt 1: rc=124 err=timeout after 10s; "
              "attempt 2: rc=255 err=Connection closed by ")
    closed = re.fullmatch(re.escape(prefix) + r"([0-9.]+) port [0-9]+", failed["error"])
    if (failed["task_id"], failed["attempt"]) != (TASK, 1) or not closed:
        raise ValueError("not the original directory probe")
    try:
        IPv4Address(closed[1])
    except ValueError:
        raise ValueError("different directory probe diagnostic") from None
    for index, status in ((3, "running"), (5, "done")):
        p = payloads[index]
        if (p["status"] != status or p.get("launch_ack_uncertain") or p.get("terminal_transition_deferred")
                or any(p[k] != row[k] for k in ("id", "node", "submitted_at", "started_at", "cmd",
                                                 "cwd", "signature", "log_path", "cpu_cores", "ram_mb"))
                or (index == 5 and p["finished_at"] != FINISHED)):
            raise ValueError("launch or completion does not match the original task")
    return dict(task_id=TASK, node=NODE, case=CASE, shard=SHARD,
                state="SINGLE_LAUNCH_AFTER_IDENTIFIED_CWD_FAILURE_ONLY",
                events=[k for k, _ in HISTORY], epochs=[ts for _, ts in HISTORY],
                submitted_at=SUBMITTED, started_at=STARTED, finished_at=FINISHED,
                worker_exit_observed=False, scientific_acceptance=False)
