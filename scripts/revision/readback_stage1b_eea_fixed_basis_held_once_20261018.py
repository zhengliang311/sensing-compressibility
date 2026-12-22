"""New EEA three-fold diagnostic originals only; no arrays or graph revalidation."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_eea_fixed_basis_held_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / "logs/stage1b_eea_fixed_basis_held_readback_20261018_r1"
DEST = "logs/stage1b_eea_fixed_basis_held_originals_20261018_r1"
TARGETS = tuple(zip(dispatch.VIEWS, ("t8386", "t8387", "t8388")))
REMOTE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,view,exit_path,token,output=sys.argv[1:7]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EEA diagnostic host/account differs')
exit_path=pathlib.Path(exit_path)
if not exit_path.is_file() or exit_path.stat().st_size>4096:raise RuntimeError('EEA original exit absent/oversized')
fields=exit_path.read_text().strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=0:raise RuntimeError('EEA original exit0/token differs')
path=pathlib.Path(output)/'complete.json';size=path.stat().st_size
if not 0<size<=16384:raise RuntimeError('EEA diagnostic complete exceeds16KiB')
raw=path.read_bytes()
if len(raw)!=size:raise RuntimeError('EEA diagnostic complete changed during read')
value=json.loads(raw)
if (value.get('schema'),value.get('state'),value.get('view'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'),value.get('scale_id'),value.get('source_unit'))!=(
 'stage1b_eea_fixed_basis_held_operational_20261018_r1','FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY',view,task,node,1004,1008,'eea_hourly_pm25_germany_L0','ug/m3'):
    raise RuntimeError('EEA new complete identity/schema/unit differs')
if any(value.get(key) is not False for key in ('basis_refit','K_reselected','held_mean_reestimated','raw_latent_signal_energy_claimed','confidence_interval_or_random_control','complete_stage1b_mechanism','detector_quantity_or_service_performance','old_graph_scientific_acceptance_repeated','validation_or_future_read')):
    raise RuntimeError('EEA diagnostic-only scope differs')
print(json.dumps(dict(task=task,node=node,view=view,uid=1004,gid=1008,exit0=True,token_matches=True,
 original_finished_epoch=float(fields[1]),bytes=size,sha256=hashlib.sha256(raw).hexdigest(),
 data_base64=base64.b64encode(raw).decode('ascii'),arrays_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def candidates():
    queue = json.loads(dispatch.QUEUE.read_text(encoding="utf-8"))
    found = []
    for view, task_id in TARGETS:
        receipt = json.loads(Path(str(dispatch.BASE) + ".submission_" + view + "_receipt.json").read_text(encoding="utf-8"))
        if (receipt.get("view"), receipt.get("task_id"), receipt.get("output")) != (view, task_id, dispatch.OUTPUTS[view]):
            raise RuntimeError("EEA sole diagnostic receipt differs")
        tasks = [task for task in queue["tasks"] if task.get("id") == task_id]
        if len(tasks) != 1 or tasks[0].get("signature") != "sensing-compressibility/eea-fixed-basis-held-20261018-r1/" + view:
            raise RuntimeError("EEA exact diagnostic queue identity differs")
        task = tasks[0]
        if (task.get("status"), task.get("exit_code")) != ("done", 0):
            return None
        if task.get("node") not in dispatch.NODES or not task.get("exit_status_path") or not task.get("exit_status_token"):
            raise RuntimeError("EEA original diagnostic launch identity absent")
        found.append((view, task))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    report = dict(state="EEA_HELD_ORIGINALS_PENDING", completed=[], remote_requests=0, scientific_acceptance=False)
    code = 2
    try:
        if not args.execute:
            print(json.dumps(dict(state="LOCAL_EEA_HELD_READBACK_SCOPE_ONLY", targets=TARGETS, destination=DEST,
                                  maximum_requests=3, original_bytes_max_each=16384)))
            return 0
        if Path.cwd().resolve() != dispatch.LOCAL.resolve() or (dispatch.LOCAL / DEST).exists():
            raise RuntimeError("canonical cwd/new destination required")
        ready = candidates()
        if ready is None:
            print(json.dumps(dict(state="LOCAL_NOT_ALL_DONE0_NO_INTENT_OR_SESSION")))
            return 2
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=TARGETS, destination=DEST, maximum_requests=3, bytes_max_each=16384))
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with dispatch.KeyObservationSession(keys) as session:
            for view, task in ready:
                output = dispatch.OUTPUTS[view]
                command = dispatch.transport.python_command(REMOTE, task["node"], task["id"], view,
                    task["exit_status_path"], task["exit_status_token"], output, environment={"PYTHONDONTWRITEBYTECODE": "1"})
                report["remote_requests"] += 1
                reply = session.node(task["node"], command, timeout=45)
                save(view + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                    raise RuntimeError("EEA selected request incomplete; no later request/replay")
                value = json.loads(reply.stdout)
                if (value.get("task"), value.get("view"), value.get("node"), value.get("uid"), value.get("gid"), value.get("exit0"), value.get("token_matches"), value.get("arrays_read")) != (task["id"], view, task["node"], 1004, 1008, True, True, False):
                    raise RuntimeError("EEA returned original identity/scope differs")
                raw = base64.b64decode(value["data_base64"], validate=True)
                if not 0 < value["bytes"] <= 16384 or len(raw) != value["bytes"]:
                    raise RuntimeError("EEA original byte count differs")
                spec = pull.make_spec(remote_path=output + "/complete.json", local_path=DEST + "/" + view + "__complete.json",
                    expected_sha256=value["sha256"], expected_bytes=value["bytes"], repo_root=dispatch.LOCAL, origin="new EEA held original through one exact-node response")
                temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
                try:
                    with temporary.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temporary, spec, len(raw))
                    pull.install_exclusively(temporary, spec, dispatch.LOCAL)
                finally:
                    temporary.unlink(missing_ok=True)
                report["completed"].append(dict(view=view, task=task["id"], node=task["node"], bytes=len(raw), original_exit0=True))
        report.update(state="THREE_NEW_EEA_HELD_COMPLETES_FIRST_COPY_BYTE_VERIFIED_ONLY", destination=DEST,
                      original_files=3, original_bytes=sum(item["bytes"] for item in report["completed"]))
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_LATER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
