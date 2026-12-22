from __future__ import annotations

import json
import sys
import types

import pytest

try:
    import paramiko  # noqa: F401
except ModuleNotFoundError:
    paramiko_stub = types.ModuleType("paramiko")
    paramiko_stub.__version__ = "4.0.0"
    sys.modules["paramiko"] = paramiko_stub

from scripts.revision import (
    submit_stage1_v10k_slot3_slurm_r5_upper_via_gpu2 as submitter,
)

direct = submitter.base.direct


def test_upper_contract_is_cpu_node_fixed_and_has_science_dependencies() -> None:
    contract = submitter.local_contract("node004")

    assert contract["prefix"] == "all4_w10_09781250_09812500_recert_r5"
    assert contract["interval"] == [0.978125, 0.98125]
    assert contract["failed_parent_prefix"].endswith("_recert_r4")
    assert contract["dependency_prefix"] == "all4_w10_09750000_09781250_recert_r5"
    assert contract["requested_node"] == "node004"
    assert contract["job_name"] == "s1-v10k-p0978125"
    assert contract["allocated_logical_cpus"] == 24
    assert contract["scientific_physical_cores"] == 12
    assert contract["memory_gib"] == 64
    assert contract["time"] == "1-00:00:00"
    assert contract["tol"] == 1e-9
    assert contract["residual_gate"] == 1e-7
    assert len(contract["files"]) == 5
    assert len(contract["deployment"]) == 5


def test_upper_rejects_node007_and_has_no_force_path() -> None:
    with pytest.raises(submitter.SubmissionError, match="ineligible"):
        submitter.local_contract("node007")
    command = submitter.submit_command("upper_test", "node004")
    assert "force" not in command
    assert "--nodelist=node004" in command


@pytest.mark.parametrize(
    ("require_bundle", "missing", "test_source", "bundle_state"),
    [
        (False, ["snapshot/wrapper.py"], "local_candidate", "INSTALL_REQUIRED"),
        (True, [], "installed_snapshot", "REMOTE_SNAPSHOT_READY"),
    ],
)
def test_upper_preflight_uses_same_requested_node_for_test_only(
    require_bundle: bool,
    missing: list[str],
    test_source: str,
    bundle_state: str,
) -> None:
    class Session:
        def __init__(self):
            self.commands: list[str] = []

        def login(self, command):
            self.commands.append(command)
            if len(self.commands) == 1:
                payload = {
                    "existing": [],
                    "lineage_errors": [],
                    "missing": missing,
                    "mismatched": [],
                    "observed": {},
                    "same_family_queue": [],
                    "requested_node": "node004",
                    "node_observation": ["node004|idle|0.01|103113|192793|192"],
                    "node_ok": True,
                    "legacy_shared_guard_available": True,
                    "node_lock_available": True,
                    "require_bundle": require_bundle,
                }
                return direct.Result(json.dumps(payload), "", 0)
            return direct.Result("TEST_ONLY_OK\n", "", 0)

    session = Session()
    payload = submitter.run_preflight(
        session,
        submitter.local_contract("node004"),
        require_bundle=require_bundle,
    )

    assert payload["test_source"] == test_source
    assert payload["bundle_state"] == bundle_state
    test_command = session.commands[1]
    assert "sbatch --test-only --nodelist=node004" in test_command
    if require_bundle:
        assert "base64 -d" not in test_command
    else:
        assert "base64 -d | sbatch" in test_command


def test_upper_default_main_is_preflight_only(
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(submitter.base.direct, "Session", Session)
    monkeypatch.setattr(
        submitter,
        "run_preflight",
        lambda _session, _contract, require_bundle: {"require_bundle": require_bundle},
    )
    monkeypatch.setattr(
        submitter,
        "install_bundle",
        lambda *_args, **_kwargs: pytest.fail("default invocation must not install"),
    )

    assert submitter.main(["--node", "node004"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "PREFLIGHT_OK"
    assert payload["write_performed"] is False


def test_upper_empty_sbatch_reply_after_intent_is_unknown(
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def login(self, _command):
            self.calls = getattr(self, "calls", 0) + 1
            if self.calls == 1:
                return direct.Result('{"state":"SUBMIT_INTENT_CREATED"}\n', "", 0)
            return direct.Result("", "", 0)

    monkeypatch.setattr(submitter.base.direct, "Session", Session)
    monkeypatch.setattr(submitter, "run_preflight", lambda *_args, **_kwargs: {"ok": True})
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: [])

    assert submitter.main(["--node", "node004", "--submit"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "UNKNOWN_SUBMITTED"
    assert payload["submit_intent_created"] is True
    assert payload["automatic_retry_forbidden"] is True
