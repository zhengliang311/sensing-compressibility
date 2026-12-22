"""Local linked submission after the proven pre-queue lock-permission refusal."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq10_12_modal_location_once_20261026_r1 as prior

BASE = prior.LOCAL / "logs/stage1_v10k_modal_location_linked_dispatch_20261026_r2"
PROOF = prior.LOCAL / "logs/stage1_v10k_modal_location_submit_permission_independent_qualification_20261026_r1.json"
FIXED = (10, 12)


def save_to(base, label, value):
    with Path(str(base) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def slot(sequence):
    return BASE if sequence == 10 else prior.BASE


def prove_prequeue(result):
    trace = result.get("stderr", "")
    required = ("PermissionError:", "scheduler_submit", "command.py\", line 92", "with deps.state_lock():",
        "scheduler_state", "locks.py\", line 72", "path.touch()", ".lock")
    if result.get("returncode") != 1 or result.get("stdout") != "" or any(text not in trace for text in required):
        raise RuntimeError("specific proven pre-task lock refusal required; unknown outcomes cannot continue")
    return True


def selected_tasks():
    binding = prior.definition()
    prepared = json.loads(Path(str(prior.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (prepared.get("state") != "TWO_MODAL_LOCATION_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or prepared.get("binding") != binding
            or prepared.get("held_sequences") != [] or [row.get("sequence") for row in prepared.get("tasks", [])] != list(FIXED)):
        raise RuntimeError("same actual two-member installed/prepared diagnostic route required")
    tasks = prepared["tasks"]
    for item in tasks:
        nodes = item.get("allowed_nodes", [])
        if not nodes or len(set(nodes)) != len(nodes) or any(node not in prior.NODES for node in nodes) or item != prior.task(item["sequence"], nodes):
            raise RuntimeError("exact original prepared command/resource/signature required")
    original_intent = json.loads(Path(str(prior.BASE) + ".seq10_intent.json").read_text(encoding="utf-8"))
    if original_intent.get("state") != "CONSUMED_BEFORE_SOLE_CLI" or any(original_intent.get(key) != value for key, value in tasks[0].items()):
        raise RuntimeError("original consumed seq10 intent differs")
    original_result = json.loads(Path(str(prior.BASE) + ".seq10_result.json").read_text(encoding="utf-8")); prove_prequeue(original_result)
    proof = json.loads(PROOF.read_text(encoding="utf-8"))
    if proof.get("state") != "CONFIRMED_LOCAL_LOCK_PERMISSION_FAILURE_BEFORE_TASK_CREATION_OR_QUEUE_WRITE":
        raise RuntimeError("actual local trace/source independent qualification required")
    for label in ("seq10_receipt", "seq12_intent", "seq12_result", "seq12_receipt", "receipts"):
        if Path(str(prior.BASE) + "." + label + ".json").exists():
            raise RuntimeError("original outcome/seq12 opportunity no longer unattempted")
    if any(Path(str(BASE) + "." + label + ".json").exists() for label in ("intent", "seq10_intent", "seq10_result", "seq10_receipt", "receipts")):
        raise RuntimeError("linked opportunity already consumed; no replay")
    return tasks


def matches(row, tasks):
    return any(row.get("signature") == item["signature"] or row.get("cmd") == item["command"] for item in tasks)


def fresh_absence(tasks):
    if any(matches(row, tasks) for row in prior.records.queue_tasks()):
        raise RuntimeError("same actual diagnostic identity in current queue; hold without CLI")
    with (prior.records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (prior.PREFIX in line or prior.NAME in line) and matches(json.loads(line), tasks):
                raise RuntimeError("same actual diagnostic identity in archive; hold without CLI")
    return dict(current_same_signature_or_command_matches=0, archive_same_signature_or_command_matches=0,
        original_state=str(prior.records.STATE), state_substituted=False)


def submit():
    tasks = selected_tasks(); reconciliation = fresh_absence(tasks)
    save_to(BASE, "intent", dict(state="LINKED_LOCAL_OPPORTUNITY_CONSUMED_BEFORE_ANY_CLI", tasks=tasks, proof=str(PROOF.relative_to(prior.LOCAL)),
        original_seq10_intent_preserved=True, original_seq10_result_preserved=True, seq12_original_identity_unattempted=True,
        reconciliation=reconciliation, host_state_write_permission_required=True, source_install_or_remote_request=False))
    receipts = []
    for item in tasks:
        sequence = item["sequence"]; label = "seq" + str(sequence); base = slot(sequence)
        # A fresh same-family check precedes each sole CLI. Earlier linked success is excluded only from its own next opportunity.
        fresh_absence([item])
        save_to(base, label + "_intent", dict(item, state="LINKED_SEQ10_CONSUMED_BEFORE_SOLE_CLI" if sequence == 10 else "CONSUMED_BEFORE_SOLE_CLI",
            original_consumed_seq10_intent=str(Path(str(prior.BASE) + ".seq10_intent.json").relative_to(prior.LOCAL))))
        environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(prior.records.STATE), SCHEDULEURM_NODES_FILE=str(prior.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
        for name in prior.access.PASSWORD_ENVIRONMENTS:
            environment.pop(name, None)
        paths = [Path(str(base) + "." + label + "_" + name + ".txt") for name in ("stdout", "stderr")]
        uncertain, code = False, None
        try:
            with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
                child = subprocess.Popen(item["argv"], cwd=prior.LOCAL, env=environment, stdout=out, stderr=err,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                try:
                    code = child.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    uncertain = True; child.kill()
                    try: code = child.wait(timeout=5)
                    except subprocess.TimeoutExpired: pass
            bodies = []
            for path in paths:
                with path.open("rb") as stream: bodies.append(stream.read(65537))
            result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode(), uncertain=uncertain)
        except Exception as exc:
            save_to(base, label + "_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
            raise RuntimeError("linked CLI launch/capture uncertain; no later action or replay") from exc
        save_to(base, label + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("linked sole CLI outcome unconfirmed; no later action or replay")
        actual = prior.records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (item["signature"], item["command"], prior.ROOT, 1, 1024, item["allowed_nodes"], 0):
            raise RuntimeError("linked actual task identity/resource differs")
        receipt = dict(item, task_id=ids[0], state="NEW_MODAL_LOCATION_DIAGNOSTIC_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False,
            linked_local_controller=Path(__file__).name, consumed_original_seq10_preserved=True)
        save_to(base, label + "_receipt", receipt); receipts.append(receipt)
    save_to(BASE, "receipts", receipts)
    return dict(state="LINKED_TWO_DIAGNOSTICS_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", receipts=receipts,
        original_seq10_identity_replayed=False, original_scientific_signatures_commands_and_state_preserved=True,
        source_install_remote_request_or_global_scheduler_mutation=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--submit-linked-once", action="store_true")
    if not parser.parse_args(argv).submit_linked_once:
        print(json.dumps(dict(state="LINKED_LOCAL_CONTINUATION_PREPARED_ONLY", remote_requests=0, scheduler_cli_calls=0))); return 0
    code = 2
    try:
        if Path.cwd().resolve() != prior.LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_LINKED_LOCAL_SUBMIT_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in prior.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save_to(BASE, "disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
