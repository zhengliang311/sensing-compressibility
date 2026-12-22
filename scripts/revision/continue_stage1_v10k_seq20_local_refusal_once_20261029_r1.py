"""One seq20 continuation after the proven pre-creation local .lock refusal.

The root operator invokes --execute with approved write access to the original
Scheduleurm state. This entry neither changes permissions nor changes state paths.
Fresh admission and the sole same-namespace CLI submission share that one call.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_v10k_seq18_lower2_complete_account_once_20261028_r3 as complete

original = complete.original
NAME = "stage1_v10k_seq20_local_refusal_continuation_20261029_r1"
BASE = original.LOCAL / ("logs/" + NAME)
RUN = "seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z"
MEMBERS = [dict(name=original.WORKER, bytes=26148), dict(name="configs/target.json", bytes=5667)]
PROOF = "logs/stage1_v10k_seq20_local_submit_refusal_independent_qualification_20261029_r1.json"
RESOURCE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,worker,run_id=sys.argv[2:6]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq20 linked resource host/account differs')
spec=importlib.util.spec_from_file_location('installed_seq20_linked_admission',root/snapshot/worker)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
with (root/snapshot/'configs/target.json').open('rb') as stream:body=stream.read(65537)
if not 0<len(body)<=65536:raise RuntimeError('original installed seq20 manifest not small')
manifest=json.loads(body)
if manifest.get('target_key')!='seq20_right' or w.validate_work_order(manifest)!=run_id:raise RuntimeError('same installed seq20 work order/run differs')
report=dict(state='LINKED_SEQ20_MEASURED_ADMISSION_HELD',node=node,uid=1004,gid=1008,run_id=run_id,
 scientific_execution=False,installed_members_reinstalled_or_rehashed=False)
try:report.update(state='LINKED_SEQ20_MEASURED_ADMISSION_READY',facts=w.prepare_cpu_selection(root,node,manifest))
except w.v3.DirectRunError as exc:report['reason']=str(exc)
print(json.dumps(report,sort_keys=True))
'''


def path(label):
    return Path(str(BASE) + "." + label + ".json")


def save(label, value):
    with path(label).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def validate_refusal(result, proof):
    trace = result.get("stderr", "")
    required = ("line 92, in cmd_submit", "with deps.state_lock():", "line 72, in _ensure_lock_file", "path.touch()")
    last = trace.splitlines()[-1] if trace else ""
    lock = str(original.records.STATE / ".lock")
    if (result.get("returncode") != 1 or result.get("uncertain") is not False or result.get("stdout") != ""
            or any(needle not in trace for needle in required)
            or not last.startswith("PermissionError: [Errno 13] Permission denied:")
            or lock not in last.replace("\\\\", "\\")
            or proof.get("state") != "PASS_CLASSIFICATION_LOCAL_STATE_LOCK_PERMISSION_REFUSAL_BEFORE_TASK_CREATION_ONLY"
            or proof.get("independent") != "PASS" or proof.get("target_key") != "seq20_right"
            or proof.get("run_id") != RUN or proof.get("new_task_created_by_failed_invocation") is not False
            or proof.get("canonical_queue_evidence", {}).get("state_root") != original.records.STATE.as_posix()):
        raise RuntimeError("only the independently confirmed original pre-creation .lock PermissionError may continue")


def require_no_task(c):
    if Path(str(c["base"]) + ".receipt.json").exists():
        raise RuntimeError("original canonical receipt exists; this continuation cannot execute")
    def matches(row):
        return row.get("signature") == c["signature"] or c["coordinate"] in (row.get("cmd") or "")
    if any(matches(row) for row in original.records.queue_tasks()):
        raise RuntimeError("original seq20 current queue identity exists")
    with (original.records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (c["coordinate"] in line or c["signature"] in line) and matches(json.loads(line)):
                raise RuntimeError("original seq20 archived queue identity exists")


def bound_original():
    c = original.context("seq20_right")
    config = original.validate_local_target(c)
    original.require_release_order(c)
    manifest = original.load(c, "manifest")
    intent = original.load(c, "preparation_intent")
    installation = original.load(c, "installation")
    prepared = original.load(c, "prepared")
    refused = original.load(c, "submission_intent")
    disposition = original.load(c, "submit_disposition")
    proof = json.loads((original.LOCAL / PROOF).read_text(encoding="utf-8"))
    validate_refusal(original.load(c, "submission_result"), proof)
    if (manifest != dict(config, run_id=RUN) or intent.get("target_key") != "seq20_right"
            or intent.get("run_id") != RUN or intent.get("members") != MEMBERS
            or installation.get("returncode") != 0 or installation.get("stderr") != ""
            or json.loads(installation["stdout"]) != dict(state="NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY",
                members=MEMBERS, first_copy_bytes_compared=True, scientific_execution=False)
            or prepared.get("state") != "NEW_TARGET_PREPARED_NOT_SUBMITTED" or prepared.get("run_id") != RUN
            or prepared.get("target_key") != c["key"] or prepared.get("source_members") != MEMBERS
            or prepared.get("command") != original.phase_command(c, RUN)
            or refused.get("state") != "SOLE_ORIGINAL_TARGET_CONSUMED_FROM_COMPLETE_ACCOUNT_FRESH_ADMISSION"
            or refused.get("prepared") != prepared or refused.get("argv", [])[:2] != [original.records.CLI, "submit"]
            or disposition.get("state") != "HOLD_NEW_RIGHT_FAILED_OR_UNCERTAIN_NO_LATER_REMOTE_OR_CLI"
            or disposition.get("target_key") != c["key"]):
        raise RuntimeError("same original seq20 installed run, members or consumed refusal lineage differs")
    require_no_task(c)
    return c


def held(reason):
    return dict(state="SEQ20_LINKED_EXPECTED_ADMISSION_HOLD_NO_ACTUAL_SUBMISSION", target_key="seq20_right",
        run_id=RUN, reason=reason, selected_requests_complete=True, transport_failure_or_uncertainty=False,
        original_refusal_preserved=True, source_reinstalled=False, scientific_execution=False,
        entry_finished_without_following_remote_or_cli=True)


def fresh_prepare(c):
    save("preparation_intent", dict(state="SEQ20_LINKED_FRESH_ADMISSION_CONSUMED_BEFORE_SESSION", run_id=RUN,
        original_manifest=str(c["base"].relative_to(original.LOCAL)).replace("\\", "/") + ".manifest.json",
        installed_members=MEMBERS, new_installation=False, new_run_or_coordinate=False))
    request_context = dict(c, base=BASE)
    request = complete.request
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with original.access.KeyObservationSession(keys) as session:
        pre = request(request_context, session, "target_before", original.TARGET_SOURCE,
            original.ROOT, c["target"]["prefix"], c["snapshot"], "1")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("same seq20 current-and-earlier coordinate family occupied/incomplete")
        for node in original.NODES:
            facts = request(request_context, session, "account_" + node, complete.ACCOUNT_SOURCE, node, "-1", node=node)
            original.access.passive_account_bound_summary(facts); accounts[node] = facts
        current = original.admission.current_records(); save("scheduler_after_account", current)
        reservations = original.reservation_snapshot(); save("long_spectrum_reservations_after_account", reservations)
        blocked = original.reserved_nodes(reservations)
        for node in original.NODES:
            decision = original.admission.classify_node(node, [row for row in current if row["node"] == node], accounts[node])
            if node in blocked or len(reservations) >= 6:
                decision.update(eligible=False, reason="NODE_RESERVED_BY_QUEUED_OR_ACTIVE_V10K_OR_SIX_INTERVAL_LIMIT", exit_items=[])
            if decision["eligible"] and decision["exit_items"]:
                items = [{key: row[key] for key in ("id", "exit_status_path", "exit_status_token")} for row in decision["exit_items"]]
                exits = request(request_context, session, "original_exits_" + node, original.admission.EXIT_SOURCE, node, json.dumps(items), node=node)
                if not original.admission.exits_eligible(node, items, exits):
                    decision.update(eligible=False, reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node] = decision
        after = original.admission.current_records(); save("scheduler_after_exits", after)
        for node in original.admission.changed_nodes(current, after):
            decisions[node].update(eligible=False, reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        save("node_account_decisions", dict(nodes=decisions, retained_unknown_nodes=list(original.RETAINED_UNKNOWN_NODES)))
        if not any(row["eligible"] for row in decisions.values()):
            return held("No fresh eligible complete-account/reservation candidate")
        if any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in accounts.values()):
            return held("Complete account evidence expired before linked resource admission")
        for node in original.NODES:
            if not decisions[node]["eligible"]:
                continue
            facts = request(request_context, session, "fresh_resources_" + node, RESOURCE_SOURCE,
                original.ROOT, node, c["snapshot"], original.WORKER, RUN, node=node)
            if ((facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("run_id")) != (node, 1004, 1008, RUN)
                    or facts.get("scientific_execution") is not False or facts.get("installed_members_reinstalled_or_rehashed") is not False):
                raise RuntimeError("linked seq20 measured resource identity/scope differs")
            if facts.get("state") == "LINKED_SEQ20_MEASURED_ADMISSION_READY":
                ready.append(node); resources[node] = facts["facts"]
            elif facts.get("state") != "LINKED_SEQ20_MEASURED_ADMISSION_HELD":
                raise RuntimeError("linked seq20 resource disposition differs")
        post = request(request_context, session, "target_after", original.TARGET_SOURCE,
            original.ROOT, c["target"]["prefix"], c["snapshot"], "1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("same seq20 post-admission coordinate family occupied/incomplete")
        final = original.admission.current_records(); save("scheduler_at_final", final)
        reservations = original.reservation_snapshot(); save("long_spectrum_reservations_at_final", reservations)
        blocked = original.admission.changed_nodes(current, final) | original.reserved_nodes(reservations)
        legacy = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}
        ready = [node for node in ready if node not in blocked and len(reservations) < 6 and not any(
            row["user"] in original.OWN_LEGACY_USERS and row["state"] in legacy
            and original.access.legacy_contains_node(row["nodes"], node) for row in post["queue"])]
        save("final_node_decisions", dict(ready=ready, blocked_nodes=sorted(blocked),
            foreign_active_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in original.OWN_LEGACY_USERS]))
        if any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in accounts.values()):
            return held("Complete account evidence expired before linked singleton preparation")
    if not ready:
        return held("No original measured12physical/24logical/96GiB/13lock candidate")
    node = ready[0]
    prepared = dict(state="NEW_TARGET_PREPARED_NOT_SUBMITTED", target_key=c["key"], run_id=RUN,
        prefix=c["target"]["prefix"], interval=c["target"]["interval"], signature=c["signature"], command=original.phase_command(c, RUN),
        allowed_nodes=[node], source_members=MEMBERS, complete_account_nodes=list(original.NODES), candidate_node_accounts=decisions,
        resource_facts={node: resources[node]}, account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True,
        expected_count=None, startup_order=original.STARTUP_ORDER, prepared_at_epoch=time.time(), scientific_acceptance=False,
        complete_account_source_scope=complete.ACCOUNT_SCOPE, linked_from_original_installed_manifest=True,
        original_prepare_replayed=False, original_local_refusal_preserved=True)
    save("prepared", prepared)
    return prepared


def submit(c, prepared):
    # This is not original.require_unattempted: its consumed refusal intent is retained.
    bound_original()
    if path("submission_intent").exists():
        raise RuntimeError("this one narrow continuation actual identity is already consumed")
    argv = original.submission_argv(c, prepared)
    save("submission_intent", dict(state="SEQ20_SAME_NAMESPACE_CONTINUATION_CONSUMED_BEFORE_ORIGINAL_CLI", argv=argv,
        prepared=prepared, original_refusal=PROOF, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(original.records.STATE),
        SCHEDULEURM_NODES_FILE=str(original.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in original.access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    paths = [Path(str(BASE) + ".submission_" + label + ".txt") for label in ("stdout", "stderr")]
    uncertain, code = False, None
    try:
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(argv, cwd=original.LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True; process.kill()
                try:
                    code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        bodies = []
        for entry in paths:
            with entry.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode(), uncertain=uncertain)
    except Exception as exc:
        save("submission_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("narrow seq20 CLI launch/capture uncertain; no replay") from exc
    save("submission_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("narrow seq20 original CLI outcome unconfirmed; preserve and stop without replay")
    actual = original.records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"),
            actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            c["signature"], prepared["command"], original.ROOT, 12, 65536, prepared["allowed_nodes"], 0):
        raise RuntimeError("original seq20 actual queue identity/resources differ")
    receipt = dict(prepared, state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=ids[0], cpu_cores=12,
        ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False)
    original.save(c, "receipt", receipt)
    save("receipt", receipt)
    return receipt


def run_once():
    c = bound_original()
    if any(path(label).exists() for label in ("run_intent", "preparation_intent", "submission_intent", "receipt", "disposition")):
        raise RuntimeError("this reviewed one-shot seq20 continuation is consumed; no replay")
    save("run_intent", dict(state="ONE_SEQ20_LOCAL_REFUSAL_CONTINUATION_CONSUMED_BEFORE_FRESH_SESSION", run_id=RUN,
        original_refusal=PROOF, original_state_root=original.records.STATE.as_posix(), same_installed_members=MEMBERS,
        no_acl_state_path_or_route_change=True))
    prepared = fresh_prepare(c)
    if prepared.get("state") != "NEW_TARGET_PREPARED_NOT_SUBMITTED":
        return prepared
    return submit(c, prepared)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="SEQ20_NARROW_CONTINUATION_PREPARED_NOT_EXECUTED", run_id=RUN)))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != original.LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = run_once(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ20_NARROW_CONTINUATION_FAILED_OR_UNCERTAIN_NO_LATER_ACTION",
            target_key="seq20_right", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
