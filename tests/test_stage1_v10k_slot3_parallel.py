from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shlex
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts" / "revision"
sys.path.insert(0, str(REVISION))

import stage1_v10k_parallel_runner_v3 as runner_v3  # noqa: E402
import stage1_v10k_slot3_parallel as slot3  # noqa: E402


def observations() -> list[dict[str, object]]:
    result = []
    active_pids = sorted(pid for pid, _ticks in slot3.ACTIVE_IDENTITIES.values())
    for index, node in enumerate(slot3.direct.ALL_NODES, start=1):
        result.append(
            {
                "node": node,
                "active": active_pids if node == slot3.ACTIVE_NODE else [],
                "queue": [],
                "logical_cpus": 192,
                "load1": float(index),
                "mem_available_kib": 200_000_000,
                "cpus": list(range(12)),
                "core_busy": [index / 100] * 12,
            }
        )
    return result


def prerequisites() -> dict[str, object]:
    return {
        "claim_only_reconciliation": {"status": "verified"},
        "completed_dependency": {"status": "complete"},
    }


def live(now: datetime) -> tuple[dict[str, object], dict[str, object]]:
    paths = [f"{slot3.ROOT}/.direct_locks/stage1_v10k.lock"] + [
        f"{slot3.ROOT}/.direct_locks/resources/{slot3.ACTIVE_NODE}.cpu{cpu:03d}.lock"
        for cpu in slot3.ACTIVE_CPUS
    ]
    locks = [
        {"fd": index + 3, "path": path, "device": 1, "inode": 100 + index}
        for index, path in enumerate(paths)
    ]

    def process(label: str) -> dict[str, object]:
        pid, ticks = slot3.ACTIVE_IDENTITIES[label]
        if label == "supervisor":
            argv = slot3._active_terminal_command()[3:]
        else:
            argv = [
                f"{slot3.ROOT}/.direct_uploads/stage1_v10k/"
                f"{slot3.ACTIVE_BUNDLE_MANIFEST_SHA256}/{slot3.SOLVER_REL.name}",
                slot3.ACTIVE_PREFIX,
            ]
        value = {
            "alive": True,
            "pid": pid,
            "start_ticks": ticks,
            "affinity": list(slot3.ACTIVE_CPUS),
            "argv": argv,
            "lock_fds": [
                {
                    **item,
                    "present": True,
                    "matches": True,
                    "path_present": True,
                    "path_matches": True,
                }
                for item in locks
            ],
        }
        if label == "supervisor":
            value.update(ppid=1, pgid=pid, sid=pid)
        elif label == "time_wrapper":
            value.update(ppid=slot3.ACTIVE_IDENTITIES["supervisor"][0], pgid=pid, sid=pid)
        else:
            wrapper_pid = slot3.ACTIVE_IDENTITIES["time_wrapper"][0]
            value.update(ppid=wrapper_pid, pgid=wrapper_pid, sid=wrapper_pid)
        return value

    receipt = {
        "run_id": slot3.ACTIVE_RUN_ID,
        "node": slot3.ACTIVE_NODE,
        "canonical_prefix": f"{slot3.direct.RESULT_DIR}/{slot3.ACTIVE_PREFIX}",
        "lower": 0.75,
        "upper": 0.775,
        "cpu_set": list(slot3.ACTIVE_CPUS),
        "supervisor_pid": slot3.ACTIVE_IDENTITIES["supervisor"][0],
        "supervisor_start_ticks": slot3.ACTIVE_IDENTITIES["supervisor"][1],
        "boot_id": slot3.ACTIVE_BOOT_ID,
        "runner_sha256": slot3.ACTIVE_RUNNER_SHA256,
        "dependency_sha256": {f"bundle/{slot3.SOLVER_REL.name}": slot3.ACTIVE_SOLVER_SHA256},
        "inherited_lock_fds": locks,
    }
    runner = {
        "time_wrapper_pid": slot3.ACTIVE_IDENTITIES["time_wrapper"][0],
        "time_wrapper_start_ticks": slot3.ACTIVE_IDENTITIES["time_wrapper"][1],
        "python_solver_pid": slot3.ACTIVE_IDENTITIES["python_solver"][0],
        "python_solver_start_ticks": slot3.ACTIVE_IDENTITIES["python_solver"][1],
        "computation_pgid": slot3.ACTIVE_IDENTITIES["time_wrapper"][0],
        "computation_sid": slot3.ACTIVE_IDENTITIES["time_wrapper"][0],
        "inherited_lock_fds": locks,
    }
    runner["time_wrapper_argv"] = process("time_wrapper")["argv"]
    runner["python_solver_argv"] = process("python_solver")["argv"]
    heartbeat = {
        "run_id": slot3.ACTIVE_RUN_ID,
        "time_wrapper_pid": slot3.ACTIVE_IDENTITIES["time_wrapper"][0],
        "time_wrapper_start_ticks": slot3.ACTIVE_IDENTITIES["time_wrapper"][1],
        "python_solver_pid": slot3.ACTIVE_IDENTITIES["python_solver"][0],
        "python_solver_start_ticks": slot3.ACTIVE_IDENTITIES["python_solver"][1],
        "timestamp_utc": (now - timedelta(seconds=100)).isoformat().replace("+00:00", "Z"),
    }
    state = {
        "boot_id": slot3.ACTIVE_BOOT_ID,
        "receipt": receipt,
        "runner": runner,
        "heartbeat": heartbeat,
        "exit": None,
        "supervisor": process("supervisor"),
        "time_wrapper": process("time_wrapper"),
        "python_solver": process("python_solver"),
    }
    state["computation_group_members"] = [
        state["time_wrapper"],
        state["python_solver"],
    ]
    command = [
        "/usr/bin/taskset",
        "-c",
        ",".join(map(str, slot3.ACTIVE_CPUS)),
        *state["supervisor"]["argv"],
    ]
    auxiliary = {
        "stderr_exists": True,
        "stderr_bytes": 0,
        "canonical_outputs": [],
        "orphan_block": False,
        "launch_intent": {
            "action": "plan",
            "write_performed": False,
            "prefix": slot3.ACTIVE_PREFIX,
            "interval": [0.75, 0.775],
            "run_id": slot3.ACTIVE_RUN_ID,
            "node": slot3.ACTIVE_NODE,
            "cpus": list(slot3.ACTIVE_CPUS),
            "memory_limit_bytes": 64 * 1024**3,
            "heartbeat_seconds": 300,
            "watchdog_seconds": 82800,
            "tol": 1e-9,
            "residual_gate": 1e-7,
            "command": command,
            "recovery_of_prefix": slot3.slot2.PARENT_PREFIX,
            "recovery_of_run_id": slot3.slot2.PARENT_RUN,
            "dependency_prefix": slot3.slot2.DEPENDENCY_PREFIX,
            "prerequisites": prerequisites(),
            "log": f"{slot3.ROOT}/logs/{slot3.ACTIVE_PREFIX}.log",
            "output": f"{slot3.direct.RESULT_DIR}/{slot3.ACTIVE_PREFIX}",
        },
        "prefix_claim": {
            "state": "CLAIMED",
            "claimed_at": "2026-09-13T14:38:18Z",
            "run_id": slot3.ACTIVE_RUN_ID,
            "node": slot3.ACTIVE_NODE,
            "canonical_prefix": f"{slot3.direct.RESULT_DIR}/{slot3.ACTIVE_PREFIX}",
            "lower": 0.75,
            "upper": 0.775,
            "runner_sha256": slot3.ACTIVE_RUNNER_SHA256,
        },
    }
    return state, auxiliary


def terminal_peer(
    now: datetime,
) -> tuple[list[dict[str, object]], dict[str, object], dict[str, object]]:
    state, auxiliary = live(now)
    state["heartbeat"]["timestamp_utc"] = (now - timedelta(days=2)).isoformat()
    for label, (pid, _ticks) in slot3.ACTIVE_IDENTITIES.items():
        state[label] = {"alive": False, "pid": pid}
    state["computation_group_members"] = []
    state["exit"] = {
        "status": "complete",
        "reason": "success",
        "run_id": slot3.ACTIVE_RUN_ID,
        "finished_at": slot3.ACTIVE_TERMINAL_AT,
        "exit_code": 0,
        "solver_returncode": 0,
        "validation": dict(slot3.ACTIVE_TERMINAL_VALIDATION),
        "sha256": dict(slot3.ACTIVE_TERMINAL_HASHES),
        "log_sha256": {"solver_stderr": hashlib.sha256(b"").hexdigest()},
    }
    canonical_prefix = f"{slot3.direct.RESULT_DIR}/{slot3.ACTIVE_PREFIX}"
    canonical = {
        "json": f"{canonical_prefix}.json",
        "npz": f"{canonical_prefix}.npz",
        "time": f"{canonical_prefix}.time.txt",
    }
    auxiliary.update(
        canonical_outputs=sorted(canonical.values()),
        canonical_sha256=dict(slot3.ACTIVE_TERMINAL_HASHES),
        canonical_metadata={
            "status": "complete",
            "interval": [0.75, 0.775],
            "tol": 1e-9,
            "n_eigenpairs": 245,
            "relative_residual_max": 1.4323793178329385e-08,
        },
        published={
            "published_at": slot3.ACTIVE_TERMINAL_AT,
            "canonical": canonical,
            "sha256": dict(slot3.ACTIVE_TERMINAL_HASHES),
            "json_published_last": True,
        },
        complete={
            "state": "COMPLETED",
            "completed_at": slot3.ACTIVE_TERMINAL_AT,
            "run_id": slot3.ACTIVE_RUN_ID,
            "node": slot3.ACTIVE_NODE,
            "canonical_prefix": canonical_prefix,
            "validation": dict(slot3.ACTIVE_TERMINAL_VALIDATION),
            "sha256": dict(slot3.ACTIVE_TERMINAL_HASHES),
        },
    )
    samples = observations()
    for sample in samples:
        sample["active"] = []
    return samples, state, auxiliary


def test_parallel_bundle_is_exact_reviewed_runner() -> None:
    bundle = slot3.parallel_bundle()
    assert bundle.runner_sha256 == (
        "79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f"
    )
    assert [member.name for member in bundle.members] == [
        "stage1_v10k_parallel_runner_v3.py",
        "stage1_slepc_spectrum_slice.py",
    ]


def test_frozen_active_peer_and_thirteen_locks_are_accepted() -> None:
    now = datetime(2026, 9, 13, 8, 0, tzinfo=UTC)
    state, auxiliary = live(now)
    assert "run_id" not in state["runner"]
    assert "runner_sha256" not in state["runner"]
    evidence = slot3.validate_active_peer(
        observations(), state, auxiliary, prerequisites(), now_utc=now
    )
    assert evidence["state"] == "RUNNING"
    assert evidence["identity"]["run_id"] == slot3.ACTIVE_RUN_ID
    assert evidence["age_seconds"] == 100
    assert len(evidence["sha256"]) == 64


def test_frozen_terminal_peer_and_three_certified_outputs_are_accepted() -> None:
    now = datetime(2026, 9, 19, 4, 0, tzinfo=UTC)
    samples, state, auxiliary = terminal_peer(now)
    evidence = slot3.validate_active_peer(samples, state, auxiliary, prerequisites(), now_utc=now)
    assert evidence["state"] == "TERMINAL_SUCCESS"
    assert evidence["identity"]["run_id"] == slot3.ACTIVE_RUN_ID
    assert evidence["identity"]["interval"] == [0.75, 0.775]
    assert evidence["identity"]["n_eigenpairs"] == 245
    assert evidence["identity"]["relative_residual_max"] <= 1e-7
    assert evidence["identity"]["output_sha256"] == slot3.ACTIVE_TERMINAL_HASHES
    assert "age_seconds" not in evidence


@pytest.mark.parametrize(
    "fault",
    [
        "nonzero_exit",
        "watchdog_reason",
        "eigenpair_count",
        "residual",
        "output_hash",
        "missing_output",
        "active_process",
        "fixed_identity",
    ],
)
def test_terminal_peer_requires_complete_consistent_certification(fault: str) -> None:
    now = datetime(2026, 9, 19, 4, 0, tzinfo=UTC)
    samples, state, auxiliary = terminal_peer(now)
    if fault == "nonzero_exit":
        state["exit"]["exit_code"] = 1
    elif fault == "watchdog_reason":
        state["exit"]["reason"] = "watchdog_timeout"
    elif fault == "eigenpair_count":
        state["exit"]["validation"]["n_eigenpairs"] = 0
    elif fault == "residual":
        auxiliary["complete"]["validation"]["relative_residual_max"] = 1.1e-7
    elif fault == "output_hash":
        auxiliary["canonical_sha256"]["json"] = "0" * 64
    elif fault == "missing_output":
        auxiliary["canonical_outputs"].pop()
    elif fault == "active_process":
        samples[2]["active"] = [999]
    elif fault == "fixed_identity":
        state["receipt"]["run_id"] = "unexpected"
    with pytest.raises(slot3.direct.SafetyError):
        slot3.validate_active_peer(samples, state, auxiliary, prerequisites(), now_utc=now)


def test_extra_v10k_process_blocks_parallel_admission() -> None:
    now = datetime(2026, 9, 13, 8, 0, tzinfo=UTC)
    state, auxiliary = live(now)
    samples = observations()
    samples[1]["active"] = [999]
    with pytest.raises(slot3.direct.SafetyError, match="unexpected V10k process"):
        slot3.validate_active_peer(samples, state, auxiliary, prerequisites(), now_utc=now)


@pytest.mark.parametrize("field", ["run_id", "runner_sha256"])
def test_receipt_remains_authoritative_for_active_run_identity(field: str) -> None:
    now = datetime(2026, 9, 13, 8, 0, tzinfo=UTC)
    state, auxiliary = live(now)
    state["receipt"][field] = "unexpected"
    with pytest.raises(slot3.direct.SafetyError, match="fixed identity differs"):
        slot3.validate_active_peer(observations(), state, auxiliary, prerequisites(), now_utc=now)


def test_stale_heartbeat_blocks_parallel_admission() -> None:
    now = datetime(2026, 9, 13, 8, 0, tzinfo=UTC)
    state, auxiliary = live(now)
    state["heartbeat"]["timestamp_utc"] = (now - timedelta(seconds=901)).isoformat()
    with pytest.raises(slot3.direct.SafetyError, match="not fresh"):
        slot3.validate_active_peer(observations(), state, auxiliary, prerequisites(), now_utc=now)


def test_missing_inherited_lock_blocks_parallel_admission() -> None:
    now = datetime(2026, 9, 13, 8, 0, tzinfo=UTC)
    state, auxiliary = live(now)
    state["python_solver"]["lock_fds"].pop()
    with pytest.raises(slot3.direct.SafetyError, match="python_solver process"):
        slot3.validate_active_peer(observations(), state, auxiliary, prerequisites(), now_utc=now)


def test_candidate_selection_excludes_active_node001() -> None:
    samples = observations()
    samples[0]["core_busy"] = [0.0] * 12
    samples[0]["load1"] = 0.0
    selected = slot3.select_node(samples)
    assert selected["node"] == "node002"


def test_transition_payload_and_runner_arguments_match() -> None:
    bundle = slot3.parallel_bundle()
    cpus = list(range(12))
    transition = slot3.make_transition(
        run_id="slot3_test", node="node002", cpus=cpus, evidence_sha256="a" * 64
    )
    command = slot3.runner_command("node002", cpus, bundle, "slot3_test", transition)
    assert command[command.index("--transition-id") + 1] == transition["transition_id"]
    assert (
        command[command.index("--transition-claim-payload-sha256") + 1]
        == transition["claim_payload_sha256"]
    )
    assert "--force" not in command
    assert transition["claim"]["maximum_concurrent_executions"] == 3


def test_transition_claim_is_accepted_by_unchanged_parallel_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cpus = list(range(12))
    transition = slot3.make_transition(
        run_id="slot3_test", node="node002", cpus=cpus, evidence_sha256="b" * 64
    )
    monkeypatch.setattr(runner_v3, "CANONICAL_ROOT", Path(slot3.ROOT))
    claim_path = Path(transition["claim_path"])
    raw = (json.dumps(transition["claim"], sort_keys=True, separators=(",", ":")) + "\n").encode()
    monkeypatch.setattr(Path, "is_symlink", lambda _self: False)
    monkeypatch.setattr(Path, "is_file", lambda _self: True)
    monkeypatch.setattr(Path, "read_text", lambda _self, encoding=None: raw.decode())
    monkeypatch.setattr(runner_v3, "sha256_file", lambda _path: hashlib.sha256(raw).hexdigest())
    args = argparse.Namespace(
        batch_id=slot3.BATCH_ID,
        transition_id=transition["transition_id"],
        transition_evidence_sha256="b" * 64,
        transition_claim_payload_sha256=hashlib.sha256(raw).hexdigest(),
        transition_generation=1,
        max_concurrent_executions=3,
        transition_claim_path=str(claim_path),
        prefix=slot3.PREFIX,
        lower=slot3.LOWER,
        upper=slot3.UPPER,
        run_id="slot3_test",
        expected_node="node002",
    )
    validated = runner_v3.validate_transition_claim(args, tuple(cpus))
    assert validated["transition_id"] == transition["transition_id"]


def test_launch_source_uses_shared_admission_lock_and_exclusive_records() -> None:
    assert "stage1_v10k_admission_v3.lock" in slot3.LAUNCH
    assert "LOCK_EX|fcntl.LOCK_NB" in slot3.LAUNCH
    assert slot3.LAUNCH.index("parallel admission holder is absent") < slot3.LAUNCH.index(
        "claim.open('xb')"
    )
    assert "claim.open('xb')" in slot3.LAUNCH
    assert "intent.open('x')" in slot3.LAUNCH


def test_admission_holder_command_cannot_match_v10k_process_probe() -> None:
    token = "0" * 32
    command = slot3.admission_holder_command(token)
    argv = shlex.split(command)
    assert slot3.ADMISSION_LOCK not in command
    assert "stage1_v10k" not in command
    pattern = re.compile(r"(?:stage1_(?:v10k|slepc)|ACTIVSg10k)")
    assert not [value for value in argv if pattern.search(Path(value).name)]
    assert base64.urlsafe_b64decode(argv[-3]).decode() == slot3.ADMISSION_LOCK
    assert argv[-2:] == [token, str(slot3.ADMISSION_HOLD_SECONDS)]


def parallel_start_fixture() -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    node = "node002"
    cpus = list(range(12))
    run_id = "slot3_test"
    supervisor_pid, supervisor_ticks = 4100, 5100
    wrapper_pid, wrapper_ticks = 4101, 5101
    solver_pid, solver_ticks = 4102, 5102
    command = ["/usr/bin/taskset", "-c", ",".join(map(str, cpus)), "python", "runner"]
    paths = [f"{slot3.ROOT}/.direct_locks/resources/{node}.v10k.lock"] + [
        f"{slot3.ROOT}/.direct_locks/resources/{node}.cpu{cpu:03d}.lock" for cpu in cpus
    ]
    locks = [
        {"fd": index + 3, "path": path, "device": 2, "inode": 200 + index}
        for index, path in enumerate(paths)
    ]

    def process(pid: int, ticks: int, argv: list[str]) -> dict[str, object]:
        return {
            "alive": True,
            "pid": pid,
            "start_ticks": ticks,
            "affinity": cpus,
            "argv": argv,
            "lock_fds": [
                {
                    **item,
                    "present": True,
                    "matches": True,
                    "path_present": True,
                    "path_matches": True,
                }
                for item in locks
            ],
        }

    supervisor = process(supervisor_pid, supervisor_ticks, command[3:])
    supervisor.update(ppid=1, pgid=supervisor_pid, sid=supervisor_pid)
    wrapper = process(wrapper_pid, wrapper_ticks, ["time", "solver"])
    wrapper.update(ppid=supervisor_pid, pgid=wrapper_pid, sid=wrapper_pid)
    solver = process(solver_pid, solver_ticks, ["python", "solver"])
    solver.update(ppid=wrapper_pid, pgid=wrapper_pid, sid=wrapper_pid)
    transition_id = "c" * 64
    plan = {
        "run_id": run_id,
        "node": node,
        "cpus": cpus,
        "command": command,
        "runner_sha256": "d" * 64,
        "transition_id": transition_id,
    }
    launch = {"pid": supervisor_pid, "start_ticks": supervisor_ticks}
    receipt = {
        "run_id": run_id,
        "node": node,
        "cpu_set": cpus,
        "lower": slot3.LOWER,
        "upper": slot3.UPPER,
        "canonical_prefix": f"{slot3.direct.RESULT_DIR}/{slot3.PREFIX}",
        "supervisor_pid": supervisor_pid,
        "supervisor_start_ticks": supervisor_ticks,
        "runner_sha256": "d" * 64,
        "execution_protocol": slot3.EXECUTION_PROTOCOL,
        "resource_lock_protocol": slot3.RESOURCE_LOCK_PROTOCOL,
        "transition_id": transition_id,
        "inherited_lock_fds": locks,
    }
    runner = {
        "run_id": run_id,
        "node": node,
        "transition_id": transition_id,
        "time_wrapper_pid": wrapper_pid,
        "time_wrapper_start_ticks": wrapper_ticks,
        "time_wrapper_argv": wrapper["argv"],
        "python_solver_pid": solver_pid,
        "python_solver_start_ticks": solver_ticks,
        "python_solver_argv": solver["argv"],
        "inherited_lock_fds": locks,
    }
    state = {
        "receipt": receipt,
        "runner": runner,
        "exit": None,
        "supervisor": supervisor,
        "time_wrapper": wrapper,
        "python_solver": solver,
        "computation_group_members": [wrapper, solver],
    }
    return state, plan, launch


def test_parallel_start_requires_live_chain_and_thirteen_held_locks() -> None:
    state, plan, launch = parallel_start_fixture()
    verified = slot3.validate_parallel_started(state, plan, launch)
    assert verified["state"] == "RUNNING"
    assert verified["locks_verified"] == 13


def test_parallel_start_rejects_missing_solver_lock() -> None:
    state, plan, launch = parallel_start_fixture()
    state["python_solver"]["lock_fds"].pop()
    with pytest.raises(slot3.direct.SafetyError, match="python_solver identity"):
        slot3.validate_parallel_started(state, plan, launch)
