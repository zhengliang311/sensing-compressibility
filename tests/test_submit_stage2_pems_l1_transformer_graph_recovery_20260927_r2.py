from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.revision import (
    submit_stage2_pems_l1_transformer_graph_recovery_20260927_r2_via_gpu2 as submitter,
)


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


def test_contract_uses_repaired_remote_code_and_fresh_outputs() -> None:
    contract = submitter.local_contract()
    manifest = contract["manifest"]
    assert manifest["worker"] == {
        "path": submitter.REMOTE_WORKER,
        "sha256": submitter.EXPECTED_WORKER_SHA256,
    }
    assert manifest["source_code"] == submitter.EXPECTED_SOURCE_CODE
    assert manifest["runtime"] == submitter.EXPECTED_RUNTIME
    assert len(manifest["input_identity_files"]) == 6
    assert [
        (row["array_index"], row["decoder_id"], row["model_seed"], row["budget_mode"])
        for row in manifest["shards"]
    ] == [
        (0, "train_only_graph_support", 0, "all"),
        (1, "train_only_graph_support", 1, "all"),
    ]
    assert all(row["reuse_from_coarse_directory"] is None for row in manifest["shards"])
    assert len(set(contract["outputs"])) == 2
    assert all("formal_20260927_r2" in output for output in contract["outputs"])
    assert all("formal_20260923_r1" not in output for output in contract["outputs"])
    assert contract["job_name"] == "s2-pems-gs-r2"
    assert manifest["slurm"]["array"] == "0-1%2"


def test_launcher_pins_manifest_worker_resources_and_distinct_logs() -> None:
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text(encoding="utf-8")
    manifest_sha = submitter.sha256_bytes(
        (submitter.LOCAL_ROOT / submitter.MANIFEST_REL).read_bytes()
    )
    for fragment in (
        manifest_sha,
        submitter.EXPECTED_WORKER_SHA256,
        "#SBATCH --array=0-1%2",
        "#SBATCH --gres=gpu:1",
        "#SBATCH --cpus-per-task=12",
        "#SBATCH --mem=32G",
        "--budget-mode all",
        "--device-index 0",
        "logs/s2_pems_gs_r2_%A_%a.out",
        "logs/s2_pems_gs_r2_%A_%a.err",
    ):
        assert fragment in launcher
    assert "logs/s2_pems_gs_r1_%A_%a" not in launcher
    assert "--reuse-from-coarse-directory" not in launcher
    assert "export CUDA_VISIBLE_DEVICES=" not in launcher


def test_remote_audit_rejects_existing_outputs_and_stale_snapshot() -> None:
    payload = eligible_remote_payload()
    payload["existing_outputs"] = [submitter.EXPECTED_OUTPUTS[0]]
    with pytest.raises(submitter.SubmissionError, match="existing_outputs"):
        submitter.verify_remote_audit_payload(payload, require_bundle=False)
    payload = eligible_remote_payload(installed=True)
    with pytest.raises(submitter.SubmissionError, match="fresh r2 snapshot already exists"):
        submitter.verify_remote_audit_payload(payload, require_bundle=False)


def test_remote_audit_rejects_incomplete_installed_bundle_and_node_queue() -> None:
    payload = eligible_remote_payload(installed=True)
    payload["missing_bundle"] = ["fresh/launcher"]
    with pytest.raises(submitter.SubmissionError, match="snapshot is incomplete"):
        submitter.verify_remote_audit_payload(payload, require_bundle=True)
    payload = eligible_remote_payload()
    payload["node_queue"] = ["19199|other-project|PENDING|node007|Resources"]
    with pytest.raises(submitter.SubmissionError, match="node_queue"):
        submitter.verify_remote_audit_payload(payload, require_bundle=False)


def test_embedded_remote_programs_are_syntactically_valid() -> None:
    for name in ("REMOTE_AUDIT", "NODE007_AUDIT", "ATOMIC_SUBMIT"):
        compile(getattr(submitter, name), f"<{name}>", "exec")


def test_launcher_syntax_check_precedes_slurm_admission() -> None:
    class Reply:
        returncode = 0
        stdout = "admission accepted"
        stderr = ""

    class FakeSession:
        def __init__(self) -> None:
            self.commands: list[str] = []

        def login(self, command: str) -> Reply:
            self.commands.append(command)
            return Reply()

    session = FakeSession()
    contract = submitter.local_contract()
    assert submitter.test_admission(session, contract, installed=False) == "admission accepted"
    assert len(session.commands) == 2
    assert session.commands[0].endswith("| bash -n")
    assert session.commands[1].endswith("| sbatch --test-only")


def test_default_main_is_read_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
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
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "PREFLIGHT_OK"
    assert payload["write_performed"] is False
    assert Path(submitter.LOCAL_ROOT) in (submitter.LOCAL_ROOT / submitter.MANIFEST_REL).parents
