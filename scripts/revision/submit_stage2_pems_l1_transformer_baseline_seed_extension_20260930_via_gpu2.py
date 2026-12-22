"""Read-only preflight; --submit admits the eight missing baseline shards once."""

from __future__ import annotations

import argparse
import base64
import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as pinned_transport
import submit_stage2_pems_l1_transformer_graph_seed_extension_20260930_via_gpu2 as extension

r3 = extension.r3
LOCAL_ROOT = Path(__file__).resolve().parents[2]
ATTEMPT_ID = "stage2_pems_l1_transformer_baseline_seed_extension_20260930"
MANIFEST_REL = Path(f"configs/{ATTEMPT_ID}.json")
LAUNCHER_REL = Path(f"scripts/revision/launch_{ATTEMPT_ID}.sh")
SNAPSHOT_REL = Path(f"code_snapshots/{ATTEMPT_ID}")
REMOTE_ROOT = r3.REMOTE_ROOT
JOB_NAME = "s2-pems-baseline-seeds1234"
FAMILY_JOB_NAMES = (*extension.FAMILY_JOB_NAMES, JOB_NAME)
COORDINATES = tuple((decoder, seed) for seed in range(1, 5)
                    for decoder in ("true_none", "spectral_only"))
EXPECTED_OUTPUTS = tuple(f"{REMOTE_ROOT}/data/stage2_pems_l1_transformer_all_{decoder}_"
                         f"seed{seed}_formal_20260930_baseline_extension" for decoder, seed in COORDINATES)
FILES = (MANIFEST_REL, LAUNCHER_REL, extension.GUARD_REL)
SubmissionError, Session = r3.SubmissionError, pinned_transport.Session
node_audit_source = extension.node_audit_source


def local_contract() -> dict:
    data = (LOCAL_ROOT / MANIFEST_REL).read_bytes()
    manifest = json.loads(data)
    source_data = (LOCAL_ROOT / r3.SOURCE_CONFIG_REL).read_bytes()
    if r3.sha256_bytes(source_data) != r3.SOURCE_CONFIG_SHA256:
        raise SubmissionError("accepted r3 source config changed")
    expected = {
        "schema": "stage2_pems_l1_transformer_baseline_seed_extension_batch_v1",
        "attempt_id": ATTEMPT_ID, "snapshot_relative": SNAPSHOT_REL.as_posix(),
        "extends": {"decoder_ids": ["true_none", "spectral_only"], "accepted_model_seeds": [0]},
        "remote_root": REMOTE_ROOT, "python": r3.REMOTE_PYTHON,
        "worker": {"path": r3.REMOTE_WORKER, "sha256": r3.EXPECTED_WORKER_SHA256},
        "inputs": r3.EXPECTED_INPUTS, "source_code": r3.EXPECTED_SOURCE_CODE,
        "runtime": r3.EXPECTED_RUNTIME, "input_identity_files": json.loads(source_data)["input_identity_files"],
        "slurm": {"job_name": JOB_NAME, "family_job_names": list(FAMILY_JOB_NAMES), "array": "0-7%2",
                  "partition": "gpu", "nodelist": "node007", "nodes": 1, "tasks": 1,
                  "cpus_per_task": 12, "memory_gib": 32, "gpus_per_task": 1, "walltime": "2-00:00:00"},
        "device_contract": {"slurm_visible_gpu_count": 1, "worker_device_index": 0,
                            "manual_cuda_visible_devices_override": False},
        "compute_guard": {"relative_path": extension.GUARD_REL.as_posix(), "sha256": extension.GUARD_SHA256},
        "restoration_contract": {"roundoff_multiplier": 64, "scaled_tolerance": 7.62939453125e-06},
        "shards": [{"array_index": index, "decoder_id": decoder, "model_seed": seed,
                    "budget_mode": "all", "reuse_from_coarse_directory": None, "output_directory": output}
                   for index, ((decoder, seed), output) in enumerate(zip(COORDINATES, EXPECTED_OUTPUTS, strict=True))],
        "submission_status": "NOT_SUBMITTED",
    }
    if manifest != expected:
        raise SubmissionError("baseline extension manifest differs from its fixed contract")
    if r3.sha256_bytes((LOCAL_ROOT / extension.GUARD_REL).read_bytes()) != extension.GUARD_SHA256:
        raise SubmissionError("compute guard changed")
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    required = (f"#SBATCH --job-name={JOB_NAME}", "#SBATCH --array=0-7%2", "#SBATCH --nodelist=node007",
                "#SBATCH --gres=gpu:1", "#SBATCH --cpus-per-task=12", "#SBATCH --mem=32G",
                "#SBATCH --time=2-00:00:00", "#SBATCH --no-requeue", r3.sha256_bytes(data),
                "logs/s2_pems_baseline_seeds1234_%A_%a.out", "logs/s2_pems_baseline_seeds1234_%A_%a.err",
                SNAPSHOT_REL.as_posix(), r3.SOURCE_SNAPSHOT_REL.as_posix(), r3.EXPECTED_WORKER_SHA256,
                extension.GUARD_SHA256, "assert_slurm_compute_context()", "torch.cuda.device_count() != 1",
                "all_${DECODER}_seed${SEED}_formal_20260930_baseline_extension", '--decoder-id "$DECODER"',
                '--model-seed "$SEED" --budget-mode all --device-index 0 --run',
                *(f"{index}) readonly SEED={seed} DECODER={decoder} ;;"
                  for index, (decoder, seed) in enumerate(COORDINATES)))
    if any(part not in launcher for part in required):
        raise SubmissionError("baseline extension launcher differs from its fixed contract")
    if "--reuse-from-coarse-directory" in launcher or re.search(
        r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE
    ):
        raise SubmissionError("reuse and GPU visibility overrides are forbidden")
    files = {(SNAPSHOT_REL / relative).as_posix(): r3.sha256_bytes((LOCAL_ROOT / relative).read_bytes())
             for relative in FILES}
    return {"manifest": manifest, "files": files,
            "launcher": f"{REMOTE_ROOT}/{(SNAPSHOT_REL / LAUNCHER_REL).as_posix()}"}


def run_audit(session, contract: dict, *, require_bundle: bool) -> dict:
    reply = session.login(r3.direct.python_command(
        r3.REMOTE_AUDIT, REMOTE_ROOT, json.dumps(contract["manifest"], sort_keys=True),
        json.dumps(contract["files"], sort_keys=True), "1" if require_bundle else "0",
        json.dumps(FAMILY_JOB_NAMES), environment={"PYTHONDONTWRITEBYTECODE": "1"}))
    payload = json.loads(reply.stdout)
    r3.verify_remote_audit_payload(payload, require_bundle=require_bundle)
    if reply.returncode:
        raise SubmissionError(f"remote audit blocked: {payload}")
    reply = session.node("node007", r3.direct.python_command(
        node_audit_source(contract["manifest"]), environment={"PYTHONDONTWRITEBYTECODE": "1"}))
    payload["node007"] = [json.loads(line) for line in reply.stdout.splitlines() if line.strip()]
    if reply.returncode:
        raise SubmissionError(f"node007 audit blocked: {payload['node007']}; {reply.stderr}")
    return payload


def test_admission(session, contract: dict, *, installed: bool) -> str:
    if installed:
        return extension.test_admission(session, contract, installed=True)
    encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode("ascii")
    pipe = f"printf %s {shlex.quote(encoded)} | base64 -d | "
    session.login(pipe + "bash -n").require("baseline launcher Bash syntax")
    return session.login(pipe + "sbatch --test-only").require("Slurm test-only admission").stdout.strip()


def install_bundle(session, contract: dict) -> list[dict]:
    receipts = []
    for relative in FILES:
        destination = (SNAPSHOT_REL / relative).as_posix()
        reply = session.login(r3.direct.python_command(
            r3.stage1_submit.INSTALL_FILE, REMOTE_ROOT, destination, contract["files"][destination],
            base64.b64encode((LOCAL_ROOT / relative).read_bytes()).decode("ascii"),
            "755" if relative == LAUNCHER_REL else "644",
            environment={"PYTHONDONTWRITEBYTECODE": "1"})).require(f"exclusive install {destination}")
        receipts.append(json.loads(reply.stdout))
    return receipts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    attempted = False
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
            receipts = install_bundle(session, contract)
            audit = run_audit(session, contract, require_bundle=True)
            admission = test_admission(session, contract, installed=True)
            attempted = True
            reply = session.login(r3.direct.python_command(
                r3.ATOMIC_SUBMIT, REMOTE_ROOT, f"{REMOTE_ROOT}/{(SNAPSHOT_REL / MANIFEST_REL).as_posix()}",
                contract["launcher"], contract["files"][(SNAPSHOT_REL / MANIFEST_REL).as_posix()],
                contract["files"][(SNAPSHOT_REL / LAUNCHER_REL).as_posix()], JOB_NAME, json.dumps(FAMILY_JOB_NAMES),
                base64.b64encode(node_audit_source(contract["manifest"]).encode()).decode("ascii"),
                environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=180)
            outcome = json.loads(reply.stdout.splitlines()[-1])
            if reply.returncode or outcome["sbatch_returncode"]:
                raise SubmissionError(f"atomic submit did not confirm success: {outcome}")
            job_id = r3.stage1_submit.parse_job_id(outcome["stdout"])
            print(json.dumps({"state": "SUBMITTED", "job_id": job_id, "job_name": JOB_NAME,
                              "attempt_id": ATTEMPT_ID, "coordinates": COORDINATES, "installed": receipts,
                              "remote": audit, "sbatch_test_only": admission,
                              "automatic_retry_forbidden": True}, sort_keys=True))
            return 0
    except Exception as exc:
        print(json.dumps({"state": "UNKNOWN_SUBMITTED" if attempted else "BLOCKED", "error": str(exc),
                          "job_name": JOB_NAME, "attempt_id": ATTEMPT_ID,
                          "automatic_retry_forbidden": attempted}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
