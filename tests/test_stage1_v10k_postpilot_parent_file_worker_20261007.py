"""New mocked file-worker contracts only; all file bodies and arrays are synthetic."""

import hashlib
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from scripts.revision import stage1_v10k_postpilot_parent_file_worker_20261007 as worker

REAL_PUBLISH = worker.publish


@pytest.fixture
def prepared(monkeypatch):
    events, bodies = [], {}
    def bound(path, body):
        bodies[str(path)] = body
        return dict(path=str(path), size=len(body), sha256=hashlib.sha256(body).hexdigest())
    directory = Path(worker.__file__).resolve().parent
    sources = dict(worker=Path(worker.__file__).resolve(), guard=Path(worker.hpc_compute_guard.__file__).resolve(),
        comparison=directory / "stage1_v10k_postpilot_parent_comparison_20261007.py",
        release=directory / "build_stage1_v10k_post_pilot_release_20261006.py")
    parent, lower, upper, run = "all4_w10_104375_105000", "all4_w10_10437500_10468750_recert_r2", "all4_w10_10468750_10500000_recert_r2", "seq2_10468750_10500000_r2_slurm_20261006T074837Z"
    paths = dict(release=worker.RELEASE, lower_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{lower}.json",
        upper_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.json",
        upper_publication=f".slurm_runs/stage1_v10k/{run}/published.json",
        parent_summary=f"{worker.BASE}/v10k_slepc_slices/{parent}.json",
        parent_npz=f"{worker.BASE}/v10k_slepc_slices/{parent}.npz",
        upper_npz=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.npz")
    def payload():
        stream = io.BytesIO()
        np.savez(stream, eigenvalues=np.array([1., 2.]), modal_energy=np.array([3., 4.]),
                 relative_residual=np.array([np.nan]))  # The worker never reads residuals.
        return stream.getvalue()
    files = {name: bound(Path(worker.ROOT) / path, payload() if name.endswith("npz") else b"{}")
             for name, path in paths.items()}
    publication = dict(canonical={suffix: files[name]["path"] for name, suffix in
        (("upper_summary", "json"), ("upper_npz", "npz"))}, sha256={suffix: files[name]["sha256"]
        for name, suffix in (("upper_summary", "json"), ("upper_npz", "npz"))})
    files["upper_publication"] = bound(files["upper_publication"]["path"], json.dumps(publication).encode())
    release = dict(evidence_files=[dict(remote_relative_path=paths[name], **{key: files[name][key]
        for key in ("size", "sha256")}) for name in ("lower_summary", "parent_summary", "parent_npz")],
        boundary_reviews=[dict(sequence=1)])
    files["release"] = bound(files["release"]["path"], json.dumps(release).encode())
    binding = dict(schema=worker.SCHEMA, reviewed=True, sequence=2, files=files,
        sources={name: bound(path, b"synthetic source bytes") for name, path in sources.items()},
        runtime=dict(python_executable=sys.executable, python_version=sys.version.split()[0], numpy_version=np.__version__),
        output_relative_path="logs/stage1_v10k_postpilot_parent_comparison_20261007/synthetic.json")
    def compare(*args):
        events.append("compare")
        assert len(args) == 10 and all(array.shape == (2,) for array in args[6:])
        return dict(state="PREPARATION_ONLY", scientific_execution_authorized=False)
    comparison = SimpleNamespace(__file__=str(sources["comparison"]), TARGETS={2: (parent, [], 0., lower, 164, upper, 197, run, "19254")}, compare_parent=compare)
    verifier = SimpleNamespace(__file__=str(sources["release"]), verify_release_record=lambda value: events.append("release"))
    monkeypatch.setattr(worker.hpc_compute_guard, "assert_slurm_compute_context", lambda: events.append("guard") or "node004")
    monkeypatch.setattr(os, "getuid", lambda: 1004, raising=False)
    monkeypatch.setattr(os, "getgid", lambda: 1008, raising=False)
    monkeypatch.setenv("SLURM_JOB_ID", "SYNTHETIC")
    monkeypatch.setattr(Path, "read_bytes", lambda path: events.append("read") or bodies[str(path)])
    monkeypatch.setattr(worker, "modules", lambda: events.append("import") or (np, comparison, verifier))
    monkeypatch.setattr(worker, "publish", lambda path, report: events.append("publish"))
    return binding, events, bodies


def test_guarded_exact_closure_and_pending_report(prepared):
    binding, events, _ = prepared
    report = worker.run(binding)
    assert events[0] == "guard" and events[-2:] == ["compare", "publish"]
    assert events.index("import") > events.index("read")
    assert report["comparison"]["scientific_execution_authorized"] is False
    assert report["full_parent_acceptance"].startswith("PENDING")


@pytest.mark.parametrize("failure", ["slurm", "node", "uid", "gid", "unreviewed"])
def test_guards_precede_sources_inputs_and_import(prepared, monkeypatch, failure):
    binding, events, _ = prepared
    if failure == "slurm": monkeypatch.setattr(worker.hpc_compute_guard, "assert_slurm_compute_context", lambda: (_ for _ in ()).throw(RuntimeError("no job")))
    elif failure == "node": monkeypatch.setattr(worker.hpc_compute_guard, "assert_slurm_compute_context", lambda: "node007")
    elif failure == "uid": monkeypatch.setattr(os, "getuid", lambda: 0)
    elif failure == "gid": monkeypatch.setattr(os, "getgid", lambda: 0)
    else: binding["reviewed"] = False
    with pytest.raises((ValueError, RuntimeError)): worker.run(binding)
    assert not {"read", "import", "compare", "publish"}.intersection(events)


@pytest.mark.parametrize("failure", ["source", "runtime", "extra_lower_npz", "input", "release_pin", "publication_pin", "output"])
def test_binding_failure_prevents_compare_or_publication(prepared, failure):
    binding, events, bodies = prepared
    if failure == "source": binding["sources"]["comparison"]["sha256"] = "0" * 64
    elif failure == "runtime": binding["runtime"]["numpy_version"] = "other"
    elif failure == "extra_lower_npz": binding["files"]["lower_npz"] = {}
    elif failure == "input": bodies[binding["files"]["parent_npz"]["path"]] = b"changed"
    elif failure in ("release_pin", "publication_pin"):
        role = "release" if failure == "release_pin" else "upper_publication"
        body = json.loads(bodies[binding["files"][role]["path"]])
        if failure == "release_pin": body["evidence_files"][0]["sha256"] = "0" * 64
        else: body["sha256"]["npz"] = "0" * 64
        raw = json.dumps(body).encode()
        bodies[binding["files"][role]["path"]] = raw
        binding["files"][role].update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    else: binding["output_relative_path"] = "logs/settled.json"
    with pytest.raises(ValueError): worker.run(binding)
    assert "publish" not in events
    assert "compare" not in events


def test_exclusive_publication_preserves_existing_output(prepared, monkeypatch):
    monkeypatch.setattr(worker, "publish", REAL_PUBLISH)
    monkeypatch.setattr(Path, "mkdir", lambda *args, **kwargs: None)
    monkeypatch.setattr(Path, "open", lambda path, mode: (_ for _ in ()).throw(FileExistsError("retained")))
    with pytest.raises(FileExistsError): worker.run(prepared[0])


def test_real_publisher_uses_exclusive_small_json_only(monkeypatch):
    stream = MagicMock()
    stream.__enter__.return_value = stream
    modes = []
    monkeypatch.setattr(Path, "mkdir", lambda *args, **kwargs: None)
    monkeypatch.setattr(Path, "open", lambda path, mode: modes.append(mode) or stream)
    monkeypatch.setattr(os, "fsync", lambda descriptor: None)
    worker.publish(Path("synthetic.json"), dict(state="COMPARISON_WORKER_COMPLETE"))
    assert modes == ["xb"]
    assert json.loads(stream.write.call_args.args[0]) == dict(state="COMPARISON_WORKER_COMPLETE")
