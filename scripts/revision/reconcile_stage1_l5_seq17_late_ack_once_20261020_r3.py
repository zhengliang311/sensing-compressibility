"""Resolve two retained late acknowledgements, then submit only32 unattempted L5 shards."""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_missing_three_scales_once_20261020_r2 as l5
import prepare_submit_stage1_v10k_seq17_replacement_tree_once_20261020_r3 as seq17

BASE = l5.LOCAL / "logs/stage1_l5_seq17_late_ack_reconciliation_20261020_r3"
FIRST_KEY = "tamu_load__L5__w1"
FIRST_ID, SEQ17_ID = "t12239", "t12241"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def original_path(dispatch, label):
    return Path(str(dispatch.BASE) + "." + label + ".json")


def prepared_l5():
    config, targets = l5.definition()
    prepared = read(original_path(l5, "prepared"))
    tasks = prepared.get("tasks", [])
    if (prepared.get("state") != "THIRTY_THREE_NATURAL_L5_TASKS_PREPARED_NOT_SUBMITTED"
            or prepared.get("config") != config or prepared.get("targets") != targets or len(tasks) != 33
            or any(not item.get("allowed_nodes") or len(set(item["allowed_nodes"])) != len(item["allowed_nodes"])
                or any(node not in l5.NODES for node in item["allowed_nodes"])
                or item != l5.task(target, item["allowed_nodes"], config)
                for item, target in zip(tasks, targets))
            or tasks[0]["target"]["key"] != FIRST_KEY):
        raise RuntimeError("exact original33 prepared L5 coordinates and commands required")
    return tasks


def timeout_ack(result, expected_id, item):
    if result.get("uncertain") is not True:
        raise RuntimeError("retained original TimeoutExpired result required")
    decoded = []
    for key in ("stdout", "stderr"):
        value = ast.literal_eval(result[key])
        if isinstance(value, bytes):
            value = value.decode("utf-8")
        if not isinstance(value, str):
            raise RuntimeError("retained timeout stdout/stderr is not text")
        decoded.append(value)
    stdout, stderr = decoded
    pattern = r"^submitted (t\d+)\s+cpu=(\d+) ram=(\d+)MB vram=(\d+)MB\b"
    found = re.findall(pattern, stdout, flags=re.MULTILINE)
    if (stderr or found != [(expected_id, str(item["cpu_cores"]), str(item["ram_mib"]), "0")]
            or re.findall(r"submitted (t\d+)", stdout) != [expected_id]):
        raise RuntimeError("retained late acknowledgement ID or declared resources differ")
    return stdout


def bind_record(row, item, task_id, root):
    wanted = dict(id=task_id, project="sensing-compressibility", cmd=item["command"], cwd=root,
        signature=item["signature"], cpu_cores=item["cpu_cores"], cpu_declared_cores=item["cpu_cores"],
        ram_mb=item["ram_mib"], est_vram_mb=0, max_auto_retry=0,
        allowed_nodes=item["allowed_nodes"], allowed_nodes_submitted=item["allowed_nodes"],
        protect_from_auto_eviction=True, skip_launch_staging=True, env_spec="none",
        result_dir=None, local_result_dir=None)
    if any(type(row.get(key)) is not type(value) or row[key] != value for key, value in wanted.items()):
        raise RuntimeError("actual queue/archive identity, command or resource binding differs: " + task_id)
    if row.get("status") not in ("queued", "launching", "running", "done", "failed"):
        raise RuntimeError("actual task state does not establish a submitted queue identity")
    return {key: row[key] for key in wanted} | {"status_at_reconciliation": row["status"]}


def l5_family(records):
    return [row for row in records if (row.get("signature") or "").startswith(l5.PREFIX)
        or l5.NAME + ".py" in (row.get("cmd") or "")]


def reconcile():
    tasks = prepared_l5()
    item17 = seq17.prepared_task(seq17.load("prepared"), seq17.definition())
    label = "submission_" + FIRST_KEY
    for dispatch, name in ((l5, label + "_receipt"), (l5, "receipts"),
                           (seq17, "submission_receipt"), (seq17, "receipts")):
        if original_path(dispatch, name).exists():
            raise RuntimeError("first original receipts already exist; no reconciliation replay")
    if read(original_path(l5, label + "_intent")) != dict(tasks[0], state="SOLE_NATURAL_L5_TASK_CONSUMED_BEFORE_CLI"):
        raise RuntimeError("original first L5 consumed intent differs")
    if seq17.load("submission_intent") != dict(item17, state="SOLE_SEQ17_TASK_CONSUMED_BEFORE_CLI"):
        raise RuntimeError("original seq17 consumed intent differs")
    stdout5 = timeout_ack(read(original_path(l5, label + "_result")), FIRST_ID, tasks[0])
    stdout17 = timeout_ack(seq17.load("submission_result"), SEQ17_ID, item17)
    queue = l5.shared.records.queue_tasks()
    if any(row["id"] != FIRST_ID for row in l5_family(queue)) or len(l5_family(queue)) > 1:
        raise RuntimeError("the actual L5 family is not its sole retained first acknowledgement")
    family17 = [row for row in queue if row.get("signature") == seq17.SIGNATURE
        or seq17.NAMES[0] in (row.get("cmd") or "")]
    if any(row["id"] != SEQ17_ID for row in family17) or len(family17) > 1:
        raise RuntimeError("the actual seq17 family is not its sole retained acknowledgement")
    actual = l5.shared.records.exact_queue_records([FIRST_ID, SEQ17_ID])
    bindings = [bind_record(actual[FIRST_ID], tasks[0], FIRST_ID, l5.ROOT),
                bind_record(actual[SEQ17_ID], item17, SEQ17_ID, seq17.ROOT)]
    save("reconciliation_intent", dict(state="TWO_ORIGINAL_LATE_ACKS_BOUND_BEFORE_FIRST_RECEIPTS",
        bindings=bindings, original_stdout=[stdout5, stdout17], queue_modified=False, scientific_acceptance=False))
    receipt5 = dict(tasks[0], task_id=FIRST_ID, state="NATURAL_L5_TASK_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
    receipt17 = dict(item17, task_id=SEQ17_ID, state="SEQ17_COMPARISON_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
    l5.save(label + "_receipt", receipt5)
    seq17.save("submission_receipt", receipt17)
    seq17.save("receipts", [receipt17])
    report = dict(state="TWO_ORIGINAL_SUBMISSIONS_RECONCILED_NO_RESUBMISSION", l5_first_task_id=FIRST_ID,
        seq17_task_id=SEQ17_ID, bindings=bindings, remaining_l5_unattempted=32,
        queue_modified=False, scientific_acceptance=False)
    save("reconciliation", report)
    return report


def invoke_cli(item, label):
    """Files, rather than inherited pipes, keep CLI waiting bounded on Windows."""
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(l5.shared.records.STATE),
        SCHEDULEURM_NODES_FILE=str(l5.shared.records.STATE / "nodes.json"),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in l5.shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    stdout_path, stderr_path = (Path(str(BASE) + "." + label + suffix) for suffix in (".stdout.txt", ".stderr.txt"))
    uncertain = False
    with stdout_path.open("x", encoding="utf-8") as out, stderr_path.open("x", encoding="utf-8") as err:
        process = subprocess.Popen(item["argv"], cwd=l5.LOCAL, env=environment, stdout=out, stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            code = process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            uncertain = True
            try:
                process.kill()
            except OSError:
                pass
            try:
                code = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                code = None
    with stdout_path.open("rb") as stream:
        stdout = stream.read(65537)
    with stderr_path.open("rb") as stream:
        stderr = stream.read(65537)
    return dict(returncode=code, stdout=stdout.decode("utf-8"), stderr=stderr.decode("utf-8"),
        uncertain=uncertain, stdout_path=str(stdout_path), stderr_path=str(stderr_path),
        output_within_bound=len(stdout) <= 65536 and len(stderr) <= 65536)


def continue_l5():
    tasks = prepared_l5()
    report = read(Path(str(BASE) + ".reconciliation.json"))
    if (report.get("state"), report.get("l5_first_task_id"), report.get("seq17_task_id"), report.get("remaining_l5_unattempted")) != (
            "TWO_ORIGINAL_SUBMISSIONS_RECONCILED_NO_RESUBMISSION", FIRST_ID, SEQ17_ID, 32):
        raise RuntimeError("reviewed original two-ack reconciliation required")
    first = read(original_path(l5, "submission_" + FIRST_KEY + "_receipt"))
    if first != dict(tasks[0], task_id=FIRST_ID, state="NATURAL_L5_TASK_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False):
        raise RuntimeError("original first L5 receipt differs")
    if original_path(l5, "receipts").exists():
        raise RuntimeError("original complete33 receipts already exist")
    for item in tasks[1:]:
        label = "submission_" + item["target"]["key"]
        if any(original_path(l5, label + suffix).exists() for suffix in ("_intent", "_result", "_receipt")):
            raise RuntimeError("a remaining L5 task was already attempted; no continuation replay")
    family = l5_family(l5.shared.records.queue_tasks())
    if any(row["id"] != FIRST_ID for row in family) or len(family) > 1:
        raise RuntimeError("L5 current family changed before first32 continuation")
    bind_record(l5.shared.records.exact_queue_records([FIRST_ID])[FIRST_ID], tasks[0], FIRST_ID, l5.ROOT)
    save("continuation_intent", dict(state="ONLY_ORIGINAL32_UNATTEMPTED_L5_CONSUMED_BEFORE_CLI",
        keys=[item["target"]["key"] for item in tasks[1:]], retained_first_task_id=FIRST_ID,
        seq17_not_submitted_again=True, scientific_acceptance=False))
    receipts = [first]
    for item in tasks[1:]:
        key = item["target"]["key"]; label = "submission_" + key
        if any(row.get("signature") == item["signature"] for row in l5.shared.records.queue_tasks()):
            raise RuntimeError("remaining L5 coordinate already queued; no later submit")
        l5.save(label + "_intent", dict(item, state="SOLE_NATURAL_L5_TASK_CONSUMED_BEFORE_CLI"))
        try:
            reply = invoke_cli(item, label)
        except Exception as exc:
            l5.save(label + "_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
            raise RuntimeError("L5 CLI launch/capture uncertain; no replay or later submit") from exc
        l5.save(label + "_result", reply)
        ids = re.findall(r"submitted (t\d+)", reply["stdout"], re.IGNORECASE)
        if reply["uncertain"] or reply["returncode"] or reply["stderr"] or not reply["output_within_bound"] or len(ids) != 1:
            raise RuntimeError("L5 CLI outcome uncertain or incomplete; no replay or later submit")
        task_id = ids[0]
        row = l5.shared.records.exact_queue_records([task_id])[task_id]
        bind_record(row, item, task_id, l5.ROOT)
        receipt = dict(item, task_id=task_id, state="NATURAL_L5_TASK_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        l5.save(label + "_receipt", receipt); receipts.append(receipt)
    if len({row["task_id"] for row in receipts}) != 33:
        raise RuntimeError("original33 L5 receipts lack33 distinct queue IDs")
    l5.save("receipts", receipts)
    result = dict(state="ALL_ORIGINAL33_L5_SUBMISSIONS_RECORDED_ONLY", task_ids=[row["task_id"] for row in receipts],
        retained_first_task_id=FIRST_ID, new_submissions=32, seq17_not_submitted_again=True, scientific_acceptance=False)
    save("continuation", result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("reconcile", "continue"))
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != l5.LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = reconcile() if args.phase == "reconcile" else continue_l5()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_LATE_ACK_OR_L5_CONTINUATION_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in l5.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
