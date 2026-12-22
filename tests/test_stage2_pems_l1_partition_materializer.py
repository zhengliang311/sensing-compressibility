from __future__ import annotations

import hashlib
import json
import os
import pickle
import shutil
import stat
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_pems_l1_partition_materializer as materializer

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace_tmp():
    root = ROOT / "output" / f"pytest_partition_materializer_{uuid.uuid4().hex}"
    root.mkdir()
    try:
        yield root
    finally:

        def make_writable_then_retry(function, path, _error):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            function(path)

        shutil.rmtree(root, onerror=make_writable_then_retry)


def small_spec() -> materializer.PartitionSpec:
    return materializer.PartitionSpec(
        scale_id=materializer.SCALE_ID,
        n_nodes=4,
        n_rows=12,
        train_stop=6,
        validation_stop=9,
        start=np.datetime64("2026-04-13T00:00:00", "us"),
        end=np.datetime64("2026-04-13T00:55:00", "us"),
        interval_seconds=300,
        split_policy_id="synthetic_fixed_split",
        split_policy_sha256="1" * 64,
    )


def small_cache(spec: materializer.PartitionSpec | None = None):
    spec = spec or small_spec()
    original = np.arange(spec.n_rows * spec.n_nodes, dtype=np.float64).reshape(
        spec.n_rows, spec.n_nodes
    )
    model = np.log1p(original)
    centered = model - model.mean(axis=0, keepdims=True)
    dates = pd.date_range(
        pd.Timestamp(spec.start),
        periods=spec.n_rows,
        freq=f"{spec.interval_seconds}s",
    )
    road = sp.csr_matrix(
        np.array(
            [
                [0.0, 1.0, 0.0, 0.0],
                [1.0, 0.0, 1.0, 0.0],
                [0.0, 1.0, 0.0, 1.0],
                [0.0, 0.0, 1.0, 0.0],
            ]
        )
    )
    return {
        "X": centered,
        "X_raw": model,
        "dates": dates,
        "coords": pd.DataFrame(
            {"Latitude": np.arange(spec.n_nodes)},
            index=np.arange(400000, 400000 + spec.n_nodes),
        ),
        "W_road": road,
        "meta": {
            "system": "pems",
            "scope": "d4_all_mainline_L1",
            "metric": "total_flow",
            "sampling": "5min",
            "log1p": True,
            "N": spec.n_nodes,
            "T": spec.n_rows,
        },
    }


def collect_keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {key for nested in value.values() for key in collect_keys(nested)}
    if isinstance(value, list):
        return {key for nested in value for key in collect_keys(nested)}
    return set()


def test_fixed_policy_identity_is_derived_from_explicit_preimage() -> None:
    expected = hashlib.sha256(
        json.dumps(
            materializer.SPLIT_POLICY_PAYLOAD,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    assert materializer.SPLIT_POLICY_SHA256 == expected
    assert materializer.PEMS_L1_SPEC.train_stop == 4032
    assert materializer.PEMS_L1_SPEC.validation_stop == 6048
    assert materializer.PEMS_L1_SPEC.n_rows == 8064


def test_prepare_uses_train_only_centering_and_exact_three_way_split() -> None:
    spec = small_spec()
    prepared = materializer.prepare_partitions(small_cache(spec), spec)
    assert prepared.train_model.shape == (6, 4)
    assert prepared.validation_model.shape == (3, 4)
    assert prepared.future_model.shape == (3, 4)
    assert np.max(np.abs(prepared.graph_fit_signal.mean(axis=0))) < 1e-14
    assert np.array_equal(prepared.train_original, np.expm1(prepared.train_model))
    assert np.array_equal(
        prepared.train_original_reference_mean,
        prepared.train_original.mean(axis=0),
    )
    assert prepared.detector_ids.tolist() == [400000, 400001, 400002, 400003]


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda cache: cache["meta"].__setitem__("sampling", "1h"), "metadata"),
        (lambda cache: cache["X"].__setitem__((0, 0), 99.0), "full-window-centered"),
        (
            lambda cache: cache.__setitem__(
                "dates",
                pd.DatetimeIndex(cache["dates"]).insert(1, cache["dates"][0])[:-1],
            ),
            "continuous",
        ),
        (
            lambda cache: cache.__setitem__(
                "W_road", sp.csr_matrix(np.triu(cache["W_road"].toarray()))
            ),
            "symmetric",
        ),
    ],
)
def test_source_contract_fails_closed(mutation, message) -> None:
    spec = small_spec()
    cache = small_cache(spec)
    mutation(cache)
    with pytest.raises(materializer.ContractError, match=message):
        materializer.prepare_partitions(cache, spec)


def test_materialization_separates_validation_visible_and_future_identities(
    workspace_tmp: Path,
) -> None:
    spec = small_spec()
    prepared = materializer.prepare_partitions(small_cache(spec), spec)
    output = workspace_tmp / "partitioned"
    reviewed_script = materializer.anchored_file_sha256(Path(materializer.__file__))
    result = materializer.materialize(
        prepared,
        output=output,
        source_sha256="2" * 64,
        source_bytes=1234,
        expected_script_sha256=reviewed_script,
        spec=spec,
        allowed_root=workspace_tmp,
    )
    assert result["write_performed"] is True
    validation = json.loads(
        (output / "validation_visible/manifest.json").read_text(encoding="utf-8")
    )
    future = json.loads((output / "sealed_future/manifest.json").read_text(encoding="utf-8"))
    assert validation["visibility"] == "training_and_validation_only"
    assert validation["future_observation_identity_included"] is False
    assert validation["signal_centering_scope"] == "training_partition_only"
    assert "future_model.npy" not in validation["files"]
    assert "future_original.npy" not in validation["files"]
    assert "future_model.npy" in future["files"]
    assert "future_original.npy" in future["files"]
    assert validation["partition"]["future_holdout_commitment"]["count"] == 3
    assert not any(key.startswith("future_observation_sha") for key in collect_keys(validation))
    assert "source_cache_sha256" not in collect_keys(validation)
    assert future["source_cache_sha256"] == "2" * 64
    assert future["source_cache_bytes"] == 1234
    assert validation["os_level_future_isolation_established"] is False
    assert validation["formal_validation_requires_validation_visible_only_mount"] is True
    assert np.array_equal(
        np.load(output / "validation_visible/train_model.npy", allow_pickle=False),
        prepared.train_model,
    )
    assert np.array_equal(
        np.load(output / "validation_visible/validation_model.npy", allow_pickle=False),
        prepared.validation_model,
    )
    assert (output / "complete.json").is_file()

    before = {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    }
    with pytest.raises(materializer.ContractError, match="already exists"):
        materializer.materialize(
            prepared,
            output=output,
            source_sha256="2" * 64,
            source_bytes=1234,
            expected_script_sha256=reviewed_script,
            spec=spec,
            allowed_root=workspace_tmp,
        )
    after = {
        path.relative_to(output).as_posix(): path.read_bytes()
        for path in output.rglob("*")
        if path.is_file()
    }
    assert after == before


def test_json_short_write_preserves_partial_and_blocks_reuse(
    workspace_tmp: Path, monkeypatch
) -> None:
    target = workspace_tmp / "partial.json"
    original_write = os.write
    calls = 0

    def fail_after_first(descriptor, payload):
        nonlocal calls
        calls += 1
        if calls == 1:
            return original_write(descriptor, payload[:1])
        raise OSError("injected short-write failure")

    monkeypatch.setattr(materializer.os, "write", fail_after_first)
    with pytest.raises(materializer.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        materializer.write_json_exclusive(
            target,
            {"ok": True},
            root=workspace_tmp,
        )
    assert target.exists()
    with pytest.raises(materializer.ContractError, match="already exists"):
        materializer.write_json_exclusive(
            target,
            {"ok": True},
            root=workspace_tmp,
        )


def test_readback_inode_change_is_preserved_as_unknown_partial(
    workspace_tmp: Path, monkeypatch
) -> None:
    target = workspace_tmp / "swapped.json"
    original_fstat = os.fstat
    calls = 0

    def changed_after_read(descriptor):
        nonlocal calls
        calls += 1
        observed = original_fstat(descriptor)
        if calls == 3:
            return SimpleNamespace(
                st_mode=observed.st_mode,
                st_dev=observed.st_dev,
                st_ino=observed.st_ino + 1,
                st_size=observed.st_size,
            )
        return observed

    monkeypatch.setattr(materializer.os, "fstat", changed_after_read)
    with pytest.raises(materializer.PartialArtifactError, match="UNKNOWN_OR_PARTIAL"):
        materializer.write_json_exclusive(target, {"ok": True}, root=workspace_tmp)
    assert target.exists()


def test_fixed_source_is_hashed_before_trusted_pickle_load(
    workspace_tmp: Path, monkeypatch
) -> None:
    path = workspace_tmp / "source.pkl"
    payload = pickle.dumps({"ok": True}, protocol=pickle.HIGHEST_PROTOCOL)
    path.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    original_loads = pickle.loads
    observed_trusted_bytes: list[bytes] = []

    def checked_loads(value: bytes):
        observed_trusted_bytes.append(value)
        return original_loads(value)

    def forbidden_stream_load(*_args, **_kwargs):
        raise AssertionError("trusted source must be deserialized from verified bytes")

    monkeypatch.setattr(materializer.pickle, "loads", checked_loads)
    monkeypatch.setattr(materializer.pickle, "load", forbidden_stream_load)
    assert materializer.load_fixed_source(
        path,
        expected_bytes=len(payload),
        expected_sha256=digest,
    ) == {"ok": True}
    assert observed_trusted_bytes == [payload]
    corrupted = bytearray(payload)
    corrupted[-1] ^= 1
    path.write_bytes(corrupted)
    observed_trusted_bytes.clear()
    with pytest.raises(materializer.ContractError, match="SHA-256 differs"):
        materializer.load_fixed_source(
            path,
            expected_bytes=len(payload),
            expected_sha256=digest,
        )
    assert observed_trusted_bytes == []
    path.write_bytes(payload + b"x")
    with pytest.raises(materializer.ContractError, match="size differs"):
        materializer.load_fixed_source(
            path,
            expected_bytes=len(payload),
            expected_sha256=digest,
        )


def test_main_marks_new_output_after_generic_failure_as_unknown_partial(
    workspace_tmp: Path, monkeypatch, capsys
) -> None:
    output = workspace_tmp / "appeared"
    prepared = materializer.prepare_partitions(small_cache(), small_spec())
    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "load_fixed_source", lambda _path: {})
    monkeypatch.setattr(materializer, "prepare_partitions", lambda _source: prepared)

    def fail_after_root_creation(_prepared, *, output: Path, **_kwargs):
        output.mkdir()
        raise RuntimeError("injected post-root failure")

    monkeypatch.setattr(materializer, "materialize", fail_after_root_creation)
    script_sha = materializer.anchored_file_sha256(Path(materializer.__file__))
    assert (
        materializer.main(
            [
                "--write",
                "--output",
                str(output),
                "--expected-script-sha256",
                script_sha,
            ]
        )
        == 3
    )
    report = json.loads(capsys.readouterr().out)
    assert report["write_performed"] == "UNKNOWN_OR_PARTIAL"
    assert report["automatic_retry_forbidden"] is True
    assert output.is_dir()


def test_main_marks_keyboard_interrupt_after_root_as_unknown_partial(
    workspace_tmp: Path, monkeypatch, capsys
) -> None:
    output = workspace_tmp / "interrupted"
    prepared = materializer.prepare_partitions(small_cache(), small_spec())
    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "load_fixed_source", lambda _path: {})
    monkeypatch.setattr(materializer, "prepare_partitions", lambda _source: prepared)

    def interrupt_after_root_creation(_prepared, *, output: Path, **_kwargs):
        output.mkdir()
        raise KeyboardInterrupt

    monkeypatch.setattr(materializer, "materialize", interrupt_after_root_creation)
    script_sha = materializer.anchored_file_sha256(Path(materializer.__file__))
    assert (
        materializer.main(
            [
                "--write",
                "--output",
                str(output),
                "--expected-script-sha256",
                script_sha,
            ]
        )
        == 3
    )
    report = json.loads(capsys.readouterr().out)
    assert report["write_performed"] == "UNKNOWN_OR_PARTIAL"
    assert report["automatic_retry_forbidden"] is True


def test_main_reports_verified_write_true_if_stdout_fails(
    workspace_tmp: Path, monkeypatch, capsys
) -> None:
    output = workspace_tmp / "completed"
    prepared = materializer.prepare_partitions(small_cache(), small_spec())
    monkeypatch.setattr(materializer, "verify_compute_context", lambda: None)
    monkeypatch.setattr(materializer, "load_fixed_source", lambda _path: {})
    monkeypatch.setattr(materializer, "prepare_partitions", lambda _source: prepared)

    def successful_materialization(_prepared, *, output: Path, **_kwargs):
        output.mkdir()
        return {"event": "complete", "write_performed": True}

    monkeypatch.setattr(materializer, "materialize", successful_materialization)
    original_emit = materializer._emit_json

    def fail_only_stdout(value, stream):
        if stream is materializer.sys.stdout:
            raise BrokenPipeError("injected stdout failure")
        original_emit(value, stream)

    monkeypatch.setattr(materializer, "_emit_json", fail_only_stdout)
    script_sha = materializer.anchored_file_sha256(Path(materializer.__file__))
    assert (
        materializer.main(
            [
                "--write",
                "--output",
                str(output),
                "--expected-script-sha256",
                script_sha,
            ]
        )
        == 4
    )
    captured = capsys.readouterr()
    assert captured.out == ""
    report = json.loads(captured.err)
    assert report["write_performed"] is True
    assert report["automatic_retry_forbidden"] is True
    assert output.is_dir()


def test_script_identity_is_checked_before_output_root_creation(workspace_tmp: Path) -> None:
    spec = small_spec()
    prepared = materializer.prepare_partitions(small_cache(spec), spec)
    output = workspace_tmp / "must_remain_absent"
    with pytest.raises(materializer.ContractError, match="identity differs"):
        materializer.materialize(
            prepared,
            output=output,
            source_sha256="2" * 64,
            source_bytes=1234,
            expected_script_sha256="0" * 64,
            spec=spec,
            allowed_root=workspace_tmp,
        )
    assert not output.exists()


def test_cli_exposes_no_force_or_split_override() -> None:
    help_text = Path(materializer.__file__).read_text(encoding="utf-8")
    assert 'add_argument("--force"' not in help_text
    assert 'add_argument("--train' not in help_text
    assert 'add_argument("--validation' not in help_text
    assert 'add_argument("--future' not in help_text
    assert materializer.parse_args([]).write is False
    assert materializer.parse_args([]).expected_script_sha256 is None
