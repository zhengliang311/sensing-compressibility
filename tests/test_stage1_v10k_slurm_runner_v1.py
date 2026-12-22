from __future__ import annotations

import inspect
import json
import signal
from pathlib import Path

import pytest

from scripts.revision import stage1_v10k_slurm_runner_v1 as runner


def valid_environment() -> dict[str, str]:
    return {
        "SLURM_JOB_ID": "19117",
        "SLURM_JOB_PARTITION": "cpu",
        "SLURM_NNODES": "1",
        "SLURM_NTASKS": "1",
        "SLURM_CPUS_PER_TASK": "24",
        "SLURM_MEM_PER_NODE": "65536",
        "S1_V10K_RUN_ID": "slot3_09750000_09875000_r3_slurm_20260920T000000Z",
    }


def test_selects_one_thread_from_twelve_distinct_physical_cores() -> None:
    allowed = tuple(range(24))
    topology = {cpu: (0, cpu // 2) for cpu in allowed}

    selected = runner.select_physical_cpus(allowed, topology)

    assert selected == tuple(range(0, 24, 2))
    assert len({topology[cpu] for cpu in selected}) == 12


def test_selection_handles_nonadjacent_smt_siblings() -> None:
    allowed = tuple(range(12)) + tuple(range(96, 108))
    topology = {
        **{cpu: (0, cpu) for cpu in range(12)},
        **{cpu: (0, cpu - 96) for cpu in range(96, 108)},
    }

    selected = runner.select_physical_cpus(allowed, topology)

    assert selected == tuple(range(12))


@pytest.mark.parametrize(
    ("allowed", "topology", "match"),
    [
        (tuple(range(23)), {cpu: (0, cpu) for cpu in range(23)}, "exactly 24"),
        (tuple(range(24)), {cpu: (0, cpu // 3) for cpu in range(24)}, "fewer than 12"),
    ],
)
def test_physical_selection_fails_closed(
    allowed: tuple[int, ...],
    topology: dict[int, tuple[int, int]],
    match: str,
) -> None:
    with pytest.raises(runner.SlurmRunError, match=match):
        runner.select_physical_cpus(allowed, topology)


def test_allocation_contract_selects_real_physical_cores() -> None:
    allowed = tuple(range(24))
    topology = {cpu: (cpu // 12, (cpu % 12) // 2) for cpu in allowed}

    selected = runner.validate_slurm_allocation(
        valid_environment(), "node003.cluster", allowed, topology
    )

    assert len(selected) == 12
    assert len({topology[cpu] for cpu in selected}) == 12


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SLURM_JOB_PARTITION", "gpu"),
        ("SLURM_NNODES", "2"),
        ("SLURM_NTASKS", "2"),
        ("SLURM_CPUS_PER_TASK", "12"),
        ("SLURM_MEM_PER_NODE", "64000"),
    ],
)
def test_allocation_contract_rejects_wrong_resources(name: str, value: str) -> None:
    environment = valid_environment()
    environment[name] = value
    allowed = tuple(range(24))
    topology = {cpu: (0, cpu) for cpu in allowed}

    with pytest.raises(runner.SlurmRunError):
        runner.validate_slurm_allocation(environment, "node003", allowed, topology)


def test_parent_lineage_requires_terminal_conflict_without_publication(tmp_path: Path) -> None:
    run_dir = tmp_path / ".direct_runs/stage1_v10k" / runner.PARENT_RUN_ID
    run_dir.mkdir(parents=True)
    (run_dir / "exit.json").write_text(
        json.dumps(
            {
                "run_id": runner.PARENT_RUN_ID,
                "status": "terminated",
                "exit_code": 90,
                "solver_returncode": -15,
                "reason": "scheduler_conflict:19116|aiyw02|001|RUNNING|node003|node003",
            }
        ),
        encoding="utf-8",
    )

    assert runner.validate_parent_lineage(tmp_path)["status"] == "terminated"

    result = tmp_path / runner.RESULT_DIR_REL
    result.mkdir(parents=True)
    (result / f"{runner.PARENT_PREFIX}.json").write_text("{}", encoding="utf-8")
    with pytest.raises(runner.SlurmRunError, match="published outputs"):
        runner.validate_parent_lineage(tmp_path)


@pytest.mark.parametrize("failure_site", ["solver.json", "heartbeat"])
def test_live_solver_is_terminated_before_global_lock_release(
    monkeypatch: pytest.MonkeyPatch,
    failure_site: str,
) -> None:
    events: list[str] = []

    class Process:
        pid = 1234
        returncode = None

        def poll(self):
            return self.returncode

        def wait(self, timeout):
            events.append(f"wait:{timeout}")
            return self.returncode

    class Lock:
        def close(self):
            events.append("lock_close")

    process = Process()

    def terminate(target, reason):
        assert target is process
        events.append(f"terminate:{failure_site}:{reason}")
        process.returncode = -15

    monkeypatch.setattr(runner.v3, "terminate_process_group", terminate)

    try:
        raise OSError(f"simulated {failure_site} write failure")
    except OSError as exc:
        runner.terminate_live_process_before_unlock(process, Lock(), str(exc))

    assert events == [
        f"terminate:{failure_site}:simulated {failure_site} write failure",
        "wait:180",
        "lock_close",
    ]


def test_pending_signal_prevents_publication(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: list[tuple] = []

    monkeypatch.setattr(
        runner.signal,
        "pthread_sigmask",
        lambda how, values: calls.append((how, values)) or set(),
        raising=False,
    )
    monkeypatch.setattr(runner.signal, "SIG_BLOCK", 1, raising=False)
    monkeypatch.setattr(runner.signal, "SIG_SETMASK", 2, raising=False)
    monkeypatch.setattr(
        runner.signal, "sigpending", lambda: {signal.SIGTERM}, raising=False
    )
    monkeypatch.setattr(
        runner.v3,
        "publish_no_replace",
        lambda *_args: pytest.fail("pending signal must prevent publication"),
    )

    with pytest.raises(runner.RunInterruptedError, match="before_publication_commit"):
        runner.publish_with_signal_barrier({}, tmp_path / "canonical", [])

    assert calls[0][0] == signal.SIG_BLOCK
    assert calls[-1][0] == signal.SIG_SETMASK


def test_publication_and_audit_complete_before_signal_mask_restore(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    events: list[str] = []

    def mask(how, _values):
        events.append("block" if how == 1 else "restore")
        return set()

    monkeypatch.setattr(runner.signal, "pthread_sigmask", mask, raising=False)
    monkeypatch.setattr(runner.signal, "SIG_BLOCK", 1, raising=False)
    monkeypatch.setattr(runner.signal, "SIG_SETMASK", 2, raising=False)
    monkeypatch.setattr(runner.signal, "sigpending", lambda: set(), raising=False)
    monkeypatch.setattr(
        runner.v3,
        "publish_no_replace",
        lambda *_args: events.append("publish") or ({"json": "a"}, {"json": "b"}),
    )

    runner.publish_with_signal_barrier(
        {},
        tmp_path / "canonical",
        [],
        after_publish=lambda *_args: events.append("audit"),
    )

    assert events == ["block", "publish", "audit", "restore"]


def test_launcher_and_runner_preserve_scientific_and_scheduler_contracts() -> None:
    root = Path(__file__).resolve().parents[1]
    launcher = (
        root / "scripts/revision/launch_stage1_v10k_slot3_slurm_r3.sh"
    ).read_text(encoding="utf-8")
    source = inspect.getsource(runner)

    assert "#SBATCH --job-name=s1-v10k-serial" in launcher
    assert "#SBATCH --partition=cpu" in launcher
    assert "#SBATCH --nodes=1" in launcher
    assert "#SBATCH --ntasks=1" in launcher
    assert "#SBATCH --cpus-per-task=24" in launcher
    assert "#SBATCH --mem=64G" in launcher
    assert "#SBATCH --time=1-00:00:00" in launcher
    assert "#SBATCH --dependency=singleton" in launcher
    assert "#SBATCH --no-requeue" in launcher
    assert "--exclusive" not in launcher
    assert "--hint" not in launcher
    assert runner.HEARTBEAT_SECONDS == 300
    assert runner.WATCHDOG_SECONDS == 82800
    assert runner.LOWER == 0.975 and runner.UPPER == 0.9875
    assert runner.PREFIX.endswith("_recert_r3")
    assert '"--tol",\n        "1e-9"' in source
    assert '"--max-relative-residual",\n        "1e-7"' in source
    assert "publish_no_replace" in source
    assert "terminate_live_process_before_unlock(process, global_lock, reason)" in source
    assert "publish_with_signal_barrier" in source
    assert "acquire_global_v10k_lock" in source
    assert "fail_on_scheduler_conflict" not in source
    helper_hash = runner.v3.sha256_file(
        root / "scripts/revision/stage1_v10k_parallel_runner_v3.py"
    )
    runner_hash = runner.v3.sha256_file(
        root / "scripts/revision/stage1_v10k_slurm_runner_v1.py"
    )
    solver_hash = runner.v3.sha256_file(
        root / "scripts/revision/stage1_slepc_spectrum_slice.py"
    )
    assert f"readonly RUNNER_SHA256={runner_hash}" in launcher
    assert f"readonly HELPER_SHA256={helper_hash}" in launcher
    assert f"readonly SOLVER_SHA256={solver_hash}" in launcher
    assert "readonly SCIENCE_ROOT=/home/zhengliang01/scheduleurm_work/" in launcher
    assert 'CODE_ROOT="$SCIENCE_ROOT/code_snapshots/stage1_v10k_slurm_r3_20260920"' in launcher
    assert 'cd "$SCIENCE_ROOT"' in launcher
    assert "#SBATCH --output=/home/zhengliang01/" in launcher
    assert "#SBATCH --error=/home/zhengliang01/" in launcher
    assert launcher.index("RUNNER_SHA256") < launcher.index('exec "$PYTHON"')
    assert launcher.index("HELPER_SHA256") < launcher.index('exec "$PYTHON"')
    assert launcher.index("SOLVER_SHA256") < launcher.index('exec "$PYTHON"')
    assert launcher.count('"$CODE_ROOT/scripts/revision/') == 4
    assert launcher.count("sha256sum --check --strict") == 3
