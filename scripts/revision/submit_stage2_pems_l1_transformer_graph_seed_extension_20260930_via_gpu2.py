"""Read-only preflight; --submit admits seeds 2/3/4 once using the accepted r3 source."""

from __future__ import annotations

import argparse
import base64
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import submit_stage2_pems_l1_transformer_graph_recovery_20260929_r3_via_gpu2 as r3

LOCAL_ROOT = Path(__file__).resolve().parents[2]
ATTEMPT_ID = "stage2_pems_l1_transformer_graph_seed_extension_20260930"
MANIFEST_REL = Path(f"configs/{ATTEMPT_ID}.json")
LAUNCHER_REL = Path(f"scripts/revision/launch_{ATTEMPT_ID}.sh")
GUARD_REL = Path("scripts/revision/hpc_compute_guard.py")
GUARD_SHA256 = "dc1156abc0d37deae3a570a960a000b54a189998d6014a3fca474800ba8f5ba2"
SNAPSHOT_REL = Path(f"code_snapshots/{ATTEMPT_ID}")
JOB_NAME = "s2-pems-gs-seeds234"
FAMILY_JOB_NAMES = (*r3.FAMILY_JOB_NAMES, JOB_NAME)
REMOTE_ROOT = r3.REMOTE_ROOT
FILES = (MANIFEST_REL, LAUNCHER_REL, GUARD_REL)
MODEL_SEEDS = (2, 3, 4)
EXPECTED_OUTPUTS = tuple(
    f"{REMOTE_ROOT}/data/stage2_pems_l1_transformer_all_train_only_graph_support_"
    f"seed{seed}_formal_20260930_extension" for seed in MODEL_SEEDS
)
EXPECTED_SLURM = {
    "job_name": JOB_NAME, "family_job_names": list(FAMILY_JOB_NAMES), "array": "0-2%2",
    "partition": "gpu", "nodelist": "node007", "nodes": 1, "tasks": 1,
    "cpus_per_task": 12, "memory_gib": 32, "gpus_per_task": 1, "walltime": "2-00:00:00",
}
SubmissionError = r3.SubmissionError
Session = r3.direct.Session


def local_contract() -> dict:
    manifest_bytes = (LOCAL_ROOT / MANIFEST_REL).read_bytes()
    manifest = json.loads(manifest_bytes)
    source_bytes = (LOCAL_ROOT / r3.SOURCE_CONFIG_REL).read_bytes()
    if r3.sha256_bytes(source_bytes) != r3.SOURCE_CONFIG_SHA256:
        raise SubmissionError("accepted r3 source config changed")
    source = json.loads(source_bytes)
    expected = {
        "schema": "stage2_pems_l1_transformer_graph_seed_extension_batch_v1",
        "attempt_id": ATTEMPT_ID, "snapshot_relative": SNAPSHOT_REL.as_posix(),
        "extends": {"array_job_id": "19218", "accepted_model_seeds": [0, 1]},
        "remote_root": REMOTE_ROOT, "python": r3.REMOTE_PYTHON,
        "worker": {"path": r3.REMOTE_WORKER, "sha256": r3.EXPECTED_WORKER_SHA256},
        "inputs": r3.EXPECTED_INPUTS, "source_code": r3.EXPECTED_SOURCE_CODE,
        "runtime": r3.EXPECTED_RUNTIME, "input_identity_files": source["input_identity_files"],
        "slurm": EXPECTED_SLURM,
        "device_contract": {"slurm_visible_gpu_count": 1, "worker_device_index": 0,
                            "manual_cuda_visible_devices_override": False},
        "compute_guard": {"relative_path": GUARD_REL.as_posix(), "sha256": GUARD_SHA256},
        "restoration_contract": {"roundoff_multiplier": 64, "scaled_tolerance": 7.62939453125e-06},
        "shards": [
            {"array_index": index, "decoder_id": "train_only_graph_support", "model_seed": seed,
             "budget_mode": "all", "reuse_from_coarse_directory": None, "output_directory": output}
            for index, (seed, output) in enumerate(zip(MODEL_SEEDS, EXPECTED_OUTPUTS, strict=True))
        ],
        "submission_status": "NOT_SUBMITTED",
    }
    if manifest != expected:
        raise SubmissionError("seed extension manifest differs from its fixed contract")
    if r3.sha256_bytes((LOCAL_ROOT / GUARD_REL).read_bytes()) != GUARD_SHA256:
        raise SubmissionError("compute guard changed")
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    required = (
        f"#SBATCH --job-name={JOB_NAME}", "#SBATCH --array=0-2%2", "#SBATCH --nodelist=node007",
        "#SBATCH --gres=gpu:1", "#SBATCH --cpus-per-task=12", "#SBATCH --mem=32G",
        "#SBATCH --time=2-00:00:00", "#SBATCH --no-requeue", "logs/s2_pems_gs_seeds234_%A_%a.out",
        "logs/s2_pems_gs_seeds234_%A_%a.err", r3.sha256_bytes(manifest_bytes),
        SNAPSHOT_REL.as_posix(), r3.SOURCE_SNAPSHOT_REL.as_posix(), r3.EXPECTED_WORKER_SHA256,
        GUARD_SHA256, "assert_slurm_compute_context()", "torch.cuda.device_count() != 1",
        "0) readonly SEED=2", "1) readonly SEED=3", "2) readonly SEED=4",
        "seed${SEED}_formal_20260930_extension", "--decoder-id train_only_graph_support",
        "--budget-mode all", "--device-index 0",
    )
    if any(part not in launcher for part in required):
        raise SubmissionError("seed extension launcher differs from its fixed contract")
    if "--reuse-from-coarse-directory" in launcher or re.search(
        r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE
    ):
        raise SubmissionError("reuse and GPU visibility overrides are forbidden")
    files = {(SNAPSHOT_REL / rel).as_posix(): r3.sha256_bytes((LOCAL_ROOT / rel).read_bytes())
             for rel in FILES}
    return {"manifest": manifest, "files": files,
            "launcher": f"{REMOTE_ROOT}/{(SNAPSHOT_REL / LAUNCHER_REL).as_posix()}"}


def node_audit_source(manifest: dict) -> str:
    source = json.loads((LOCAL_ROOT / r3.SOURCE_CONFIG_REL).read_bytes())
    source_root = f"{REMOTE_ROOT}/{source['snapshot_relative']}"
    visible = [manifest["python"], *manifest["inputs"].values(), *manifest["input_identity_files"],
               f"{source_root}/{r3.SOURCE_CONFIG_REL.as_posix()}",
               *(f"{source_root}/{rel}" for rel in source["code"]["files"])]
    return r3.NODE007_AUDIT + f"\nvisibility_paths={visible!r}\n" + r'''
import time
def cpu_sample():
    values=[int(value) for value in pathlib.Path('/proc/stat').read_text().splitlines()[0].split()[1:]]
    return sum(values[:8]), values[3]+values[4]
first=cpu_sample(); time.sleep(1); second=cpu_sample()
total=second[0]-first[0]; idle=second[1]-first[1]; logical=os.cpu_count()
if total<=0 or logical is None: raise SystemExit('CPU utilization sample is unavailable')
busy=logical*(total-idle)/total
memory={line.split(':')[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()}
available=memory['MemAvailable']*1024
missing=[value for value in visibility_paths if not pathlib.Path(value).exists()]
cpu_ok=busy+24<=logical; memory_ok=available>=64*1024**3
print(json.dumps(dict(logical_cpus=logical,observed_busy_cpus=busy,requested_peak_cpus=24,
    available_memory_bytes=available,requested_peak_memory_bytes=64*1024**3,
    cpu_ok=cpu_ok,memory_ok=memory_ok,missing_shared_paths=missing),sort_keys=True))
if not cpu_ok or not memory_ok or missing: raise SystemExit('node007 resource/path admission failed')
'''


def run_audit(session, contract: dict, *, require_bundle: bool) -> dict:
    reply = session.login(r3.direct.python_command(
        r3.REMOTE_AUDIT, REMOTE_ROOT, json.dumps(contract["manifest"], sort_keys=True),
        json.dumps(contract["files"], sort_keys=True), "1" if require_bundle else "0",
        json.dumps(FAMILY_JOB_NAMES), environment={"PYTHONDONTWRITEBYTECODE": "1"},
    ))
    payload = json.loads(reply.stdout)
    r3.verify_remote_audit_payload(payload, require_bundle=require_bundle)
    if reply.returncode:
        raise SubmissionError(f"remote audit blocked: {payload}")
    node = session.node("node007", r3.direct.python_command(
        node_audit_source(contract["manifest"]), environment={"PYTHONDONTWRITEBYTECODE": "1"}
    ))
    records = [json.loads(line) for line in node.stdout.splitlines() if line.strip()]
    if node.returncode:
        raise SubmissionError(f"node007 audit blocked: {records}; {node.stderr}")
    payload["node007"] = records
    return payload


def test_admission(session, contract: dict, *, installed: bool) -> str:
    if installed:
        script = shlex.quote(contract["launcher"])
        syntax, admission = "bash -n " + script, "sbatch --test-only " + script
    else:
        encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode("ascii")
        pipe = f"printf %s {shlex.quote(encoded)} | base64 -d | "
        syntax, admission = pipe + "bash -n", pipe + "sbatch --test-only"
    session.login(syntax).require("launcher Bash syntax")
    return session.login(admission).require("Slurm test-only admission").stdout.strip()


def install_bundle(session, contract: dict) -> list[dict]:
    installed = []
    for relative in FILES:
        destination = (SNAPSHOT_REL / relative).as_posix()
        data = (LOCAL_ROOT / relative).read_bytes()
        reply = session.login(r3.direct.python_command(
            r3.stage1_submit.INSTALL_FILE, REMOTE_ROOT, destination, contract["files"][destination],
            base64.b64encode(data).decode("ascii"), "755" if relative == LAUNCHER_REL else "644",
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )).require(f"exclusive install {destination}")
        installed.append(json.loads(reply.stdout))
    return installed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    submit_attempted = False
    try:
        r3.verify_local_root()
        contract = local_contract()
        with Session() as session:
            audit = run_audit(session, contract, require_bundle=False)
            admission = test_admission(session, contract, installed=False)
            if not args.submit:
                print(json.dumps({"state": "PREFLIGHT_OK", "write_performed": False,
                                  "remote": audit, "sbatch_test_only": admission}, sort_keys=True))
                return 0
            installed = install_bundle(session, contract)
            audit = run_audit(session, contract, require_bundle=True)
            admission = test_admission(session, contract, installed=True)
            submit_attempted = True
            reply = session.login(r3.direct.python_command(
                r3.ATOMIC_SUBMIT, REMOTE_ROOT,
                f"{REMOTE_ROOT}/{(SNAPSHOT_REL / MANIFEST_REL).as_posix()}", contract["launcher"],
                contract["files"][(SNAPSHOT_REL / MANIFEST_REL).as_posix()],
                contract["files"][(SNAPSHOT_REL / LAUNCHER_REL).as_posix()], JOB_NAME,
                json.dumps(FAMILY_JOB_NAMES),
                base64.b64encode(node_audit_source(contract["manifest"]).encode()).decode("ascii"),
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            ), timeout=180)
            outcome = json.loads(reply.stdout.splitlines()[-1])
            if reply.returncode or outcome["sbatch_returncode"]:
                raise SubmissionError(f"atomic submit did not confirm success: {outcome}")
            job_id = r3.stage1_submit.parse_job_id(outcome["stdout"])
            print(json.dumps({"state": "SUBMITTED", "job_id": job_id, "job_name": JOB_NAME,
                              "attempt_id": ATTEMPT_ID, "model_seeds": list(MODEL_SEEDS),
                              "installed": installed, "remote": audit, "sbatch_test_only": admission,
                              "automatic_retry_forbidden": True}, sort_keys=True))
            return 0
    except Exception as exc:
        print(json.dumps({"state": "UNKNOWN_SUBMITTED" if submit_attempted else "BLOCKED",
                          "error": str(exc), "job_name": JOB_NAME, "attempt_id": ATTEMPT_ID,
                          "automatic_retry_forbidden": submit_attempted}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
