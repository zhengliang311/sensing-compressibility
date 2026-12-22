"""First seven-small-file terminal readback of the accepted-boundary lower task.

This one-shot read-only scope does not execute science, inspect arrays, repeat
the retired initial chain, or decide scientific acceptance.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import pull_hpc_files_nonoverwriting as pull

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_t8405_lower_terminal_readback_20261018_r1"
DESTINATION = "logs/stage1_t8405_lower_terminal_originals_20261018_r1"
RECEIPT = LOCAL / "logs/stage1_t4124_bisect_20261018_r1.lower.receipt.json"
QUEUE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
TASK = "t8405"
NODE = "node001"
RUN = "t4124_cut09593750_lower_20261018_20261018T011620Z"
PREFIX = "all4_w10_09562500_09593750_recert_r3"
INTERVAL = [0.95625, 0.959375]
SIGNATURE = "sensing-compressibility/t4124-cut09593750-lower-20261018-r1"
EXIT_PATH = "/tmp/scheduleurm_exit_t8405_52a65fce3874b9ccb77f51eb.status"
EXIT_TOKEN = "1792286357360555600:29004:43492"
REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
RUN_DIRECTORY = REMOTE_ROOT + "/.scheduleurm_runs/stage1_v10k/" + RUN
CANONICAL = REMOTE_ROOT + "/figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/" + PREFIX
FILES = (
    (RUN_DIRECTORY + "/exit.json", "run_exit.json"),
    (RUN_DIRECTORY + "/published.json", "run_published.json"),
    (REMOTE_ROOT + "/.scheduleurm_claims/stage1_v10k/" + PREFIX + "/complete.json", "claim_complete.json"),
    (CANONICAL + ".json", PREFIX + ".json"),
    (CANONICAL + ".time.txt", PREFIX + ".time.txt"),
    (RUN_DIRECTORY + "/solver.stdout.log", "run_solver.stdout.log"),
    (RUN_DIRECTORY + "/solver.stderr.log", "run_solver.stderr.log"),
)
RESPONSE_MAX = 524288
SOURCE = "FILES=" + repr(FILES) + "\n" + r'''
import base64,hashlib,json,os,pathlib,socket
expected=dict(execution_protocol='scheduleurm_t4124_bisect_v1',scheduler_task_id='t8405',
    run_id='t4124_cut09593750_lower_20261018_20261018T011620Z',node='node001',
    phase='lower',sequence=17,half=2,prefix='all4_w10_09562500_09593750_recert_r3',
    interval=[.95625,.959375],failed_source_task_id='t4124',reference_diagnostic_task_id='t7322',
    recovery_parent_interval=[.95625,.9625],boundary=.959375,
    accepted_midpoint_task_id='t8400',tol=1e-9,residual_gate=1e-7)
report=dict(state='NEW_LOWER_TERMINAL_ORIGINAL_CAPTURE_INCOMPLETE',capture_complete=False,
    task_id='t8405',node='node001',run_id=expected['run_id'],prefix=expected['prefix'],
    interval=expected['interval'],uid=os.getuid(),gid=os.getgid(),originals=[],
    scientific_execution=False,scientific_acceptance=False,arrays_read=False,
    initial_records_read=False,source_audit=False)
def read_small(path,limit,allow_empty=False):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if len(body)>limit or (not body and not allow_empty):
        raise RuntimeError('original small file absent,empty or oversized: '+path.name)
    return body
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node001',1004,1008):
        raise RuntimeError('new lower terminal node/account differs')
    # The exact original launch exit is the first remote file read.
    exit_body=read_small(pathlib.Path('/tmp/scheduleurm_exit_t8405_52a65fce3874b9ccb77f51eb.status'),4096)
    fields=exit_body.decode('utf-8').strip().split('\t')
    if len(fields)!=3 or fields[2]!='1792286357360555600:29004:43492' or int(fields[0])!=0:
        raise RuntimeError('original scheduler exit token/success differs')
    report['original_scheduler_exit']=dict(path='/tmp/scheduleurm_exit_t8405_52a65fce3874b9ccb77f51eb.status',
        raw=exit_body.decode('utf-8'),exit_code=0,identity_matches=True,finished_epoch=float(fields[1]))
    total=0
    for remote,name in FILES:
        body=read_small(pathlib.Path(remote),65536,allow_empty=name=='run_solver.stderr.log')
        total+=len(body)
        if total>360448:raise RuntimeError('seven original files exceed the aggregate response budget')
        if name in ('run_exit.json','run_published.json','claim_complete.json'):
            value=json.loads(body)
            if not isinstance(value,dict) or any(value.get(key)!=item for key,item in expected.items()):
                raise RuntimeError('original lower metadata identity differs: '+name)
        report['originals'].append(dict(name=name,remote_path=remote,bytes=len(body),
            sha256=hashlib.sha256(body).hexdigest(),data_base64=base64.b64encode(body).decode('ascii')))
    report.update(state='NEW_LOWER_SEVEN_ORIGINALS_CAPTURE_COMPLETE_PENDING_ACCEPTANCE',
        capture_complete=True,original_bytes=total)
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>524288:
    report=dict(state='NEW_LOWER_TERMINAL_ORIGINAL_RESPONSE_OVERSIZE_HOLD',capture_complete=False,
        task_id='t8405',node='node001',run_id=expected['run_id'],scientific_acceptance=False,arrays_read=False)
    encoded=json.dumps(report,sort_keys=True)
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def terminal_task(receipt, queue):
    expected = dict(state="SUBMITTED_NEW_FIXED_PHASE_ONLY", phase="lower", task_id=TASK,
        run_id=RUN, prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE,
        allowed_nodes=["node001", "node003"], snapshot="code_snapshots/stage1_t4124_bisect_20261018_r1",
        scientific_acceptance=False, next_phase_automatically_authorized=False)
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise RuntimeError("the sole lower submission receipt differs")
    matches = [item for item in queue["tasks"] if item.get("id") == TASK]
    if len(matches) != 1 or matches[0].get("signature") != SIGNATURE:
        raise RuntimeError("exact lower task identity is unavailable")
    task = matches[0]
    if (task.get("status"), task.get("exit_code")) != ("done", 0):
        return None, dict(state="LOCAL_LOWER_NOT_DONE0_NO_SESSION_OR_CONSUMPTION",
            task_id=TASK, scheduler_state=task.get("status"), scheduler_exit=task.get("exit_code"),
            scientific_acceptance=False)
    if (task.get("node"), task.get("exit_status_path"), task.get("exit_status_token")) != (NODE, EXIT_PATH, EXIT_TOKEN):
        raise RuntimeError("original lower node/scheduler exit identity differs")
    return task, None


def copy_originals(observed):
    expected = dict(state="NEW_LOWER_SEVEN_ORIGINALS_CAPTURE_COMPLETE_PENDING_ACCEPTANCE",
        capture_complete=True,task_id=TASK,node=NODE,run_id=RUN,prefix=PREFIX,interval=INTERVAL,
        uid=1004,gid=1008,scientific_execution=False,scientific_acceptance=False,
        arrays_read=False,initial_records_read=False,source_audit=False)
    files = observed.get("originals", [])
    if (any(observed.get(key) != value for key, value in expected.items())
            or tuple((item.get("remote_path"), item.get("name")) for item in files) != FILES):
        raise RuntimeError("new lower retained originals scope differs")
    exit_record = observed.get("original_scheduler_exit", {})
    if (exit_record.get("path") != EXIT_PATH or exit_record.get("exit_code") != 0
            or exit_record.get("identity_matches") is not True):
        raise RuntimeError("retained original scheduler exit differs")
    completed = []
    for item in files:
        raw = base64.b64decode(item["data_base64"], validate=True)
        size = item["bytes"]
        if (type(size) is not int or not 0 <= size <= 65536 or len(raw) != size
                or (size == 0 and item["name"] != "run_solver.stderr.log")):
            raise RuntimeError("original small-file byte count differs")
        spec = pull.make_spec(remote_path=item["remote_path"],
            local_path=DESTINATION + "/" + item["name"], expected_sha256=item["sha256"],
            expected_bytes=size, repo_root=LOCAL, origin="first t8405 lower terminal originals")
        temporary = pull.create_owned_temp(spec.local_path, LOCAL)
        try:
            with temporary.open("wb") as stream:
                stream.write(raw)
            pull.verify_download(temporary, spec, len(raw))
            pull.install_exclusively(temporary, spec, LOCAL)
        finally:
            temporary.unlink(missing_ok=True)
        completed.append(dict(name=item["name"], bytes=size))
    if observed.get("original_bytes") != sum(item["bytes"] for item in completed):
        raise RuntimeError("original aggregate byte count differs")
    return completed


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve() or (LOCAL / DESTINATION).exists():
        raise RuntimeError("canonical cwd and unused first-readback destination required")
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    task, held = terminal_task(receipt, json.loads(QUEUE.read_text(encoding="utf-8")))
    if task is None:
        return held
    save("intent", dict(state="NEW_LOWER_TERMINAL_READBACK_CONSUMED_BEFORE_SESSION",
        task_id=TASK,node=NODE,run_id=RUN,destination=DESTINATION,files=FILES,
        bytes_per_original_max=65536,response_bytes_max=RESPONSE_MAX,sftp=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(NODE, access.transport.python_command(SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > RESPONSE_MAX:
            raise RuntimeError("first lower readback incomplete; no later remote request or replay")
        observed = json.loads(reply.stdout)
    completed = copy_originals(observed)
    return dict(state="SEVEN_NEW_LOWER_ORIGINALS_COPIED_BYTE_VERIFIED_PENDING_SCIENTIFIC_ACCEPTANCE",
        task_id=TASK,node=NODE,run_id=RUN,prefix=PREFIX,interval=INTERVAL,destination=DESTINATION,
        originals=completed,original_bytes=sum(item["bytes"] for item in completed),
        original_exit_code=0,original_exit_identity_matches=True,
        scientific_acceptance=False,arrays_read=False,source_audit=False,
        next_phase_automatically_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_NEW_LOWER_TERMINAL_READBACK_SCOPE_ONLY",
            task_id=TASK,run_id=RUN,files=FILES,destination=DESTINATION,
            bytes_per_original_max=65536,response_bytes_max=RESPONSE_MAX,remote_requests=0),sort_keys=True))
        return 0
    code = 2
    try:
        report = run_once()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_LOWER_READBACK_NO_LATER_REMOTE_ACTION_OR_REPLAY",
            error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != "LOCAL_LOWER_NOT_DONE0_NO_SESSION_OR_CONSUMPTION":
        save("disposition", report)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

