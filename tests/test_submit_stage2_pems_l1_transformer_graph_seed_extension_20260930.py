from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import (
    submit_stage2_pems_l1_transformer_graph_seed_extension_20260930_via_gpu2 as submitter,
)


def test_fixed_seed_extension_source_and_input_contract() -> None:
    contract = submitter.local_contract()
    manifest = contract["manifest"]
    coordinates = [(row["array_index"], row["model_seed"], row["budget_mode"])
                   for row in manifest["shards"]]
    assert coordinates == [(0, 2, "all"), (1, 3, "all"), (2, 4, "all")]
    assert manifest["extends"] == {"array_job_id": "19218", "accepted_model_seeds": [0, 1]}
    assert manifest["worker"] == {"path": submitter.r3.REMOTE_WORKER,
                                  "sha256": submitter.r3.EXPECTED_WORKER_SHA256}
    assert manifest["source_code"] == submitter.r3.EXPECTED_SOURCE_CODE
    assert manifest["runtime"] == submitter.r3.EXPECTED_RUNTIME
    source = json.loads((submitter.LOCAL_ROOT / submitter.r3.SOURCE_CONFIG_REL).read_bytes())
    assert manifest["input_identity_files"] == source["input_identity_files"]
    assert len(manifest["input_identity_files"]) == 6
    assert all(row["reuse_from_coarse_directory"] is None for row in manifest["shards"])
    assert tuple(row["output_directory"] for row in manifest["shards"]) == submitter.EXPECTED_OUTPUTS
    assert len(set(submitter.EXPECTED_OUTPUTS)) == 3
    assert manifest["restoration_contract"] == {
        "roundoff_multiplier": 64, "scaled_tolerance": 7.62939453125e-06,
    }


@pytest.mark.parametrize("change", ["seed", "source", "input", "tolerance"])
def test_manifest_changes_are_rejected(monkeypatch, change: str) -> None:
    path = submitter.LOCAL_ROOT / submitter.MANIFEST_REL
    original = Path.read_bytes
    manifest = json.loads(original(path))
    if change == "seed":
        manifest["shards"][0]["model_seed"] = 0
    elif change == "source":
        manifest["worker"]["sha256"] = "0" * 64
    elif change == "input":
        manifest["input_identity_files"][next(iter(manifest["input_identity_files"]))]["size_bytes"] += 1
    else:
        manifest["restoration_contract"]["scaled_tolerance"] *= 2
    monkeypatch.setattr(Path, "read_bytes", lambda item: json.dumps(manifest).encode()
                        if item == path else original(item))
    with pytest.raises(submitter.SubmissionError, match="fixed contract"):
        submitter.local_contract()


def test_launcher_bounded_resources_and_compute_guard() -> None:
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text()
    for part in ("--array=0-2%2", "--cpus-per-task=12", "--mem=32G", "--gres=gpu:1",
                 "--time=2-00:00:00", "--no-requeue", "--device-index 0", submitter.GUARD_SHA256):
        assert part in launcher
    assert launcher.index("assert_slurm_compute_context()") < launcher.index("import os, torch")
    assert launcher.index("assert_slurm_compute_context()") < launcher.index('exec "$PYTHON"')
    assert "torch.cuda.device_count() != 1" in launcher
    assert "export CUDA_VISIBLE_DEVICES=" not in launcher
    assert "--reuse-from-coarse-directory" not in launcher


def test_node_and_atomic_programs_parse_and_share_capacity_source() -> None:
    contract = submitter.local_contract()
    source = submitter.node_audit_source(contract["manifest"])
    compile(source, "<node007-extension-audit>", "exec")
    compile(submitter.r3.ATOMIC_SUBMIT, "<atomic-submit>", "exec")
    assert source.startswith(submitter.r3.NODE007_AUDIT)
    assert "time.sleep(1)" in source
    assert "busy+24<=logical" in source
    assert "available>=64*1024**3" in source
    assert "missing_shared_paths=missing" in source
    assert submitter.r3.REMOTE_WORKER in source
    assert "os.O_WRONLY|os.O_CREAT|os.O_EXCL" in submitter.r3.ATOMIC_SUBMIT
    assert submitter.r3.ATOMIC_SUBMIT.count("['sbatch','--parsable'") == 1


@pytest.mark.parametrize("busy_ticks, memory_gib, missing, passes", [
    (40, 64, False, True), (41, 64, False, False),
    (0, 63, False, False), (0, 64, True, False),
])
def test_live_capacity_admission_boundaries(monkeypatch, capsys, busy_ticks, memory_gib, missing, passes):
    # The sample spans 64 ticks on 64 CPUs; one busy tick is one observed busy CPU.
    stats = iter(["cpu 0 0 0 1000 0 0 0 0", f"cpu {busy_ticks} 0 0 {1064-busy_ticks} 0 0 0 0"])

    class FakePath:
        def __init__(self, value):
            self.value = value

        def read_text(self):
            return next(stats) if self.value == "/proc/stat" else f"MemAvailable: {memory_gib*1024**2} kB"

        def exists(self):
            return not missing

    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    source = submitter.node_audit_source(submitter.local_contract()["manifest"])
    capacity_source = source[len(submitter.r3.NODE007_AUDIT):]
    namespace = {"pathlib": SimpleNamespace(Path=FakePath),
                 "os": SimpleNamespace(cpu_count=lambda: 64), "json": json}
    if passes:
        exec(compile(capacity_source, "<synthetic-capacity-audit>", "exec"), namespace)
    else:
        with pytest.raises(SystemExit, match="resource/path admission failed"):
            exec(compile(capacity_source, "<synthetic-capacity-audit>", "exec"), namespace)
    result = json.loads(capsys.readouterr().out)
    assert result["observed_busy_cpus"] == busy_ticks
    assert result["requested_peak_cpus"] == 24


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


def test_default_preflight_does_not_install_or_submit(monkeypatch, capsys) -> None:
    calls = mock_execution(monkeypatch)
    monkeypatch.setattr(submitter, "install_bundle",
                        lambda *_args: pytest.fail("default must not install"))
    assert submitter.main([]) == 0
    assert calls == []
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "PREFLIGHT_OK" and result["write_performed"] is False


@pytest.mark.parametrize("mode", ["disconnect", "invalid_json", "failed_sbatch"])
def test_ambiguous_or_failed_submit_has_no_retry(monkeypatch, capsys, mode: str) -> None:
    reply = SimpleNamespace(returncode=0, stdout="not-json")
    failure = EOFError("transport disconnected") if mode == "disconnect" else None
    if mode == "failed_sbatch":
        reply = SimpleNamespace(returncode=30, stdout=json.dumps({
            "sbatch_returncode": 1, "stdout": "", "stderr": "not admitted",
        }))
    calls = mock_execution(monkeypatch, reply=reply, failure=failure)
    assert submitter.main(["--submit"]) == 2
    assert len(calls) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "UNKNOWN_SUBMITTED"
    assert result["automatic_retry_forbidden"] is True


def test_confirmed_submit_once_maps_new_seeds(monkeypatch, capsys) -> None:
    reply = SimpleNamespace(returncode=0, stdout=json.dumps({
        "sbatch_returncode": 0, "stdout": "19230", "stderr": "",
    }))
    calls = mock_execution(monkeypatch, reply=reply)
    assert submitter.main(["--submit"]) == 0
    assert len(calls) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["job_id"] == "19230" and result["model_seeds"] == [2, 3, 4]
    assert result["automatic_retry_forbidden"] is True
