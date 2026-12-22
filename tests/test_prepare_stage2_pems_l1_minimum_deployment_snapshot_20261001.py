from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.revision import prepare_stage2_pems_l1_minimum_deployment_snapshot_20261001 as prepare


def test_source_bundle_keeps_selector_original_and_restores_only_approved_service():
    bundle = prepare.build_source_bundle()
    assert len(bundle) == 8
    selector = "scripts/revision/stage2_service_constrained_minimum_deployment.py"
    assert bundle[selector] == (prepare.LOCAL_ROOT / selector).read_bytes()
    assert b'REPOSITORY_ROOT = Path(r"D:\\FFFFFFFFFFFFFFF\\NaturePaper_SensorCompress\\sensing-compressibility")' in bundle[selector]
    current = (prepare.LOCAL_ROOT / prepare.SERVICE_REL).read_bytes()
    assert bundle[prepare.SERVICE_REL] == current.replace(prepare.STREAMING_READBACK, prepare.APPROVED_READBACK, 1)
    assert hashlib.sha256(bundle[prepare.SERVICE_REL]).hexdigest() == prepare.APPROVED_SOURCE_IDENTITIES[prepare.SERVICE_REL]
    for relative, identity in prepare.APPROVED_SOURCE_IDENTITIES.items():
        assert hashlib.sha256(bundle[relative]).hexdigest() == identity
        if relative != prepare.SERVICE_REL:
            assert bundle[relative] == (prepare.LOCAL_ROOT / relative).read_bytes()
    assert bundle[prepare.WORKER_REL] == (prepare.LOCAL_ROOT / prepare.WORKER_REL).read_bytes()


def test_preparation_reads_only_source_and_config_and_never_writes(monkeypatch):
    original = Path.read_bytes
    observed = []

    def read_bytes(path):
        observed.append(path.relative_to(prepare.LOCAL_ROOT).as_posix())
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    monkeypatch.setattr(Path, "write_bytes", lambda *_args: pytest.fail("source preparation must not write"))
    monkeypatch.setattr(Path, "write_text", lambda *_args, **_kwargs: pytest.fail("source preparation must not write"))
    bundle = prepare.build_source_bundle()
    assert set(observed) == set(bundle)
    assert all(path.startswith(("scripts/revision/", "configs/")) for path in observed)
    assert not any("prediction" in path or path.endswith((".npz", ".csv", ".pt")) for path in observed)


@pytest.mark.parametrize("change", ["numpy", "approved_service", "selector_bytes"])
def test_unapproved_source_or_relaxed_numpy_is_rejected(monkeypatch, change):
    original = Path.read_bytes
    config_path = prepare.LOCAL_ROOT / prepare.CONFIG_REL
    config = json.loads(original(config_path))
    if change == "numpy":
        config["runtime"]["numpy_version"] = "1.26.4"
    elif change == "approved_service":
        config["source_files"][prepare.SERVICE_REL] = prepare.CURRENT_SERVICE_SHA256

    def read_bytes(path):
        if path == config_path:
            return json.dumps(config).encode()
        payload = original(path)
        if change == "selector_bytes" and path.name == "stage2_service_constrained_minimum_deployment.py":
            return payload + b"\n# altered source\n"
        return payload

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    with pytest.raises(prepare.SnapshotPreparationError):
        prepare.build_source_bundle()


def test_default_cli_reports_unprovisioned_preparation_not_execution(monkeypatch, capsys):
    config = json.loads((prepare.LOCAL_ROOT / prepare.CONFIG_REL).read_bytes())
    monkeypatch.setattr(prepare, "build_source_bundle", lambda: {prepare.CONFIG_REL.as_posix(): json.dumps(config).encode()})
    assert prepare.main([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["write_performed"] is False and report["scientific_computation_performed"] is False
    assert report["scientific_inputs_read"] is False and report["runtime_installation_performed"] is False
    assert report["runtime"]["provisioning_status"] == "UNPROVISIONED"
    assert report["runtime"]["verification_status"] == "UNVERIFIED"
    assert report["submission_status"] == "NOT_SUBMITTED" and report["scientific_status"] == "NOT_RUN"


def test_preparation_cli_has_no_scientific_run_switch(monkeypatch):
    monkeypatch.setattr(prepare, "build_source_bundle", lambda: pytest.fail("--run must not construct or execute"))
    with pytest.raises(SystemExit) as outcome:
        prepare.main(["--run"])
    assert outcome.value.code == 2
