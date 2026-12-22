from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from scripts.revision import submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2 as submitter


def test_exact_cpu_entry_and_scientific_interface() -> None:
    contract = submitter.local_contract()
    assert len(contract["files"]) == 8
    assert contract["manifest"]["slurm"]["memory_gib"] * 1024 == 180224 < 192793
    assert contract["manifest"]["process_memory_limit_bytes"] == 160 * 1024**3
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text()
    assert launcher.count("--prediction-directory ") == 17
    assert launcher.index("assert_slurm_compute_context()") < launcher.index('exec "$PYTHON"')
    assert "#SBATCH --gres" not in launcher and "node007" not in launcher
    assert "--replicate-count" not in launcher and "--root-seed" not in launcher
    compile(submitter.REMOTE_AUDIT, "<CPU-audit>", "exec")
    compile(submitter.NODE_AUDIT, "<CPU-node-audit>", "exec")
    compile(submitter.ATOMIC_SUBMIT, "<CPU-atomic-submit>", "exec")
    assert submitter.ATOMIC_SUBMIT.count("['sbatch','--parsable'") == 1
    assert "os.O_WRONLY|os.O_CREAT|os.O_EXCL" in submitter.ATOMIC_SUBMIT
    assert "nvidia-smi" not in submitter.REMOTE_AUDIT + submitter.NODE_AUDIT + submitter.ATOMIC_SUBMIT


def inventory_namespace():
    namespace = {}
    exec(submitter.REMOTE_COMMON, namespace)
    plan = submitter.local_contract()["plan"]
    files = {}
    for bundle in plan["decoder_bundles"]:
        for run in bundle["runs"]:
            directory = run["prediction_directory"]
            records = []
            for k in plan["formal_budget_ks"]:
                metadata = f"k{k}.metadata.json"
                payload = f"k{k}.prediction.npz"
                records.append(dict(k=k, model_seed=run["model_seed"], metadata_path=metadata, payload_path=payload))
                files[f"{directory}/{metadata}"] = dict(decoder_id=bundle["decoder_id"], k=k,
                    model_seed=run["model_seed"], partition="validation", scientific_result=True)
                files[f"{directory}/{payload}"] = "never read this prediction payload"
            if bundle["decoder_id"] == "train_only_laplacian_tikhonov":
                records.append(dict(k=19, model_seed=0, metadata_path="extra.json", payload_path="extra.npz"))
                files[f"{directory}/extra.json"] = dict(decoder_id="strict_graph_bandlimited_least_squares")
            files[f"{directory}/inventory.json"] = dict(
                schema="stage2_validation_prediction_artifact_inventory_v1", artifacts=records)

    class FakePath:
        def __init__(self, value): self.value = str(value)
        def __truediv__(self, other): return FakePath(self.value + "/" + other)
        def __str__(self): return self.value
        def is_file(self): return self.value in files

    namespace["pathlib"] = SimpleNamespace(Path=FakePath)
    namespace["read_json"] = lambda path: files[str(path)]
    return namespace, plan, files


def test_final_inventories_accept_mixed_decoder_without_payload_read() -> None:
    namespace, plan, _files = inventory_namespace()
    assert namespace["prediction_inventory_audit"](plan) == dict(
        run_count=17, required_coordinate_count=272, prediction_payload_read=False)


@pytest.mark.parametrize("change", ["missing_inventory", "wrong_seed", "missing_budget"])
def test_incomplete_or_wrong_prediction_coordinates_block(change: str) -> None:
    namespace, plan, files = inventory_namespace()
    directory = plan["decoder_bundles"][-1]["runs"][-1]["prediction_directory"]
    inventory = files[f"{directory}/inventory.json"]
    if change == "missing_inventory":
        del files[f"{directory}/inventory.json"]
    elif change == "wrong_seed":
        record = inventory["artifacts"][0]
        record["model_seed"] = 3
        files[f'{directory}/{record["metadata_path"]}']["model_seed"] = 3
    else:
        inventory["artifacts"].pop()
    with pytest.raises((RuntimeError, KeyError)):
        namespace["prediction_inventory_audit"](plan)


@pytest.mark.parametrize("change", ["gpu_parent_only", "node_queue", "busy_state", "insufficient_scheduler_memory"])
def test_cpu_scheduler_admission_refuses_occupied_or_too_small(change: str) -> None:
    namespace = {}
    exec(submitter.REMOTE_COMMON, namespace)
    manifest = submitter.local_contract()["manifest"]

    def run(command, **_kwargs):
        if command[0] == "sinfo":
            row = "node004|mixed|192|192793" if change == "busy_state" else "node004|idle|192|180223" if change == "insufficient_scheduler_memory" else "node004|idle|192|192793"
        elif "-w" in command:
            row = "123|other|RUNNING|node004" if change == "node_queue" else ""
        else:
            row = "19225|s2-pems-gs-seeds234|RUNNING|node007"
        return SimpleNamespace(returncode=0, stdout=row)

    namespace["subprocess"] = SimpleNamespace(run=run)
    if change == "gpu_parent_only":
        assert namespace["scheduler_audit"](manifest) == ["node004", "idle", "192", "192793"]
    else:
        with pytest.raises(RuntimeError):
            namespace["scheduler_audit"](manifest)


@pytest.mark.parametrize("available,load,passes", [(176, 12, True), (175, 0, False), (180, 12.1, False)])
def test_actual_memory_and_non_slurm_load_boundaries(available, load, passes, capsys):
    contract = submitter.local_contract()

    class FakePath:
        def __init__(self, value): self.value = value
        def read_text(self):
            return f"MemAvailable: {available * 1024**2} kB" if self.value == "/proc/meminfo" else f"{load} 0 0 1/2 3"
        def is_file(self): return True

    namespace = dict(json=json, pathlib=SimpleNamespace(Path=FakePath),
                     socket=SimpleNamespace(gethostname=lambda: "node004"),
                     os=SimpleNamespace(cpu_count=lambda: 192),
                     sys=SimpleNamespace(argv=["node-audit", json.dumps(contract["manifest"]),
                                               json.dumps(contract["plan"]), "0"]))
    body = submitter.NODE_AUDIT.split("\n", 2)[2]
    if passes:
        exec(body, namespace)
    else:
        with pytest.raises(SystemExit, match="memory/load/shared-path"):
            exec(body, namespace)
    result = json.loads(capsys.readouterr().out)
    assert result["available_memory_bytes"] == available * 1024**3


def mock_main(monkeypatch, *, reply=None, failure=None):
    calls = []

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def login(self, command, **_kwargs):
            calls.append(command)
            if failure: raise failure
            return reply

    monkeypatch.setattr(submitter, "Session", FakeSession)
    monkeypatch.setattr(submitter, "run_audit", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(submitter, "test_admission", lambda *_args, **_kwargs: "test-only")
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: [])
    return calls


def test_default_preflight_never_installs_or_submits(monkeypatch, capsys):
    calls = mock_main(monkeypatch)
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: pytest.fail("preflight must not install"))
    assert submitter.main([]) == 0 and calls == []
    assert json.loads(capsys.readouterr().out)["write_performed"] is False


@pytest.mark.parametrize("mode", ["disconnect", "unparseable", "failed_sbatch", "confirmed"])
def test_one_shot_submission_and_unknown_outcome_no_retry(monkeypatch, capsys, mode):
    reply = SimpleNamespace(returncode=0, stdout=json.dumps(dict(state="SUBMITTED", stdout="19240", receipt="receipt.json")))
    if mode == "unparseable": reply.stdout = "not-json"
    if mode == "failed_sbatch":
        reply = SimpleNamespace(returncode=30, stdout=json.dumps(dict(state="UNKNOWN_SUBMITTED", stdout="", receipt="receipt.json")))
    calls = mock_main(monkeypatch, reply=reply, failure=EOFError("transport disconnected") if mode == "disconnect" else None)
    assert submitter.main(["--submit"]) == (0 if mode == "confirmed" else 2)
    assert len(calls) == 1
    outcome = json.loads(capsys.readouterr().out)
    assert outcome["automatic_retry_forbidden"] is True
    assert outcome["state"] == ("SUBMITTED" if mode == "confirmed" else "UNKNOWN_SUBMITTED")


def test_prior_receipt_refuses_before_any_runtime_or_node_probe():
    namespace = {}
    exec(submitter.REMOTE_COMMON, namespace)

    class FakePath:
        def __init__(self, value): self.value = str(value)
        def __truediv__(self, value): return FakePath(self.value + "/" + value)
        def exists(self): return True
        def glob(self, _pattern): return ["uncertain.json"]

    namespace["pathlib"] = SimpleNamespace(Path=FakePath)
    namespace["subprocess"] = SimpleNamespace(run=lambda *_args, **_kwargs: pytest.fail("prior receipt must block first"))
    with pytest.raises(RuntimeError, match="prior or uncertain"):
        namespace["remote_audit"](submitter.local_contract(), False)


def test_prior_receipt_preflight_keeps_retry_prohibition(monkeypatch, capsys):
    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def login(self, _command):
            return SimpleNamespace(returncode=20, stdout=json.dumps(dict(
                error="prior or uncertain paired-analysis submission receipt", automatic_retry_forbidden=True)))

    monkeypatch.setattr(submitter, "Session", FakeSession)
    monkeypatch.setattr(submitter, "test_admission", lambda *_args, **_kwargs: pytest.fail("prior receipt blocks admission"))
    monkeypatch.setattr(submitter, "install_bundle", lambda *_args: pytest.fail("prior receipt blocks install"))
    assert submitter.main([]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "BLOCKED" and result["automatic_retry_forbidden"] is True
