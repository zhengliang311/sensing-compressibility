from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import (
    submit_stage2_pems_l1_transformer_baseline_seed_extension_20260930_via_gpu2 as submitter,
)


def test_exact_baseline_seeds_and_frozen_science() -> None:
    manifest = submitter.local_contract()["manifest"]
    assert [(row["array_index"], row["decoder_id"], row["model_seed"])
            for row in manifest["shards"]] == [
        (0, "true_none", 1), (1, "spectral_only", 1), (2, "true_none", 2), (3, "spectral_only", 2),
        (4, "true_none", 3), (5, "spectral_only", 3), (6, "true_none", 4), (7, "spectral_only", 4),
    ]
    assert manifest["source_code"] == submitter.r3.EXPECTED_SOURCE_CODE
    assert manifest["runtime"] == submitter.r3.EXPECTED_RUNTIME
    assert manifest["inputs"] == submitter.r3.EXPECTED_INPUTS
    assert manifest["worker"]["sha256"] == submitter.r3.EXPECTED_WORKER_SHA256
    assert manifest["restoration_contract"]["scaled_tolerance"] == 7.62939453125e-06
    assert all(row["budget_mode"] == "all" and row["reuse_from_coarse_directory"] is None
               for row in manifest["shards"])
    assert len(set(submitter.EXPECTED_OUTPUTS)) == 8
    assert tuple(row["output_directory"] for row in manifest["shards"]) == submitter.EXPECTED_OUTPUTS
    assert submitter.extension.JOB_NAME in submitter.FAMILY_JOB_NAMES
    assert submitter.JOB_NAME in submitter.FAMILY_JOB_NAMES


@pytest.mark.parametrize("change", ["seed", "decoder", "budget", "source", "input", "tolerance"])
def test_manifest_drift_rejected(monkeypatch, change: str) -> None:
    path = submitter.LOCAL_ROOT / submitter.MANIFEST_REL
    read = Path.read_bytes
    manifest = json.loads(read(path))
    if change in ("seed", "decoder", "budget"):
        key, value = {"seed": ("model_seed", 0), "decoder": ("decoder_id", "train_only_graph_support"),
                      "budget": ("budget_mode", "coarse")}[change]
        manifest["shards"][0][key] = value
    elif change == "source":
        manifest["worker"]["sha256"] = "0" * 64
    elif change == "input":
        manifest["input_identity_files"][next(iter(manifest["input_identity_files"]))]["size_bytes"] += 1
    else:
        manifest["restoration_contract"]["scaled_tolerance"] *= 2
    monkeypatch.setattr(Path, "read_bytes", lambda item: json.dumps(manifest).encode() if item == path else read(item))
    with pytest.raises(submitter.SubmissionError, match="fixed contract"):
        submitter.local_contract()


def test_launcher_resources_guard_and_no_reuse() -> None:
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text()
    for part in ("--array=0-7%2", "--cpus-per-task=12", "--mem=32G", "--gres=gpu:1",
                 "--time=2-00:00:00", "--no-requeue", "--device-index 0"):
        assert part in launcher
    assert launcher.index("assert_slurm_compute_context()") < launcher.index("import os, torch")
    assert launcher.index("assert_slurm_compute_context()") < launcher.index('exec "$PYTHON"')
    assert "export CUDA_VISIBLE_DEVICES=" not in launcher
    assert "--reuse-from-coarse-directory" not in launcher
    assert "readonly SEED=0" not in launcher


@pytest.mark.parametrize("extra", ["\nexport CUDA_VISIBLE_DEVICES=0\n", "\n--reuse-from-coarse-directory previous\n"])
def test_launcher_visibility_or_reuse_override_rejected(monkeypatch, extra: str) -> None:
    path = submitter.LOCAL_ROOT / submitter.LAUNCHER_REL
    read = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda item, *args, **kwargs:
                        read(item, *args, **kwargs) + extra if item == path else read(item, *args, **kwargs))
    with pytest.raises(submitter.SubmissionError, match="forbidden"):
        submitter.local_contract()


@pytest.mark.parametrize("blocker", ["same_family_queue", "node_queue", "intent_exists", "node_ok"])
def test_occupied_family_node_or_consumed_intent_refuses_before_node_probe(blocker: str) -> None:
    payload = {"errors": [], "existing_outputs": [], "mismatched_bundle": [], "same_family_queue": [],
               "node_queue": [], "intent_exists": False, "node_ok": True, "snapshot_exists": False}
    payload[blocker] = False if blocker == "node_ok" else True if blocker == "intent_exists" else ["19225|RUNNING"]

    class FakeSession:
        def login(self, _command):
            return SimpleNamespace(stdout=json.dumps(payload), returncode=20)

        def node(self, *_args):
            pytest.fail("occupied admission must refuse before a node probe")

    with pytest.raises(submitter.SubmissionError):
        submitter.run_audit(FakeSession(), submitter.local_contract(), require_bundle=False)


def test_reused_capacity_and_atomic_programs_preserve_exclusive_admission() -> None:
    source = submitter.node_audit_source(submitter.local_contract()["manifest"])
    assert submitter.node_audit_source is submitter.extension.node_audit_source
    compile(source, "<baseline-capacity-audit>", "exec")
    assert source.startswith(submitter.r3.NODE007_AUDIT)
    assert "busy+24<=logical" in source and "available>=64*1024**3" in source
    assert "os.O_WRONLY|os.O_CREAT|os.O_EXCL" in submitter.r3.ATOMIC_SUBMIT
    assert submitter.r3.ATOMIC_SUBMIT.count("['sbatch','--parsable'") == 1
    assert "same-family queue is nonempty" in submitter.r3.ATOMIC_SUBMIT
    assert "node007 queue is nonempty" in submitter.r3.ATOMIC_SUBMIT
    assert "mode=='created'" in submitter.r3.stage1_submit.INSTALL_FILE or "os.O_EXCL" in submitter.r3.stage1_submit.INSTALL_FILE


def mock_execution(monkeypatch, *, reply=None, failure=None):
    calls = []

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def login(self, command, **_kwargs):
            calls.append(command)
            if failure is not None:
                raise failure
            return reply

    monkeypatch.setattr(submitter, "Session", FakeSession)
    monkeypatch.setattr(submitter.r3, "verify_local_root", lambda: None)
    monkeypatch.setattr(submitter, "run_audit", lambda *_args, **_kwargs: {"ok": True})
    monkeypatch.setattr(submitter, "test_admission", lambda *_args, **_kwargs: "test-only")
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: [])
    return calls


def test_default_is_read_only(monkeypatch, capsys) -> None:
    calls = mock_execution(monkeypatch)
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: pytest.fail("default must not install"))
    assert submitter.main([]) == 0
    assert calls == []
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "PREFLIGHT_OK" and result["write_performed"] is False


@pytest.mark.parametrize("mode", ["disconnect", "invalid_json", "failed_sbatch"])
def test_unknown_submit_never_retries(monkeypatch, capsys, mode: str) -> None:
    reply = SimpleNamespace(returncode=0, stdout="not-json")
    failure = EOFError("transport disconnected") if mode == "disconnect" else None
    if mode == "failed_sbatch":
        reply = SimpleNamespace(returncode=30, stdout=json.dumps({"sbatch_returncode": 1, "stdout": ""}))
    calls = mock_execution(monkeypatch, reply=reply, failure=failure)
    assert submitter.main(["--submit"]) == 2
    assert len(calls) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "UNKNOWN_SUBMITTED" and result["automatic_retry_forbidden"] is True


def test_confirmed_submit_is_once_and_keeps_eight_coordinates(monkeypatch, capsys) -> None:
    reply = SimpleNamespace(returncode=0, stdout=json.dumps({"sbatch_returncode": 0, "stdout": "19230"}))
    calls = mock_execution(monkeypatch, reply=reply)
    assert submitter.main(["--submit"]) == 0
    assert len(calls) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["job_id"] == "19230" and len(result["coordinates"]) == 8
    assert result["automatic_retry_forbidden"] is True
