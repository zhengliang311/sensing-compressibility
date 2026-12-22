import ast
import hashlib
import json
from types import SimpleNamespace

import pytest

from scripts.revision import stage1_v10k_slot2_r3 as worker


def observation(node="node001", **updates):
    result = dict(
        node=node,
        active=[],
        queue=[],
        logical_cpus=192,
        load1=8,
        mem_available_kib=180_000_000,
        cpus=list(range(12)),
        core_busy=[0.01] * 12,
    )
    result.update(updates)
    return result


def dependency_record(**updates):
    result = dict(
        status="complete",
        scale_id="tamu_voltage_N10000",
        interval=[1.05, 1.053125],
        tol=1e-9,
        max_relative_residual_allowed=1e-7,
        eps_converged_reason=1,
        n_eigenpairs=183,
        relative_residual_max=8.088184398245415e-09,
        run_finished_utc="2026-09-13T13:14:10Z",
    )
    result.update(updates)
    return result


def claim_only_record(**updates):
    result = dict(
        schema="stage1_v10k_claim_only_reconciliation_v1",
        canonical_local_root=str(worker.LOCAL_ROOT),
        read_only_reconciliation=True,
        remote_mutation_performed=False,
        automatic_retry_forbidden=True,
        original_prefix_reusable=False,
        scientific_run_started=False,
        scientific_result_published=False,
        reconciliation_conclusion="pre_intent_claim_consumed_no_scientific_run",
        identity=dict(
            prefix=worker.PARENT_PREFIX,
            run_id=worker.PARENT_RUN,
            interval=["0.75", "0.775"],
        ),
        claim_evidence=dict(payload_identity_verified=True, byte_identical=True),
        absence_evidence=dict(
            all_nonprocess_paths_absent_verified=True,
            double_sample_process_absence_verified=True,
            all_seven_nodes_complete=True,
        ),
    )
    result.update(updates)
    return result


def test_real_claim_only_reconciliation_is_exact():
    evidence = worker.verify_claim_only_reconciliation()
    assert evidence["sha256"] == worker.CLAIM_ONLY_LEDGER_SHA256
    assert evidence["parent_prefix"] == worker.PARENT_PREFIX
    assert evidence["parent_run_id"] == worker.PARENT_RUN


def test_claim_only_reconciliation_hash_mismatch_blocks(monkeypatch):
    path = worker.Path("ledger.json")
    monkeypatch.setattr(worker.Path, "read_bytes", lambda _self: b"{}")
    with pytest.raises(worker.direct.SafetyError, match="SHA256 differs"):
        worker.verify_claim_only_reconciliation(path)


def test_claim_only_reconciliation_facts_are_checked(monkeypatch):
    path = worker.Path("ledger.json")
    payload = json.dumps(claim_only_record(scientific_run_started=True)).encode()
    monkeypatch.setattr(worker.Path, "read_bytes", lambda _self: payload)
    monkeypatch.setattr(worker, "CLAIM_ONLY_LEDGER_SHA256", hashlib.sha256(payload).hexdigest())
    with pytest.raises(worker.direct.SafetyError, match="facts differ"):
        worker.verify_claim_only_reconciliation(path)


def test_real_slot1_completion_satisfies_dependency():
    evidence = worker.verify_completed_dependency()
    assert evidence["prefix"] == worker.DEPENDENCY_PREFIX
    assert evidence["status"] == "complete"
    assert evidence["relative_residual_max"] <= 1e-7


@pytest.mark.parametrize(
    "updates",
    [
        {"status": "running"},
        {"interval": [1.05, 1.06]},
        {"tol": 1e-8},
        {"eps_converged_reason": -1},
        {"n_eigenpairs": 0},
        {"relative_residual_max": 1.1e-7},
    ],
)
def test_incomplete_slot1_dependency_blocks(monkeypatch, updates):
    path = worker.Path("slot1.json")
    payload = json.dumps(dependency_record(**updates))
    monkeypatch.setattr(worker.Path, "read_text", lambda _self, **_kwargs: payload)
    with pytest.raises(worker.direct.SafetyError, match="does not satisfy"):
        worker.verify_completed_dependency(path)


@pytest.mark.parametrize(
    "updates",
    [
        {"active": [123]},
        {"queue": ["123"]},
        {"mem_available_kib": 100},
        {"core_busy": [1] * 12},
        {"cpus": [0] * 12},
        {"load1": 180},
    ],
)
def test_unavailable_resources_block(updates):
    with pytest.raises(worker.direct.SafetyError):
        worker.select_node([observation(**updates)])


def test_node007_never_selected_but_active_process_blocks():
    assert worker.select_node([observation(), observation("node007")])["node"] == "node001"
    with pytest.raises(worker.direct.SafetyError):
        worker.select_node([observation(), observation("node007", active=[123])])


def test_command_is_fixed_and_has_exact_cpu_limit():
    bundle = SimpleNamespace(manifest_sha256="bundle", runner_sha256="runner")
    command = worker.runner_command("node001", list(range(12)), bundle, "run")
    assert command[:3] == ["/usr/bin/taskset", "-c", ",".join(map(str, range(12)))]
    assert command[command.index("--prefix") + 1] == worker.PREFIX
    assert command[command.index("--lower") + 1] == "0.75"
    assert command[command.index("--upper") + 1] == "0.775"
    assert "--force" not in command


def test_plan_has_exact_scientific_and_resource_settings(monkeypatch):
    class Result:
        def __init__(self, value):
            self.stdout = json.dumps(value)

        def require(self, _label):
            return self

    class Session:
        def login(self, *_args, **_kwargs):
            return Result(
                dict(
                    targets=[],
                    missing=[],
                    cache_bytes=worker.direct.EXPECTED_CACHE_BYTES,
                    free_disk_kib=20_000_000,
                )
            )

        def node(self, node, *_args, **_kwargs):
            return Result(observation(node))

    prerequisites = {"verified": True}
    bundle = SimpleNamespace(manifest_sha256="bundle", runner_sha256="runner")
    monkeypatch.setattr(worker.direct, "now", lambda: "stamp")
    result = worker.plan(Session(), bundle, prerequisites)
    assert result["prefix"] == "all4_w10_07500000_07750000_recert_r3"
    assert result["interval"] == [0.75, 0.775]
    assert result["node"] in worker.CPU_NODES
    assert len(result["cpus"]) == 12
    assert result["memory_limit_bytes"] == 64 * 1024**3
    assert result["watchdog_seconds"] == 82800
    assert result["heartbeat_seconds"] == 300
    assert result["tol"] == 1e-9
    assert result["residual_gate"] == 1e-7
    assert result["prerequisites"] is prerequisites


def test_default_main_never_installs_or_launches(monkeypatch, capsys):
    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def node(self, *_args, **_kwargs):
            pytest.fail("launch attempted")

    monkeypatch.setattr(worker, "verify_local_prerequisites", lambda: {"verified": True})
    monkeypatch.setattr(worker.direct, "Session", Session)
    monkeypatch.setattr(worker.direct, "local_bundle", lambda: None)
    monkeypatch.setattr(
        worker,
        "plan",
        lambda *_args: {"action": "plan", "write_performed": False},
    )
    monkeypatch.setattr(
        worker.direct,
        "install_bundle",
        lambda *_args: pytest.fail("upload attempted"),
    )
    assert worker.main([]) == 0
    assert json.loads(capsys.readouterr().out)["write_performed"] is False


def test_local_evidence_failure_precedes_transport(monkeypatch, capsys):
    monkeypatch.setattr(
        worker,
        "verify_local_prerequisites",
        lambda: (_ for _ in ()).throw(worker.direct.SafetyError("bad local evidence")),
    )
    monkeypatch.setattr(
        worker.direct,
        "local_bundle",
        lambda: pytest.fail("bundle inspection attempted"),
    )
    assert worker.main([]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "BLOCKED"
    assert result["launch_attempted"] is False


def test_probe_sources_compile_and_do_not_include_mutations():
    for source in [worker.NODE_PROBE, worker.PATH_PROBE]:
        ast.parse(source)
        for token in ["mkdir", "unlink", "write_text", "write_bytes", "flock", "Popen"]:
            assert token not in source
    assert "exit.json" not in worker.PATH_PROBE
    ast.parse(worker.LAUNCH)
    assert "resource.RLIMIT_AS" in worker.LAUNCH
    assert "intent.open('x')" in worker.LAUNCH


def test_launch_error_is_unknown_and_not_retried(monkeypatch, capsys):
    calls = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def node(self, *_args, **_kwargs):
            calls.append("launch")
            raise OSError("transport disconnected")

    monkeypatch.setattr(worker, "verify_local_prerequisites", lambda: {"verified": True})
    monkeypatch.setattr(worker.direct, "Session", Session)
    monkeypatch.setattr(worker.direct, "local_bundle", lambda: None)
    monkeypatch.setattr(worker.direct, "install_bundle", lambda *_args: calls.append("upload"))
    monkeypatch.setattr(worker, "plan", lambda *_args: {"node": "node001"})
    assert worker.main(["--launch"]) == 2
    assert calls == ["upload", "launch"]
    assert json.loads(capsys.readouterr().out)["state"] == "UNKNOWN_ACTIVE"
