"""New mocked contracts for the frozen stat-only scope; no SSH or payload reads."""
import builtins
import copy
import json
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest

RECORD = Path(__file__).resolve().parents[1] / "logs/stage2_pems_l1_paired_validation_payload_stat_scope_20261009_r1.json"


def namespace():
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    ns = {"__name__": "new_scope_contract"}
    exec(compile(record["remote_source"], "<new-stat-scope>", "exec"), ns)
    ns["os"] = SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008)
    ns["socket"] = SimpleNamespace(gethostname=lambda: "zndx")
    return record, ns


def forbid_stat(path):
    raise AssertionError("invalid scope must not stat any path")


def fake_regular(path):
    return SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_size=12345, st_dev=7, st_ino=11)


def test_complete_scope_no_payload_open_hash_or_scientific_import(monkeypatch):
    record, ns = namespace()
    requested = copy.deepcopy(ns["EXPECTED_SCOPE"])
    calls = []
    real_import = builtins.__import__

    def restricted_import(name, *args, **kwargs):
        if name.split(".")[0] in {"numpy", "scipy", "torch"}:
            raise AssertionError("scientific runtime import is forbidden")
        return real_import(name, *args, **kwargs)

    def forbidden_open(*args, **kwargs):
        raise AssertionError("payload content must not be opened")

    def observed_stat(path):
        calls.append(path)
        return fake_regular(path)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", forbidden_open)
        patch.setattr(builtins, "__import__", restricted_import)
        result = ns["collect_stats"](requested, observed_stat)
    assert result["state"] == "VALIDATION_PAYLOAD_STAT_OBSERVATIONS_ONLY_NOT_REVIEWED"
    assert calls == [item["source_path"] for item in record["paths"]]
    assert len(calls) == len(set(calls)) == 278
    assert sum(item["required_panel"] for item in record["paths"]) == 272
    assert sum(not item["required_panel"] for item in record["paths"]) == 6
    assert all(item["exists"] and item["is_file"] and item["size"] == 12345 for item in result["stat_records"])
    assert all(not result[name] for name in ("scientific_execution", "payload_contents_read", "payload_hashes_computed", "payload_copied", "runtime_observed", "reviewed_for_paired_production"))
    assert len(json.dumps(result, separators=(",", ":")).encode("utf-8")) < record["remote_output_ceiling_bytes"]


def test_omitting_six_mixed_inventory_extras_holds_before_stat():
    _, ns = namespace()
    request = copy.deepcopy(ns["EXPECTED_SCOPE"])
    request[1]["files"] = request[1]["files"][6:]
    result = ns["collect_stats"](request, forbid_stat)
    assert result["state"] == "HOLD_STAT_SCOPE"
    assert result["stat_records"] == []


@pytest.mark.parametrize("mutation", ["duplicate", "wrong_directory"])
def test_duplicate_or_wrong_directory_holds_before_stat(mutation):
    _, ns = namespace()
    request = copy.deepcopy(ns["EXPECTED_SCOPE"])
    if mutation == "duplicate":
        request[0]["files"][1] = request[0]["files"][0]
    else:
        request[0]["directory"] = request[1]["directory"]
    result = ns["collect_stats"](request, forbid_stat)
    assert result["state"] == "HOLD_STAT_SCOPE"
    assert result["stat_records"] == []


@pytest.mark.parametrize("exception,expected_exists", [(FileNotFoundError, False), (PermissionError, None)])
def test_stat_failure_holds_without_claiming_science(exception, expected_exists):
    _, ns = namespace()
    first = ns["EXPECTED_SCOPE"][0]
    failure_path = first["directory"] + "/" + first["files"][0]

    def observed_stat(path):
        if path == failure_path:
            raise exception(path)
        return fake_regular(path)

    result = ns["collect_stats"](copy.deepcopy(ns["EXPECTED_SCOPE"]), observed_stat)
    assert result["state"] == "HOLD_VALIDATION_PAYLOAD_STAT_INCOMPLETE"
    assert result["failed_file_count"] == 1
    assert result["observed_file_count"] == 278
    assert result["stat_records"][0]["exists"] is expected_exists
    assert result["stat_records"][0]["size"] is None
    assert result["reviewed_for_paired_production"] is False


def test_non_file_stat_holds():
    _, ns = namespace()
    calls = 0

    def observed_stat(path):
        nonlocal calls
        calls += 1
        found = fake_regular(path)
        if calls == 1:
            found.st_mode = stat.S_IFDIR | 0o755
        return found

    result = ns["collect_stats"](copy.deepcopy(ns["EXPECTED_SCOPE"]), observed_stat)
    assert result["state"] == "HOLD_VALIDATION_PAYLOAD_STAT_INCOMPLETE"
    assert result["stat_records"][0]["exists"] is True
    assert result["stat_records"][0]["is_file"] is False
