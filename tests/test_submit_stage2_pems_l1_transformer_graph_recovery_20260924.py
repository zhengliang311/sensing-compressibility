from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts.revision import (
    submit_stage2_pems_l1_transformer_graph_recovery_20260924_via_gpu2 as submitter,
)


def eligible_remote_payload() -> dict[str, object]:
    return {
        "errors": [],
        "existing_outputs": [],
        "missing_bundle": [],
        "mismatched_bundle": [],
        "same_family_queue": [],
        "node_ok": True,
        "intent_exists": False,
    }


def test_local_contract_contains_only_two_graph_recovery_shards() -> None:
    contract = submitter.local_contract()
    manifest = contract["manifest"]
    shards = manifest["shards"]
    assert [(row["array_index"], row["decoder_id"], row["model_seed"]) for row in shards] == [
        (0, "train_only_graph_support", 0),
        (1, "train_only_graph_support", 1),
    ]
    assert [row["reuse_from_coarse_directory"] for row in shards] == [None, None]
    assert contract["outputs"] == list(submitter.EXPECTED_OUTPUTS)
    assert contract["attempt_id"] == submitter.ATTEMPT_ID
    assert contract["job_name"] == "s2-pems-gs-r1"
    assert contract["family_job_names"] == ["s2-pems-tf-r1", "s2-pems-gs-r1"]


def test_launcher_has_two_gpu_shards_and_no_empty_reuse_expansion() -> None:
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text(encoding="utf-8")
    assert "#SBATCH --array=0-1%2" in launcher
    assert "#SBATCH --gres=gpu:1" in launcher
    assert "#SBATCH --cpus-per-task=12" in launcher
    assert "#SBATCH --mem=32G" in launcher
    assert "--decoder-id train_only_graph_support" in launcher
    assert "--reuse-from-coarse-directory" not in launcher
    assert "${reuse[@]}" not in launcher
    assert re.search(r"^\s*reuse=", launcher, re.MULTILINE) is None
    assert re.search(r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE) is None


def test_changed_worker_identity_blocks_local_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(submitter, "EXPECTED_WORKER_SHA256", "0" * 64)
    with pytest.raises(submitter.SubmissionError, match="worker identity differs"):
        submitter.local_contract()


def test_remote_preflight_rejects_any_existing_output() -> None:
    payload = eligible_remote_payload()
    payload["existing_outputs"] = [submitter.EXPECTED_OUTPUTS[0]]
    with pytest.raises(submitter.SubmissionError, match="existing_outputs"):
        submitter.verify_remote_audit_payload(payload, require_bundle=False)


def test_remote_preflight_rejects_old_or_recovery_family_queue() -> None:
    for job_name in submitter.FAMILY_JOB_NAMES:
        payload = eligible_remote_payload()
        payload["same_family_queue"] = [f"19199|{job_name}|RUNNING|node007|node007"]
        with pytest.raises(submitter.SubmissionError, match="same_family_queue"):
            submitter.verify_remote_audit_payload(payload, require_bundle=False)


def test_remote_preflight_requires_complete_installed_snapshot() -> None:
    payload = eligible_remote_payload()
    payload["missing_bundle"] = ["code_snapshots/missing.json"]
    submitter.verify_remote_audit_payload(payload, require_bundle=False)
    with pytest.raises(submitter.SubmissionError, match="snapshot is incomplete"):
        submitter.verify_remote_audit_payload(payload, require_bundle=True)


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
        lambda _session, _contract, *, require_bundle: {"require_bundle": require_bundle},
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


def test_new_manifest_and_launcher_paths_are_inside_repository() -> None:
    for relative in (submitter.MANIFEST_REL, submitter.LAUNCHER_REL):
        path = submitter.LOCAL_ROOT / relative
        assert path.is_file()
        assert Path(submitter.LOCAL_ROOT) in path.parents
