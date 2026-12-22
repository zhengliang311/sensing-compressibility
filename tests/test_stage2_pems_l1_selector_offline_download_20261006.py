"""Mocked download-only contracts; no sessions, actual package bodies or solver."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shlex
from types import SimpleNamespace

import pytest

from scripts.revision import download_stage2_pems_l1_selector_offline_packages_20261006_via_gpu2 as entry


@pytest.fixture
def prepared_context():
    plan = json.loads((entry.LOCAL_ROOT / entry.PLAN_REL).read_text(encoding="utf-8"))
    return plan, entry.load_local_preparation(plan)


def test_actual_frozen_small_metadata_is_used_without_resolving(prepared_context):
    _plan, context = prepared_context
    assert entry.Session is entry.pinned_transport.Session
    assert len(context["packages"]) == 31
    assert context["archive_total_bytes"] == 73242170
    packages = {item["name"]: item for item in context["packages"]}
    assert packages["python"]["version"] == "3.13.15"
    assert packages["numpy"]["build"] == "py313hf6604e3_0"
    assert "--download-only" in context["download_argv"] and "--no-rc" in context["download_argv"]
    assert not set(("--dry-run", "--offline", "--channel")) & set(context["download_argv"])
    assert context["download_argv"][-1] == context["tool_root"] + "/source_explicit.txt"
    assert entry.minimum_free_bytes(context) == 1073741824
    assert entry.cache_archive_relative_path(packages["python"]) == (
        "root/pkgs/https/conda.anaconda.org/conda-forge/linux-64/" + packages["python"]["filename"])


@pytest.mark.parametrize("name,key,value", [
    ("prepare_receipt.json", "state", "GPU2_PREPARATION_FAILED"),
    ("prepare_receipt.json", "native_solver_target_bound", False),
    ("prepare_intent.json", "software_transferred", True),
    ("prepare_receipt.json", "package_count", 30),
])
def test_incomplete_or_changed_first_phase_is_not_replayed(prepared_context, name, key, value):
    plan, _context = prepared_context
    directory = entry.LOCAL_ROOT / entry.COPIES_REL
    inputs = {source: (directory / source).read_text(encoding="utf-8") if source.endswith(".txt")
              else json.loads((directory / source).read_bytes()) for source in entry.SOURCE_NAMES}
    inputs[name][key] = value
    with pytest.raises(ValueError):
        entry.validate_prepared_inputs(plan, inputs)


def test_source_explicit_must_remain_original_complete_urls(prepared_context):
    plan, _context = prepared_context
    directory = entry.LOCAL_ROOT / entry.COPIES_REL
    inputs = {source: (directory / source).read_text(encoding="utf-8") if source.endswith(".txt")
              else json.loads((directory / source).read_bytes()) for source in entry.SOURCE_NAMES}
    inputs["source_explicit.txt"] = "@EXPLICIT\nfile:///other-project/python.conda\n"
    with pytest.raises(ValueError, match="source-explicit identity differs"):
        entry.validate_prepared_inputs(plan, inputs)


@pytest.fixture
def mock_download_context(tmp_path):
    # Three fake package archives exercise streamed verification, not real downloads.
    tool = tmp_path / "private_tool"
    tool.mkdir()
    target = dict(platform="linux-64", glibc="2.17", archspec="x86_64", cuda=None,
                  linux_release="mock-approved-kernel")
    records, bodies = [], {}
    for name, version, build in (("python", "3.13.15", "mock_cp313"),
                                 ("python_abi", "3.13", "9_cp313"),
                                 ("numpy", "2.4.4", "py313hf6604e3_0")):
        filename = f"{name}-{version}-{build}.conda"
        body = ("fake software archive " + name).encode("ascii")
        record = dict(name=name, version=version, build=build, filename=filename,
                      subdir="linux-64", source_url=f"https://conda.anaconda.org/conda-forge/linux-64/{filename}",
                      archive_size=len(body), sha256=hashlib.sha256(body).hexdigest(), depends=[], constrains=[])
        records.append(record)
        bodies[filename] = body
    context = dict(tool_root=str(tool), target=target, packages=records,
                   source_bindings={name: dict(size=10, sha256="a" * 64) for name in entry.SOURCE_NAMES},
                   download_argv=[str(tool / "bin/micromamba"), "--no-rc", "--root-prefix", str(tool / "root"),
                                  "create", "--yes", "--download-only", "--copy", "--prefix",
                                  str(tool / "download-prefix"), "--platform", "linux-64", "--file",
                                  str(tool / "source_explicit.txt")],
                   archive_total_bytes=sum(item["archive_size"] for item in records))
    return context, bodies


def fake_downloader(monkeypatch, context, bodies, mode):
    calls = []
    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        assert (Path(context["tool_root"]) / "download_intent.json").is_file()
        if mode == "timeout":
            raise entry.subprocess.TimeoutExpired(argv, kwargs["timeout"])
        if mode == "failed":
            return SimpleNamespace(returncode=8)
        for index, item in enumerate(context["packages"]):
            if mode == "missing" and index == 1:
                continue
            destination = Path(context["tool_root"]) / entry.cache_archive_relative_path(item)
            destination.parent.mkdir(parents=True, exist_ok=True)
            body = bodies[item["filename"]]
            if mode == "bad_sha" and index == 0:
                body = b"x" * len(body)
            if mode == "bad_size" and index == 0:
                body += b"x"
            destination.write_bytes(body)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(entry.subprocess, "run", run)
    return calls


def test_download_once_streams_frozen_archives_and_inventory_is_last(monkeypatch, mock_download_context):
    context, bodies = mock_download_context
    calls = fake_downloader(monkeypatch, context, bodies, "success")
    publications = []
    real_exclusive = entry.exclusive_json
    def publish(path, payload):
        publications.append(path.name)
        real_exclusive(path, payload)
    monkeypatch.setattr(entry, "exclusive_json", publish)
    result = entry.execute_download(context, dict(GPU2_PASSWORD="fake-secret", HPC_PASSWORD="fake-secret",
        PYTHONPATH="/other-env", LD_LIBRARY_PATH="/other-libs", CONDA_PKGS_DIRS="/other-cache"))
    assert result["state"] == "GPU2_FROZEN_ARCHIVES_READY"
    assert publications == ["download_intent.json", "download_receipt.json", "archive_inventory.json"]
    assert len(calls) == 1 and calls[0][0] == context["download_argv"]
    environment = calls[0][1]["env"]
    assert not {"GPU2_PASSWORD", "HPC_PASSWORD", "PYTHONPATH", "LD_LIBRARY_PATH"} & set(environment)
    assert environment["CONDA_PKGS_DIRS"] == context["tool_root"] + "/root/pkgs"
    assert environment["CONDA_OVERRIDE_GLIBC"] == "2.17"
    assert environment["MAMBA_PLATFORM"] == "linux-64"
    inventory = json.loads((Path(context["tool_root"]) / "archive_inventory.json").read_bytes())
    entry.verify_archive_inventory(inventory, context)
    assert inventory["software_transferred"] is inventory["hpc_runtime_installed"] is False
    # The explicit phase cannot execute a second time, even through its lower-level helper.
    assert entry.execute_download(context, {})["state"] == "BLOCKED"
    assert len(calls) == 1


@pytest.mark.parametrize("mode", ["failed", "timeout", "missing", "bad_sha", "bad_size"])
def test_failed_or_partial_download_retains_one_attempt_and_never_publishes(monkeypatch, mock_download_context, mode):
    context, bodies = mock_download_context
    calls = fake_downloader(monkeypatch, context, bodies, mode)
    report = entry.execute_download(context, {})
    tool = Path(context["tool_root"])
    assert report["state"] == "GPU2_DOWNLOAD_FAILED"
    assert report["automatic_retry_forbidden"] is True
    assert (tool / "download_intent.json").is_file() and (tool / "download_receipt.json").is_file()
    assert not (tool / "archive_inventory.json").exists()
    assert entry.execute_download(context, {})["state"] == "BLOCKED"
    assert len(calls) == 1


def fake_main(monkeypatch, tmp_path, context, mode="success", initial="READ_ONLY_DOWNLOAD_READY"):
    calls = []
    (tmp_path / "logs").mkdir(exist_ok=True)
    real_root = entry.LOCAL_ROOT
    def local_preparation(_plan):
        return context
    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): pass
    def gateway_request(_session, command, timeout):
        calls.append((command, timeout))
        request = json.loads(shlex.split(command)[4])
        if not request["execute"]:
            return entry.pinned_transport.Result(json.dumps(dict(state=initial,
                scientific_computation_performed=False, write_performed=False)), "", 0)
        if mode == "disconnect": raise EOFError("mock transport interruption")
        state = "GPU2_FROZEN_ARCHIVES_READY" if mode == "success" else "GPU2_DOWNLOAD_FAILED"
        return entry.pinned_transport.Result(json.dumps(dict(state=state,
            automatic_retry_forbidden=True, scientific_computation_performed=False)), "", 0 if mode == "success" else 20)
    monkeypatch.setattr(entry, "LOCAL_ROOT", tmp_path)
    monkeypatch.setattr(entry, "PLAN_REL", str(real_root / entry.PLAN_REL))
    (tmp_path / "scripts/revision").mkdir(parents=True)
    (tmp_path / "scripts/revision/stage2_pems_l1_selector_offline_runtime_contract_20261002.py").write_bytes(
        (real_root / "scripts/revision/stage2_pems_l1_selector_offline_runtime_contract_20261002.py").read_bytes())
    monkeypatch.setattr(entry, "load_local_preparation", local_preparation)
    monkeypatch.setattr(entry, "Session", FakeSession)
    monkeypatch.setattr(entry.prepared, "gateway_request", gateway_request)
    return calls


def test_default_reconciliation_has_no_mutating_command_or_local_intent(monkeypatch, tmp_path, capsys, prepared_context):
    _plan, context = prepared_context
    calls = fake_main(monkeypatch, tmp_path, context)
    assert entry.main([]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["write_performed"] is False
    assert len(calls) == 1 and calls[0][1] == 60
    assert not (tmp_path / entry.LOCAL_INTENT_REL).exists()


@pytest.mark.parametrize("mode", ["success", "failed", "disconnect"])
def test_main_seals_one_dispatch_and_lost_reply_cannot_replay(monkeypatch, tmp_path, capsys, prepared_context, mode):
    _plan, context = prepared_context
    calls = fake_main(monkeypatch, tmp_path, context, mode)
    assert entry.main(["--download"]) == (0 if mode == "success" else 2)
    report = json.loads(capsys.readouterr().out)
    assert len(calls) == 2 and calls[-1][1] == 3900
    assert (tmp_path / entry.LOCAL_INTENT_REL).is_file()
    assert (tmp_path / entry.LOCAL_RECEIPT_REL).is_file()
    if mode == "disconnect": assert report["state"] == "UNKNOWN_DOWNLOAD_OUTCOME"
    assert entry.main(["--download"]) == 2
    second_report = json.loads(capsys.readouterr().out)
    assert second_report["automatic_retry_forbidden"] is True
    assert len(calls) == 3


@pytest.mark.parametrize("initial", ["GPU2_FROZEN_ARCHIVES_READY", "GPU2_DOWNLOAD_FAILED",
                                     "UNKNOWN_DOWNLOAD_OUTCOME", "WAITING_FOR_GPU2_SOFTWARE_SPACE"])
def test_prior_attempt_or_insufficient_space_cannot_dispatch(monkeypatch, tmp_path, capsys, prepared_context, initial):
    _plan, context = prepared_context
    calls = fake_main(monkeypatch, tmp_path, context, initial=initial)
    assert entry.main(["--download"]) == 2
    assert len(calls) == 1
    assert not (tmp_path / entry.LOCAL_INTENT_REL).exists()
    assert json.loads(capsys.readouterr().out)["state"] == initial


def test_remote_entry_contains_only_reviewed_download_phase():
    source = entry.remote_source()
    compile(source, "<download-only-phase>", "exec")
    assert "native_link_records" not in source and "resolve_argv" not in entry.execute_download.__code__.co_names
    assert "sbatch" not in source and "sftp" not in source and "unshare" not in source
    assert "rmtree" not in source and "unlink" not in source
    assert "stream.read(1024 * 1024)" in source
    assert "--download-only" not in entry.read_remote_state.__code__.co_consts


def test_readonly_phase_reconciliation_requires_space_and_no_consumed_paths(mock_download_context):
    context, _bodies = mock_download_context
    tool = Path(context["tool_root"])
    assert entry.reconcile_download_state(context, tool, 2 ** 32)["state"] == "READ_ONLY_DOWNLOAD_READY"
    assert entry.reconcile_download_state(context, tool, 1)["state"] == "WAITING_FOR_GPU2_SOFTWARE_SPACE"
    (tool / "download-prefix").mkdir()
    assert entry.reconcile_download_state(context, tool, 2 ** 32)["state"] == "UNKNOWN_DOWNLOAD_OUTCOME"
    assert not (tool / "download_intent.json").exists()


def test_unrecorded_cache_archive_is_not_reused_or_replaced(mock_download_context):
    context, bodies = mock_download_context
    item = context["packages"][0]
    path = Path(context["tool_root"]) / entry.cache_archive_relative_path(item)
    path.parent.mkdir(parents=True)
    path.write_bytes(bodies[item["filename"]])
    report = entry.reconcile_download_state(context, Path(context["tool_root"]), 2 ** 32)
    assert report["state"] == "UNKNOWN_DOWNLOAD_OUTCOME"
    assert report["existing_packages"] == [item["filename"]]


def test_readonly_completed_reconciliation_uses_small_inventory_not_archive_hash_loop(monkeypatch, mock_download_context):
    context, bodies = mock_download_context
    fake_downloader(monkeypatch, context, bodies, "success")
    entry.execute_download(context, {})
    report = entry.reconcile_download_state(context, Path(context["tool_root"]), 2 ** 32)
    assert report["state"] == "GPU2_FROZEN_ARCHIVES_READY"
    assert report["write_performed"] is False
    item = context["packages"][0]
    path = Path(context["tool_root"]) / entry.cache_archive_relative_path(item)
    path.write_bytes(path.read_bytes() + b"x")
    with pytest.raises(ValueError, match="size changed"):
        entry.reconcile_download_state(context, Path(context["tool_root"]), 2 ** 32)


def test_inventory_incomplete_or_changed_closure_is_not_terminal(monkeypatch, mock_download_context):
    context, bodies = mock_download_context
    fake_downloader(monkeypatch, context, bodies, "success")
    entry.execute_download(context, {})
    inventory_path = Path(context["tool_root"]) / "archive_inventory.json"
    inventory = json.loads(inventory_path.read_bytes())
    changed = deepcopy(inventory)
    changed["archives"].pop()
    with pytest.raises(ValueError, match="complete frozen closure"):
        entry.verify_archive_inventory(changed, context)
    changed = deepcopy(inventory)
    changed["dependency_archives_downloaded"] = False
    with pytest.raises(ValueError, match="identity differs"):
        entry.verify_archive_inventory(changed, context)
