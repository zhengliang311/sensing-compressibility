"""New mocked adapter and launcher contracts; no real binding/input/worker execution."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import stage1_v10k_postpilot_parent_hpc_entry_20261007 as entry


@pytest.fixture
def prepared(monkeypatch):
    events = []
    # Synthetic interface only; this True value is not a real production review.
    binding = dict(reviewed=True, sequence=2, schema="synthetic")
    body = [json.dumps(binding).encode()]
    report = dict(state="COMPARISON_WORKER_COMPLETE", comparison=dict(state="PREPARATION_ONLY",
        scientific_execution_authorized=False), full_parent_acceptance="PENDING_INDEPENDENT_SCIENTIFIC_READBACK")
    def read(path):
        events.append("binding")
        assert str(path) == "/explicit/synthetic/binding.json"
        return body[0]
    def run(value):
        events.append("worker")
        assert value == binding
        return report
    def load():
        events.append("load")
        return SimpleNamespace(run=run)
    monkeypatch.setattr(entry.hpc_compute_guard, "assert_slurm_compute_context", lambda: events.append("guard") or "node004")
    monkeypatch.setattr(os, "getuid", lambda: 1004, raising=False)
    monkeypatch.setattr(os, "getgid", lambda: 1008, raising=False)
    monkeypatch.setattr(entry, "Path", lambda path: SimpleNamespace(read_bytes=lambda: read(path)))
    monkeypatch.setattr(entry, "fixed_worker", load)
    return events, binding, body, report


def test_fixed_worker_called_once_and_report_unchanged(prepared):
    events, _, _, report = prepared
    actual = entry.run("/explicit/synthetic/binding.json")
    assert events == ["guard", "binding", "load", "worker"]
    assert actual is report and actual["comparison"]["scientific_execution_authorized"] is False


@pytest.mark.parametrize("failure", ["slurm", "node", "uid", "gid"])
def test_context_failure_precedes_binding_worker_or_numpy(prepared, monkeypatch, failure):
    events, _, _, _ = prepared
    if failure == "slurm":
        monkeypatch.setattr(entry.hpc_compute_guard, "assert_slurm_compute_context", lambda: (_ for _ in ()).throw(RuntimeError("no allocation")))
    elif failure == "node":
        monkeypatch.setattr(entry.hpc_compute_guard, "assert_slurm_compute_context", lambda: "node007")
    elif failure == "uid": monkeypatch.setattr(os, "getuid", lambda: 0)
    else: monkeypatch.setattr(os, "getgid", lambda: 0)
    with pytest.raises((RuntimeError, ValueError)): entry.run("/explicit/synthetic/binding.json")
    assert not {"binding", "load", "worker"}.intersection(events)


@pytest.mark.parametrize("candidate", [False, None, "true"])
def test_preparation_candidate_or_missing_real_review_is_held(prepared, candidate):
    events, binding, body, _ = prepared
    binding["reviewed"] = candidate
    body[0] = json.dumps(binding).encode()
    with pytest.raises(ValueError, match="reviewed production"):
        entry.run("/explicit/synthetic/binding.json")
    assert events == ["guard", "binding"]


@pytest.mark.parametrize("body", [b"", b" " * 65537, b"[]", b"broken"],
                         ids=["empty", "oversized", "wrong-shape", "invalid-json"])
def test_invalid_binding_never_reaches_worker(prepared, body):
    events, _, holder, _ = prepared
    holder[0] = body
    with pytest.raises(ValueError): entry.run("/explicit/synthetic/binding.json")
    assert "load" not in events and "worker" not in events


def test_existing_report_failure_has_no_fallback_or_retry(prepared, monkeypatch):
    events, _, _, _ = prepared
    def fail():
        events.append("load")
        return SimpleNamespace(run=lambda value: (_ for _ in ()).throw(FileExistsError("exclusive report retained")))
    monkeypatch.setattr(entry, "fixed_worker", fail)
    with pytest.raises(FileExistsError): entry.run("/explicit/synthetic/binding.json")
    assert events == ["guard", "binding", "load"]


def test_cli_uses_explicit_binding_and_small_pending_report(prepared, capsys):
    assert entry.main(["--binding", "/explicit/synthetic/binding.json"]) == 0
    assert json.loads(capsys.readouterr().out)["full_parent_acceptance"].startswith("PENDING")


def test_new_launcher_requires_parameters_and_never_allocates_or_falls_back():
    path = Path(__file__).resolve().parents[1] / "scripts/revision/launch_stage1_v10k_postpilot_parent_comparison_20261007.sh"
    source = path.read_text(encoding="utf-8")
    assert "[[ $# -eq 3 ]]" in source and 'cd -- "$SNAPSHOT"' in source
    assert 'exec "$PYTHON" -B -s -u -m scripts.revision.stage1_v10k_postpilot_parent_hpc_entry_20261007' in source
    assert '--binding "$BINDING"' in source and "SLURM_JOB_ID" in source
    assert not any(word in source for word in ("#SBATCH", "sbatch", "srun", "sudo", "/home/", "--cpus", "--mem", "npz", "fallback"))
