"""First small originals for the complete WebTRIS L2 stable-L5 case only."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_missing_three_scales_once_20261020_r2 as dispatch
import readback_stage1_l5_missing_three_scales_once_20261020_r2 as original_scope

CASE = "webtris_l2"
IDS = tuple("t" + str(number) for number in range(12277, 12287))
BASE = dispatch.LOCAL / "logs/stage1_l5_webtris_l2_complete_case_readback_20261020_r3"
DESTINATION = dispatch.LOCAL / "logs/stage1_l5_webtris_l2_complete_case_originals_20261020_r3"
SOURCE = original_scope.SOURCE  # Same bounded original exit/token and complete schema.


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def coordinates():
    """The ten actual original coordinates, not a new L5 design or decomposition."""
    rows = [("l5_alone", "L5", 1.0)]
    for role, subset in (("best_l1_l4_plus_l5", "L1+L2+L3+L4+L5"),
                         ("l2_plus_l5", "L2+L5"), ("l1_l2_plus_l5", "L1+L2+L5")):
        rows.extend((role, subset, omega) for omega in (1.0, 5.0, 10.0))
    result = []
    for role, subset, omega in rows:
        slug = subset.replace("+", "_") + "__w" + format(omega, "g")
        result.append(dict(case=CASE, scale_id="webtris_all_active_L2", role=role, subset=subset, omega=omega,
            key=CASE + "__" + slug,
            output=dispatch.ROOT + "/data/" + dispatch.NAME + "__" + CASE + "__" + slug))
    return result


def fixed_targets():
    config = dispatch.worker.read_config(dispatch.CONFIG)
    targets = coordinates()
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    all_receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    tasks = [item for item in prepared["tasks"] if item["target"]["case"] == CASE]
    receipts = [item for item in all_receipts if item["target"]["case"] == CASE]
    if (prepared.get("state") != "THIRTY_THREE_NATURAL_L5_TASKS_PREPARED_NOT_SUBMITTED"
            or prepared.get("config") != config
            or [target for target in prepared["targets"] if target["case"] == CASE] != targets
            or len(tasks) != 10 or len(receipts) != 10
            or tuple(item.get("task_id") for item in receipts) != IDS
            or config["epsilons"] != [.05, .1, .2, .5]
            or config["cases"][CASE]["expected_natural_shards"] != 10):
        raise RuntimeError("ten sole actual WebTRIS L2 L5 coordinates and receipts required")
    for target, receipt, task in zip(targets, receipts, tasks):
        nodes = task["allowed_nodes"]
        if (not nodes or any(node not in dispatch.NODES for node in nodes)
                or task != dispatch.task(target, nodes, config)
                or {key: receipt.get(key) for key in task} != task
                or receipt.get("state") != "NATURAL_L5_TASK_SUBMITTED_NOT_ACCEPTED"
                or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("WebTRIS sole receipt differs from its original prepared coordinate")
    return config, targets, receipts, tasks


def candidates():
    config, targets, receipts, tasks = fixed_targets()
    records = dispatch.shared.records.exact_queue_records(list(IDS))
    selected, all_terminal = [], True
    for target, receipt, original in zip(targets, receipts, tasks):
        task = records[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cwd"), task.get("cmd")) != (
                receipt["task_id"], original["signature"], dispatch.ROOT, original["command"]):
            raise RuntimeError("WebTRIS original queue task/command differs")
        if task.get("status") not in ("done", "failed"):
            all_terminal = False
        elif (task.get("node") not in original["allowed_nodes"] or any(
                not isinstance(task.get(key), str) or not task[key]
                for key in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("WebTRIS original node/exit/token/log binding missing")
        selected.append((receipt, task))
    return (config, selected) if all_terminal else None


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError("canonical cwd and exclusive unused WebTRIS original destination required")
    if any((original_scope.DESTINATION / target["key"] / "complete.json").exists() for target in coordinates()):
        raise RuntimeError("a WebTRIS original was already copied; do not repeat its readback")
    result = candidates()
    if result is None:
        return dict(state="WEBTRIS_L2_TEN_L5_TASKS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    config, selected = result
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", case=CASE, task_ids=list(IDS),
        targets=[dict(task_id=task["id"], node=task["node"], target=receipt["target"]) for receipt, task in selected],
        files_per_task=1, bytes_per_file_max=16384, arrays_read=False, new_hashes=False,
        all33_scope_replayed=False, tamu_results_reinterpreted=False, global_count_promotion=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            target = receipt["target"]
            command = dispatch.shared.transport.python_command(SOURCE, task["node"], task["id"],
                task["exit_status_path"], task["exit_status_token"], task["log_path"], target["output"],
                json.dumps(target), json.dumps(config["cases"][CASE]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(target["key"] + "_result", dict(selected_gateway=session.selected_gateway,
                returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("WebTRIS selected request incomplete; no later request or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("uid"),
                    observed.get("gid"), observed.get("arrays_read"), observed.get("original_exit_identity_matches")) != (
                    task["id"], task["node"], target["key"], 1004, 1008, False, True):
                raise RuntimeError("WebTRIS retained original scope differs")
            fields = observed.get("original_exit", "").strip().split("\t")
            if (len(fields) != 3 or fields[2] != task["exit_status_token"]
                    or int(fields[0]) != observed.get("original_exit_code")):
                raise RuntimeError("WebTRIS retained original exit/token differs")
            if observed["original_exit_code"] != 0:
                save(target["key"] + "_failure", observed)
                raise RuntimeError("WebTRIS original exit nonzero; retained and later requests held")
            if observed.get("state") != "L5_SMALL_ORIGINAL_CAPTURED_ONLY":
                raise RuntimeError("WebTRIS original small capture state differs")
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (not 0 < len(body) <= 16384 or len(body) != observed["bytes"]
                    or observed["remote_path"] != target["output"] + "/complete.json"):
                raise RuntimeError("WebTRIS original bounded bytes/path differs")
            directory = DESTINATION / target["key"]
            directory.mkdir(parents=True)
            path = directory / "complete.json"
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("WebTRIS first small original copy differs")
            originals.append(dict(key=target["key"], case=CASE, task_id=task["id"], node=task["node"], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    report = dict(state="WEBTRIS_L2_TEN_L5_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE", case=CASE,
        task_ids=list(IDS), originals=originals, bytes=sum(item["bytes"] for item in originals), arrays_read=False,
        new_hashes=False, all33_scope_replayed=False, tamu_results_reinterpreted=False,
        scientific_acceptance=False, global_count_promotion=False)
    save("disposition", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit new WebTRIS ten-original scope execute required")
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_WEBTRIS_L5_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
