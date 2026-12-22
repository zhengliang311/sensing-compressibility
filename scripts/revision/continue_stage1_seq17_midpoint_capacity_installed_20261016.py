"""Later one-shot continuation of the installed capacity-aware comparison.

Do not execute in the run whose selected-session post-install request failed.
Reuse exactly its node, core, source, output and scientific identity; no install.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_seq17_midpoint_capacity_20261016 as prepared

ROOT = prepared.ROOT
BASE = "logs/stage1_seq17_midpoint_capacity_installed_continuation_20261016_r1"
NODE = "node001"
PAIR = [48, 144]


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def pending_installation():
    installation = json.loads((ROOT / (prepared.BASE + ".installation.json")).read_text())
    failed = json.loads((ROOT / (prepared.BASE + ".postinstall_admission.json")).read_text())
    if (installation["returncode"] != 0 or installation["stderr"]
            or failed["returncode"] != 1 or failed["stdout"]
            or "installed members not visible within15s" not in failed["stderr"]):
        raise RuntimeError("retained installation/visibility disposition differs")
    files = json.loads(installation["stdout"])
    if files["state"] != "EXCLUSIVELY_INSTALLED":
        raise RuntimeError("original exclusive installation not recorded")
    members = [(item["relative"].removeprefix(prepared.SNAPSHOT + "/"), item["size"])
               for item in files["files"]]
    if members != [(prepared.WORKER, 15067), ("configs/compare.json", 4872)]:
        raise RuntimeError("original installed two-member identity differs")
    return members


def check_unsubmitted():
    for base in (prepared.BASE, BASE):
        for suffix in ("actual_submit_intent", "submit_result", "receipt"):
            if (ROOT / (base + "." + suffix + ".json")).exists():
                raise RuntimeError("submit record exists; no replay")
    tasks = json.loads(prepared.p.existing.QUEUE_PATH.read_text(encoding="utf-8"))["tasks"]
    if any(task.get("signature") == prepared.SIGNATURE for task in tasks):
        raise RuntimeError("installed scientific identity already has a task")


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", scope="LATER_INSTALLED_ONLY_CONTINUATION",
                        node=NODE, logical_cpus=PAIR, source_installation=False, automatic_retry=False))
    members = pending_installation()
    check_unsubmitted()
    binding = json.loads((ROOT / (prepared.BASE + ".binding.json")).read_text())
    if (binding["node"] != NODE or binding["logical_cpus"] != PAIR
            or binding["output_directory"] != prepared.OUTPUT):
        raise RuntimeError("original frozen execution binding differs")
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with prepared.p.existing.KeyObservationSession(keys) as session:
        command = prepared.p.existing.transport.python_command(prepared.resource_source(),
            prepared.REMOTE_ROOT, prepared.SNAPSHOT, prepared.OUTPUT, NODE, "installed",
            json.dumps(PAIR), json.dumps(members),
            environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                         "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
        reply = session.node(NODE, command, timeout=60)
        save("admission_result", dict(selected_gateway=session.selected_gateway,
             returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("installed-only request incomplete; no further remote action")
        report = json.loads(reply.stdout)
        prepared.validate_capture(report, NODE)
        if not report["eligible"]:
            return dict(state="HOLD_FROZEN_CORE_NOT_CURRENTLY_ELIGIBLE", scientific_submission=False)
        if report["logical_cpus"] != PAIR or report["runtime"] != binding["runtime"]:
            raise RuntimeError("original frozen core/runtime differs")
    check_unsubmitted()
    command = ("env PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
               + prepared.p.PYTHON + " -u " + prepared.REMOTE_ROOT + "/" + prepared.SNAPSHOT + "/" + prepared.WORKER
               + " --binding-json " + prepared.REMOTE_ROOT + "/" + prepared.SNAPSHOT + "/configs/compare.json"
               + " --scheduler-task-id \"$SCHEDULEURM_TASK_ID\"")
    save("actual_submit_intent", dict(state="SOLE_SUBMIT_CONSUMED_BEFORE_CLI", signature=prepared.SIGNATURE,
                                      node=NODE, command=command, source_installation=False))
    args = [prepared.p.CLI, "submit", "--cmd", command, "--cwd", prepared.REMOTE_ROOT,
            "--description", "V10k seq17 midpoint comparison on a measured disjoint core",
            "--signature", prepared.SIGNATURE, "--project", "sensing-compressibility", "--require-node", NODE,
            "--cpu", "1", "--ram-mb", "1024", "--vram", "0", "--max-auto-retry", "0",
            "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    try:
        reply = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submit_result", dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError("sole submit uncertain; no replay") from exc
    save("submit_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode:
        raise RuntimeError("sole submit failed; no replay")
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if len(ids) != 1:
        raise RuntimeError("sole submitted identity uncertain; no replay")
    task = next(t for t in json.loads(prepared.p.existing.QUEUE_PATH.read_text())["tasks"] if t["id"] == ids[0])
    if (task.get("signature") != prepared.SIGNATURE or task.get("require_node") != NODE
            or task.get("cpu_cores") != 1 or task.get("ram_mb") != 1024
            or task.get("max_auto_retry") != 0 or not task.get("protect_from_auto_eviction")):
        raise RuntimeError("sole task resource/identity differs")
    report = dict(state="SUBMITTED_INSTALLED_CAPACITY_COMPARISON_ONCE", task_id=ids[0], node=NODE,
                  logical_cpus=PAIR, source_installation=False, scientific_acceptance=False,
                  half2_dispatch_authorized=False, automatic_retry=False)
    save("receipt", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_INSTALLED_CAPACITY_NO_RECONNECT_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        try:
            save("disposition", report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in prepared.p.existing.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
