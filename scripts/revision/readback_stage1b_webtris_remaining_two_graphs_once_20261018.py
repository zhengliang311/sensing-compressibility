"""First original completes for the two newly terminal WebTRIS graph views."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import pull_hpc_files_nonoverwriting as pull

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_webtris_remaining_two_graph_readback_20261018_r1"
DISPATCH = LOCAL / "logs/stage1b_webtris_traffic_graph_dispatch_20261018_r1"
QUEUE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
TARGETS = (("t8397", "full_training", "node001", 743, 4032, 6),
           ("t8399", "train4w_hold2w", "node001", 746, 2688, 4))
DESTINATIONS = {task: "logs/stage1b_webtris_" + task + "_graph_original_20261018_r1" for task, *_ in TARGETS}
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_name,token=sys.argv[1:6]
allowed={'t8397':('full_training','node001',743,4032,6),'t8399':('train4w_hold2w','node001',746,2688,4)}
expected=allowed.get(task)
if expected is None or expected[:2]!=(view,node):raise RuntimeError('new WebTRIS two-target scope differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new WebTRIS fitting original host/account differs')
exit_path=pathlib.Path(exit_name)
if not exit_path.is_file() or exit_path.stat().st_size>4096:raise RuntimeError('original exit absent or exceeds bound')
fields=exit_path.read_text().strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=0:raise RuntimeError('original exit identity or success differs')
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
output=root+'/data/stage1b_webtris_traffic_graph_20261018_r1__'+view
path=pathlib.Path(output)/'complete.json';size=path.stat().st_size
if not 0<size<=65536:raise RuntimeError('new WebTRIS fitting complete exceeds fixed64KiB bound')
raw=path.read_bytes()
if len(raw)!=size:raise RuntimeError('new WebTRIS fitting complete changed during bounded read')
value=json.loads(raw)
if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'))!=(
    'stage1b_webtris_traffic_training_graph_20261018_r1','TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY',view,task,node,1004,1008):
    raise RuntimeError('new WebTRIS fitting complete identity differs')
source=root+'/data/stage1b_webtris_m25_training_boundary_20261017_r1/'+view
shared=root+'/code_snapshots/stage1b_epa_air_graph_20261017_r1/scripts/revision/'
bindings=dict(source_view=source,source_manifest=source+'/manifest.json',
    source_model_input=source+'/train_model_input_centered_log1p.npy',raw_observation_mask=source+'/train_observed.npy',
    source_unit='vehicles_per_15_minute_reporting_interval',scale_id='webtris_m25_L0',
    traffic_estimator_source=shared+'webtris_12week_cache.py',node_math_source=shared+'stage2_actionable_node_bandwidth.py')
if any(value.get(key)!=expected_value for key,expected_value in bindings.items()):
    raise RuntimeError('new WebTRIS fitting original source/unit/math binding differs')
if any(value.get(key) is not False for key in ('held_block_read','validation_or_future_read',
    'source_boundary_reaccepted_or_modified','complete_stage1b_mechanism','stage2_prediction_or_budget_selection')):
    raise RuntimeError('new WebTRIS fitting-only scope differs')
summary=value.get('summary',{});n,rows,weeks=expected[2:]
if (summary.get('physical_node_count'),summary.get('fitting_rows'),summary.get('mi_rows'),summary.get('granger_rows'),
    summary.get('sampling_minutes'),summary.get('granger_lag_samples'),summary.get('granger_lag_minutes'),summary.get('weekly_slice_count'))!=(
    n,rows,rows,rows,15,3,45,weeks):raise RuntimeError('new WebTRIS fitting physical/time axis differs')
print(json.dumps(dict(task_id=task,node=node,view=view,uid=1004,gid=1008,original_exit_code=0,
    original_exit_identity_matches=True,original_finished_epoch=float(fields[1]),remote_path=str(path),
    bytes=size,sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii'),
    arrays_or_future_payloads_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def terminal_targets():
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    targets = []
    for task_id, view, node, nodes, rows, weeks in TARGETS:
        output = ROOT + "/data/stage1b_webtris_traffic_graph_20261018_r1__" + view
        receipt = json.loads(Path(str(DISPATCH) + ".submission_" + view + "_receipt.json").read_text(encoding="utf-8"))
        if (receipt.get("task_id"), receipt.get("view"), receipt.get("output")) != (task_id, view, output):
            raise RuntimeError("sole original WebTRIS fitting receipt differs")
        matches = [task for task in queue["tasks"] if task.get("id") == task_id]
        if len(matches) != 1:
            raise RuntimeError("exact original WebTRIS fitting task unavailable")
        task = matches[0]
        if (task.get("status"), task.get("exit_code"), task.get("node"), task.get("signature")) != (
                "done", 0, node, "sensing-compressibility/webtris-traffic-stage1b-20261018-r1/" + view):
            raise RuntimeError("both exact cached WebTRIS done0 candidates required before intent or Session")
        if not task.get("exit_status_path") or not task.get("exit_status_token"):
            raise RuntimeError("original WebTRIS fitting launch/exit identity missing")
        targets.append((task, view, output))
    return targets


def decode_original(observed, task, view, output):
    if (observed.get("task_id"), observed.get("node"), observed.get("view"), observed.get("uid"), observed.get("gid"),
            observed.get("original_exit_code"), observed.get("original_exit_identity_matches"),
            observed.get("arrays_or_future_payloads_read"), observed.get("remote_path")) != (
            task["id"], task["node"], view, 1004, 1008, 0, True, False, output + "/complete.json"):
        raise RuntimeError("new WebTRIS original fitting task/view/exit/path scope differs")
    raw = base64.b64decode(observed["data_base64"], validate=True)
    if not 0 < observed["bytes"] <= 65536 or len(raw) != observed["bytes"]:
        raise RuntimeError("new WebTRIS original transfer byte count differs")
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_NEW_WEBTRIS_TWO_FITTING_GRAPH_READBACK_ONLY", targets=TARGETS,
            destinations=DESTINATIONS, original_bytes_per_file_max=65536, response_bytes_max=131072,
            remote_requests=0, scientific_acceptance=False), sort_keys=True))
        return 0
    report, code = dict(state="NEW_WEBTRIS_TWO_ORIGINALS_PENDING", completed=[], scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve() or any((LOCAL / path).exists() for path in DESTINATIONS.values()):
            raise RuntimeError("canonical cwd and two unused destinations required")
        targets = terminal_targets()
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=TARGETS, destinations=DESTINATIONS,
            original_bytes_per_file_max=65536, response_bytes_max=131072, sftp=False))
        keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
        with KeyObservationSession(keys) as connection:
            for task, view, output in targets:
                reply = connection.node(task["node"], transport.python_command(SOURCE, task["node"], task["id"], view,
                    task["exit_status_path"], task["exit_status_token"], environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
                save(task["id"] + "_result", dict(selected_gateway=connection.selected_gateway,
                    returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 131072:
                    raise RuntimeError("new WebTRIS terminal capture incomplete; stop all further remote action")
                observed = json.loads(reply.stdout)
                raw = decode_original(observed, task, view, output)
                destination = DESTINATIONS[task["id"]]
                spec = pull.make_spec(remote_path=observed["remote_path"], local_path=destination + "/complete.json",
                    expected_sha256=observed["sha256"], expected_bytes=observed["bytes"], repo_root=LOCAL,
                    origin="new WebTRIS fitting complete through one exact-node SSH response")
                temporary = pull.create_owned_temp(spec.local_path, LOCAL)
                try:
                    with temporary.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report["completed"].append(dict(task=task["id"], view=view, node=task["node"],
                    original_exit_code=0, bytes=len(raw), destination=destination))
        report.update(state="TWO_NEW_ORIGINAL_WEBTRIS_FITTING_COMPLETES_COPIED_BYTE_VERIFIED_ONLY",
            original_files=2, original_bytes=sum(item["bytes"] for item in report["completed"]),
            arrays_or_future_payloads_read=False, retired_t8398_observed=False)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
