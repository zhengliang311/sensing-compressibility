"""One Scheduleurm verification of t46039's stored service bounds. No new draws."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_epa_service_storage_20261213_r1 as worker
import submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1 as source

LOCAL, ENV, records = source.LOCAL, source.ENV, source.records
prior, protocol, access = source.prior, source.protocol, source.access
NAME, NODE, read = worker.NAME, worker.NODE, source.read
CTRL = "scripts/revision/" + Path(__file__).name
BASE = LOCAL / "logs" / (NAME + ".dispatch")
DEST = LOCAL / "logs" / (NAME + "_originals")


def save(label, value):
    with Path(f"{BASE}.{label}.json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, allow_nan=False, sort_keys=True)
        stream.write("\n")


def require_reviews():
    storage = read("logs/sensing_epa_storage_inventory_independent_review_20261213_r1.json")["storage"]
    review = read("logs/" + NAME + "_controller_independent_review.json")
    tests = read("logs/" + NAME + "_controller_tests.json")
    if ((storage["module"], storage["result"]) != ("scripts/revision/"+NAME+".py", "PASS_STATIC_HANDOFF_ONLY")
            or (review["independent"], review["reviewed_controller"]) != ("PASS", CTRL)
            or (tests["main"], tests["python_exit"], tests["test_module"]) !=
            ("PASS", 0, "tests.test_stage2_epa_service_storage_controller_20261213_r1")):
        raise RuntimeError("storage worker and controller review and tests required")


def original_request():
    prefix = source.base(source.EPA)
    receipt = read(f"{prefix}.receipt.json")
    item = source.descriptor(source.EPA, source.original.worker, NODE)
    if receipt != dict(item, task_id=worker.TASK, state=source.SUBMITTED, result_sync=False,
                       scientific_acceptance=False):
        raise RuntimeError("requires exact original t46039 continuation receipt")
    copied = read(f"{prefix}.first_copy.json")
    if copied != read(f"{prefix}.collect.disposition.json"):
        raise RuntimeError("original summary collection incomplete")
    binding, _ = source.original.accepted_bindings()
    body = (source.original.DESTINATION / "complete.json").read_bytes()
    return worker.original_request(receipt, copied, body, binding)


def members(request):
    def encode(value):
        return (json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))+"\n").encode()
    verifier = "verify_" + worker.stored.NAME + ".py"
    files = [(NAME+".py", Path(worker.__file__).read_bytes()),
             (NAME+".json", encode(worker.definition())),
             (verifier, Path(worker.stored.__file__).read_bytes()),
             ("original.json", encode(request))]
    if len(files[-1][1]) > worker.required_inputs()["request"]["max_bytes"]:
        raise RuntimeError("original request exceeds 36 KiB")
    inventory = [dict(name=n, bytes=len(b)) for n, b in files]
    wire = encode([dict(row, body_b64=base64.b64encode(body).decode("ascii"))
                   for row, (_, body) in zip(inventory, files)])
    if len(wire) > 65536:
        raise RuntimeError("storage installation exceeds 64 KiB")
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("selected request failed or incomplete; no later remote request or CLI")
    return json.loads(reply.stdout)


def install():
    wire, inventory = members(original_request())
    save("installation_intent", dict(members=inventory, original_task=worker.TASK, scientific_execution=False))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, str(worker.SNAPSHOT),
            json.dumps([r["name"] for r in inventory]), str(worker.OUTPUT), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "storage install stdout"),
            access.transport.channel_text(stderr.read(65537), "storage install stderr"), stdout.channel.recv_exit_status())
        result = retain("installation_result", reply, session.selected_gateway)
    if result != prior.retained.prepared(inventory):
        raise RuntimeError("storage source installation unconfirmed")
    save("prepared", result)
    return result


def descriptor():
    if NODE != "node001" or worker.specification()["resources"] != dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600):
        raise RuntimeError("fixed node or resource scope differs")
    cmd = shlex.join(["timeout", "3600s", "env", *[k+"="+v for k,v in ENV.items()],
                      str(worker.PYTHON), "-B", str(worker.SNAPSHOT/(NAME+".py")), "--write"])
    return dict(case="two_cases", node=NODE, output=str(worker.OUTPUT), cmd=cmd, cwd=str(worker.ROOT),
                signature="sensing-compressibility/"+NAME, cpu_cores=1, ram_mb=4096,
                allowed_nodes=[NODE], no_auto_requeue=True)


def check_row(row, item, task):
    if task == worker.TASK:
        raise RuntimeError("verification cannot be original inference")
    estimate = row.get("ram_mb")
    if estimate != item["ram_mb"]:
        # A recorded pre-placement project estimate changes scheduler accounting,
        # not the original request, live 4 GiB admission or the worker's AS limit.
        update = row.get("last_resource_estimate_update") or {}
        if not (row.get("ram_mb_explicit") is True and type(estimate) is int and 512 <= estimate < 4096
                and (update.get("kind"), update.get("evidence_scope")) == ("ram_learned_project_lower", "project")
                and update.get("old_ram_mb") == item["ram_mb"] and update.get("new_ram_mb") == estimate
                and update.get("sample_count", 0) > 0 and update.get("observed_mb", 0) > 0
                and row["submitted_at"] <= update["ts"] <= (row.get("started_at") or time.time())):
            raise RuntimeError("unexplained RAM estimate change")
    source.check_row(row, dict(item, ram_mb=estimate), task)


def admit(item, inventory):
    if read(f"{BASE}.prepared.json") != prior.retained.prepared(inventory):
        raise RuntimeError("verified storage installation required")
    prior.no_existing(item)
    inputs = worker.required_inputs()
    save("submission_intent", dict(item, original_task=worker.TASK, state="CONSUMED_BEFORE_STORAGE_ADMISSION"))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(prior.retained.NODE, NODE, str(worker.SNAPSHOT), item["output"],
            str(worker.PYTHON), item["case"], json.dumps(inventory), json.dumps(inputs), "4096", environment=ENV)
        facts = retain("visibility", session.node(NODE, command, timeout=45), session.selected_gateway)
    if ((facts["state"], facts["node"], facts["case"], facts["uid"], facts["gid"]) !=
            ("NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY", NODE, item["case"], 1004, 1008)
            or facts["runtime"] != dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
            or facts["source_bindings"] != worker.source_bindings_expected() or facts["resource_ready"] is not True
            or any(facts[k] is not False for k in ("arrays_read", "scientific_execution", "capacity_reserved"))
            or len(facts["inputs"]) != len(inputs)
            or {r["role"]:r["path"] for r in facts["inputs"] if r["ready"] is True} != {k:r["path"] for k,r in inputs.items()}):
        raise RuntimeError("storage runtime, dependency or resource admission failed")
    prior.no_existing(item)
    if not 0 <= time.monotonic()-started <= 120:
        raise RuntimeError("storage admission expired")
    save("fresh_admission", dict(item, captured_epoch=facts["captured_epoch"], input_count=len(inputs),
                                capacity_reserved=False, final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))


def submit():
    if any(Path(f"{BASE}.{k}.json").exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("storage submission consumed; follow original only")
    item = descriptor()
    _, inventory = members(original_request())
    admit(item, inventory)
    argv = [records.CLI, "submit", "--description", "EPA t46039 independent stored 1496 verification",
            "--cmd", item["cmd"], "--cwd", item["cwd"], "--signature", item["signature"],
            "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096", "--vram", "0",
            "--no-auto-requeue", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging",
            "--env-spec", "none", "--allowed-node", NODE, "--allow-cpu-training",
            "--cpu-training-justification", "Verify four pre-existing t46039 artifacts only; no resampling or prediction."]
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in access.PASSWORD_ENVIRONMENTS:
        env.pop(key, None)
    try:
        result = subprocess.run(argv, cwd=LOCAL, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("storage submission uncertain; no replay") from exc
    save("submission_result", dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    ids = re.findall(r"submitted (t\d+)", result.stdout, re.I)
    if result.returncode or result.stderr or len(result.stdout.encode()) > 65536 or len(ids)!=1:
        raise RuntimeError("storage submission unconfirmed; no replay")
    task = ids[0]
    row = records.exact_queue_records([task])[task]
    check_row(row, item, task)
    receipt = dict(item, state=source.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)
    save("receipt", receipt)
    return receipt


def check_storage_launch(row, task):
    # First placement had no fit or PID. Compare the actual acknowledged launch
    # rather than treating two placement passes as two worker invocations.
    record = read("logs/sensing_t46047_launch_observed_20261213_1149_r1.json")
    prior_row, = [x for x in read(record["prior"])["items"] if x["id"] == task]
    launch = record["launch"]
    if (task != "t46047" or prior_row["status"] != "queued" or prior_row["placement_attempts"] != 1
            or prior_row["started"] is not None or prior_row["pids"] or not prior_row["block_reason"].startswith("no fit")
            or (launch["id"], launch["node"], launch["status"], launch["dispatch_attempt_count"]) !=
               (task, NODE, "running", 2)
            or not launch["started_at"] or not launch["remote_pids"]
            or any(row.get(k) != launch[k] for k in
                   ("id","node","signature","started_at","remote_pids","dispatch_attempt_count"))):
        raise RuntimeError("not the recorded t46047 launch following no fit")


def collect():
    if Path(f"{BASE}.readback_intent.json").exists() or DEST.exists():
        raise RuntimeError("storage first collection consumed")
    receipt = read(f"{BASE}.receipt.json")
    item, task = descriptor(), receipt["task_id"]
    if receipt != dict(item, state=source.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False):
        raise RuntimeError("storage receipt differs")
    row = records.exact_queue_records([task])[task]
    check_row(row, item, task)
    if not prior.retained.terminal_row(row):
        return dict(state=source.NOT_TERMINAL, task_id=task, status=row["status"])
    check_storage_launch(row, task)
    if (row["node"] != NODE or type(row["exit_code"]) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row["log_path"] != "/tmp/sched_"+task+".log"):
        raise RuntimeError("storage verification exit identity incomplete")
    wanted = dict(worker.specification()["expected_complete"], scheduler_task_id=task, node=NODE, uid=1004, gid=1008)
    save("readback_intent", dict(task_id=task, node=NODE, expected=wanted,
         queue_ram_mb=row["ram_mb"], estimate_update=row.get("last_resource_estimate_update")))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, NODE, task, row["exit_status_path"],
            row["exit_status_token"], row["log_path"], item["output"], str(row["exit_code"]), json.dumps(wanted), environment=ENV)
        value = retain("readback_result", session.node(NODE, command, timeout=35), session.selected_gateway)
    if ((value["task_id"], value["node"], value["original_exit_code"], value["original_exit_token_matches"])
            != (task, NODE, row["exit_code"], True)):
        raise RuntimeError("storage original exit binding differs")
    if row["exit_code"]:
        raise RuntimeError("storage verification failure retained; no replay")
    if (value["state"] != "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"] != item["output"]+"/complete.json"):
        raise RuntimeError("storage summary path differs")
    body = base64.b64decode(value["data_base64"], validate=True)
    if not 0 < len(body) == value["bytes"] <= 32768:
        raise RuntimeError("storage summary size differs")
    report = json.loads(body)
    if any(type(report[k]) is not type(v) or report[k] != v for k,v in wanted.items()):
        raise RuntimeError("storage verification identity differs")
    DEST.mkdir(parents=True, exist_ok=False)
    target = DEST / "complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes() != body:
        raise RuntimeError("storage first-copy differs")
    result = dict(state="FIRST_STORAGE_CHECK_SMALL_COPY_PENDING_ACCEPTANCE", task_id=task,
                  source_task=worker.TASK, node=NODE, original=target.relative_to(LOCAL).as_posix(), original_bytes=len(body),
                  original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
                  scientific_acceptance=False)
    save("first_copy", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("install","submit","collect"))
    args = parser.parse_args()
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project root required")
        require_reviews()
        result = {"install":install, "submit":submit, "collect":collect}[args.phase]()
        code = 0
    except Exception as exc:
        result = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
        code = 2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    if result["state"] != source.NOT_TERMINAL:
        save(args.phase+".disposition", result)
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
