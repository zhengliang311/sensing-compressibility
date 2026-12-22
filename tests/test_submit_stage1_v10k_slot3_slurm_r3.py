from __future__ import annotations

import json

import pytest

from scripts.revision import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as submitter

direct = submitter.direct


def test_local_contract_is_fixed_to_scheduler_owned_resources() -> None:
    contract = submitter.local_contract()

    assert contract["prefix"] == "all4_w10_09750000_09875000_recert_r3"
    assert contract["job_name"] == "s1-v10k-serial"
    assert contract["snapshot_id"] == "stage1_v10k_slurm_r3_20260920"
    assert contract["code_snapshot"] == "code_snapshots/stage1_v10k_slurm_r3_20260920"
    assert contract["code_root"] == (
        submitter.REMOTE_ROOT + "/code_snapshots/stage1_v10k_slurm_r3_20260920"
    )
    assert contract["partition"] == "cpu"
    assert contract["allocated_logical_cpus"] == 24
    assert contract["scientific_physical_cores"] == 12
    assert contract["heartbeat_seconds"] == 300
    assert contract["watchdog_seconds"] == 82800
    assert contract["tol"] == 1e-9
    assert contract["residual_gate"] == 1e-7
    assert set(contract["files"]) == {
        path.as_posix() for path in submitter.SNAPSHOT_FILES.values()
    }
    assert len(contract["files"]) == 4
    assert contract["deployment"] == [
        {
            "source": local.as_posix(),
            "destination": (
                submitter.REMOTE_ROOT
                + "/"
                + submitter.SNAPSHOT_FILES[local].as_posix()
            ),
            "sha256": contract["files"][submitter.SNAPSHOT_FILES[local].as_posix()],
        }
        for local in submitter.EXECUTION_FILES
    ]


def test_snapshot_preflight_does_not_compare_historical_root_solver() -> None:
    historical = "scripts/revision/stage1_slepc_spectrum_slice.py"
    snapshot = submitter.SNAPSHOT_FILES[submitter.SOLVER_REL].as_posix()

    assert snapshot.startswith(submitter.SNAPSHOT_REL.as_posix() + "/")
    assert historical not in submitter.local_contract()["files"]
    assert "for rel,digest in expected.items()" in submitter.REMOTE_PREFLIGHT
    assert "root/rel" in submitter.REMOTE_PREFLIGHT


def test_submit_install_maps_all_four_files_to_snapshot_without_replace() -> None:
    assert tuple(submitter.SNAPSHOT_FILES) == submitter.EXECUTION_FILES
    assert all(
        remote == submitter.SNAPSHOT_REL / local
        for local, remote in submitter.SNAPSHOT_FILES.items()
    )
    assert "if target.exists():" in submitter.INSTALL_FILE
    assert "if actual!=expected: raise RuntimeError" in submitter.INSTALL_FILE
    assert "os.link(temp,target)" in submitter.INSTALL_FILE
    assert "force" not in submitter.submit_command("slot3_test")


@pytest.mark.parametrize(
    ("require_bundle", "missing", "test_source", "bundle_state"),
    [
        (False, ["snapshot/runner.py"], "local_candidate", "INSTALL_REQUIRED"),
        (True, [], "installed_snapshot", "REMOTE_SNAPSHOT_READY"),
    ],
)
def test_preflight_distinguishes_local_candidate_from_installed_snapshot(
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


@pytest.mark.parametrize(
    ("text", "expected"),
    [("19117\n", "19117"), ("19117;cluster\n", "19117")],
)
def test_parse_job_id_accepts_only_sbatch_parsable_contract(text: str, expected: str) -> None:
    assert submitter.parse_job_id(text) == expected


@pytest.mark.parametrize("text", ["", "Submitted batch job 19117", "abc", "0"])
def test_parse_job_id_rejects_ambiguous_output(text: str) -> None:
    with pytest.raises(ValueError):
        submitter.parse_job_id(text)


def test_submit_command_carries_run_identity_without_changing_job_name() -> None:
    run_id = "slot3_09750000_09875000_r3_slurm_20260920T000000Z"
    command = submitter.submit_command(run_id)

    assert "--parsable" in command
    assert f"--comment={run_id}" in command
    assert f"S1_V10K_RUN_ID={run_id}" in command
    assert f"{run_id}_%j.out" in command
    assert str(submitter.SNAPSHOT_FILES[submitter.LAUNCHER_REL]).replace("\\", "/") in command
    assert "--force" not in command
    assert "--exclusive" not in command


def test_default_main_is_preflight_only(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(submitter.direct, "Session", Session)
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
    assert payload["remote"] == {"require_bundle": False}


def test_empty_sbatch_reply_after_intent_is_unknown_and_not_retried(
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def login(self, _command, timeout=120):
            del timeout
            self.calls = getattr(self, "calls", 0) + 1
            if self.calls == 1:
                return direct.Result('{"state":"SUBMIT_INTENT_CREATED"}\n', "", 0)
            return direct.Result("", "", 0)

    monkeypatch.setattr(submitter.direct, "Session", Session)
    monkeypatch.setattr(
        submitter,
        "run_preflight",
        lambda *_args, **_kwargs: {"ok": True},
    )
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: [])

    assert submitter.main(["--submit"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "UNKNOWN_SUBMITTED"
    assert payload["submit_intent_created"] is True
    assert payload["sbatch_called"] is True
    assert payload["automatic_retry_forbidden"] is True
