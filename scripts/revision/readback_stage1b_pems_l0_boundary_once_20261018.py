"""First t8504 terminal original exit and four JSONs, or its bounded failure log."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_pems_l0_boundary_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / "logs/stage1b_pems_l0_boundary_readback_20261018_r1"
DESTINATION = "logs/stage1b_pems_l0_boundary_originals_20261018_r1"
TASK = "t8504"
RELATIVES = ("complete.json", "source_input_scope.json", "full_training/manifest.json", "train1w_hold1w/manifest.json")
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,exit_name,token,log_name=sys.argv[1:6]
if task!='t8504' or node not in tuple('node%03d'%i for i in range(1,7)):
    raise RuntimeError('new L0 exact task/node scope differs')
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new L0 original exit host/account differs')
exit_path=pathlib.Path(exit_name)
with exit_path.open('rb') as stream:exit_raw=stream.read(4097)
if not 0<len(exit_raw)<=4096:raise RuntimeError('new L0 original exit absent/oversized')
fields=exit_raw.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new L0 original exit token differs')
code=int(fields[0]);finished=float(fields[1])
root='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
output=pathlib.Path(root+'/data/stage1b_pems_d4_us101_training_boundary_20261018_r1')
report=dict(state='NEW_L0_ORIGINAL_EXIT_RETAINED',task=task,node=node,uid=1004,gid=1008,
 original_exit_code=code,original_exit_identity_matches=True,original_finished_epoch=finished,
 source_root=root,output=str(output),arrays_or_observation_payloads_read=False,files=[])
if code:
    tail=dict(path=log_name,exists=False,bytes=None,tail='',stdout_stderr_combined=True)
    if log_name:
        try:
            with pathlib.Path(log_name).open('rb') as stream:
                stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
            tail.update(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
        except FileNotFoundError:pass
    report.update(state='FAILED_NEW_L0_ORIGINAL_EXIT_AND_BOUNDED_LOG_RETAINED_ONLY',combined_log_tail=tail,
                  publication_copied=False,scientific_acceptance=False)
else:
    relatives=('complete.json','source_input_scope.json','full_training/manifest.json','train1w_hold1w/manifest.json')
    total=0
    for relative in relatives:
        path=output/relative
        with path.open('rb') as stream:raw=stream.read(16385)
        total+=len(raw)
        if not 0<len(raw)<=16384 or total>32768:raise RuntimeError('new L0 four originals exceed fixed small scope')
        value=json.loads(raw)
        if (value.get('schema'),value.get('scale_id'),value.get('source_unit'))!=(
            'stage1b_pems_d4_us101_training_boundary_20261018_r1','pems_d4_us101_L0','vehicles_per_5_minute_reporting_interval'):
            raise RuntimeError('new L0 original schema/scale/unit differs')
        if value.get('validation_or_future_values_read') is not False:raise RuntimeError('new L0 original future scope differs')
        if relative=='complete.json':
            if (value.get('state'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'),value.get('source_candidate_count'))!=(
                'TRAINING_BOUNDARY_PUBLISHED_ONLY',task,node,1004,1008,673):raise RuntimeError('new L0 complete task/node/candidate differs')
            if set(value.get('views',{}))!={'full_training','train1w_hold1w'}:raise RuntimeError('new L0 complete view set differs')
            if any(value.get(key) is not False for key in ('old_full_window_cache_used','inherited_L1_935_station_filter',
                'graph_fit','spectral_computation','deployment_selection')):raise RuntimeError('new L0 boundary scope differs')
        if relative=='source_input_scope.json':
            expected_manifest=root+'/data/stage2_pems_l1_raw_boundary_v1/audit_not_for_model_process/source_inventory_manifest.json'
            if value.get('original_source_manifest')!=expected_manifest or value.get('source_metadata')!=root+'/data/pems/d04_text_meta_2026_04_08.txt':
                raise RuntimeError('new L0 original raw-source provenance differs')
            if value.get('static_candidate_count')!=673 or len(value.get('training_sources',[]))!=14 or any(
                row.get('role')!='training' for row in value['training_sources']):raise RuntimeError('new L0 training sources differ')
        else:
            if value.get('source_scope')!=str(output/'source_input_scope.json'):raise RuntimeError('new L0 source-scope path differs')
            if value.get('original_pure_parser_source')!=root+'/scripts/revision/stage2_pems_l1_raw_boundary_materializer.py':
                raise RuntimeError('new L0 pure-parser source differs')
            if relative!='complete.json':
                view=relative.split('/')[0];expected=(4032,0,2823) if view=='full_training' else (2016,2016,1412)
                summary=value.get('summary',{})
                if (summary.get('name'),summary.get('candidate_stations'),summary.get('fitting_rows'),summary.get('held_training_rows'),summary.get('minimum_fitting_observed_count'))!=(
                    view,673,*expected):raise RuntimeError('new L0 original fitting view calendar/candidates differ')
        report['files'].append(dict(relative=relative,remote_path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
                                   data_base64=base64.b64encode(raw).decode('ascii')))
    report.update(state='NEW_L0_FOUR_TERMINAL_ORIGINALS_CAPTURED_ONLY',original_bytes=total)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('new L0 terminal response exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def candidate():
    receipt = json.loads(Path(str(dispatch.BASE) + ".receipt.json").read_text(encoding="utf-8"))
    if (receipt.get("state"),receipt.get("task_id"),receipt.get("signature"),receipt.get("output"))!=(
            "NEW_L0_BOUNDARY_SUBMITTED_ONLY",TASK,dispatch.SIGNATURE,dispatch.OUTPUT):
        raise RuntimeError("sole original L0 dispatch receipt differs")
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    queue = json.loads((dispatch.STATE / "queue.json").read_text(encoding="utf-8"))
    matches = [task for task in queue["tasks"] if task.get("id") == TASK]
    if len(matches)!=1 or matches[0].get("signature")!=dispatch.SIGNATURE:
        raise RuntimeError("exact original L0 queue identity differs")
    task = matches[0]
    if task.get("status") not in ("done", "failed"):
        return None
    if (task.get("node") not in dispatch.NODES or task.get("cwd")!=dispatch.ROOT
            or task.get("cmd")!=prepared["task"]["command"]
            or not task.get("exit_status_path") or not task.get("exit_status_token")):
        raise RuntimeError("original L0 terminal node/root/command/launch identity differs")
    return task


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    report, code = dict(state="NEW_L0_TERMINAL_ORIGINALS_PENDING",task=TASK,scientific_acceptance=False),2
    try:
        if not args.execute:
            print(json.dumps(dict(state="LOCAL_L0_TERMINAL_SCOPE_ONLY",task=TASK,relatives=RELATIVES,destination=DESTINATION,
                original_bytes_max_each=16384,original_bytes_total_max=32768,response_bytes_max=65536,failed_combined_log_tail_bytes=4096)))
            return 0
        if Path.cwd().resolve()!=dispatch.LOCAL.resolve() or (dispatch.LOCAL/DESTINATION).exists():
            raise RuntimeError("canonical cwd and new L0 destination required")
        task = candidate()
        if task is None:
            print(json.dumps(dict(state="LOCAL_L0_NOT_TERMINAL_NO_INTENT_OR_SESSION",task=TASK)))
            return 2
        save("intent",dict(state="CONSUMED_BEFORE_SESSION",task=TASK,node=task["node"],output=dispatch.OUTPUT,
            destination=DESTINATION,relatives=RELATIVES,failed_original_log_tail_bytes=4096))
        keys = {name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
        with dispatch.KeyObservationSession(keys) as session:
            command = dispatch.transport.python_command(SOURCE,task["node"],TASK,task["exit_status_path"],
                task["exit_status_token"],task.get("log_path") or "",environment={"PYTHONDONTWRITEBYTECODE":"1"})
            reply = session.node(task["node"],command,timeout=45)
            save("result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8"))>65536:
                raise RuntimeError("new L0 terminal capture incomplete; no further remote action or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task"),observed.get("node"),observed.get("uid"),observed.get("gid"),
                    observed.get("original_exit_identity_matches"),observed.get("source_root"),observed.get("output"),
                    observed.get("arrays_or_observation_payloads_read"))!=(
                    TASK,task["node"],1004,1008,True,dispatch.ROOT,dispatch.OUTPUT,False):
                raise RuntimeError("new L0 retained original terminal scope differs")
            if observed["original_exit_code"]!=0:
                if observed.get("state")!="FAILED_NEW_L0_ORIGINAL_EXIT_AND_BOUNDED_LOG_RETAINED_ONLY" or observed.get("files")!=[]:
                    raise RuntimeError("new L0 failure capture scope differs")
                report.update(state="FAILED_L0_ORIGINAL_EXIT_AND_LOG_RETAINED_NO_PUBLICATION_ACCEPTED",observation=observed)
            else:
                files = observed["files"]
                if observed.get("state")!="NEW_L0_FOUR_TERMINAL_ORIGINALS_CAPTURED_ONLY" or [item["relative"] for item in files]!=list(RELATIVES):
                    raise RuntimeError("new L0 four original file set differs")
                total=0
                for item in files:
                    raw=base64.b64decode(item["data_base64"],validate=True);total+=len(raw)
                    if not 0<len(raw)<=16384 or len(raw)!=item["bytes"] or total>32768 or item["remote_path"]!=dispatch.OUTPUT+"/"+item["relative"]:
                        raise RuntimeError("new L0 original path or transfer byte count differs")
                    spec=pull.make_spec(remote_path=item["remote_path"],local_path=DESTINATION+"/"+item["relative"],
                        expected_sha256=item["sha256"],expected_bytes=len(raw),repo_root=dispatch.LOCAL,
                        origin="new PeMS L0 boundary originals through sole exact-node SSH response")
                    temporary=pull.create_owned_temp(spec.local_path,dispatch.LOCAL)
                    try:
                        with temporary.open("wb") as stream:stream.write(raw)
                        pull.verify_download(temporary,spec,len(raw))
                        pull.install_exclusively(temporary,spec,dispatch.LOCAL)
                    finally:temporary.unlink(missing_ok=True)
                report.update(state="FOUR_NEW_L0_ORIGINALS_FIRST_COPY_BYTE_VERIFIED_ONLY",destination=DESTINATION,
                    node=task["node"],original_exit_code=0,original_files=4,original_bytes=total)
        code=0
    except Exception as exc:
        report.update(state="HOLD_NEW_L0_NO_FURTHER_REMOTE_ACTION_OR_REPLAY",error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save("disposition",report)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__=="__main__":
    sys.exit(main())
