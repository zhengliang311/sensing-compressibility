"""Two new WebTRIS held-diagnostic originals; terminal admission precedes consumption."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_webtris_fixed_basis_held_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / "logs/stage1b_webtris_fixed_basis_held_readback_20261018_r1"
DESTINATION = "logs/stage1b_webtris_fixed_basis_held_originals_20261018_r1"
TARGETS = (("train2w_hold2w", "t8439", 73), ("train4w_hold2w", "t8440", 109))
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_name,token,output=sys.argv[1:7]
allowed={'train2w_hold2w':('t8439',73,749,'t8398'),'train4w_hold2w':('t8440',109,746,'t8399')}
expected=allowed.get(view)
if expected is None or expected[0]!=task:raise RuntimeError('new WebTRIS diagnostic tuple differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new WebTRIS diagnostic original host/account differs')
exit_path=pathlib.Path(exit_name)
if not exit_path.is_file() or exit_path.stat().st_size>4096:raise RuntimeError('original exit absent or exceeds bound')
fields=exit_path.read_text().strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=0:raise RuntimeError('original diagnostic exit0/token differs')
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
if output!=root+'/data/stage1b_webtris_fixed_basis_held_operational_20261018_r1__'+view:raise RuntimeError('new diagnostic output differs')
path=pathlib.Path(output)/'complete.json';size=path.stat().st_size
if not 0<size<=16384:raise RuntimeError('new WebTRIS diagnostic complete exceeds16KiB')
raw=path.read_bytes()
if len(raw)!=size:raise RuntimeError('new WebTRIS diagnostic complete changed during read')
value=json.loads(raw)
if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'))!=(
 'stage1b_webtris_fixed_basis_held_operational_20261018_r1','FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY',view,task,node,1004,1008):
    raise RuntimeError('new WebTRIS diagnostic identity differs')
source=root+'/data/stage1b_webtris_m25_training_boundary_20261017_r1/'+view
graph=root+'/data/stage1b_webtris_traffic_graph_20261018_r1__'+view
bindings=dict(scale_id='webtris_m25_L0',source_unit='vehicles_per_15_minute_reporting_interval',
 model_input_unit='log1p_of_vehicles_per_15_minute_reporting_interval',fixed_K=expected[1],physical_nodes=expected[2],
 supplied_basis_columns=expected[2],held_rows=1344,sampling_minutes=15,original_fitting_graph_task=expected[3],
 original_graph_complete=graph+'/complete.json',centering='subtract_existing_fitted_analysis_center_model_input_only',
 shared_scoring_math_source=root+'/code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py')
if any(value.get(key)!=wanted for key,wanted in bindings.items()):raise RuntimeError('new WebTRIS diagnostic rank/axis/source/unit differs')
if value.get('input_paths')!=dict(held_model_input_centered_log1p=source+'/held_training_model_input_centered_log1p.npy',
 original_observation_mask=source+'/held_training_observed.npy',basis=graph+'/node_basis.npy',
 fitted_analysis_center_model_input=graph+'/analysis_center_model_input.npy'):
    raise RuntimeError('new WebTRIS held/basis/fitted-center paths differ')
if any(value.get(key) is not False for key in ('basis_refit','K_reselected','held_mean_reestimated',
 'raw_latent_signal_energy_claimed','confidence_interval_or_random_control','complete_stage1b_mechanism',
 'detector_quantity_or_service_performance','old_graph_scientific_acceptance_repeated','validation_or_future_read')):
    raise RuntimeError('new WebTRIS diagnostic-only scope differs')
print(json.dumps(dict(task=task,node=node,view=view,uid=1004,gid=1008,exit0=True,token_matches=True,
 original_finished_epoch=float(fields[1]),remote_path=str(path),bytes=size,sha256=hashlib.sha256(raw).hexdigest(),
 data_base64=base64.b64encode(raw).decode('ascii'),arrays_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def candidates():
    queue = json.loads((dispatch.STATE / "queue.json").read_text(encoding="utf-8"))
    found = []
    for view, task_id, rank in TARGETS:
        receipt = json.loads(Path(str(dispatch.BASE) + ".submission_" + view + "_receipt.json").read_text(encoding="utf-8"))
        if (receipt.get("view"), receipt.get("task_id"), receipt.get("fixed_K"), receipt.get("output")) != (
                view, task_id, rank, dispatch.OUTPUTS[view]):
            raise RuntimeError("sole original WebTRIS diagnostic receipt differs")
        matches = [task for task in queue["tasks"] if task.get("id") == task_id]
        if len(matches) != 1 or matches[0].get("signature") != dispatch.SIGNATURE + view:
            raise RuntimeError("exact WebTRIS diagnostic queue identity differs")
        task = matches[0]
        if (task.get("status"), task.get("exit_code")) != ("done", 0):
            return None
        if task.get("node") not in dispatch.NODES or not task.get("exit_status_path") or not task.get("exit_status_token"):
            raise RuntimeError("WebTRIS diagnostic original node/launch/exit identity absent")
        found.append((view, task))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    report, code = dict(state="NEW_WEBTRIS_HELD_ORIGINALS_PENDING", completed=[], remote_requests=0, scientific_acceptance=False), 2
    try:
        if not args.execute:
            print(json.dumps(dict(state="LOCAL_WEBTRIS_HELD_READBACK_SCOPE_ONLY", targets=TARGETS,
                destination=DESTINATION, maximum_requests=2, original_bytes_max_each=16384, response_bytes_max=32768)))
            return 0
        if Path.cwd().resolve() != dispatch.LOCAL.resolve() or (dispatch.LOCAL / DESTINATION).exists():
            raise RuntimeError("canonical cwd and new destination required")
        ready = candidates()
        if ready is None:
            print(json.dumps(dict(state="LOCAL_NOT_ALL_DONE0_NO_INTENT_OR_SESSION")))
            return 2
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=TARGETS, destination=DESTINATION,
            maximum_requests=2, original_bytes_max_each=16384, response_bytes_max=32768, sftp=False))
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with dispatch.KeyObservationSession(keys) as session:
            for view, task in ready:
                output = dispatch.OUTPUTS[view]
                command = dispatch.transport.python_command(SOURCE, task["node"], task["id"], view,
                    task["exit_status_path"], task["exit_status_token"], output, environment={"PYTHONDONTWRITEBYTECODE": "1"})
                report["remote_requests"] += 1
                reply = session.node(task["node"], command, timeout=45)
                save(view + "_result", dict(selected_gateway=session.selected_gateway,
                    returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 32768:
                    raise RuntimeError("new WebTRIS diagnostic capture incomplete; no later request/replay")
                observed = json.loads(reply.stdout)
                if (observed.get("task"), observed.get("node"), observed.get("view"), observed.get("uid"), observed.get("gid"),
                        observed.get("exit0"), observed.get("token_matches"), observed.get("arrays_read"), observed.get("remote_path")) != (
                        task["id"], task["node"], view, 1004, 1008, True, True, False, output + "/complete.json"):
                    raise RuntimeError("new WebTRIS original diagnostic transfer identity differs")
                raw = base64.b64decode(observed["data_base64"], validate=True)
                if not 0 < observed["bytes"] <= 16384 or len(raw) != observed["bytes"]:
                    raise RuntimeError("new WebTRIS diagnostic original byte count differs")
                spec = pull.make_spec(remote_path=observed["remote_path"], local_path=DESTINATION + "/" + view + "__complete.json",
                    expected_sha256=observed["sha256"], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
                    origin="new WebTRIS held diagnostic original through sole exact-node SSH response")
                temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
                try:
                    with temporary.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, dispatch.LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report["completed"].append(dict(task=task["id"], view=view, node=task["node"], bytes=len(raw), original_exit0=True))
        report.update(state="TWO_NEW_WEBTRIS_HELD_COMPLETES_FIRST_COPY_BYTE_VERIFIED_ONLY", destination=DESTINATION,
            original_files=2, original_bytes=sum(item["bytes"] for item in report["completed"]), scientific_acceptance=False)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
