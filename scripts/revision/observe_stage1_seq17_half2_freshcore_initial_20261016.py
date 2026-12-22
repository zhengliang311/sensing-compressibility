"""One bounded initial observation of the sole new freshcore half2 task.

A queued local task does not consume this observer or open a Session. Once the
real task is running, one exclusive identity permits one exact-node request.
Only new worker metadata and two bounded solver-log tails are read.
"""

from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as connection

ROOT = Path(__file__).resolve().parents[2]
QUEUE_PATH = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
DISPATCH_RECEIPT = ROOT / "logs/stage1_seq17_half2_freshcore_dispatch_20261016_r1.receipt.json"
BASE = ROOT / "logs/stage1_seq17_half2_freshcore_initial_observation_20261016_r1"
RUN_ID_PREFIX = "seq17_09562500_09625000_r2_freshcore_"
PROTOCOL = "scheduleurm_direct_seq17_half2_freshcore_v1"
PREFIX = "all4_w10_09562500_09625000_recert_r2"
INTERVAL = [0.95625, 0.9625]
SIGNATURE = "sensing-compressibility/seq17-half2-freshcore-20261016"
CPU_NODES = tuple(f"node{i:03d}" for i in range(1, 7))
IDENTITY_FILE = Path(r"C:\Users\Liang\.ssh\id_ed25519")

REMOTE_SOURCE = r'''
import json,os,pathlib,re,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];task=sys.argv[3];run_id=sys.argv[4]
prefix=sys.argv[5];interval=json.loads(sys.argv[6])
run_prefix='seq17_09562500_09625000_r2_freshcore_'
expected=dict(scheduler_task_id=task,run_id=run_id,node=node,sequence=17,half=2,
              prefix=prefix,interval=interval,execution_protocol='scheduleurm_direct_seq17_half2_freshcore_v1')
report=dict(state='NEW_FRESHCORE_INITIAL_CAPTURE_INCOMPLETE',capture_complete=False,
    task_id=task,run_id=run_id,node=node,sequence=17,half=2,prefix=prefix,interval=interval,
    uid=os.getuid(),gid=os.getgid(),phase='initial',scientific_execution=False,
    scientific_acceptance=False,captured_at_epoch=time.time())
def small_json(path,required=False):
    try:
        with path.open('rb') as stream:body=stream.read(65537)
    except FileNotFoundError:
        if required:raise RuntimeError('required new worker metadata absent: '+path.name)
        return None
    if not 0<len(body)<=65536:raise RuntimeError('new worker JSON exceeds65536B: '+path.name)
    record=json.loads(body)
    if not isinstance(record,dict) or any(record.get(k)!=v for k,v in expected.items()):
        raise RuntimeError('new worker metadata identity differs: '+path.name)
    return record
def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);stream.seek(max(0,stream.tell()-2048));body=stream.read(2048)
        return body.decode('utf-8','replace')
    except FileNotFoundError:return None
try:
    if node not in ('node001','node002','node003','node004','node005','node006') or (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
        raise RuntimeError('actual CPU node/account identity differs')
    if (re.fullmatch(r't\d+',task) is None or not run_id.startswith(run_prefix)
            or re.fullmatch(r'[A-Za-z0-9_]+',run_id) is None or not len(run_prefix)<len(run_id)<=127
            or prefix!='all4_w10_09562500_09625000_recert_r2' or interval!=[.95625,.9625]):
        raise RuntimeError('fixed new half2 observation target differs')
    run=root/'.scheduleurm_runs/stage1_v10k'/run_id
    report['receipt']=small_json(run/'receipt.json',True)
    report['exit']=small_json(run/'exit.json')
    heartbeats=sorted(run.glob('heartbeat_*.json'))
    report['heartbeat_count']=len(heartbeats)
    report['first_heartbeat']=small_json(run/'heartbeat_000000.json',True)
    if not heartbeats:raise RuntimeError('initial heartbeat inventory absent')
    latest=report['first_heartbeat'] if heartbeats[-1].name=='heartbeat_000000.json' else small_json(heartbeats[-1],True)
    report['latest_heartbeat_name']=heartbeats[-1].name
    report['latest_heartbeat_metadata']={k:v for k,v in latest.items() if k!='compute_chain'}
    if not isinstance(report['first_heartbeat'].get('compute_chain'),dict):
        raise RuntimeError('original initial compute chain absent')
    report['tails']={name:tail(run/name) for name in ('solver.stdout.log','solver.stderr.log')}
    if any(value is None for value in report['tails'].values()):
        raise RuntimeError('new worker solver log absent')
    report.update(state='NEW_FRESHCORE_INITIAL_CAPTURE_COMPLETE_NOT_SCIENTIFIC_ACCEPTANCE',capture_complete=True)
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,ensure_ascii=True)
if len(encoded.encode())>131072:
    encoded=json.dumps(dict(state='NEW_FRESHCORE_INITIAL_CAPTURE_OVERSIZE_HOLD',capture_complete=False,
        task_id=task,run_id=run_id,node=node,uid=os.getuid(),gid=os.getgid(),
        scientific_execution=False,scientific_acceptance=False,output_limit_bytes=131072),sort_keys=True)
    report['capture_complete']=False
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def write_exclusive(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True, ensure_ascii=True)
        stream.write("\n")


def running_task(queue, receipt):
    task_id, run_id = receipt.get("task_id", ""), receipt.get("run_id", "")
    if (not isinstance(task_id, str) or re.fullmatch(r"t\d+", task_id) is None
            or not isinstance(run_id, str) or not run_id.startswith(RUN_ID_PREFIX)
            or not len(RUN_ID_PREFIX) < len(run_id) <= 127
            or re.fullmatch(r"[A-Za-z0-9_]+", run_id) is None):
        raise RuntimeError("the sole freshcore dispatch task/run identity differs")
    fixed = dict(execution_protocol=PROTOCOL, prefix=PREFIX, interval=INTERVAL,
                 signature=SIGNATURE, state="SUBMITTED_NOT_RUNTIME_OR_SCIENTIFIC_ACCEPTANCE")
    if (any(receipt.get(key) != value for key, value in fixed.items())
            or receipt.get("allowed_nodes") != list(CPU_NODES)):
        raise RuntimeError("the new dispatch receipt identity differs")
    matches = [item for item in queue["tasks"] if item.get("id") == task_id]
    if len(matches) != 1 or matches[0].get("signature") != SIGNATURE:
        raise RuntimeError("the exact new Scheduleurm task is absent or differs")
    task = matches[0]
    if task.get("status") != "running":
        return None, dict(state="LOCAL_NEW_TASK_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION",
            task_id=task_id, scheduler_state=task.get("status"),
            scientific_execution=False, scientific_acceptance=False)
    if task.get("node") not in CPU_NODES or task["node"] not in receipt["allowed_nodes"]:
        raise RuntimeError("the actual running task node differs from its approved pool")
    return task, None


def validate_capture(observed, node, task_id, run_id):
    expected = dict(task_id=task_id, run_id=run_id, node=node, sequence=17, half=2,
        prefix=PREFIX, interval=INTERVAL, uid=1004, gid=1008, phase="initial", capture_complete=True)
    if any(observed.get(key) != value for key, value in expected.items()):
        raise RuntimeError("new initial capture identity or completeness differs")
    metadata = dict(scheduler_task_id=task_id, run_id=run_id, node=node, sequence=17,
        half=2, prefix=PREFIX, interval=INTERVAL, execution_protocol="scheduleurm_direct_seq17_half2_freshcore_v1")
    for label in ("receipt", "first_heartbeat", "latest_heartbeat_metadata"):
        record = observed.get(label, {})
        if any(record.get(key) != value for key, value in metadata.items()):
            raise RuntimeError("new initial metadata identity differs: " + label)
    if observed.get("exit") is not None and any(observed["exit"].get(key) != value for key,value in metadata.items()):
        raise RuntimeError("new terminal metadata identity differs")
    if (not isinstance(observed["first_heartbeat"].get("compute_chain"), dict)
            or type(observed.get("heartbeat_count")) is not int or observed["heartbeat_count"] < 1):
        raise RuntimeError("new initial compute chain or heartbeat count absent")


def run_once(*, session_factory=None, queue_path=QUEUE_PATH, receipt_path=DISPATCH_RECEIPT, base=BASE):
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    task, held = running_task(json.loads(queue_path.read_text(encoding="utf-8")), receipt)
    if task is None:
        return held, 0
    node = task["node"]
    task_id, run_id = receipt["task_id"], receipt["run_id"]
    intent, capture = Path(str(base) + ".intent.json"), Path(str(base) + ".json")
    write_exclusive(intent, dict(state="CONSUMED_BEFORE_SESSION", task_id=task_id,
        run_id=run_id, prefix=PREFIX, interval=INTERVAL, node=node, phase="initial",
        scientific_execution=False, scientific_acceptance=False))
    # Reserve the capture before authentication. Existing identity is never replayed.
    with capture.open("x", encoding="utf-8") as stream:
        report = dict(state="NEW_INITIAL_OBSERVATION_INCOMPLETE_NO_RECONNECT", task_id=task_id,
            run_id=run_id, node=node, phase="initial", scientific_execution=False,
            scientific_acceptance=False, capture_complete=False)
        code = 2
        factory = session_factory or (lambda: connection.KeyObservationSession(
            {label: IDENTITY_FILE for label in ("GPU2", "GPU1", "311linux", "HPC")}))
        try:
            with factory() as session:
                report["selected_gateway"] = session.selected_gateway
                command = connection.transport.python_command(REMOTE_SOURCE, connection.ROOT,
                    node, task_id, run_id, PREFIX, json.dumps(INTERVAL),
                    environment={"PYTHONDONTWRITEBYTECODE": "1"})
                result = session.node(node, command, timeout=60)
                report.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)
                # Persist the exact Result before any parsing or disposition.
                write_exclusive(Path(str(base) + ".result.json"), dict(
                    selected_gateway=session.selected_gateway, node=node,
                    returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
                if result.returncode or result.stderr or len(result.stdout.encode()) > 131072:
                    raise RuntimeError("one exact-node initial request failed or exceeded its bound")
                observed = json.loads(result.stdout)
                validate_capture(observed, node, task_id, run_id)
                report.update(state="NEW_INITIAL_CAPTURE_COMPLETE_NOT_SCIENTIFIC_ACCEPTANCE",
                    capture_complete=True, observation=observed)
                code = 0
        except Exception as exc:
            report.update(error_type=type(exc).__name__, error=str(exc))
        report["finished_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        json.dump(report, stream, sort_keys=True, ensure_ascii=True)
        stream.write("\n")
    return report, code


def main():
    code = 2
    try:
        report, code = run_once()
        print(json.dumps(report, sort_keys=True, ensure_ascii=True))
    except Exception as exc:
        print(json.dumps(dict(state="LOCAL_INITIAL_OBSERVER_HOLD_NO_REPLAY",
            error_type=type(exc).__name__, error=str(exc), scientific_execution=False,
            scientific_acceptance=False), sort_keys=True))
    finally:
        for name in connection.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
