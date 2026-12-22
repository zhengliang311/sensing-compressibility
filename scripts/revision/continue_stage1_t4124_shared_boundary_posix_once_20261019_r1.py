"""Observed-path correction for the original, still-unattempted scalar comparison."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_t4124_shared_boundary_once_20261018 as original

LOCAL, STATE = original.LOCAL, original.STATE
BASE = LOCAL / "logs/stage1_t4124_shared_boundary_corrected_dispatch_20261019_r1"
RECONCILIATION = LOCAL / "logs/stage1_t4124_shared_boundary_path_reconcile_20261019_r1"
SNAPSHOT, OUTPUT = original.worker.SNAPSHOT.as_posix(), original.worker.OUTPUT.as_posix()


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def observed_reconciliation():
    capture = json.loads(Path(str(RECONCILIATION) + ".result.json").read_text(encoding="utf-8"))
    disposition = json.loads(Path(str(RECONCILIATION) + ".disposition.json").read_text(encoding="utf-8"))
    if capture.get("returncode") != 0 or capture.get("stderr") != "":
        raise RuntimeError("the new exact-path reconciliation did not complete")
    facts = json.loads(capture["stdout"])
    if ((facts.get("state"), facts.get("host"), facts.get("uid"), facts.get("gid"), facts.get("capture_complete")) != (
            "EXACT_A_PREPARATION_PATH_METADATA_ONLY", "zndx", 1004, 1008, True)
            or disposition.get("state") != "NEW_EXACT_A_PATH_RECONCILIATION_OBSERVED_ONLY"
            or disposition.get("observed_paths") != facts.get("paths")
            or facts.get("filesystem_modified") is not False or facts.get("scientific_execution") is not False):
        raise RuntimeError("new retained reconciliation identity or scope differs")
    for key, path in (("intended_absolute_snapshot", SNAPSHOT), ("intended_absolute_output", OUTPUT)):
        item = facts["paths"][key]
        if item.get("requested") != path or item.get("is_absolute") is not True or item["metadata"].get("exists") is not False:
            raise RuntimeError("the observed intended target was occupied or differs; no corrected installation")
    literal = facts["paths"]["sent_literal_snapshot"]
    if (literal.get("requested") != SNAPSHOT.replace("/", "\\")
            or literal.get("is_absolute") is not False or literal["metadata"].get("kind") != "directory"
            or facts["paths"]["sent_literal_output"]["metadata"].get("exists") is not False):
        raise RuntimeError("retained literal-path observation differs")
    members = literal.get("exact_known_member_metadata", [])
    expected = [(original.NAME, 8103), ("binding.json", 2073)]
    if ([(member.get("name"), member.get("metadata", {}).get("bytes")) for member in members] != expected
            or any((member["metadata"].get("exists"), member["metadata"].get("uid"), member["metadata"].get("gid"))
                   != (True, 1004, 1008) for member in members)):
        raise RuntimeError("original wrong-directory member metadata differs")
    return facts


def is_comparison_attempt(task):
    return task.get("signature") == original.SIGNATURE or original.NAME in task.get("cmd", "")


def comparison_unattempted():
    for base in (original.BASE, BASE):
        for label in ("submission_intent", "submission_result", "receipt"):
            if Path(str(base) + "." + label + ".json").exists():
                raise RuntimeError("comparison actual identity already consumed; no replay or changed submitter")
    queue = json.loads((STATE / "queue.json").read_text(encoding="utf-8"))
    if any(is_comparison_attempt(task) for task in queue["tasks"]):
        raise RuntimeError("comparison queue attempt exists; preserve original output and reconcile")
    with (STATE / "queue_archive.jsonl").open(encoding="utf-8") as archive:
        for line in archive:
            if original.SIGNATURE not in line and original.NAME not in line:
                continue
            if is_comparison_attempt(json.loads(line)):
                raise RuntimeError("comparison archived attempt exists; no new execution")


def original_members():
    acceptance = json.loads((LOCAL / "logs/stage1_t8405_lower_scientific_child_acceptance_20261018_r1.json").read_text())
    independent = json.loads((LOCAL / "logs/stage1_t8405_lower_child_independent_qualification_20261018_r1.json").read_text())
    if (acceptance.get("state"), acceptance.get("task_id"), acceptance.get("interval"), independent.get("state")) != (
            "SCIENTIFICALLY_ACCEPTED_CHILD_ONLY", "t8405", [.95625, .959375], "PASS_SCIENTIFICALLY_ACCEPTED_CHILD_ONLY"):
        raise RuntimeError("original accepted lower dependency differs")
    body = (LOCAL / "scripts/revision" / original.NAME).read_bytes()
    binding = json.dumps(dict(lower_acceptance=acceptance, source_reference_task="t7322",
        reference_is_failed_diagnostic_only=True), sort_keys=True).encode()
    members = [(original.NAME, body), ("binding.json", binding)]
    if [(name, len(data)) for name, data in members] != [(original.NAME, 8103), ("binding.json", 2073)]:
        raise RuntimeError("original frozen comparison members changed; hold for review")
    return members


def installation_arguments(members):
    wire = json.dumps([(name, base64.b64encode(data).decode("ascii")) for name, data in members])
    return SNAPSHOT, OUTPUT, wire


def visibility_arguments(node, members):
    sizes = [((original.worker.SNAPSHOT / name).as_posix(), len(data)) for name, data in members]
    inputs = [prefix.with_suffix(ext).as_posix() for prefix in (original.worker.LOWER, original.worker.REFERENCE)
              for ext in (".json", ".npz")]
    inputs.append((original.worker.BISECT / "stage1_t4124_bisect_midpoint_20261018.py").as_posix())
    return node, json.dumps(sizes), json.dumps(inputs), OUTPUT


def request(session, label, source, *arguments, node=None):
    command = original.access.transport.python_command(source, *arguments, environment=original.ENV)
    reply = session.node(node, command, timeout=45) if node else session.login(command, timeout=45)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("corrected selected request incomplete; stop every later request or CLI without replay")
    return json.loads(reply.stdout)


def prepare():
    facts = observed_reconciliation()
    comparison_unattempted()
    members = original_members()
    save("preparation_intent", dict(state="CORRECTED_PATH_PREPARATION_CONSUMED_BEFORE_SESSION",
        reconciliation=str(RECONCILIATION) + ".result.json", original_consumed_preparation=str(original.BASE),
        snapshot=SNAPSHOT, output=OUTPUT, signature=original.SIGNATURE,
        observed_login_cwd=facts["login_cwd"], historical_login_cwd_was_not_recorded=True,
        wrong_literal_installation_preserved=True, worker_or_science_changed=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with original.access.KeyObservationSession(keys) as session:
        installed = request(session, "installation", original.INSTALL, *installation_arguments(members))
        expected = [dict(name=name, bytes=len(data)) for name, data in members]
        if installed != dict(state="NEW_SCALAR_COMPARISON_MEMBERS_INSTALLED_ONLY", installed=expected):
            raise RuntimeError("corrected original two-member installation differs")
        for node in original.NODES:
            captured = request(session, node, original.VISIBLE, *visibility_arguments(node, members), node=node)
            if ((captured.get("state"), captured.get("node"), captured.get("uid"), captured.get("gid"),
                    captured.get("source_and_inputs_visible"), captured.get("output_unoccupied"),
                    captured.get("scalar_payloads_read"), captured.get("scientific_execution")) != (
                    "NEW_SCALAR_COMPARISON_VISIBILITY_ONLY", node, 1004, 1008, True, True, False, False)):
                raise RuntimeError("corrected current visibility capture differs; stop later requests")
            if captured["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no currently ready scalar-comparison node; no queue write")
    prepared = dict(state="CORRECTED_SCALAR_COMPARISON_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT,
        output=OUTPUT, signature=original.SIGNATURE, task=original.prepared_task(ready), capacity_reserved=False,
        result_sync=False, wrong_literal_installation_preserved=True, upper_submitted=False)
    save("prepared", prepared)
    return prepared


def read_prepared():
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    task = prepared["task"]
    pool = task["allowed_nodes"]
    if (prepared.get("state") != "CORRECTED_SCALAR_COMPARISON_PREPARED_NOT_SUBMITTED"
            or (prepared.get("snapshot"), prepared.get("output"), prepared.get("signature")) != (
                SNAPSHOT, OUTPUT, original.SIGNATURE)
            or not pool or pool != [node for node in original.NODES if node in pool]
            or task != original.prepared_task(pool) or prepared.get("capacity_reserved") is not False
            or prepared.get("result_sync") is not False):
        raise RuntimeError("sole queue write must use the actually corrected preparation and unchanged task")
    return prepared


def submit():
    task = read_prepared()["task"]
    comparison_unattempted()
    save("submission_intent", dict(task, state="SAME_COMPARISON_SOLE_CLI_CONSUMED_BEFORE_CALL"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"),
                       SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in original.access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(task["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True, stdout=None if exc.stdout is None else
            original.access.transport.channel_text(exc.stdout, "comparison CLI stdout"),
            stderr=None if exc.stderr is None else original.access.transport.channel_text(exc.stderr, "comparison CLI stderr")))
        raise RuntimeError("sole comparison submit uncertain; no later action or replay") from exc
    save("submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError("sole comparison submit unconfirmed; no retry or changed submitter")
    receipt = dict(state="CORRECTED_PATH_SAME_SCALAR_COMPARISON_SUBMITTED_ONLY", task_id=ids[0],
        signature=original.SIGNATURE, output=OUTPUT, scientific_acceptance=False, upper_submitted=False,
        result_sync=False, wrong_literal_installation_preserved=True)
    save("receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--prepare-remote", action="store_true")
    phase.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    if not args.prepare_remote and not args.submit_prepared:
        print(json.dumps(dict(state="LOCAL_OBSERVED_PATH_CORRECTION_ONLY", snapshot=SNAPSHOT, output=OUTPUT,
            signature=original.SIGNATURE, remote_requests=0, scientific_execution=False), sort_keys=True))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = submit() if args.submit_prepared else prepare()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NO_FURTHER_REMOTE_OR_CLI_ACTION_NO_REPLAY", error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False, upper_submitted=False)
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("submission_disposition" if args.submit_prepared else "preparation_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
