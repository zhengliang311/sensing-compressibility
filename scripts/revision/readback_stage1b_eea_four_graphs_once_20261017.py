"""One terminal complete.json request per new EEA graph task; no array access."""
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
BASE = LOCAL / "logs/stage1b_eea_four_graphs_readback_20261017_r1"
DISPATCH = LOCAL / "logs/stage1b_eea_air_graph_dispatch_20261017_r1"
DESTINATION = "logs/stage1b_eea_four_graph_originals_20261017_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
TARGETS = (("full_training", "t7273", "node004"), ("train2018_hold2019", "t7274", "node005"),
           ("train2018_2019_hold2020", "t7275", "node005"), ("train2018_2020_hold2021", "t7276", "node004"))
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_name,token,output=sys.argv[1:7]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new EEA graph original host/account differs')
exit_path=pathlib.Path(exit_name)
if not exit_path.is_file() or exit_path.stat().st_size>4096:raise RuntimeError('original exit absent or exceeds bound')
fields=exit_path.read_text().strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=0:raise RuntimeError('original exit identity or success differs')
path=pathlib.Path(output)/'complete.json'
size=path.stat().st_size
if not 0<size<=32768:raise RuntimeError('new EEA graph complete exceeds small-file bound')
raw=path.read_bytes()
if len(raw)!=size:raise RuntimeError('new EEA graph complete changed during its bounded read')
value=json.loads(raw)
if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'))!=(
    'stage1b_eea_air_training_graph_20261017_r1','TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY',view,task,node,1004,1008):
    raise RuntimeError('new EEA original complete identity differs')
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
source=root+'/data/stage1b_eea_germany_calendar_boundary_20261017_r1/'+view
bindings=dict(source_view=source,source_manifest=source+'/manifest.json',
    raw_observation_mask=source+'/train_observed.npy',source_model_z=source+'/train_model_input_z.npy',
    scale_id='eea_hourly_pm25_germany_L0',source_unit='ug/m3',
    common_air_math_source=root+'/code_snapshots/stage1b_epa_air_graph_20261017_r1/stage1b_epa_air_graph_adapter_20261017.py',
    policy_scope='new_common_air_training_policy_not_old_EEA_graph_reproduction')
if any(value.get(key)!=expected for key,expected in bindings.items()):
    raise RuntimeError('new EEA original source view/unit/common-math binding differs')
if any(value.get(key) is not False for key in ('held_block_read','validation_or_future_read',
    'source_boundary_reaccepted_or_modified','complete_stage1b_mechanism','stage2_prediction_or_budget_selection')):
    raise RuntimeError('new EEA fitting-only scope differs')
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
    queue = json.loads(Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json").read_text())
    targets = []
    for view, task_id, node in TARGETS:
        receipt = json.loads(Path(str(DISPATCH) + ".submission_" + view + "_receipt.json").read_text())
        output = ROOT + "/data/stage1b_eea_air_graph_20261017_r1__" + view
        if (receipt.get("task_id"), receipt.get("view"), receipt.get("output")) != (task_id, view, output):
            raise RuntimeError("sole EEA view submission receipt differs")
        matches = [task for task in queue["tasks"] if task.get("id") == task_id]
        if len(matches) != 1:
            raise RuntimeError("exact EEA graph task unavailable")
        task = matches[0]
        if (task.get("status"), task.get("exit_code"), task.get("node"), task.get("signature")) != (
                "done", 0, node, "sensing-compressibility/eea-air-stage1b-20261017-r1/" + view):
            raise RuntimeError("four exact original EEA terminal candidates required before intent or Session")
        if not task.get("exit_status_path") or not task.get("exit_status_token"):
            raise RuntimeError("original EEA launch/exit identity missing")
        targets.append((view, task, output))
    return targets


def decode_original(observed, view, task, output):
    if (observed.get("task_id"), observed.get("node"), observed.get("view"), observed.get("uid"), observed.get("gid"),
            observed.get("original_exit_code"), observed.get("original_exit_identity_matches"),
            observed.get("arrays_or_future_payloads_read"), observed.get("remote_path")) != (
            task["id"], task["node"], view, 1004, 1008, 0, True, False, output + "/complete.json"):
        raise RuntimeError("new EEA original task/view/exit/path scope differs")
    raw = base64.b64decode(observed["data_base64"], validate=True)
    if not 0 < observed["bytes"] <= 32768 or len(raw) != observed["bytes"]:
        raise RuntimeError("new EEA original transfer byte count differs")
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_NEW_EEA_FOUR_GRAPH_READBACK_SCOPE_ONLY", targets=TARGETS,
             destination=DESTINATION, original_bytes_per_file_max=32768, response_bytes_max=65536,
             remote_requests=0), sort_keys=True))
        return 0
    report = dict(state="NEW_EEA_FOUR_GRAPH_ORIGINALS_PENDING", completed=[], scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve() or (LOCAL / DESTINATION).exists():
            raise RuntimeError("canonical cwd and unused destination required")
        targets = terminal_targets()
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=TARGETS, destination=DESTINATION,
                            original_bytes_per_file_max=32768, sftp=False))
        keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
        with KeyObservationSession(keys) as connection:
            for view, task, output in targets:
                reply = connection.node(task["node"], transport.python_command(SOURCE, task["node"], task["id"], view,
                    task["exit_status_path"], task["exit_status_token"], output,
                    environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
                save(view + "_result", dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                                           stdout=reply.stdout, stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                    raise RuntimeError("new EEA terminal capture incomplete; stop all later remote action")
                observed = json.loads(reply.stdout)
                raw = decode_original(observed, view, task, output)
                spec = pull.make_spec(remote_path=observed["remote_path"],
                    local_path=DESTINATION + "/" + view + "__complete.json",
                    expected_sha256=observed["sha256"], expected_bytes=observed["bytes"],
                    repo_root=LOCAL, origin="new EEA terminal complete through one exact-node SSH response")
                temporary = pull.create_owned_temp(spec.local_path, LOCAL)
                try:
                    with temporary.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report["completed"].append(dict(view=view, task_id=task["id"], node=task["node"],
                                                original_exit_code=0, bytes=len(raw)))
        report.update(state="FOUR_ORIGINAL_EEA_GRAPH_COMPLETES_COPIED_BYTE_VERIFIED_ONLY",
                      original_files=4, original_bytes=sum(item["bytes"] for item in report["completed"]),
                      arrays_or_future_payloads_read=False, destination=DESTINATION)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_LATER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
