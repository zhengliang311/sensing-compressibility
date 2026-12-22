"""Offline comparison only. A matching candidate is neither a receipt nor an acceptance."""
import json

from scripts.revision import observe_stage2_epa_t46184_launch_once_20261214_r1 as prior


edge = prior.wave.edge
IDENTITY = dict(task_id=prior.TASK, node=prior.NODE, case=prior.CASE, shard=prior.SHARD,
                map_task_id="t46136", output=prior.OUTPUT)
SUMMARY = dict(bytes=1696, mtime=1797206105.777389)
FIRST = (1797205567.7365181, 1797205665.5118623)
SECOND = (1797205881.7942376, 1797205882.112875)


def _attempts(meta):
    """Match the two observed node exits by role, not filename order or queue clock."""
    local = meta["local"]
    if (any(meta[k] != v or local[k] != v for k, v in IDENTITY.items())
            or meta["state"] != "HOLD_FAILED_LAUNCH_METADATA_ONLY"
            or meta["directory"] is not True or meta["unbound_attempts"] != 0
            or any(meta[k] is not False for k in ("writer_resolved", "first_copy_authorized",
                    "retry_authorized", "scientific_acceptance", "data_read", "remote_writes"))
            or (local["status"], local["exit_code"], local["timeout_attempt"]) != ("failed", 1, 1)
            or (local["event_epoch"], local["ack_epoch"], local["watch_start"]) !=
               (prior.RETRY, prior.ACK, prior.OFFSET)
            or (local["queue_started"], local["queue_finished"]) != (prior.STARTED, prior.FINISHED)
            or local["first_delivery_unknown"] is not True or len(meta["attempts"]) != 2):
        raise ValueError("wrong original failed history")
    by_timeout = {a["timeout_attempt_1"]: a for a in meta["attempts"]}
    for timeout, times, code in ((True, FIRST, 0), (False, SECOND, 1)):
        row = by_timeout.get(timeout)
        if (not row or row["queue_binding"] is not (not timeout)
                or not row["launch"] or row["launch"]["process"] != "PID_ABSENT"
                or row["launch"]["started"] != times[0]
                or row["exit"] != dict(code=code, epoch=times[1], marker_matches=True)):
            raise ValueError("different node launch or exit")
    # The node-local log belongs to the later crash; it is not a success line.
    if (meta["log"]["bytes"] != 640 or not SECOND[0] <= meta["log"]["mtime"] <= SECOND[1]
            or not FIRST[1] < SECOND[0] < SECOND[1] <= meta["observed_epoch"]):
        raise ValueError("inconsistent node chronology")


def candidate(meta, req, path, before, body, after):
    """Use the original request and independently supplied raw bytes and file stats.

    The original edge checker consults only the local pilot summary for source tasks.
    No acquisition, publication, scheduler call or change of authority occurs here.
    """
    _attempts(meta)
    # Compare shared-volume times only with that same file's observed metadata.
    if (path != prior.OUTPUT + "/complete.json" or not before == meta["summary"] == after == SUMMARY
            or not isinstance(body, bytes) or len(body) != SUMMARY["bytes"]):
        raise ValueError("not the unchanged observed summary")
    wanted = edge.w.expected(prior.CASE, req, prior.TASK, prior.NODE)
    if (wanted["output"] != prior.OUTPUT or wanted["shard"] != prior.SHARD
            or (wanted["map_task_id"], wanted["pilot_task_id"], wanted["verification_task_id"])
            != ("t46136", "t46055", "t46133")):
        raise ValueError("not the original map and score range")
    report = json.loads(body)
    edge.check_summary(report, wanted)
    seconds = FIRST[1] - FIRST[0]
    if not 0 < report["elapsed_seconds"] <= seconds:
        raise ValueError("worker duration outside first node launch")
    return dict(IDENTITY, state="HOLD_FIRST_WRITER_CANDIDATE_ONLY",
                first_node_exit=0, first_node_seconds=seconds, acknowledged_node_exit=1,
                queue_status="failed", queue_exit=1, elapsed_seconds=report["elapsed_seconds"],
                first_copy_authorized=False, retry_authorized=False, scientific_acceptance=False)
