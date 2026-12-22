"""Mock transport for the real eight-member API; no installation or science.

Synthetic True binding flags exercise serialization, not scientific acceptance.
The adapter remains disconnected from both existing entry modes.
"""

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import prepare_stage2_pems_l1_paired_slurm_integration_20261006 as integration
from scripts.revision import submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2 as entry


@pytest.fixture
def contract():
    preparation, paired = integration.preparation, integration.paired
    plan = dict(formal_budget_ks=list(preparation.BUDGETS), resampling=preparation.RESAMPLING,
        inputs=preparation.INPUTS, output_directory=integration.OUTPUT_DIRECTORY, decoder_bundles=[])
    original = dict(schema="stage2_pems_l1_validation_resample_hpc_entry_v1", attempt_id=integration.ORIGINAL_ATTEMPT_ID,
        remote_root=integration.ROOT, snapshot_relative="code_snapshots/" + integration.ORIGINAL_ATTEMPT_ID,
        python=paired.PY310_ROOT + "/bin/python", worker_module=paired.WORKER_MODULE,
        preparation_plan_relative=integration.PLAN_REL,
        source_files={"scripts/revision/" + name: digest for name, digest in paired.CODE_IDENTITIES.items()},
        slurm=integration.SLURM, node_admission=integration.NODE_ADMISSION,
        process_memory_limit_bytes=paired.PROCESS_MEMORY_LIMIT_BYTES)
    files = []

    def file(role, source, virtual, digest="a" * 64):
        files.append(dict(role=role, source_path=source, virtual_path=virtual, sha256=digest,
                          byte_count=64, device=7, inode=len(files) + 1))

    for name, digest in paired.CODE_IDENTITIES.items():
        file("code", integration.ROOT + "/scripts/revision/" + name, "/scope/code/scripts/revision/" + name, digest)
    file("runtime", paired.PY310_ROOT + "/bin/python", "/runtime/bin/python")
    inputs = {}
    for name, source in preparation.INPUTS.items():
        inputs[name] = "/scope/inputs/" + name + ".json"
        file("metadata", source, inputs[name])
    directories = []
    for decoder, seeds in preparation.DECODER_SEEDS:
        bundle = dict(decoder_id=decoder, model_seeds=list(seeds), decoder_stochasticity=
            "deterministic_single_run" if len(seeds) == 1 else "stochastic_fixed_seed_ensemble", runs=[])
        for seed in seeds:
            source = preparation._run_directory(decoder, seed)
            virtual = f"/scope/inputs/run{len(directories):02d}"
            directories.append(virtual)
            bundle["runs"].append(dict(model_seed=seed, prediction_directory=source))
            file("metadata", source + "/inventory.json", virtual + "/inventory.json")
            for k in preparation.BUDGETS:
                name = f"{decoder}_{k}_{seed}"
                file("metadata", source + "/" + name + ".json", virtual + "/" + name + ".json")
                file("validation_payload", source + "/" + name + ".npz", virtual + "/" + name + ".npz")
        plan["decoder_bundles"].append(bundle)
    inputs["prediction_directories"] = directories
    binding = dict(schema=paired.BINDING_SCHEMA, reviewed_for_paired_production=True,
        scientific_acceptance_reconciled=True, runtime_file_closure_reviewed=True, input_file_closure_reviewed=True,
        runtime_source_root=paired.PY310_ROOT, runtime_python_version="3.10", run_uid=1004, run_gid=1008,
        python_virtual_path="/runtime/bin/python", python_home_virtual_path="/runtime", files=files, inputs=inputs,
        forbidden_host_paths=[integration.ROOT + "/data/training"], forbidden_virtual_paths=["/scope/inputs/training"])
    controls = {name: b"# mock control bytes\n" for name in preparation.CONTROL_FILES}
    launcher = (Path(__file__).resolve().parents[1] / integration.LAUNCHER_REL).read_bytes()
    return integration.build_isolated_contract(json.dumps(original).encode(), json.dumps(plan).encode(),
        json.dumps(binding).encode(), controls, launcher)


def mocked_transport(monkeypatch, fail_at=None):
    commands, installed, labels = [], [], []

    def python_command(source, *arguments, environment):
        assert source == entry.stage1_submit.INSTALL_FILE
        commands.append((arguments, environment))
        return "mock-command-" + str(len(commands) - 1)

    class Session:
        def login(self, command):
            index = int(command.removeprefix("mock-command-"))

            def require(label):
                labels.append(label)
                if index == fail_at:
                    raise RuntimeError("mock exclusive install rejected")
                destination = commands[index][0][1]
                installed.append(destination)
                return SimpleNamespace(stdout=json.dumps({"path": destination}))

            return SimpleNamespace(require=require)

    monkeypatch.setattr(entry.direct, "python_command", python_command)
    return Session(), commands, installed, labels


def test_real_eight_member_bytes_destination_digest_mode_map_without_disk_staging(contract, monkeypatch):
    """Detect wrong installer arguments; reject integration before using changed bytes/modes."""
    session, commands, installed, labels = mocked_transport(monkeypatch)
    monkeypatch.setattr(Path, "read_bytes", lambda *_args: pytest.fail("adapter staged/read local files"))
    results = entry.install_isolated_members(session, contract)
    assert len(commands) == len(results) == 8
    for member, (arguments, environment), label in zip(contract["install_members"], commands, labels):
        assert arguments == (entry.REMOTE_ROOT, member["remote_relative_path"], member["sha256"],
                             base64.b64encode(member["body"]).decode("ascii"), f'{member["mode"]:o}')
        assert environment == {"PYTHONDONTWRITEBYTECODE": "1"}
        assert label.endswith(member["remote_relative_path"])
    assert installed == [member["remote_relative_path"] for member in contract["install_members"]]
    assert {arguments[-1] for arguments, _ in commands} == {"644", "440", "755"}
    assert contract["state"] == "PREPARATION_ONLY" and contract["actual_execution_authorized"] is False


def test_install_failure_stops_once_and_preserves_already_installed_members(contract, monkeypatch):
    """Detect retry or continued installation; retain the partial assets for reconciliation."""
    session, commands, installed, _ = mocked_transport(monkeypatch, fail_at=2)
    with pytest.raises(RuntimeError, match="exclusive install rejected"):
        entry.install_isolated_members(session, contract)
    assert len(commands) == 3 and len(installed) == 2
    assert len({arguments[1] for arguments, _ in commands}) == 3
    assert installed == [member["remote_relative_path"] for member in contract["install_members"][:2]]


def test_adapter_is_not_called_by_existing_main_or_plain_installer():
    """Detect accidentally enabling either mode; keep the new adapter preparation-only."""
    assert "install_isolated_members" not in entry.main.__code__.co_names
    assert "install_isolated_members" not in entry.install_bundle.__code__.co_names
