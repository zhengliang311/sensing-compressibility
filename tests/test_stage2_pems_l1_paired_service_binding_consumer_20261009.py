"""Three new caller contracts; every transport and transfer API is fake."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
PREPARATION = REPO_ROOT / "logs/stage2_pems_l1_paired_service_binding_consumer_preparation_20261009_r1.json"
REMOTE = (
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/"
    "data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json"
)
DESTINATION = "logs/stage2_pems_l1_paired_service_binding_20261009_r1"
LOCAL = DESTINATION + "/service_binding.json"
PIN = "a5139ef5c6ff5347a24890443cf5cf00e489a731d975e74b842dcfd69191f398"


def run_caller(monkeypatch, capsys, *, occupied=False, transfer_failure=False):
    preparation = json.loads(PREPARATION.read_text(encoding="utf-8"))
    events = []
    specs_seen = []
    stats = {REMOTE: (397, 1)}

    class MockRepoRoot:
        def __truediv__(self, relative):
            assert relative == DESTINATION
            return SimpleNamespace(exists=lambda: occupied)

    mock_root = MockRepoRoot()

    class SFTP:
        def close(self):
            events.append("sftp_close")

    sftp = SFTP()

    class HPC:
        def open_sftp(self):
            events.append("open_sftp")
            return sftp

    class Session:
        def __init__(self):
            events.append("session")
            self.selected_gateway = "GPU2"
            self.hpc = HPC()

        def __enter__(self):
            events.append("session_enter")
            return self

        def __exit__(self, *_args):
            events.append("session_close")

    def make_spec(**kwargs):
        events.append("make_spec")
        specs_seen.append(kwargs)
        return SimpleNamespace(
            remote_path=kwargs["remote_path"], local_rel=kwargs["local_path"],
            expected_sha256=kwargs["expected_sha256"], expected_bytes=kwargs["expected_bytes"],
            origin=kwargs["origin"],
        )

    def remote_preflight(actual_sftp, specs):
        assert actual_sftp is sftp and len(specs) == 1
        events.append("remote_preflight")
        return stats

    def pull_pending(actual_sftp, specs, observed, repo_root):
        assert actual_sftp is sftp and len(specs) == 1
        assert observed is stats and repo_root is mock_root
        events.append("pull_pending")
        if transfer_failure:
            raise EOFError("mock transfer interrupted")
        print(f"INSTALLED {LOCAL} bytes=397 sha256={PIN}")

    monkeypatch.setitem(sys.modules, "dispatch_stage1_v10k_parallel_v3_via_gpu2", SimpleNamespace(Session=Session))
    monkeypatch.setitem(sys.modules, "pull_hpc_files_nonoverwriting", SimpleNamespace(
        REPO_ROOT=mock_root, make_spec=make_spec,
        remote_preflight=remote_preflight, pull_pending=pull_pending,
    ))
    with pytest.raises(SystemExit) as outcome:
        exec(compile(preparation["consumer_source"], str(PREPARATION), "exec"), {})
    lines = capsys.readouterr().out.splitlines()
    return outcome.value.code, json.loads(lines[-1]), events, specs_seen, lines, mock_root


def assert_production_flags_false(report):
    for name in (
        "scientific_acceptance_reaudited", "scientific_execution", "production_binding_constructed",
        "reviewed_for_paired_production", "runtime_observed", "allocation_local_root_authority",
    ):
        assert report[name] is False


def test_occupied_directory_stops_before_spec_or_session(monkeypatch, capsys):
    code, report, events, specs, _, _ = run_caller(monkeypatch, capsys, occupied=True)
    assert code == 2 and events == [] and specs == []
    assert report["failed_phase"] == "local_destination_admission"
    assert report["state"] == "HOLD_INCOMPLETE_SERVICE_BINDING_RECOVERY_NO_REPLAY_NO_RECONNECT"
    assert report["copy_complete"] is False
    assert_production_flags_false(report)


def test_success_is_one_fixed_sftp_copy_with_existing_pin(monkeypatch, capsys):
    code, report, events, specs, lines, mock_root = run_caller(monkeypatch, capsys)
    assert code == 0
    assert events == ["make_spec", "session", "session_enter", "open_sftp", "remote_preflight",
                      "pull_pending", "sftp_close", "session_close"]
    assert specs == [{"remote_path": REMOTE, "local_path": LOCAL, "expected_sha256": PIN,
                      "expected_bytes": 397, "repo_root": mock_root, "origin": "new paired service binding recovery"}]
    assert report["copy_inventory"] == [{"remote_path": REMOTE, "local_path": LOCAL,
                                         "expected_sha256": PIN, "expected_bytes": 397,
                                         "origin": "new paired service binding recovery"}]
    assert lines[0] == f"INSTALLED {LOCAL} bytes=397 sha256={PIN}"
    assert report["copy_complete"] is True and report["copied_bytes_match_existing_pin"] is True
    assert report["copied_files"] == 1 and report["copied_bytes"] == 397
    assert report["selected_gateway"] == "GPU2"
    assert_production_flags_false(report)


def test_transfer_failure_closes_once_and_never_reports_copy_complete(monkeypatch, capsys):
    code, report, events, _, lines, _ = run_caller(monkeypatch, capsys, transfer_failure=True)
    assert code == 2
    assert events == ["make_spec", "session", "session_enter", "open_sftp", "remote_preflight",
                      "pull_pending", "sftp_close", "session_close"]
    assert report["state"] == "HOLD_INCOMPLETE_SERVICE_BINDING_RECOVERY_NO_REPLAY_NO_RECONNECT"
    assert report["failed_phase"] == "exclusive_verified_service_binding_transfer"
    assert report["error_type"] == "EOFError"
    assert report["copy_complete"] is False and report["copied_bytes_match_existing_pin"] is False
    assert "copied_files" not in report and "copied_bytes" not in report
    assert len(lines) == 1
    assert_production_flags_false(report)
