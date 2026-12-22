from __future__ import annotations

import json

import pytest

from scripts.revision import submit_stage1_v10k_slot3_slurm_r4_via_gpu2 as submitter

direct = submitter.base.direct


def test_r4_contract_installs_five_immutable_execution_files() -> None:
    contract = submitter.local_contract()

    assert contract["prefix"] == "all4_w10_09750000_09812500_recert_r4"
    assert contract["interval"] == [0.975, 0.98125]
    assert contract["parent_prefix"].endswith("_recert_r3")
    assert contract["parent_run_id"] == submitter.PARENT_RUN_ID
    assert contract["snapshot_id"] == "stage1_v10k_slurm_r4_20260920"
    assert len(contract["files"]) == 5
    assert len(contract["deployment"]) == 5
    assert set(contract["files"]) == {
        path.as_posix() for path in submitter.SNAPSHOT_FILES.values()
    }
    assert all(
        row["destination"].startswith(submitter.REMOTE_ROOT + "/code_snapshots/")
        for row in contract["deployment"]
    )


def test_r4_install_is_no_replace_and_has_no_force_path() -> None:
    assert "if target.exists():" in submitter.base.INSTALL_FILE
    assert "if actual!=expected: raise RuntimeError" in submitter.base.INSTALL_FILE
    assert "os.link(temp,target)" in submitter.base.INSTALL_FILE
    assert "force" not in submitter.submit_command("slot3_r4_test")


@pytest.mark.parametrize(
    ("require_bundle", "missing", "test_source", "bundle_state"),
    [
        (False, ["snapshot/wrapper.py"], "local_candidate", "INSTALL_REQUIRED"),
        (True, [], "installed_snapshot", "REMOTE_SNAPSHOT_READY"),
    ],
)
def test_r4_preflight_distinguishes_candidate_and_installed_snapshot(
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
                    "queue_conflicts": [],
                    "global_lock_available": True,
                    "require_bundle": require_bundle,
                }
                return direct.Result(json.dumps(payload), "", 0)
            return direct.Result("TEST_ONLY_OK\n", "", 0)

    session = Session()
    payload = submitter.run_preflight(
        session,
        submitter.local_contract(),
        require_bundle=require_bundle,
    )

    assert payload["test_source"] == test_source
    assert payload["bundle_state"] == bundle_state
    test_command = session.commands[1]
    snapshot_launcher = (
        submitter.REMOTE_ROOT
        + "/"
        + submitter.SNAPSHOT_FILES[submitter.LAUNCHER_REL].as_posix()
    )
    if require_bundle:
        assert test_command == "sbatch --test-only " + snapshot_launcher
        assert "base64 -d" not in test_command
    else:
        assert "base64 -d | sbatch --test-only" in test_command
        assert snapshot_launcher not in test_command


def test_r4_submit_command_uses_fresh_run_and_snapshot_launcher() -> None:
    run_id = "slot3_09750000_09812500_r4_slurm_20260920T000000Z"
    command = submitter.submit_command(run_id)

    assert "--parsable" in command
    assert f"--comment={run_id}" in command
    assert f"S1_V10K_RUN_ID={run_id}" in command
    assert f"{run_id}_%j.out" in command
    assert submitter.SNAPSHOT_FILES[submitter.LAUNCHER_REL].as_posix() in command
    assert "--force" not in command


def test_r4_default_main_is_preflight_only(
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

    assert submitter.main([]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "PREFLIGHT_OK"
    assert payload["write_performed"] is False


def test_r4_empty_sbatch_reply_after_intent_is_unknown(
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

    assert submitter.main(["--submit"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "UNKNOWN_SUBMITTED"
    assert payload["submit_intent_created"] is True
    assert payload["automatic_retry_forbidden"] is True
