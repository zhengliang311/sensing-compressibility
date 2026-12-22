from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts.revision import (
    submit_stage2_pems_l1_transformer_gpu_batch_20260923_via_gpu2 as submitter,
)


def test_local_contract_fixes_four_unique_shards() -> None:
    contract = submitter.local_contract()
    manifest = contract["manifest"]
    shards = manifest["shards"]
    assert [(row["decoder_id"], row["model_seed"]) for row in shards] == [
        ("true_none", 0),
        ("spectral_only", 0),
        ("train_only_graph_support", 0),
        ("train_only_graph_support", 1),
    ]
    assert len(set(contract["outputs"])) == 4
    assert shards[0]["reuse_from_coarse_directory"]
    assert shards[1]["reuse_from_coarse_directory"]
    assert shards[2]["reuse_from_coarse_directory"] is None
    assert shards[3]["reuse_from_coarse_directory"] is None


def test_launcher_uses_slurm_gpu_remapping_without_override() -> None:
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text(encoding="utf-8")
    assert "#SBATCH --array=0-3%4" in launcher
    assert "#SBATCH --gres=gpu:1" in launcher
    assert 'torch.cuda.device_count()' in launcher
    assert "--device-index 0" in launcher
    assert re.search(r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE) is None


def test_changed_worker_identity_blocks_local_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    original = submitter.EXPECTED_WORKER_SHA256
    monkeypatch.setattr(submitter, "EXPECTED_WORKER_SHA256", "0" * 64)
    with pytest.raises(submitter.SubmissionError, match="worker identity differs"):
        submitter.local_contract()
    assert original != "0" * 64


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


def test_manifest_and_launcher_paths_are_inside_repository() -> None:
    for relative in (submitter.MANIFEST_REL, submitter.LAUNCHER_REL):
        path = submitter.LOCAL_ROOT / relative
        assert path.is_file()
        assert Path(submitter.LOCAL_ROOT) in path.parents
