from __future__ import annotations

import json

import pytest

from scripts.revision import (
    submit_stage2_pems_l1_transformer_graph_recovery_20260929_r3_via_gpu2 as submitter,
)
from scripts.revision import upload_stage2_pems_formal_code_workspace as code_workspace


def eligible_remote_payload(*, installed: bool = False) -> dict[str, object]:
    return {
        "errors": [],
        "existing_outputs": [],
        "missing_bundle": [] if installed else ["fresh/manifest", "fresh/launcher"],
        "mismatched_bundle": [],
        "same_family_queue": [],
        "node_queue": [],
        "node_ok": True,
        "intent_exists": False,
        "snapshot_exists": installed,
    }


def test_r3_source_closure_and_formal_contract() -> None:
    contract = submitter.local_contract()
    manifest = contract["manifest"]
    source = json.loads((submitter.LOCAL_ROOT / submitter.SOURCE_CONFIG_REL).read_text())
    worker = "scripts/revision/stage2_train_only_transformer_file_worker.py"
    graph = "sensingcompress/nn/causal_graph_temporal_transformer.py"
    closure = code_workspace.dependency_closure((worker,))

    assert source["schema"] == "stage2_pems_l1_transformer_graph_bmm_source_config_v1"
    assert source["code"]["entrypoint"] == worker
    assert tuple(sorted(source["code"]["files"])) == closure
    assert len(closure) == 11
    assert source["code"]["files"][graph] == submitter.sha256_bytes(
        (submitter.LOCAL_ROOT / graph).read_bytes()
    )
    assert manifest["source_code"] == submitter.EXPECTED_SOURCE_CODE
    assert manifest["worker"] == {
        "path": submitter.REMOTE_WORKER,
        "sha256": submitter.EXPECTED_WORKER_SHA256,
    }
    assert manifest["runtime"] == submitter.EXPECTED_RUNTIME
    assert len(manifest["input_identity_files"]) == 6
    assert manifest["recovery_of"]["array_job_id"] == "19198"
    assert manifest["recovery_of"]["failed_array_indices"] == [1]
    assert "s2-pems-gs-r2" in manifest["slurm"]["family_job_names"]
    assert "s2-pems-gs-r3" == contract["job_name"]
    coordinates = [
        (row["array_index"], row["model_seed"], row["budget_mode"])
        for row in manifest["shards"]
    ]
    assert coordinates == [
        (0, 0, "all"),
        (1, 1, "all"),
    ]
    assert all(row["reuse_from_coarse_directory"] is None for row in manifest["shards"])
    assert len(set(contract["outputs"])) == 2
    assert all("formal_20260929_r3" in output for output in contract["outputs"])
    assert all("formal_20260927_r2" not in output for output in contract["outputs"])


def test_launcher_pins_new_source_and_fresh_logs() -> None:
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text()
    manifest_sha = submitter.sha256_bytes(
        (submitter.LOCAL_ROOT / submitter.MANIFEST_REL).read_bytes()
    )
    for fragment in (
        manifest_sha,
        submitter.EXPECTED_WORKER_SHA256,
        submitter.SOURCE_SNAPSHOT_REL.as_posix(),
        "#SBATCH --array=0-1%2",
        "logs/s2_pems_gs_r3_%A_%a.out",
        "logs/s2_pems_gs_r3_%A_%a.err",
        "--decoder-id train_only_graph_support",
        "--budget-mode all",
        "--device-index 0",
    ):
        assert fragment in launcher
    assert "--reuse-from-coarse-directory" not in launcher
    assert "export CUDA_VISIBLE_DEVICES=" not in launcher
    assert "stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1" not in launcher


def test_preflight_requires_new_source_and_absent_outputs() -> None:
    payload = eligible_remote_payload()
    payload["errors"] = ["source_code_config_missing"]
    with pytest.raises(submitter.SubmissionError, match="source_code_config_missing"):
        submitter.verify_remote_audit_payload(payload, require_bundle=False)
    payload = eligible_remote_payload()
    payload["existing_outputs"] = [submitter.EXPECTED_OUTPUTS[0]]
    with pytest.raises(submitter.SubmissionError, match="existing_outputs"):
        submitter.verify_remote_audit_payload(payload, require_bundle=False)


def test_embedded_remote_programs_parse_and_default_does_not_install(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in ("REMOTE_AUDIT", "NODE007_AUDIT", "ATOMIC_SUBMIT"):
        compile(getattr(submitter, name), f"<{name}>", "exec")

    class FakeSession:
        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(submitter.direct, "Session", FakeSession)
    monkeypatch.setattr(
        submitter,
        "run_audit",
        lambda _session, _contract, *, require_bundle: eligible_remote_payload(),
    )
    monkeypatch.setattr(
        submitter,
        "test_admission",
        lambda _session, _contract, *, installed: f"installed={installed}",
    )
    monkeypatch.setattr(
        submitter,
        "install_bundle",
        lambda *_args, **_kwargs: pytest.fail("default mode must not install"),
    )
    assert submitter.main([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "PREFLIGHT_OK"
    assert result["write_performed"] is False
