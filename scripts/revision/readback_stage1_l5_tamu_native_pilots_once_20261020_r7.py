"""First two linked pilot originals, retaining original launch/exit identity."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_tamu_native_pilots_once_20261020_r7 as dispatch

BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".originals")
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output=sys.argv[1:7];row=json.loads(sys.argv[7]);config=json.loads(sys.argv[8]);item=config['cases'][row['target']['case']]
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('pilot original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('pilot original exit absent/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('pilot original launch token differs')
report=dict(task_id=task,node=node,key=row['target']['key'],uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=int(fields[0]),original_exit_identity_matches=True,arrays_read=False)
if report['original_exit_code']:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_LINKED_L5_PILOT_ORIGINAL_ONLY',log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(32769)
    if not 0<len(body)<=32768:raise RuntimeError('linked pilot original complete absent/oversized')
    value=json.loads(body)
    expected=dict(schema='stage1_l5_tamu_native_reader_20261020_r7',state='TAMU_NATIVE_READER_L5_PILOT_CANDIDATE_PUBLISHED',scheduler_task_id=task,node=node,uid=1004,gid=1008,target=row['target'],original_failed_task_id=row['original_failed_task_id'],original_failed_output_preserved=row['original_output'],source_cache=item['cache'],N=item['N'],T=item['T'],subset_size=1,n_modes_max=item['n_modes_max'],reader_tool=config['reader_tool'],reader_target=config['reader_target'],spectral_contract='parseval_full_lifted_projector_v2',decomposition_count=1,epsilon_decompositions_shared=True,runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1',pandas='2.3.2'))
    for key,wanted in expected.items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('pilot original coordinate/runtime/source differs: '+key)
    for key in ['graph_refit','static_baseline_recomputed','new_hashes_computed','arrays_published','stage1b_or_stage2_science','source_cache_modified','shared_environment_upgrade','scientific_acceptance','global_count_promotion']:
        if value.get(key) is not False:raise RuntimeError('pilot original scope differs: '+key)
    native=value.get('native_cache_metadata',{})
    if native.get('native_full_cache_load_completed') is not True or native.get('cache_metadata_coerced') is not False or native.get('compatibility_monkeypatch') is not False or type(value.get('quality')) is not dict or len(value.get('results',[]))!=4:raise RuntimeError('pilot native-input/quality record differs')
    report.update(state='LINKED_L5_PILOT_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
print(json.dumps(report,sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    tasks = dispatch.prepared_tasks()
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    if not isinstance(receipts, list) or len(receipts) != 2 or len({row["task_id"] for row in receipts}) != 2:
        raise RuntimeError("two sole new pilot receipts required")
    actual = dispatch.shared.records.exact_queue_records([row["task_id"] for row in receipts])
    selected, terminal = [], True
    for receipt, item in zip(receipts, tasks):
        if receipt != dict(item, task_id=receipt["task_id"], state="LINKED_L5_PILOT_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False):
            raise RuntimeError("new pilot receipt differs from sole original command")
        row = actual[receipt["task_id"]]
        if (row.get("signature"), row.get("cmd"), row.get("cwd")) != (item["signature"], item["command"], dispatch.ROOT):
            raise RuntimeError("pilot exact original queue command differs")
        if row.get("status") not in ("done", "failed"):
            terminal = False
        elif row.get("node") not in item["allowed_nodes"] or any(not row.get(key) for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("pilot original launch/exit binding absent")
        selected.append((receipt, row))
    return selected if terminal else None


def run():
    selected = candidates()
    if selected is None:
        return dict(state="TWO_PILOTS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    if DESTINATION.exists():
        raise RuntimeError("pilot original first-copy destination occupied")
    config, _ = dispatch.definition()
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_ids=[row["id"] for _, row in selected], bytes_per_file_max=32768, arrays_read=False, remaining21_released=False))
    originals, failures = [], []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, row in selected:
            key = receipt["row"]["target"]["key"]
            command = dispatch.shared.transport.python_command(SOURCE, row["node"], row["id"], row["exit_status_path"], row["exit_status_token"], row["log_path"], receipt["output"], json.dumps(receipt["row"]), json.dumps(config), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(row["node"], command, timeout=35)
            save(key + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
                raise RuntimeError("pilot original request incomplete; no later request/replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("original_exit_identity_matches")) != (row["id"], row["node"], key, True):
                raise RuntimeError("pilot original captured identity differs")
            if observed["original_exit_code"]:
                if observed.get("state") != "FAILED_LINKED_L5_PILOT_ORIGINAL_ONLY":
                    raise RuntimeError("pilot failed-job observation state differs")
                save(key + "_failure", observed)
                failures.append(dict(task_id=row["id"], node=row["node"], key=key,
                    original_exit_code=observed["original_exit_code"],
                    retained_failure=str(Path(str(BASE) + "." + key + "_failure.json").relative_to(dispatch.LOCAL)).replace("\\", "/")))
                continue
            body = base64.b64decode(observed["data_base64"], validate=True)
            if observed.get("state") != "LINKED_L5_PILOT_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0<len(body)<=32768 or len(body)!=observed["bytes"] or observed["remote_path"]!=receipt["output"]+"/complete.json":
                raise RuntimeError("pilot bounded original path/bytes differ")
            directory = DESTINATION / key; directory.mkdir(parents=True)
            path = directory / "complete.json"
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("pilot first original byte comparison differs")
            originals.append(dict(task_id=row["id"], node=row["node"], key=key, bytes=len(body), first_copy_bytes_compared=True,
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/")))
    report = dict(state="TWO_LINKED_L5_PILOT_TERMINAL_RECORDS_PENDING_ACCEPTANCE_OR_FAILURE_DISPOSITION", originals=originals,
        failures=failures, successful_original_count=len(originals), failed_original_job_count=len(failures),
        bytes=sum(row["bytes"] for row in originals), scientific_acceptance=False, remaining21_released=False, arrays_read=False)
    save("disposition", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"] or Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit execute required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_PILOT_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    if code:
        save("failure_disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
