"""Install and submit the file-kind-corrected midpoint comparator once.

The failed t3842 and its files remain untouched. This is a reviewed semantic
correction, not a replay: historical JSON and current diagnostic NPZ identities
are distinct. Original resources, comparison tolerances and child acceptance stay.
"""

from __future__ import annotations

import base64
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_seq17_midpoint_installed_20261016 as installed
import stage1_seq17_half1_midpoint_compare_bindingfix_20261016 as worker

p = installed.prepared
ROOT = p.ROOT
BASE = "logs/stage1_seq17_midpoint_bindingfix_dispatch_20261016_r2"
SNAPSHOT = "code_snapshots/stage1_seq17_half1_midpoint_compare_bindingfix_20261016_r2"
WORKER = "scripts/revision/stage1_seq17_half1_midpoint_compare_bindingfix_20261016.py"
OUTPUT = p.REMOTE_ROOT + "/logs/stage1_seq17_half1_midpoint_compare_bindingfix_20261016_r2"
SIGNATURE = "sensing-compressibility/seq17-half1-midpoint-compare-bindingfix-20261016-r2"


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True)
        f.write("\n")


def check_new_identity():
    tasks = json.loads(p.existing.QUEUE_PATH.read_text(encoding="utf-8"))["tasks"]
    old = next(t for t in tasks if t["id"] == "t3842")
    if (old.get("signature") != p.SIGNATURE or old.get("status") != "failed"
            or old.get("exit_code") != 1 or old.get("max_auto_retry") != 0):
        raise RuntimeError("failed binding-only predecessor not settled")
    capture = (ROOT / "logs/stage1_seq17_midpoint_t3842_terminal_log_capture_20261016_r1.json").read_text()
    if "original scalar payload binding differs" not in capture:
        raise RuntimeError("predecessor's file-kind failure not retained")
    if any(t.get("signature") == SIGNATURE for t in tasks):
        raise RuntimeError("corrected scientific identity already attempted")
    for suffix in ("actual_submit_intent", "submit_result", "receipt"):
        if (ROOT / (BASE + "." + suffix + ".json")).exists():
            raise RuntimeError("corrected submit record exists; no replay")


def postinstall_source(members):
    source = "MEMBERS=" + repr(members) + "\n" + r'''
import contextlib,io,json,os,pathlib,socket,sys,time
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node005',1004,1008):
    raise RuntimeError('corrected midpoint target differs')
snapshot=pathlib.Path(sys.argv[1])/sys.argv[2]
def observe():
    rows=[]
    for relative,size in MEMBERS:
        path=snapshot/relative
        try:
            attrs=path.stat()
            rows.append(dict(relative=relative,exists=True,matches=path.is_file() and attrs.st_size==size,size=attrs.st_size,inode=attrs.st_ino))
        except FileNotFoundError:rows.append(dict(relative=relative,exists=False,matches=False))
    return rows
'''
    source += inspect.getsource(installed.wait_for_visibility)
    source += "\nvisible=wait_for_visibility(observe,time.monotonic,time.sleep)\ncaptured=io.StringIO()\nwith contextlib.redirect_stdout(captured):\n    exec(compile(" + repr(p.ADMISSION_SOURCE) + ",'<corrected-midpoint-fresh-admission>','exec'))\n"
    source += "result=json.loads(captured.getvalue())\nresult['installed_members']=visible\nprint(json.dumps(result,sort_keys=True))\n"
    return source


def request(session, label, source, *args, node=None):
    command = p.existing.transport.python_command(source, *args,
        environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                     "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                     stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr:
        raise RuntimeError(label + " incomplete; no further remote request or replay")
    return json.loads(reply.stdout)


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", purpose="CORRECT_JSON_VS_NPZ_BINDING",
                        predecessor="t3842", snapshot=SNAPSHOT, output=OUTPUT, automatic_retry=False))
    check_new_identity()
    observed = json.loads((ROOT / "logs/stage1_seq17_midpoint_parent_file_kind_observation_20261016_r1.receipt.json").read_text())
    files = {item["suffix"]: item for item in observed["files"]}
    if (files[".json"]["sha256"] != worker.PARENT_JSON_SHA256
            or files[".npz"]["sha256"] != worker.PARENT_SHA256
            or observed["npz_pin_is_historical"] is not False):
        raise RuntimeError("correct file-kind observations differ")
    binding = json.loads((ROOT / (p.BASE + ".binding.json")).read_text())
    binding.update(parent_json_sha256=worker.PARENT_JSON_SHA256, parent_npz_sha256=worker.PARENT_SHA256,
                   parent_npz_binding_kind="CURRENT_OBSERVED_DIAGNOSTIC_FILE", output_directory=OUTPUT)
    # worker.binding_identity uses Linux Path strings and runs on node005; do
    # not evaluate that host-specific function in this Windows controller.
    save("binding", binding)
    identities = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519")
                  for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with p.existing.KeyObservationSession(identities) as session:
        pre = request(session, "preinstall_admission", p.ADMISSION_SOURCE,
                      p.REMOTE_ROOT, SNAPSHOT, OUTPUT, "uninstalled", node=p.NODE)
        if pre["logical_cpus"] != binding["logical_cpus"] or pre["runtime"] != binding["runtime"]:
            raise RuntimeError("original fixed core/runtime not currently eligible")
        bodies = ((WORKER, (ROOT / WORKER).read_bytes()),
                  ("configs/compare.json", (json.dumps(binding, sort_keys=True) + "\n").encode()))
        items = [dict(relative=SNAPSHOT + "/" + relative, sha256=hashlib.sha256(body).hexdigest(),
                      body_b64=base64.b64encode(body).decode()) for relative, body in bodies]
        installation = request(session, "installation", p.existing.INSTALL_SOURCE,
                               p.REMOTE_ROOT, json.dumps(items))
        expected = [dict(relative=item["relative"], size=len(body), sha256=item["sha256"])
                    for item, (_, body) in zip(items, bodies)]
        if installation.get("state") != "EXCLUSIVELY_INSTALLED" or installation.get("files") != expected:
            raise RuntimeError("corrected two-member installation differs")
        post = request(session, "postinstall_admission", postinstall_source(tuple((name, len(body)) for name, body in bodies)),
                       p.REMOTE_ROOT, SNAPSHOT, OUTPUT, "installed", node=p.NODE)
        if post["logical_cpus"] != binding["logical_cpus"] or post["runtime"] != binding["runtime"]:
            raise RuntimeError("fixed core/runtime changed before submit")
    check_new_identity()
    command = ("env PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
               + p.PYTHON + " -u " + p.REMOTE_ROOT + "/" + SNAPSHOT + "/" + WORKER
               + " --binding-json " + p.REMOTE_ROOT + "/" + SNAPSHOT + "/configs/compare.json"
               + " --scheduler-task-id \"$SCHEDULEURM_TASK_ID\"")
    save("actual_submit_intent", dict(state="SOLE_SUBMIT_CONSUMED_BEFORE_CLI", signature=SIGNATURE,
                                      command=command, automatic_retry=False))
    args = [p.CLI, "submit", "--cmd", command, "--cwd", p.REMOTE_ROOT,
            "--description", "V10k seq17 corrected midpoint scalar comparison", "--signature", SIGNATURE,
            "--project", "sensing-compressibility", "--require-node", p.NODE,
            "--cpu", "1", "--ram-mb", "1024", "--vram", "0", "--max-auto-retry", "0",
            "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    try:
        reply = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submit_result", dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError("corrected submit uncertain; no replay") from exc
    save("submit_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode:
        raise RuntimeError("corrected sole submit failed; no replay")
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if len(ids) != 1:
        raise RuntimeError("corrected submitted identity uncertain; no replay")
    task = next(t for t in json.loads(p.existing.QUEUE_PATH.read_text())["tasks"] if t["id"] == ids[0])
    if (task.get("signature") != SIGNATURE or task.get("require_node") != p.NODE
            or task.get("max_auto_retry") != 0 or task.get("cpu_cores") != 1
            or task.get("ram_mb") != 1024 or not task.get("protect_from_auto_eviction")):
        raise RuntimeError("corrected task resource/identity differs")
    report = dict(state="SUBMITTED_CORRECTED_MIDPOINT_COMPARISON_ONCE", task_id=ids[0], node=p.NODE,
                  snapshot=SNAPSHOT, output_directory=OUTPUT, scientific_acceptance=False,
                  half2_dispatch_authorized=False, automatic_retry=False)
    save("receipt", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_BINDINGFIX_NO_RECONNECT_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        try:
            save("disposition", report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in p.existing.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
