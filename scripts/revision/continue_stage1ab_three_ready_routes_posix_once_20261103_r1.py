"""Named POSIX continuation of eight unqueued successors after a pre-CLI failure."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import time

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as prior

LOCAL, access, records, ENV = prior.LOCAL, prior.access, prior.records, prior.ENV
NAME = "stage1ab_three_ready_routes_posix_continuation_20261103_r1"
BASE = LOCAL / ("logs/" + NAME)
REVIEW = "logs/stage1ab_three_ready_routes_posix_continuation_source_independent_review_20261103_r1.json"
AUTHORITY = "logs/stage1ab_three_ready_routes_posix_continuation_human_authority_20261103_r1.json"
FAMILIES = prior.FAMILIES
CONTINUATION = "scripts/revision/continue_stage1ab_three_ready_routes_posix_once_20261103_r1.py"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def read(path):
    return json.loads((LOCAL / path).read_text(encoding="utf-8"))


def targets():
    controls = prior.module("controls")
    return [("controls", case) for case in controls.CASES] + [("guidance", "guidance"), ("seq20", "seq20")]


def require_reviews(family):
    review = read(REVIEW)
    if review.get("independent") != "PASS" or review.get("reviewed_continuation") != CONTINUATION:
        raise RuntimeError("actual independent named POSIX continuation review required")
    row = read(prior.REVIEWS[family]); stem = FAMILIES[family]
    if (row.get("independent") != "PASS" or row.get("reviewed_worker") != "scripts/revision/" + stem + ".py"
            or row.get("reviewed_config") != "configs/" + stem + ".json"):
        raise RuntimeError("fixed corrected worker/config independent review required")
    worker = prior.module(family); binding = read("configs/" + stem + ".json")
    if binding != worker.binding_definition():
        raise RuntimeError("unchanged scientific worker/config binding required")
    return worker, binding


def require_authority():
    authority = read(AUTHORITY)
    scope = authority.get("scope", {})
    if (authority.get("state") != "HUMAN_DIRECTED_NEW_NAMED_POSIX_CONTINUATION_OF_EIGHT_UNCREATED_TASKS"
            or (scope.get("fixed_scientific_tasks"), scope.get("EPA_same_K_matched_control_cases"),
                scope.get("EPA_L2_complete_training_guidance_tasks"), scope.get("seq20_new_replacement_tree_scalar_tasks")) != (8, 6, 1, 1)
            or scope.get("first_intended_POSIX_source_install_families") != ["controls", "guidance"]
            or scope.get("reuse_correct_existing_source_without_reinstallation") != "seq20"
            or scope.get("required_scheduler") != "Scheduleurm" or scope.get("max_auto_retry") != 0
            or scope.get("automatic_result_directory_sync") is not False):
        raise RuntimeError("this named eight-target human continuation authority required")


def old_path(label):
    return Path(str(prior.BASE) + "." + label + ".json")


def require_original_precli_failure():
    """No old CLI attempt may be converted into a new submission."""
    for family, case in targets():
        for kind in ("submission_result", "submission_receipt"):
            if old_path(family + "." + case + "." + kind).exists():
                raise RuntimeError("original successor CLI result/receipt exists; reconcile, never repeat")
    worker = prior.module("guidance")
    intent, result, disposition = [read(old_path("guidance.guidance." + key).relative_to(LOCAL))
        for key in ("submission_intent", "visibility", "submit.disposition")]
    item = prior.descriptor("guidance", "guidance", "node002")
    wrong_root, wrong_output = worker.ROOT.as_posix().replace("/", "\\"), worker.OUTPUT.as_posix().replace("/", "\\")
    if (any(intent.get(key) != item[key] for key in ("family", "case", "node", "signature", "cpu_cores", "ram_mib", "max_auto_retry", "result_sync"))
            or intent.get("state") != "CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION"
            or intent.get("cwd") != wrong_root or intent.get("output") != wrong_output
            or worker.PYTHON.as_posix().replace("/", "\\") not in intent.get("command", "")
            or result.get("returncode") != 1 or result.get("stdout") != ""
            or "PermissionError: [Errno 13] Permission denied:" not in result.get("stderr", "")
            or worker.NAME + "/SOURCE_READY.json" not in result.get("stderr", "")
            or disposition.get("state") != "HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY"):
        raise RuntimeError("exact original guidance Windows-path pre-CLI failure evidence required")
    return dict(original_intent=old_path("guidance.guidance.submission_intent").relative_to(LOCAL).as_posix(),
        original_failure=old_path("guidance.guidance.visibility").relative_to(LOCAL).as_posix(),
        all_original_cli_results_and_receipts_absent=True, original_consumed_scope_replayed=False)


def require_unattempted(item):
    label = item["family"] + "." + item["case"]
    if Path(str(BASE) + "." + label + ".submission_intent.json").exists():
        raise RuntimeError("named successor continuation already consumed")
    if any(row.get("signature") == item["signature"] for row in records.queue_tasks()):
        raise RuntimeError("same scientific successor already exists; no new queue")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(item["signature"] in line for line in stream):
                raise RuntimeError("same scientific successor archived; no new queue")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("named continuation selected request failed; no later remote/CLI/replay")
    return json.loads(reply.stdout)


def prepare(family):
    require_authority(); evidence = require_original_precli_failure()
    worker, _ = require_reviews(family); wire, inventory = prior.members(family)
    if family == "seq20":
        old = read(old_path("seq20.installation_result").relative_to(LOCAL))
        installed = json.loads(old["stdout"])
        if ((old.get("returncode"), old.get("stderr")) != (0, "")
                or (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared"))
                != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True)):
            raise RuntimeError("original correctly POSIX-installed seq20 source receipt required")
        report = dict(state="NAMED_SUCCESSOR_SOURCE_READY_FOR_NEW_NODE_ADMISSION", family=family, members=inventory,
            canonical_snapshot=worker.SNAPSHOT.as_posix(), canonical_output=worker.OUTPUT.as_posix(),
            source_action="REUSE_ORIGINAL_SEQ20_INSTALLATION_NO_REINSTALL", original_installation=old_path("seq20.installation_result").relative_to(LOCAL).as_posix(),
            actual_node_visibility_pending=True, original_failure=evidence, scientific_execution=False)
    else:
        save(family + ".installation_intent", dict(state="NAMED_FIRST_ABSOLUTE_POSIX_SOURCE_PLACEMENT_CONSUMED", members=inventory,
            canonical_snapshot=worker.SNAPSHOT.as_posix(), canonical_output=worker.OUTPUT.as_posix(), original_failure=evidence))
        with access.KeyObservationSession(prior.keys()) as session:
            command = access.transport.python_command(prior.INSTALL, worker.SNAPSHOT.as_posix(), json.dumps([row["name"] for row in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
            stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
            stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
            reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "named POSIX installation stdout"),
                access.transport.channel_text(stderr.read(65537), "named POSIX installation stderr"), stdout.channel.recv_exit_status())
            value = retain(family + ".installation_result", reply, session.selected_gateway)
            if (value.get("state"), value.get("members"), value.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
                raise RuntimeError("first absolute POSIX source placement unconfirmed")
        report = dict(state="NAMED_SUCCESSOR_SOURCE_READY_FOR_NEW_NODE_ADMISSION", family=family, members=inventory,
            canonical_snapshot=worker.SNAPSHOT.as_posix(), canonical_output=worker.OUTPUT.as_posix(),
            source_action="FIRST_CORRECT_ABSOLUTE_POSIX_PLACEMENT", actual_node_visibility_pending=True,
            original_failure=evidence, scientific_execution=False)
    save(family + ".prepared", report); return report


def submit(family, case, node):
    require_authority(); evidence = require_original_precli_failure()
    worker, _ = require_reviews(family); item = prior.descriptor(family, case, node); require_unattempted(item)
    _, inventory = prior.members(family)
    prepared = read(Path(str(BASE) + "." + family + ".prepared.json").relative_to(LOCAL))
    action = "REUSE_ORIGINAL_SEQ20_INSTALLATION_NO_REINSTALL" if family == "seq20" else "FIRST_CORRECT_ABSOLUTE_POSIX_PLACEMENT"
    if (prepared.get("state") != "NAMED_SUCCESSOR_SOURCE_READY_FOR_NEW_NODE_ADMISSION" or prepared.get("family") != family
            or prepared.get("members") != inventory or prepared.get("canonical_snapshot") != worker.SNAPSHOT.as_posix()
            or prepared.get("canonical_output") != worker.OUTPUT.as_posix() or prepared.get("source_action") != action):
        raise RuntimeError("this named canonical source preparation required")
    inputs = worker.source_inputs(case) if family == "controls" else worker.source_inputs(); label = family + "." + case
    save(label + ".submission_intent", dict(item, state="NAMED_CONTINUATION_CONSUMED_BEFORE_ONE_NEW_NODE_ADMISSION", original_failure=evidence))
    with access.KeyObservationSession(prior.keys()) as session:
        command = access.transport.python_command(prior.NODE, node, worker.SNAPSHOT.as_posix(), item["output"], worker.PYTHON.as_posix(), case,
            json.dumps(inventory), json.dumps(inputs), str(item["ram_mib"]), environment=ENV)
        facts = retain(label + ".visibility", session.node(node, command, timeout=45), session.selected_gateway)
        if ((facts.get("state"), facts.get("node"), facts.get("case"), facts.get("uid"), facts.get("gid")) != ("NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY", node, case, 1004, 1008)
                or facts.get("resource_ready") is not True or facts.get("arrays_read") is not False or facts.get("scientific_execution") is not False
                or not 0 <= time.time() - facts.get("captured_epoch", 0) <= 120
                or facts.get("runtime") != dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
                or len(facts.get("inputs", [])) != len(inputs) or {row.get("role") for row in facts["inputs"]} != set(inputs)
                or any(row.get("ready") is not True or row.get("path") != inputs[row["role"]]["path"] for row in facts["inputs"])):
            raise RuntimeError("named actual same-node input/runtime/resource admission incomplete")
    save(label + ".fresh_workorder", dict(item, captured_epoch=facts["captured_epoch"]))
    argv = [records.CLI, "submit", "--description", "Sensing named POSIX successor " + family + " " + case,
        "--cmd", item["command"], "--cwd", item["cwd"], "--signature", item["signature"], "--project", "sensing-compressibility",
        "--cpu", str(item["cpu_cores"]), "--ram-mb", str(item["ram_mib"]), "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allowed-node", node,
        "--allow-cpu-training", "--cpu-training-justification", "Unchanged accepted inputs for one original scientific successor, after named POSIX pre-CLI continuation; no duplicate task, retraining or future observations."]
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(label + ".submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("named sole CLI uncertain; no replay") from exc
    save(label + ".submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("named sole CLI outcome unconfirmed; no replay")
    task = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item["signature"], cmd=item["command"], cwd=item["cwd"], cpu_cores=item["cpu_cores"], ram_mb=item["ram_mib"], allowed_nodes=[node], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()):
        raise RuntimeError("named actual original successor queue binding differs")
    report = dict(item, state="NAMED_POSIX_SUCCESSOR_SUBMITTED_NOT_ACCEPTED", task_id=ids[0], scientific_acceptance=False)
    save(label + ".submission_receipt", report); return report


def collect(family, case):
    worker, _ = require_reviews(family); label = family + "." + case
    receipt = read(Path(str(BASE) + "." + label + ".submission_receipt.json").relative_to(LOCAL))
    item = prior.descriptor(family, case, receipt["node"]); task = records.exact_queue_records([receipt["task_id"]])[receipt["task_id"]]
    if receipt != dict(item, state="NAMED_POSIX_SUCCESSOR_SUBMITTED_NOT_ACCEPTED", task_id=receipt["task_id"], scientific_acceptance=False):
        raise RuntimeError("named original successor receipt differs")
    expected = dict(signature=item["signature"], cmd=item["command"], cwd=item["cwd"], cpu_cores=item["cpu_cores"], ram_mb=item["ram_mib"], allowed_nodes=[item["node"]], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError("named cached terminal identity differs")
    if task.get("status") not in ("done", "failed"):
        return dict(state="NAMED_SUCCESSOR_NOT_TERMINAL_NO_SESSION", task_id=task["id"], status=task.get("status"))
    if (task.get("node") != item["node"] or type(task.get("exit_code")) is not int or not task.get("exit_status_token")
            or not str(task.get("exit_status_path", "")).startswith("/tmp/scheduleurm_exit_" + task["id"] + "_")
            or task.get("log_path") != "/tmp/sched_" + task["id"] + ".log"):
        raise RuntimeError("named original terminal exit/token/log missing")
    wanted = dict(schema=worker.NAME, scheduler_task_id=task["id"], node=item["node"], uid=1004, gid=1008)
    save(label + ".readback_intent", dict(item, task_id=task["id"], original_exit_path=task["exit_status_path"], expected=wanted))
    with access.KeyObservationSession(prior.keys()) as session:
        command = access.transport.python_command(prior.SMALL_SOURCE, item["node"], task["id"], task["exit_status_path"], task["exit_status_token"],
            task["log_path"], item["output"], str(task["exit_code"]), json.dumps(wanted), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        value = retain(label + ".readback_result", session.node(item["node"], command, timeout=35), session.selected_gateway)
    if (value.get("task_id"), value.get("node"), value.get("original_exit_code"), value.get("original_exit_token_matches")) != (task["id"], item["node"], task["exit_code"], True):
        raise RuntimeError("named original exit/result differs")
    if task["exit_code"]:
        save(label + ".failure", value); raise RuntimeError("named original task failed; bounded failure log retained")
    body = base64.b64decode(value["data_base64"], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get("bytes"): raise RuntimeError("named original small result bound/bytes differ")
    original = json.loads(body)
    if any(type(original.get(key)) is not type(value) or original[key] != value for key, value in wanted.items()):
        raise RuntimeError("named original embedded result identity differs")
    destination = LOCAL / ("logs/" + NAME + "_originals") / family / case; destination.mkdir(parents=True)
    path = destination / "complete.json"
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("named first original copy differs")
    report = dict(state="NAMED_POSIX_ORIGINAL_FIRST_COPIED_PENDING_FOCUSED_ACCEPTANCE", family=family, case=case,
        task_id=task["id"], original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True,
        original_exit_code=0, scientific_acceptance=False)
    save(label + ".first_copy", report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit", "collect"))
    parser.add_argument("--family", choices=tuple(FAMILIES), required=True); parser.add_argument("--case"); parser.add_argument("--node")
    args = parser.parse_args(argv); code = 2; label = args.family + "." + str(args.case or "source") + "." + args.phase
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        if args.phase == "prepare": report = prepare(args.family)
        elif args.phase == "submit": report = submit(args.family, args.case or args.family, args.node)
        else: report = collect(args.family, args.case or args.family)
        code = 0
    except Exception as exc: report = dict(state="HOLD_NAMED_POSIX_CONTINUATION_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "NAMED_SUCCESSOR_NOT_TERMINAL_NO_SESSION": save(label + ".disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
