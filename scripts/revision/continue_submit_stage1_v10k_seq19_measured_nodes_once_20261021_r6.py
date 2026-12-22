"""Fresh candidate-node admission for the installed, unsubmitted seq19 identity."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_v10k_seq19_installed_account_once_20261020_r4 as installed
import prepare_submit_stage1_v10k_seq18_scheduleurm_once_20261020_r6 as account

original = installed.original
BASE = original.LOCAL / "logs/stage1_v10k_seq19_measured_nodes_continuation_20261021_r6"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def require_actual_unattempted():
    original.require_unattempted()
    for label in ("submission_intent", "receipt"):
        if Path(str(original.BASE) + "." + label + ".json").exists():
            raise RuntimeError("original seq19 sole actual identity already consumed")
    archive = original.records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            for line in stream:
                if original.SIGNATURE in line or "10000000_10062500" in line:
                    row = json.loads(line)
                    if row.get("signature") == original.SIGNATURE or "10000000_10062500" in (row.get("cmd") or ""):
                        raise RuntimeError("seq19 already has an archived actual coordinate")


def request(session, label, source, *args, node=None):
    command = original.access.transport.python_command(source, *args, environment=original.ENV)
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    limit = 524288 if source == original.access.ACCOUNT_BOUND_SOURCE else 262144
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > limit:
        raise RuntimeError("seq19 selected request incomplete; no later request or replay")
    return json.loads(reply.stdout)


def prepare():
    require_actual_unattempted()
    manifest, members = installed.installed_prerequisites()  # Recorded installation only; no old consumer invocation.
    run_id = manifest["run_id"]
    save("prepare_intent", dict(state="CONSUMED_BEFORE_FRESH_INSTALLED_SOURCE_ADMISSION", run_id=run_id,
        source_installation_replayed=False, original_actual_identity_unattempted=True,
        candidate_nodes=list(original.NODES), retained_unknown_node001_excluded_not_resolved=True))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    accounts, decisions, ready = {}, {}, []
    with original.access.KeyObservationSession(keys) as session:
        pre = request(session, "pre_target", original.ACCOUNT_SOURCE,
            original.ROOT, original.PREFIX, original.SNAPSHOT, "1")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("installed seq19 target family occupied or incomplete")
        for node in original.NODES:
            facts = request(session, "account_" + node, original.access.ACCOUNT_BOUND_SOURCE, node, "-1", node=node)
            original.access.passive_account_bound_summary(facts)
            accounts[node] = facts
        current = account.current_records()
        save("scheduler_after_account", current)
        for node in original.NODES:
            decision = account.classify_node(node, [row for row in current if row["node"] == node], accounts[node])
            if decision["eligible"] and decision["exit_items"]:
                items = [{key: row[key] for key in ("id", "exit_status_path", "exit_status_token")}
                    for row in decision["exit_items"]]
                facts = request(session, "original_exits_" + node, account.EXIT_SOURCE, node, json.dumps(items), node=node)
                if not account.exits_eligible(node, items, facts):
                    decision.update(eligible=False, reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node] = decision
        for node in account.changed_nodes(current, account.current_records()):
            decisions[node].update(eligible=False, reason="NODE_ALLOCATION_CHANGED_AFTER_ACCOUNT")
        save("node_decisions", dict(nodes=decisions, node001_terminal_resolution_claimed=False,
            node007_observed_or_released=False, queue_modified=False))
        for node in original.NODES:
            if not decisions[node]["eligible"]:
                continue
            facts = request(session, "resources_" + node, original.NODE, original.ROOT, node,
                original.SNAPSHOT, run_id, json.dumps(members), node=node)
            if facts.get("node") != node or facts.get("scientific_execution") is not False:
                raise RuntimeError("seq19 installed dependency/resource response differs")
            if facts.get("state") == "SEQ19_READY_MEASURED_CORE_RESOURCES_ONLY":
                ready.append(node)
            elif facts.get("state") != "SEQ19_HELD_MEASURED_CORE_RESOURCES_ONLY":
                raise RuntimeError("seq19 measured resource disposition differs")
        post = request(session, "post_target", original.ACCOUNT_SOURCE,
            original.ROOT, original.PREFIX, original.SNAPSHOT, "1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("seq19 post-admission target family occupied or incomplete")
        blocked = account.changed_nodes(current, account.current_records())
        active = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}
        ready = [node for node in ready if node not in blocked and not any(row["state"] in active and
            original.access.legacy_contains_node(row["nodes"], node) for row in post["queue"])]
        if any(not 0 <= time.time() - facts["captured_at_epoch"] <= 120 for facts in accounts.values()):
            raise RuntimeError("six-node actual account evidence expired before preparation")
    if not ready:
        raise RuntimeError("no seq19 candidate meets current account/core/memory/lock admission")
    prepared = dict(state="SEQ19_PREPARED_NOT_SUBMITTED", run_id=run_id, prefix=original.PREFIX,
        interval=[1.0, 1.00625], command=original.phase_command(run_id), signature=original.SIGNATURE,
        allowed_nodes=ready, source_members=members, complete_account_nodes=list(original.NODES),
        account_reconciled=True, worker_reobserves_resources=True, prepared_at_epoch=time.time(),
        installed_readonly_continuation=str(BASE.relative_to(original.LOCAL)), scientific_acceptance=False,
        source_installation_replayed=False, node001_terminal_resolution_claimed=False)
    original.save("prepared", prepared)  # First original preparation, never overwrites the installed manifest.
    save("prepared", prepared)
    return dict(state=prepared["state"], run_id=run_id, allowed_nodes=ready, scientific_acceptance=False)


def submission_argv(prepared):
    nodes = prepared.get("allowed_nodes", [])
    if (prepared.get("state") != "SEQ19_PREPARED_NOT_SUBMITTED" or prepared.get("signature") != original.SIGNATURE
            or prepared.get("prefix") != original.PREFIX or prepared.get("interval") != [1.0, 1.00625]
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in original.NODES or node == "node001" for node in nodes)
            or prepared.get("account_reconciled") is not True or prepared.get("source_installation_replayed") is not False
            or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120
            or re.fullmatch(r"seq19_10000000_10062500_r2_scheduleurm_\d{8}T\d{6}Z", prepared.get("run_id", "")) is None
            or prepared.get("command") != original.phase_command(prepared["run_id"])):
        raise RuntimeError("sole seq19 submission requires its exact fresh installed-source preparation")
    argv = [original.records.CLI, "submit", "--description", "V10k original first-child19 SLEPc solve",
        "--cmd", prepared["command"], "--cwd", original.ROOT, "--signature", original.SIGNATURE,
        "--project", "sensing-compressibility", "--cpu", "12", "--ram-mb", "65536", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    for node in nodes:
        argv += ["--allowed-node", node]
    return argv


def submit():
    require_actual_unattempted()
    original.validate_local_target()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if prepared != original.load("prepared"):
        raise RuntimeError("original seq19 prepared receipt differs from the fresh linked preparation")
    argv = submission_argv(prepared)
    original.save("submission_intent", dict(state="SOLE_SEQ19_CONSUMED_BEFORE_CLI", argv=argv,
        prepared=prepared, result_sync=False, entry=str(Path(__file__).relative_to(original.LOCAL))))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(original.records.STATE),
        SCHEDULEURM_NODES_FILE=str(original.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in original.access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    paths = [Path(str(original.BASE) + ".submission_" + label + ".txt") for label in ("stdout", "stderr")]
    code, uncertain = None, False
    try:
        with paths[0].open("xb") as out, paths[1].open("xb") as err:
            process = subprocess.Popen(argv, cwd=original.LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True
                process.kill()
                code = process.wait(timeout=5)
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, uncertain=uncertain, stdout=bodies[0].decode("utf-8"), stderr=bodies[1].decode("utf-8"))
    except Exception as exc:
        original.save("submission_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("seq19 sole CLI capture uncertain; no replay") from exc
    original.save("submission_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("seq19 sole queue outcome unconfirmed; no replay")
    actual = original.records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"),
            actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            original.SIGNATURE, prepared["command"], original.ROOT, 12, 65536, prepared["allowed_nodes"], 0):
        raise RuntimeError("seq19 actual queue identity/resources differ; retain and stop")
    receipt = dict(prepared, state="SEQ19_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=ids[0],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False)
    original.save("receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != original.LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ19_LINKED_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
