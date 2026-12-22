"""One WEBTRIS terminal request: original exit first, then five small JSON originals."""
from __future__ import annotations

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
BASE = LOCAL / "logs/stage1b_webtris_boundary_readback_20261017_r1"
RECEIPT = LOCAL / "logs/stage1b_webtris_boundary_dispatch_20261017_r1.receipt.json"
QUEUE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
SIGNATURE = "sensing-compressibility/webtris-m25-training-boundary-20261017-r1"
OUTPUT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_training_boundary_20261017_r1"
DESTINATION = "logs/stage1b_webtris_boundary_originals_20261017_r1"
RELATIVES = ("complete.json", "source_input_scope.json", "full_training/manifest.json",
             "train2w_hold2w/manifest.json", "train4w_hold2w/manifest.json")
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,exit_name,token=sys.argv[1:5]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('WebTRIS original exit node/account differs')
exit_path=pathlib.Path(exit_name)
if not exit_path.is_file() or exit_path.stat().st_size>4096:raise RuntimeError('WebTRIS original exit absent or exceeds bound')
parts=exit_path.read_text().strip().split('\t')
if len(parts)!=3:raise RuntimeError('original Scheduleurm three-field exit format differs')
code=int(parts[0]);finished=float(parts[1]);matched=parts[2]==token
if not matched or code!=0:raise RuntimeError('WebTRIS original exit token or exit0 differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_training_boundary_20261017_r1')
raw_source='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_raw_20261017_r1'
relatives=('complete.json','source_input_scope.json','full_training/manifest.json',
           'train2w_hold2w/manifest.json','train4w_hold2w/manifest.json')
files=[];total=0;complete=None
for relative in relatives:
    path=root/relative
    size=path.stat().st_size;total+=size
    if not 0<size<=16384 or total>32768:raise RuntimeError('WebTRIS original five JSONs exceed fixed byte scope')
    raw=path.read_bytes()
    if len(raw)!=size:raise RuntimeError('WebTRIS original JSON changed during its bounded read')
    value=json.loads(raw)
    if relative=='source_input_scope.json':
        if (not all(key in value for key in ('candidate_active_geolocated_m25','candidates_with_original_report',
                                            'missing_original_report_site_ids','parser_counts'))
                or value['candidates_with_original_report']!=complete['candidate_m25_stations_with_report']
                or len(value['missing_original_report_site_ids'])!=complete['missing_original_report_count']):
            raise RuntimeError('WebTRIS original source-input scope differs from its completion')
    else:
        if (value.get('schema')!='stage1b_webtris_m25_training_boundary_20261017_r1'
                or value.get('scale_id')!='webtris_m25_L0' or value.get('source')!=raw_source
                or value.get('source_unit')!='vehicles_per_15_minute_reporting_interval'
                or value.get('source_scope')!=str(root/'source_input_scope.json')
                or value.get('validation_or_future_volume_cells_numerically_parsed') is not False
                or value.get('old_full_window_completeness_or_interpolated_cache_used') is not False):
            raise RuntimeError('WebTRIS original training-only source/schema/scope differs')
        if relative=='complete.json':
            if (value.get('scheduler_task_id'),value.get('node'),value.get('state'))!=(task,node,'TRAINING_BOUNDARY_PUBLISHED_ONLY'):
                raise RuntimeError('WebTRIS original complete task/node/state differs')
            if set(value.get('views',{}))!={'full_training','train2w_hold2w','train4w_hold2w'}:
                raise RuntimeError('WebTRIS original completion does not cover the three frozen training views')
            if any(value.get(key) is not False for key in ('graph_fit','spectral_computation','deployment_selection')):
                raise RuntimeError('WebTRIS boundary completion claims downstream execution')
            complete=value
        elif value.get('summary',{}).get('name')!=relative.split('/')[0]:
            raise RuntimeError('WebTRIS original fitting-view identity differs')
    files.append(dict(relative=relative,remote_path=str(path),bytes=size,
        sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii')))
print(json.dumps(dict(task_id=task,node=node,uid=1004,gid=1008,original_exit_code=code,
    original_exit_identity_matches=matched,original_finished_epoch=finished,files=files,
    arrays_or_future_payloads_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def exact_task():
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    if (receipt.get("state"), receipt.get("signature"), receipt.get("output"), receipt.get("task_id")) != (
            "WEBTRIS_BOUNDARY_SUBMITTED_ONLY", SIGNATURE, OUTPUT, "t7278"):
        raise RuntimeError("unique original WEBTRIS submission receipt required")
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    matches = [task for task in queue["tasks"] if task.get("id") == receipt["task_id"]]
    if (len(matches) != 1 or matches[0].get("signature") != SIGNATURE
            or matches[0].get("node") not in tuple(f"node{i:03d}" for i in range(1, 7))
            or not matches[0].get("exit_status_path") or not matches[0].get("exit_status_token")):
        raise RuntimeError("exact launched WEBTRIS original task/exit identity unavailable")
    if (matches[0].get("status"), matches[0].get("exit_code")) != ("done", 0):
        raise RuntimeError("cached WEBTRIS done/exit0 terminal candidate required before intent or Session")
    return matches[0]


def decode_originals(observed, task):
    if ((observed.get("task_id"), observed.get("node"), observed.get("uid"), observed.get("gid"))
            != (task["id"], task["node"], 1004, 1008)
            or observed.get("original_exit_code") != 0
            or observed.get("original_exit_identity_matches") is not True
            or observed.get("arrays_or_future_payloads_read") is not False):
        raise RuntimeError("WEBTRIS original exit identity or small-file scope differs")
    records = observed.get("files", [])
    if tuple(record.get("relative") for record in records) != RELATIVES:
        raise RuntimeError("WEBTRIS fixed complete/source/three-view file coverage differs")
    decoded = []
    for record in records:
        if (record.get("remote_path") != OUTPUT + "/" + record["relative"]
                or not 0 < record["bytes"] <= 16384):
            raise RuntimeError("WEBTRIS original JSON path or bound differs")
        raw = base64.b64decode(record["data_base64"], validate=True)
        if len(raw) != record["bytes"]:
            raise RuntimeError("WEBTRIS original transfer byte count differs")
        decoded.append(raw)
    if sum(map(len, decoded)) > 32768:
        raise RuntimeError("WEBTRIS original five-file total exceeds scope")
    return records, decoded


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_WEBTRIS_TERMINAL_READBACK_PREPARED_ONLY", output=OUTPUT,
             destination=DESTINATION, relatives=list(RELATIVES), bytes_per_file_max=16384,
             total_payload_bytes_max=32768, result_stdout_bytes_max=65536, remote_requests=0), sort_keys=True))
        return 0
    report, code = dict(state="WEBTRIS_TERMINAL_READBACK_PENDING", copied_files=0, scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if (LOCAL / DESTINATION).exists():
            raise RuntimeError("new WEBTRIS original destination already exists; no overwrite, reverify or replay")
        task = exact_task()
        save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_id=task["id"], node=task["node"],
             local_queue_status=task.get("status"), destination=DESTINATION, fixed_files=5,
             bytes_per_file_max=16384, total_payload_bytes_max=32768, sftp_request=False))
        keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
        with KeyObservationSession(keys) as connection:
            command = transport.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"],
                task["exit_status_token"], environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = connection.node(task["node"], command, timeout=45)
            save("result", dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                 stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                raise RuntimeError("WEBTRIS terminal request incomplete; no copy or further remote action")
            records, decoded = decode_originals(json.loads(reply.stdout), task)
            for record, raw in zip(records, decoded):
                spec = pull.make_spec(remote_path=record["remote_path"],
                    local_path=DESTINATION + "/" + record["relative"].replace("/", "__"),
                    expected_sha256=record["sha256"], expected_bytes=record["bytes"],
                    repo_root=LOCAL, origin="new WEBTRIS original terminal JSON via one SSH response")
                temp = pull.create_owned_temp(spec.local_path, LOCAL)
                try:
                    with temp.open("wb") as stream:
                        stream.write(raw)
                    pull.verify_download(temp, spec, len(raw))
                    pull.install_exclusively(temp, spec, LOCAL)
                    report["copied_files"] += 1
                finally:
                    temp.unlink(missing_ok=True)
            report.update(state="WEBTRIS_ORIGINAL_FIVE_SMALL_JSONS_COPIED_BYTE_VERIFIED_ONLY",
                task_id=task["id"], node=task["node"], selected_gateway=connection.selected_gateway,
                original_exit_code=0, original_exit_identity_matches=True,
                bytes=sum(map(len, decoded)), destination=DESTINATION, sftp_request=False,
                remote_requests=1, arrays_or_future_payloads_copied=False)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_WEBTRIS_TERMINAL_READBACK_NO_FURTHER_REMOTE_ACTION_OR_REPLAY",
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
