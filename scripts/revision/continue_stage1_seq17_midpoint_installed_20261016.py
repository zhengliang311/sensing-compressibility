"""Continue the unsubmitted midpoint comparison without reinstalling anything.

Wait only for the two known NFS members inside one node request, then obtain
fresh resources and submit the original scientific identity once.
"""

from __future__ import annotations

import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_seq17_midpoint_compare_20261016 as prepared

ROOT = prepared.ROOT
BASE = "logs/stage1_seq17_midpoint_installed_continuation_20261016_r1"
MEMBERS = (
    (prepared.WORKER, 14305, 379977841),
    ("configs/compare.json", 4708, 379977843),
)


def wait_for_visibility(observe, now, sleep):
    """Bounded metadata visibility wait, not a reconnect or scientific retry."""
    deadline = now() + 15
    while True:
        records = observe()
        if any(item["exists"] and not item["matches"] for item in records):
            raise RuntimeError("installed member metadata differs: " + json.dumps(records))
        if records and all(item["exists"] for item in records):
            return records
        if now() >= deadline:
            raise RuntimeError("installed members not visible within15s: " + json.dumps(records))
        sleep(.5)


def admission_source():
    prefix = "MEMBERS=" + repr(MEMBERS) + "\n" + r'''
import contextlib,io,json,os,pathlib,socket,sys,time
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node005',1004,1008):
    raise RuntimeError('installed-source continuation host/account differs')
_snapshot=pathlib.Path(sys.argv[1])/sys.argv[2]
def _observe_installed():
    result=[]
    for relative,size,inode in MEMBERS:
        path=_snapshot/relative
        try:
            attrs=path.stat()
            result.append(dict(relative=relative,exists=True,size=attrs.st_size,inode=attrs.st_ino,
                matches=path.is_file() and attrs.st_size==size and attrs.st_ino==inode))
        except FileNotFoundError:result.append(dict(relative=relative,exists=False,matches=False))
    return result
'''
    suffix = "\n_visibility_started=time.monotonic()\n_visibility=wait_for_visibility(_observe_installed,time.monotonic,time.sleep)\n_visibility_elapsed=time.monotonic()-_visibility_started\n"
    suffix += "_captured=io.StringIO()\nwith contextlib.redirect_stdout(_captured):\n    exec(compile(" + repr(prepared.ADMISSION_SOURCE) + ",'<fresh-installed-midpoint-admission>','exec'))\n"
    suffix += "_result=json.loads(_captured.getvalue())\n_result.update(installed_members=_visibility,visibility_wait_seconds=_visibility_elapsed,source_installation=False)\nprint(json.dumps(_result,sort_keys=True))\n"
    return prefix + inspect.getsource(wait_for_visibility) + suffix


def save(label, payload):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True)
        stream.write("\n")


def validate_unsubmitted_preparation():
    failure = json.loads((ROOT / "logs/stage1_seq17_midpoint_preparation_failure_disposition_20261016_r1.json").read_text())
    if (failure["scheduleurm_submit_called"] is not False
            or failure["boundary_comparison_actual_opportunity"] != "UNATTEMPTED"):
        raise RuntimeError("original scientific opportunity is not unattempted")
    for suffix in ("submit_result", "receipt"):
        if (ROOT / (prepared.BASE + "." + suffix + ".json")).exists():
            raise RuntimeError("original submit record exists; hold without replay")
    queue = json.loads(prepared.existing.QUEUE_PATH.read_text())
    if any(task.get("signature") == prepared.SIGNATURE for task in queue["tasks"]):
        raise RuntimeError("scientific signature already has a scheduler record")
    if prepared.queue_snapshot():
        raise RuntimeError("node005 already has queued or active scheduler work")


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", purpose="INSTALLED_SOURCE_CONTINUATION_ONLY",
                        snapshot=prepared.SNAPSHOT, output=prepared.OUTPUT,
                        source_installation=False, automatic_retry=False))
    validate_unsubmitted_preparation()
    binding = json.loads((ROOT / (prepared.BASE + ".binding.json")).read_text())
    identities = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519")
                  for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with prepared.existing.KeyObservationSession(identities) as session:
        reply = session.node(prepared.NODE, prepared.existing.transport.python_command(
            admission_source(), prepared.REMOTE_ROOT, prepared.SNAPSHOT, prepared.OUTPUT, "installed",
            environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                         "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}), timeout=60)
        save("admission_result", dict(selected_gateway=session.selected_gateway,
             returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr:
            raise RuntimeError("fresh installed-source admission incomplete; stop without reconnect")
        admission = json.loads(reply.stdout)
        if (admission.get("state") != "FRESH_TARGET_ADMISSION_PASS"
                or admission.get("logical_cpus") != binding["logical_cpus"]
                or admission.get("runtime") != binding["runtime"]):
            raise RuntimeError("fresh resources differ from installed fixed binding")
    validate_unsubmitted_preparation()
    command = ("env PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
               + prepared.PYTHON + " -u " + prepared.REMOTE_ROOT + "/" + prepared.SNAPSHOT + "/" + prepared.WORKER
               + " --binding-json " + prepared.REMOTE_ROOT + "/" + prepared.SNAPSHOT + "/configs/compare.json"
               + " --scheduler-task-id \"$SCHEDULEURM_TASK_ID\"")
    save("actual_submit_intent", dict(state="SOLE_SUBMIT_CONSUMED_BEFORE_CLI",
         signature=prepared.SIGNATURE, command=command, source_installation=False))
    arguments = [prepared.CLI, "submit", "--cmd", command, "--cwd", prepared.REMOTE_ROOT,
                 "--description", "V10k seq17 midpoint scalar boundary analysis",
                 "--signature", prepared.SIGNATURE, "--project", "sensing-compressibility",
                 "--require-node", prepared.NODE, "--cpu", "1", "--ram-mb", "1024", "--vram", "0",
                 "--max-auto-retry", "0", "--protect-from-auto-eviction",
                 "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    try:
        result = subprocess.run(arguments, cwd=ROOT, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submit_result", dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError("sole submit timed out; no retry") from exc
    save("submit_result", dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode:
        raise RuntimeError("sole submit failed; no retry")
    matches = re.findall(r"submitted (t\d+)", result.stdout, flags=re.IGNORECASE)
    if len(matches) != 1:
        raise RuntimeError("submitted identity uncertain; no retry")
    task_id = matches[0]
    queue = json.loads(prepared.existing.QUEUE_PATH.read_text())
    task = next(task for task in queue["tasks"] if task["id"] == task_id)
    if (task.get("signature") != prepared.SIGNATURE or task.get("require_node") != prepared.NODE
            or task.get("max_auto_retry") != 0 or task.get("ram_mb") != 1024
            or task.get("cpu_cores") != 1 or not task.get("protect_from_auto_eviction")):
        raise RuntimeError("new task resource/identity differs; hold without replay")
    report = dict(state="SUBMITTED_ORIGINAL_MIDPOINT_COMPARISON_ONCE", task_id=task_id,
                  node=prepared.NODE, output_directory=prepared.OUTPUT, snapshot=prepared.SNAPSHOT,
                  source_installation=False, scientific_acceptance=False,
                  half2_dispatch_authorized=False, automatic_retry=False)
    save("receipt", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        report = run_once()
        code = 0
        print(json.dumps(report, sort_keys=True))
    except Exception as exc:
        report = dict(state="HOLD_INSTALLED_CONTINUATION_NO_RECONNECT_NO_REPLAY",
                      error_type=type(exc).__name__, error=str(exc))
        try:
            save("disposition", report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in prepared.existing.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
