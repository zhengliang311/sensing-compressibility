from __future__ import annotations

import json

import pytest

from scripts.revision import submit_stage1_v10k_slot3_slurm_r5_via_gpu2 as submitter

direct = submitter.base.direct


def test_r5_contract_is_node_fixed_and_parallel_across_families() -> None:
    contract = submitter.local_contract("node003")

    assert contract["prefix"] == "all4_w10_09750000_09781250_recert_r5"
    assert contract["interval"] == [0.975, 0.978125]
    assert contract["parent_slurm_job_id"] == "19140"
    assert contract["requested_node"] == "node003"
    assert contract["job_name"] == "s1-v10k-p0975"
    assert contract["same_family_singleton"] is True
    assert contract["cross_family_parallel_allowed"] is True
    assert len(contract["files"]) == 5
    assert len(contract["deployment"]) == 5


def test_r5_rejects_node007_and_has_no_force_path() -> None:
    with pytest.raises(submitter.SubmissionError, match="ineligible"):
        submitter.local_contract("node007")
    assert "force" not in submitter.submit_command("r5_test", "node003")
    assert "--nodelist=node003" in submitter.submit_command("r5_test", "node003")


@pytest.mark.parametrize(
    ("require_bundle", "missing", "test_source", "bundle_state"),
    [
        (False, ["snapshot/wrapper.py"], "local_candidate", "INSTALL_REQUIRED"),
        (True, [], "installed_snapshot", "REMOTE_SNAPSHOT_READY"),
    ],
)
def test_r5_preflight_uses_same_requested_node_for_test_only(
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
                    "parent_ok": True,
                    "parent_errors": [],
                    "missing": missing,
                    "mismatched": [],
                    "observed": {},
                    "same_family_queue": [],
                    "requested_node": "node003",
                    "node_observation": ["node003|idle|0.01|103113|192793|192"],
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
        submitter.local_contract("node003"),
        require_bundle=require_bundle,
    )

    assert payload["test_source"] == test_source
    assert payload["bundle_state"] == bundle_state
    test_command = session.commands[1]
    assert "sbatch --test-only --nodelist=node003" in test_command
    if require_bundle:
        assert "base64 -d" not in test_command
    else:
        assert "base64 -d | sbatch" in test_command


def test_r5_default_main_is_preflight_only(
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

    assert submitter.main(["--node", "node003"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "PREFLIGHT_OK"
    assert payload["write_performed"] is False


def test_r5_empty_sbatch_reply_after_intent_is_unknown(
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

    assert submitter.main(["--node", "node003", "--submit"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "UNKNOWN_SUBMITTED"
    assert payload["submit_intent_created"] is True
    assert payload["automatic_retry_forbidden"] is True
