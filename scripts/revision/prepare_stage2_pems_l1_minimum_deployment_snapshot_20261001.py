"""Prepare the distinct selector source bundle in memory, without installation."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Sequence

LOCAL_ROOT = Path(__file__).resolve().parents[2]
CONFIG_REL = Path("configs/stage2_pems_l1_minimum_deployment_hpc_20261001.json")
WORKER_REL = "scripts/revision/stage2_pems_l1_minimum_deployment_file_worker_20261001.py"
SERVICE_REL = "scripts/revision/stage2_retention_service_validation.py"
CURRENT_SERVICE_SHA256 = "2db0a86ef16ff97c7a68db98ed81b3c7db6b2ecd0bf95ecd42dc52f556359730"
APPROVED_SOURCE_IDENTITIES = {
    "scripts/revision/stage2_service_constrained_minimum_deployment.py":
        "20bb3e61bf56ff7cc00c397578c61aeecc3f1c0b9826768591347f838cbd34a8",
    SERVICE_REL: "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68",
    "scripts/revision/stage2_stage1_guided_complete_ranking.py":
        "3227c0732aa94139c8f9913142e813381929f9ac9bad028819eb1ed568178b1d",
    "scripts/revision/hpc_compute_guard.py":
        "dc1156abc0d37deae3a570a960a000b54a189998d6014a3fca474800ba8f5ba2",
    "scripts/revision/stage2_pems_l1_validation_resample_file_worker.py":
        "432346e7bc9c7d0ec2bbdbc01ae261eedc9da1b91b6948c8e1d0d2d679b34cbf",
    "scripts/revision/stage2_validation_curve_resample_bundle.py":
        "f6750d102d2f00c10b0ef674ba71e05d0c4b999ae5a4c37aeba006bfffc302bc",
}
STREAMING_READBACK = (
    b"        readback = hashlib.sha256()\n"
    b"        while chunk := handle.read(1024 * 1024):\n"
    b"            readback.update(chunk)\n"
    b"        observed = readback.hexdigest()"
)
APPROVED_READBACK = b'        observed = hashlib.file_digest(handle, "sha256").hexdigest()'


class SnapshotPreparationError(ValueError):
    """A preparation source does not have its approved binding."""


def restore_approved_service(payload: bytes) -> bytes:
    """Invert only the proved streaming-readback edit; never write the source."""

    if hashlib.sha256(payload).hexdigest() != CURRENT_SERVICE_SHA256:
        raise SnapshotPreparationError("current service source is not the known streaming version")
    if payload.count(STREAMING_READBACK) != 1:
        raise SnapshotPreparationError("the known service readback edit is not unique")
    restored = payload.replace(STREAMING_READBACK, APPROVED_READBACK, 1)
    if hashlib.sha256(restored).hexdigest() != APPROVED_SOURCE_IDENTITIES[SERVICE_REL]:
        raise SnapshotPreparationError("restored service bytes are not the approved 6941 source")
    return restored


def build_source_bundle(repository_root: Path = LOCAL_ROOT) -> dict[str, bytes]:
    """Return deployment-relative source bytes only; read no scientific inputs."""

    config_bytes = (repository_root / CONFIG_REL).read_bytes()
    config = json.loads(config_bytes)
    if (config["runtime"]["python_version"] != "3.13"
        or config["runtime"]["numpy_version"] != "2.4.4"
        or config["runtime"]["provisioning_status"] != "UNPROVISIONED"
        or config["runtime"]["verification_status"] != "UNVERIFIED"
        or config["selector_source_binding"] != "approved_original_bytes_worker_root_adaptation_in_memory"
        or config["service_source_input_sha256"] != CURRENT_SERVICE_SHA256
        or config["submission_status"] != "NOT_SUBMITTED" or config["scientific_status"] != "NOT_RUN"):
        raise SnapshotPreparationError("configuration differs from the preparation-only source/runtime contract")
    sources = config["source_files"]
    if set(sources) != set(APPROVED_SOURCE_IDENTITIES) | {WORKER_REL}:
        raise SnapshotPreparationError("selector module closure differs")
    for relative, identity in APPROVED_SOURCE_IDENTITIES.items():
        if sources[relative] != identity:
            raise SnapshotPreparationError(f"approved source binding differs: {relative}")
    bundle = {CONFIG_REL.as_posix(): config_bytes}
    for relative, identity in sources.items():
        payload = (repository_root / relative).read_bytes()
        if relative == SERVICE_REL:
            payload = restore_approved_service(payload)
        if hashlib.sha256(payload).hexdigest() != identity:
            raise SnapshotPreparationError(f"source bytes differ from the prepared binding: {relative}")
        bundle[relative] = payload
    return bundle


def preparation_report(bundle: dict[str, bytes]) -> dict:
    config = json.loads(bundle[CONFIG_REL.as_posix()])
    return dict(
        schema="stage2_pems_l1_minimum_deployment_snapshot_preparation_v1",
        action="prepare_in_memory", source_bundle_constructed_in_memory=True,
        snapshot_written=False, write_performed=False, scientific_inputs_read=False,
        scientific_computation_performed=False, runtime_installation_performed=False,
        submission_status=config["submission_status"], scientific_status=config["scientific_status"],
        runtime=config["runtime"], snapshot_relative=config["snapshot_relative"],
        source_file_count=len(bundle),
        files=[dict(relative_path=relative, size_bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest()) for relative, payload in bundle.items()],
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        print(json.dumps(preparation_report(build_source_bundle()), sort_keys=True))
        return 0
    except (OSError, KeyError, json.JSONDecodeError, SnapshotPreparationError) as exc:
        print(json.dumps(dict(status="PREPARATION_BLOCKED", error=str(exc),
                              write_performed=False, scientific_computation_performed=False), sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
