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

from scripts.revision import submit_stage1_v10k_slot3_slurm_r4_upper_via_gpu2 as submitter

direct = submitter.base.direct


def test_contract_has_fresh_upper_prefix_and_reviewed_resources() -> None:
    contract = submitter.local_contract("node003")
    assert contract["prefix"] == "all4_w10_09812500_09875000_recert_r4"
    assert contract["interval"] == [0.98125, 0.9875]
    assert contract["dependency_prefixes"] == [
        "all4_w10_09750000_09781250_recert_r5",
        "all4_w10_09781250_09812500_recert_r5",
    ]
    assert contract["requested_node"] == "node003"
    assert contract["allocated_logical_cpus"] == 24
    assert contract["scientific_physical_cores"] == 12
    assert contract["memory_gib"] == 64
    assert contract["tol"] == 1e-9
    assert contract["residual_gate"] == 1e-7
    assert len(contract["files"]) == 7
    compile(submitter.REMOTE_PREFLIGHT, "<remote-preflight>", "exec")


def test_node007_is_ineligible_and_submit_command_has_no_force() -> None:
    with pytest.raises(submitter.SubmissionError, match="ineligible"):
        submitter.local_contract("node007")
    command = submitter.submit_command("upper_test", "node003")
    assert "--nodelist=node003" in command
    assert "force" not in command


def test_default_invocation_is_pure_preflight(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(submitter.base.direct, "Session", Session)
    monkeypatch.setattr(submitter, "run_preflight", lambda *_args, **_kwargs: {"node_ok": True})
    monkeypatch.setattr(
        submitter,
        "install_bundle",
        lambda *_args: pytest.fail("preflight must not install a snapshot"),
    )
    assert submitter.main(["--node", "node003"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "PREFLIGHT_OK"
    assert payload["write_performed"] is False


def test_post_intent_failure_is_unknown_active(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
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
    monkeypatch.setattr(submitter, "run_preflight", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: [])
    assert submitter.main(["--node", "node003", "--submit"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "UNKNOWN_ACTIVE"
    assert payload["submit_intent_attempted"] is True
    assert payload["automatic_retry_forbidden"] is True
