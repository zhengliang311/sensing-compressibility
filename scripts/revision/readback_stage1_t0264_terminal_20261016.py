"""Copy the seven necessary original small terminal files of direct task t0264.

This fixed, one-shot readback does not rerun validation or read scientific arrays.
The existing key transport and non-overwriting copied-byte verifier are reused.
"""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path, PurePosixPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KeyObservationSession, PASSWORD_ENVIRONMENTS,
)
import pull_hpc_files_nonoverwriting as pull

ROOT = Path(__file__).resolve().parents[2]
TASK = "t0264"
RUN = "seq17_09500000_09562500_r2_direct_control3_20261015T140138Z"
PREFIX = "all4_w10_09500000_09562500_recert_r2"
INTERVAL = [0.95, 0.95625]
BASE = "logs/stage1_t0264_terminal_readback_20261016_r1"
DESTINATION = "logs/stage1_t0264_terminal_originals_20261016_r1"
REMOTE_ROOT = PurePosixPath(transport.REMOTE_ROOT)
RUN_DIRECTORY = REMOTE_ROOT / ".scheduleurm_runs/stage1_v10k" / RUN
CANONICAL = REMOTE_ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2" / PREFIX
FILES = (
    (str(RUN_DIRECTORY / "exit.json"), "run_exit.json"),
    (str(RUN_DIRECTORY / "published.json"), "run_published.json"),
    (str(RUN_DIRECTORY / "solver.stdout.log"), "run_solver.stdout.log"),
    (str(RUN_DIRECTORY / "solver.stderr.log"), "run_solver.stderr.log"),
    (str(REMOTE_ROOT / ".scheduleurm_claims/stage1_v10k" / PREFIX / "complete.json"), "claim_complete.json"),
    (str(CANONICAL) + ".json", PREFIX + ".json"),
    (str(CANONICAL) + ".time.txt", PREFIX + ".time.txt"),
)


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def inventory_source():
    return "FILES=" + repr(FILES) + "\n" + r'''
import datetime,hashlib,json,os,pathlib,socket
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid()) != ('zndx',1004,1008):
    raise RuntimeError('terminal inventory host/account differs')
files=[];total=0;terminal=None
for remote_path,local_name in FILES:
    with pathlib.Path(remote_path).open('rb') as stream:body=stream.read(65537)
    if len(body)>65536:raise RuntimeError('original small file exceeds65536B')
    total+=len(body)
    if total>262144:raise RuntimeError('original small files exceed262144B')
    files.append(dict(remote_path=remote_path,local_name=local_name,expected_bytes=len(body),expected_sha256=hashlib.sha256(body).hexdigest()))
    if local_name=='run_exit.json':terminal=json.loads(body)
expected=dict(scheduler_task_id='t0264',node='node005',sequence=17,half=1,
    run_id='seq17_09500000_09562500_r2_direct_control3_20261015T140138Z',
    prefix='all4_w10_09500000_09562500_recert_r2',interval=[0.95,0.95625],tol=1e-9,residual_gate=1e-7)
if any(terminal.get(key)!=value for key,value in expected.items()):raise RuntimeError('terminal identity/settings differ')
if (terminal.get('status'),terminal.get('reason'),terminal.get('exit_code'),terminal.get('solver_returncode'),terminal.get('cleanup_error')) != ('complete','scientific_result_published',0,0,None):
    raise RuntimeError('worker did not publish a successful terminal candidate')
print(json.dumps(dict(expected,host='zndx',uid=os.getuid(),gid=os.getgid(),files=files,total_bytes=total,
    observed_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),scientific_execution=False,payload_or_npz_content_reads=False),sort_keys=True))
'''


def validate_inventory(inventory):
    expected = dict(scheduler_task_id=TASK, node="node005", sequence=17, half=1,
                    run_id=RUN, prefix=PREFIX, interval=INTERVAL, tol=1e-9,
                    residual_gate=1e-7, host="zndx", uid=1004, gid=1008,
                    scientific_execution=False, payload_or_npz_content_reads=False)
    if any(inventory.get(key) != value for key, value in expected.items()):
        raise RuntimeError("fixed terminal inventory differs")
    files = inventory["files"]
    if tuple((item["remote_path"], item["local_name"]) for item in files) != FILES:
        raise RuntimeError("fixed seven-file inventory differs")
    sizes = [item["expected_bytes"] for item in files]
    if any(type(size) is not int or not 0 <= size <= 65536 for size in sizes):
        raise RuntimeError("small-file size differs")
    if inventory.get("total_bytes") != sum(sizes) or sum(sizes) > 262144:
        raise RuntimeError("small-file aggregate differs")


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    with (ROOT / (BASE + ".intent.json")).open("x", encoding="utf-8") as stream:
        json.dump(dict(state="CONSUMED_BEFORE_SESSION", task_id=TASK, run_id=RUN,
                       prefix=PREFIX, interval=INTERVAL, destination=DESTINATION,
                       files=FILES, created_at_utc=utc_now(), scientific_execution=False), stream)
        stream.write("\n")
    report = dict(state="TERMINAL_READBACK_PENDING", task_id=TASK, run_id=RUN,
                  original_files=DESTINATION, capture_complete=False,
                  scientific_execution=False, scientific_acceptance=False,
                  payload_or_npz_content_reads=False, local_overwrite_performed=False)
    code = 2
    with (ROOT / (BASE + ".json")).open("x", encoding="utf-8") as output:
        try:
            if (ROOT / DESTINATION).exists():
                raise RuntimeError("fixed readback destination is occupied")
            with (ROOT / (BASE + ".metadata_result.json")).open("x", encoding="utf-8") as metadata:
                identities = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519")
                              for name in ("GPU2", "GPU1", "311linux", "HPC")}
                with KeyObservationSession(identities) as session:
                    report["selected_gateway"] = session.selected_gateway
                    reply = session.login(transport.python_command(
                        inventory_source(), environment={"PYTHONDONTWRITEBYTECODE": "1"}))
                    json.dump(dict(returncode=reply.returncode, stdout=reply.stdout,
                                   stderr=reply.stderr), metadata, sort_keys=True)
                    metadata.write("\n")
                    metadata.flush()
                    if reply.returncode != 0 or reply.stderr:
                        raise RuntimeError("terminal inventory request incomplete")
                    inventory = json.loads(reply.stdout)
                    validate_inventory(inventory)
                    report["copy_inventory"] = inventory
                    specs = [pull.make_spec(remote_path=item["remote_path"],
                             local_path=DESTINATION + "/" + item["local_name"],
                             expected_sha256=item["expected_sha256"],
                             expected_bytes=item["expected_bytes"], repo_root=ROOT,
                             origin="new_t0264_terminal") for item in inventory["files"]]
                    sftp = session.hpc.open_sftp()
                    try:
                        observed = pull.remote_preflight(sftp, specs)
                        pull.pull_pending(sftp, specs, observed, ROOT)
                    finally:
                        sftp.close()
                    report.update(state="SEVEN_SMALL_ORIGINALS_COPIED_BYTE_VERIFIED_NOT_ACCEPTED",
                                  capture_complete=True, copied_byte_verified=True)
                    code = 0
        except Exception as exc:
            report.update(state="HOLD_INCOMPLETE_READBACK_NO_RECONNECT_NO_REPLAY",
                          error_type=type(exc).__name__, error=str(exc))
        report["finished_at_utc"] = utc_now()
        json.dump(report, output, sort_keys=True)
        output.write("\n")
    return report, code


if __name__ == "__main__":
    code = 2
    try:
        report, code = run_once()
        print(json.dumps(report, sort_keys=True))
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_LOCAL_READBACK_ERROR_NO_REPLAY",
                              error_type=type(exc).__name__, error=str(exc))))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
