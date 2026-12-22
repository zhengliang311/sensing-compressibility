"""Continue the installed midpoint check using measured, disjoint resources.

Other node005 scheduler tasks do not establish resource occupation. The original
fresh admission and installed worker remain responsible for actual core,
affinity, load, memory and lock checks; neither installed member is changed.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_seq17_midpoint_installed_20261016 as installed

prepared = installed.prepared
ROOT = prepared.ROOT
BASE = "logs/stage1_seq17_midpoint_resource_aware_continuation_20261016_r1"


def save(label, payload):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True)
        stream.write("\n")


def assert_submit_unattempted(present_submit_records, tasks):
    if present_submit_records:
        raise RuntimeError("previous submission record exists; hold without replay: "
                           + ", ".join(present_submit_records))
    if any(task.get("signature") == prepared.SIGNATURE for task in tasks):
        raise RuntimeError("scientific signature already has a scheduler record")


def validate_unsubmitted_preparation():
    failure = json.loads((ROOT / "logs/stage1_seq17_midpoint_preparation_failure_disposition_20261016_r1.json").read_text())
    if (failure["scheduleurm_submit_called"] is not False
            or failure["boundary_comparison_actual_opportunity"] != "UNATTEMPTED"):
        raise RuntimeError("original scientific opportunity is not unattempted")
    # The first continuation stopped at its local node-exclusivity guard. Its
    # preparation intent stays consumed; any actual-submit record forbids this
    # new correction as well, including uncertain submissions.
    candidates = [prepared.BASE + "." + suffix + ".json"
                  for suffix in ("submit_result", "receipt")]
    candidates += [base + "." + suffix + ".json"
                   for base in (installed.BASE, BASE)
                   for suffix in ("actual_submit_intent", "submit_result", "receipt")]
    queue = json.loads(prepared.existing.QUEUE_PATH.read_text(encoding="utf-8"))
    assert_submit_unattempted([path for path in candidates if (ROOT / path).exists()], queue["tasks"])


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", purpose="MEASURED_RESOURCE_CONTROLLER_CORRECTION_ONLY",
                        snapshot=prepared.SNAPSHOT, output=prepared.OUTPUT,
                        source_installation=False, automatic_retry=False))
    validate_unsubmitted_preparation()
    binding = json.loads((ROOT / (prepared.BASE + ".binding.json")).read_text())
    identities = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519")
                  for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with prepared.existing.KeyObservationSession(identities) as session:
        reply = session.node(prepared.NODE, prepared.existing.transport.python_command(
            installed.admission_source(), prepared.REMOTE_ROOT, prepared.SNAPSHOT, prepared.OUTPUT, "installed",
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
    queue = json.loads(prepared.existing.QUEUE_PATH.read_text(encoding="utf-8"))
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
        report = dict(state="HOLD_RESOURCE_AWARE_CONTINUATION_NO_RECONNECT_NO_REPLAY",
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
