"""One linked EPA CPU-policy continuation; never replay original preparation."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_source_semantics_once_20261022_r1 as original

LOCAL, NAME, ROOT = original.LOCAL, original.NAME, original.ROOT
worker, access, records = original.worker, original.access, original.records
BASE = LOCAL / "logs/stage1b_epa_source_semantics_cpu_continuation_20261023_r2"
FIRST = "88101_2018"
FIRST_SIGNATURE = original.PREFIX + FIRST + "/cpu-policy-continuation-20261023-r2"
PREPARED_STATE = "EIGHT_EPA_SOURCE_DIAGNOSTICS_LINKED_PREPARED_NOT_SUBMITTED"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def original_path(label):
    return str(Path(str(original.BASE) + "." + label + ".json").relative_to(LOCAL)).replace("\\", "/")


def description(key, nodes):
    task = original.description(key, nodes)
    if key == FIRST:
        task["signature"] = FIRST_SIGNATURE
        task["argv"][task["argv"].index("--signature") + 1] = FIRST_SIGNATURE
    return task


def before_cpu_declaration(task):
    """Bind exactly the observed old prepared argv, not a new execution route."""
    task = dict(task, argv=list(task["argv"]))
    task["argv"].remove("--allow-cpu-training")
    position = task["argv"].index("--cpu-training-justification")
    del task["argv"][position:position + 2]
    return task


def bind_original():
    prepared = original.load("prepared"); nodes = prepared.get("allowed_nodes", [])
    if (prepared.get("state") != "EIGHT_EPA_SOURCE_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or not nodes
            or len(nodes) != len(set(nodes)) or any(node not in original.NODES for node in nodes)
            or prepared.get("tasks") != [before_cpu_declaration(original.description(key, nodes)) for key in worker.SPECS]):
        raise RuntimeError("original installed-worker EPA preparation differs")
    intent = original.load(FIRST + "_intent"); result = original.load(FIRST + "_result")
    if (intent != dict(prepared["tasks"][0], state="SOLE_NEW_EPA_DIAGNOSTIC_CONSUMED_BEFORE_CLI")
            or result.get("returncode") != 2 or result.get("stdout") != "" or not isinstance(result.get("stderr"), str)
            or not result["stderr"].startswith("REFUSED: cmd looks like training but scheduler CPU/GPU policy is inconsistent.")
            or "--allow-cpu-training AND --cpu-training-justification" not in result["stderr"]
            or re.search(r"submitted\s+t\d+", result["stderr"], re.IGNORECASE)):
        raise RuntimeError("original first-coordinate explicit CPU-policy refusal is not the linked observation")
    installation = original.load("installation")
    installed = json.loads(installation["stdout"])
    if (installation.get("returncode") != 0 or installation.get("stderr") != ""
            or installed != dict(state="NEW_EPA_DIAGNOSTIC_SOURCE_INSTALLED_ONLY", name=NAME + ".py", bytes=12094, first_copy_bytes_compared=True)):
        raise RuntimeError("original first-copy installed worker record differs")
    for key in worker.SPECS:
        labels = (key + "_receipt",) if key == FIRST else tuple(key + "_" + suffix for suffix in ("intent", "result", "receipt"))
        if any(Path(str(original.BASE) + "." + label + ".json").exists() for label in labels):
            raise RuntimeError("an original EPA coordinate is submitted or no longer unattempted; reconcile without replay")
        if key != FIRST and any(Path(str(original.BASE) + "." + key + "_" + suffix + ".txt").exists() for suffix in ("stdout", "stderr")):
            raise RuntimeError("later original EPA coordinate has unexpected CLI evidence")
    return dict(state=PREPARED_STATE, allowed_nodes=nodes, tasks=[description(key, nodes) for key in worker.SPECS],
        original_prepared=original_path("prepared"), original_installation=original_path("installation"),
        original_visibility=[original_path("prepared_" + node) for node in nodes],
        linked_refusal_intent=original_path(FIRST + "_intent"), linked_refusal_result=original_path(FIRST + "_result"),
        original_preparation_replayed=False, source_installed_again=False, capacity_reserved=False, scientific_acceptance=False)


def matching_family(row):
    return ((row.get("signature") or "").startswith(original.PREFIX)
            or original.SNAPSHOT + "/" + NAME + ".py" in (row.get("cmd") or ""))


def fresh_family_reconciliation():
    """Read current and archive now; yesterday's/earlier absence is not reused."""
    current = records.queue_tasks()
    matches = [dict(source="current", task_id=row.get("id"), signature=row.get("signature"), status=row.get("status"))
               for row in current if matching_family(row)]
    archive_lines = 0
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            archive_lines += 1
            if original.PREFIX not in line and NAME not in line:
                continue
            row = json.loads(line)
            if matching_family(row):
                matches.append(dict(source="archive", task_id=row.get("id"), signature=row.get("signature"), status=row.get("status")))
    return dict(state="FRESH_EPA_FAMILY_CURRENT_ARCHIVE_RECONCILIATION_COMPLETE", captured_utc=datetime.now(timezone.utc).isoformat(),
        current_rows=len(current), archive_lines=archive_lines, matches=matches,
        no_matching_actual_tasks=len(matches) == 0, account_capacity_inferred=False)


def only_unsubmitted(manifest, facts):
    if (facts.get("state") != "FRESH_EPA_FAMILY_CURRENT_ARCHIVE_RECONCILIATION_COMPLETE"
            or facts.get("no_matching_actual_tasks") is not True or facts.get("matches") != []):
        raise RuntimeError("EPA family actual task exists or is unknown; hold without duplicate submission")
    if tuple(task["key"] for task in manifest["tasks"]) != tuple(worker.SPECS):
        raise RuntimeError("linked EPA continuation is not the original eight unique coordinates")
    return manifest["tasks"]


def case_base(key):
    # The refused first opportunity receives new artifacts. The seven untouched
    # opportunities retain their original names and exclusive intent/receipts.
    return BASE if key == FIRST else original.BASE


def case_save(key, suffix, value):
    with Path(str(case_base(key)) + "." + key + "_" + suffix + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def submit_once():
    if Path.cwd().resolve() != LOCAL.resolve() or any(Path(str(BASE) + "." + suffix + ".json").exists()
            for suffix in ("continuation_intent", "prepared", "receipts", "disposition", FIRST + "_intent")):
        raise RuntimeError("canonical cwd and unused named EPA continuation required; no replay")
    manifest = bind_original()
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    save("continuation_intent", dict(state="NAMED_EPA_CONTINUATION_CONSUMED_BEFORE_FRESH_RECONCILIATION",
        linked_refusal_result=manifest["linked_refusal_result"], original_prepare_or_submit_called=False))
    facts = fresh_family_reconciliation(); save("reconciliation", facts)
    tasks = only_unsubmitted(manifest, facts)
    save("prepared", manifest)
    receipts = []
    for task in tasks:
        key = task["key"]
        case_save(key, "intent", dict(task, state="SOLE_NEW_EPA_DIAGNOSTIC_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(case_base(key)) + "." + key + "_" + suffix + ".txt") for suffix in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(task["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill(); case_save(key, "result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("EPA continuation CLI uncertain; no later coordinate/replay")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); case_save(key, "result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("EPA continuation CLI unconfirmed; no later coordinate/replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
                task["signature"], task["command"], ROOT, 1, worker.RAM_MIB, manifest["allowed_nodes"], 0):
            raise RuntimeError("linked EPA scheduler identity/resources differ")
        if ids[0] in {row["task_id"] for row in receipts}:
            raise RuntimeError("linked EPA actual task ID is not unique")
        receipt = dict(task, state="NEW_EPA_SOURCE_DIAGNOSTIC_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
        case_save(key, "receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="EIGHT_LINKED_EPA_SOURCE_DIAGNOSTICS_SUBMITTED_ONLY", tasks=[row["task_id"] for row in receipts],
        original_refusal_preserved=True, original_prepare_or_submit_called=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--submit-linked", action="store_true", required=True)
    parser.parse_args(argv); code = 2
    try:
        report = submit_once(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_LINKED_EPA_CONTINUATION_NO_LATER_CLI_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
