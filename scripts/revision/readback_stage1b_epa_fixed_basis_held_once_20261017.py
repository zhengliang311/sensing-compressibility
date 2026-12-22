"""Three new EPA diagnostic completes only; original exit first, no arrays."""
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
BASE = LOCAL / "logs/stage1b_epa_fixed_basis_held_readback_20261017_r1"
DISPATCH = LOCAL / "logs/stage1b_epa_fixed_basis_held_dispatch_20261017_r1"
DESTINATION = "logs/stage1b_epa_fixed_basis_held_originals_20261017_r1"
QUEUE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
TARGETS = (("train2018_hold2019", "t7309"), ("train2018_2019_hold2020", "t7310"),
           ("train2018_2020_hold2021", "t7311"))
VIEWS = tuple(view for view, task_id in TARGETS)
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_name,token,output=sys.argv[1:7]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new EPA diagnostic original host/account differs')
exit_path=pathlib.Path(exit_name)
if not exit_path.is_file() or exit_path.stat().st_size>4096:raise RuntimeError('original exit absent or exceeds bound')
fields=exit_path.read_text().strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=0:raise RuntimeError('original exit identity or exit0 differs')
path=pathlib.Path(output)/'complete.json';size=path.stat().st_size
if not 0<size<=16384:raise RuntimeError('new diagnostic complete exceeds16KiB scope')
raw=path.read_bytes()
if len(raw)!=size:raise RuntimeError('new diagnostic complete changed during bounded read')
value=json.loads(raw)
if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'))!=(
 'stage1b_epa_fixed_basis_held_operational_20261017_r1','FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY',view,task,node,1004,1008):
    raise RuntimeError('new original diagnostic task/view/node/schema differs')
facts={'train2018_hold2019':(97,81,8760,'t7162'),'train2018_2019_hold2020':(94,81,8784,'t7163'),
       'train2018_2020_hold2021':(88,74,8760,'t7164')}
if (value.get('physical_nodes'),value.get('fixed_K'),value.get('held_rows'),value.get('original_fitting_graph_task'))!=facts[view]:
    raise RuntimeError('new diagnostic fixed-fold metadata differs')
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
boundary=root+'/data/stage1b_epa_california_calendar_boundary_20261017_r1/'+view
graph=root+'/data/stage1b_epa_air_graph_20261017_r1__'+view
expected_paths=dict(held_model_z=boundary+'/held_training_model_input_z.npy',
 original_observation_mask=boundary+'/held_training_observed.npy',basis=graph+'/node_basis.npy',
 fitted_analysis_center_z=graph+'/analysis_center_z.npy')
if (value.get('input_paths')!=expected_paths or value.get('original_graph_complete')!=graph+'/complete.json'
 or value.get('source_unit')!='Micrograms/cubic meter (LC)' or value.get('scale_id')!='epa_hourly_pm25_california_L0'
 or value.get('centering')!='subtract_existing_fitted_analysis_center_z_only'
 or value.get('denominator')!='full_held_operational_input_energy_not_energy_in_supplied_modes'
 or value.get('mask_role')!='coverage_only_not_filled_values_as_truth'):
    raise RuntimeError('new diagnostic input/center/energy endpoint differs')
if any(value.get(key) is not False for key in ('basis_refit','K_reselected','held_mean_reestimated',
 'raw_latent_signal_energy_claimed','confidence_interval_or_random_control','complete_stage1b_mechanism',
 'detector_quantity_or_service_performance','old_graph_scientific_acceptance_repeated','validation_or_future_read')):
    raise RuntimeError('new operational-input diagnostic scope differs')
print(json.dumps(dict(task_id=task,node=node,view=view,uid=1004,gid=1008,original_exit_code=0,
 original_exit_identity_matches=True,original_finished_epoch=float(fields[1]),remote_path=str(path),bytes=size,
 sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii'),
 arrays_or_future_payloads_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def terminal_targets():
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    targets = []
    for view, task_id in TARGETS:
        receipt = json.loads(Path(str(DISPATCH) + ".submission_" + view + "_receipt.json").read_text(encoding="utf-8"))
        output = ROOT + "/data/stage1b_epa_fixed_basis_held_operational_20261017_r1__" + view
        if (receipt.get("task_id"), receipt.get("view"), receipt.get("output")) != (task_id, view, output):
            raise RuntimeError("fixed-fold sole new diagnostic submission receipt differs")
        matches = [task for task in queue["tasks"] if task.get("id") == task_id]
        if len(matches) != 1:
            raise RuntimeError("exact new diagnostic task unavailable")
        task = matches[0]
        if task.get("signature") != "sensing-compressibility/epa-fixed-basis-held-20261017-r1/" + view:
            raise RuntimeError("new diagnostic exact queue signature differs")
        if (task.get("status"), task.get("exit_code")) != ("done", 0):
            return None  # No intent, destination, disposition or Session is consumed while not all done0.
        if (task.get("node") not in tuple(f"node{i:03d}" for i in range(1, 7))
                or not task.get("exit_status_path") or not task.get("exit_status_token")):
            raise RuntimeError("new diagnostic original launch/exit identity missing")
        targets.append((view, task, output))
    return targets


def decode_original(observed, view, task, output):
    if (observed.get("task_id"), observed.get("node"), observed.get("view"), observed.get("uid"), observed.get("gid"),
            observed.get("original_exit_code"), observed.get("original_exit_identity_matches"),
            observed.get("arrays_or_future_payloads_read"), observed.get("remote_path")) != (
            task["id"], task["node"], view, 1004, 1008, 0, True, False, output + "/complete.json"):
        raise RuntimeError("new diagnostic original exit/task/view/path differs")
    raw = base64.b64decode(observed["data_base64"], validate=True)
    if not 0 < observed["bytes"] <= 16384 or len(raw) != observed["bytes"]:
        raise RuntimeError("new diagnostic original transfer size differs")
    return raw


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    report = dict(state="NEW_EPA_FIXED_BASIS_HELD_ORIGINALS_PENDING", completed=[],
                  remote_requests_attempted=0, scientific_acceptance=False)
    code = 2
    try:
        if not args.execute:
            print(json.dumps(dict(state="LOCAL_THREE_FIXED_FOLD_READBACK_SCOPE_ONLY", views=VIEWS,
                targets=TARGETS, task_ids="fixed IDs also bound to three sole new receipts", destination=DESTINATION,
                original_bytes_per_file_max=16384, response_bytes_max=65536, remote_requests=0), sort_keys=True))
            return 0
        if Path.cwd().resolve() != LOCAL.resolve() or (LOCAL / DESTINATION).exists():
            raise RuntimeError("canonical cwd and unused original destination required")
        targets = terminal_targets()
        if targets is None:
            report.update(state="LOCAL_CANDIDATES_NOT_ALL_DONE0_NO_INTENT_OR_SESSION")
            print(json.dumps(report, sort_keys=True))
            return 2
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", destination=DESTINATION,
            targets=[dict(view=view, task_id=task["id"], node=task["node"], output=output) for view, task, output in targets],
            original_bytes_per_file_max=16384, maximum_remote_requests=3, sftp=False))
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with KeyObservationSession(keys) as connection:
            for view, task, output in targets:
                report["remote_requests_attempted"] += 1
                reply = connection.node(task["node"], transport.python_command(SOURCE, task["node"], task["id"], view,
                    task["exit_status_path"], task["exit_status_token"], output,
                    environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
                save(view + "_result", dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                                           stdout=reply.stdout, stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                    raise RuntimeError("new diagnostic terminal request incomplete; stop all later remote action")
                observed = json.loads(reply.stdout)
                raw = decode_original(observed, view, task, output)
                spec = pull.make_spec(remote_path=observed["remote_path"], local_path=DESTINATION + "/" + view + "__complete.json",
                    expected_sha256=observed["sha256"], expected_bytes=observed["bytes"], repo_root=LOCAL,
                    origin="new EPA diagnostic original complete through one exact-node SSH response")
                temporary = pull.create_owned_temp(spec.local_path, LOCAL)
                try:
                    with temporary.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report["completed"].append(dict(view=view, task_id=task["id"], node=task["node"], original_exit_code=0, bytes=len(raw)))
        report.update(state="THREE_NEW_EPA_HELD_DIAGNOSTIC_COMPLETES_COPIED_BYTE_VERIFIED_ONLY", original_files=3,
            original_bytes=sum(item["bytes"] for item in report["completed"]), destination=DESTINATION,
            arrays_or_future_payloads_read=False)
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
