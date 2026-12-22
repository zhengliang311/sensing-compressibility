"""File-contract tests with mocked scientific APIs; no model or bootstrap work."""

from __future__ import annotations

import hashlib
import json
import sys
import types
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_pems_l1_minimum_deployment_file_worker_20261001 as worker


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


@pytest.fixture
def workspace_tmp():
    directory = (
        Path(__file__).resolve().parents[1]
        / "output"
        / f"pytest_minimum_deployment_mock_{uuid.uuid4().hex}"
    )
    directory.mkdir(parents=True)
    return directory


@pytest.fixture
def file_case(workspace_tmp, monkeypatch):
    tmp_path = workspace_tmp
    decoders = [
        SimpleNamespace(
            decoder_id=name,
            decoder_stochasticity="deterministic_single_run"
            if name.startswith("train_only_sample") or name.endswith("tikhonov")
            else "stochastic_fixed_seed_ensemble",
            model_seeds=(0,)
            if name.startswith("train_only_sample") or name.endswith("tikhonov")
            else (0, 1, 2, 3, 4),
        )
        for name in sorted(worker.REQUIRED_DECODERS)
    ]
    service = SimpleNamespace(
        scale_id="pems_d4_all_mainline_L1",
        placement_id="stage1_guided_primary",
        service_manifest_identity_sha256="a" * 64,
        service_plan_identity_sha256="b" * 64,
    )
    requirements = SimpleNamespace(
        decoder_bundles=decoders,
        service_requirements=({"metric": "r2_pooled", "direction": "at_least", "threshold": 0.9},),
        resample_plan={
            "resample_plan_sha256": "c" * 64,
            "cross_bundle_scope_sha256": "d" * 64,
            "replicate_count": 639,
        },
    )
    calls = []
    sources = {item.decoder_id: {(145, 0): {"accepted": item.decoder_id}} for item in decoders}
    arguments = {name: digest(name) for name in worker.INDEPENDENT_ARGUMENTS}
    arguments["expected_service_manifest_identity_sha256"] = "a" * 64
    arguments["expected_service_plan_identity_sha256"] = "b" * 64
    arguments["expected_resample_plan_sha256"] = "c" * 64

    def forbidden(*args, **kwargs):
        raise AssertionError("array/producer/verifier/scientific execution API must not be called")

    def read_json(path, *, label):
        raw = path.read_bytes()
        parsed = json.loads(raw)
        assert canonical(parsed) == raw
        return parsed, raw

    def contract(*, sources, bundle, service, requirements):
        assert sources == [{"accepted": bundle.decoder_id}]
        calls.append(("bind", bundle.decoder_id))
        return dict(arguments)

    paired = SimpleNamespace(
        load_service_inputs=lambda *paths: service,
        load_scientific_requirements=lambda path, **kwargs: requirements,
        scan_prediction_directories=lambda paths: sources,
        _load_canonical_json=read_json,
        _bundle_contract=contract,
        _load_artifact=forbidden,
        execute=forbidden,
        resample_core=SimpleNamespace(
            build_validation_curve_resample_package=forbidden,
            verify_validation_curve_resample_package=forbidden,
        ),
    )

    def select(bundle, **bound):
        assert set(bound) == set(worker.INDEPENDENT_ARGUMENTS) | {"expected_bundle_identity_sha256"}
        assert {name: bound[name] for name in worker.INDEPENDENT_ARGUMENTS} == arguments
        for name in worker.INDEPENDENT_ARGUMENTS:
            field = name.removeprefix("expected_")
            if field == "evaluation_identity_collection_sha256":
                field = "ordered_evaluation_identity_collection_sha256"
            if field == "resample_plan_sha256":
                value = bundle["resampling"][field]
            else:
                value = bundle[field]
            if value != bound[name]:
                raise worker.MinimumDeploymentWorkerError("independent identity binding differs")
        assert bound["expected_bundle_identity_sha256"] == bundle["bundle_identity_sha256"]
        calls.append(("select", bundle["decoder_id"]))
        status = (
            "not_identified" if bundle["decoder_id"] == "train_only_graph_support" else "selected"
        )
        result = {
            "selection": {"status": status, "k": None if status == "not_identified" else 145},
            "decoder_id": bundle["decoder_id"],
            "raw_nonmonotone_curve_preserved": True,
            "future_confirmation_commitment": {"future_budget_reselection_allowed": False},
        }
        result["record_identity_sha256"] = digest(result)
        return result

    selector = SimpleNamespace(
        canonical_json_bytes=canonical,
        canonical_sha256=digest,
        select_minimum_sufficient_deployment=select,
    )
    monkeypatch.setattr(worker, "assert_cpu_compute_context", lambda: "node004")
    monkeypatch.setattr(worker, "load_approved_selector", lambda path: selector)
    monkeypatch.setattr(worker, "load_paired_api", lambda: paired)
    directory = tmp_path / "paired"
    directory.mkdir()
    records = []
    for decoder in decoders:
        bundle = {
            "decoder_id": decoder.decoder_id,
            "scale_id": service.scale_id,
            "placement_id": service.placement_id,
            "requirements": list(requirements.service_requirements),
            "resampling": {},
        }
        for name, value in arguments.items():
            field = name.removeprefix("expected_")
            if field == "evaluation_identity_collection_sha256":
                field = "ordered_evaluation_identity_collection_sha256"
            if field == "resample_plan_sha256":
                bundle["resampling"][field] = value
            else:
                bundle[field] = value
        bundle["bundle_identity_sha256"] = digest(bundle)
        evidence = {
            "bundle_identity_sha256": bundle["bundle_identity_sha256"],
            **requirements.resample_plan,
            "model_seed_order": list(decoder.model_seeds),
            "decoder_stochasticity": decoder.decoder_stochasticity,
            "partition": "validation",
        }
        evidence["evidence_identity_sha256"] = digest(evidence)
        package = {
            "schema": "stage2_validation_curve_resample_package_v1",
            "bundle": bundle,
            "construction_evidence": evidence,
        }
        filename = f"{decoder.decoder_id}.resample_package.json"
        raw = canonical(package)
        (directory / filename).write_bytes(raw)
        records.append(
            {
                "decoder_id": decoder.decoder_id,
                "path": filename,
                "file_sha256": hashlib.sha256(raw).hexdigest(),
                "bundle_identity_sha256": bundle["bundle_identity_sha256"],
                "construction_evidence_identity_sha256": evidence["evidence_identity_sha256"],
            }
        )
    inventory = {
        "schema": "stage2_pems_l1_validation_resample_inventory_v1",
        "status": "complete",
        "partition": "validation",
        "inventory_published_last": True,
        "expected_package_count": 5,
        "completed_package_count": 5,
        "missing_decoder_ids": [],
        "failed_decoder_ids": [],
        "packages": records,
        "scale_id": service.scale_id,
        "placement_id": service.placement_id,
        "service_manifest_identity_sha256": "a" * 64,
        "service_plan_identity_sha256": "b" * 64,
        **requirements.resample_plan,
        "service_requirements": list(requirements.service_requirements),
        "decoder_bundles": [
            {
                "decoder_id": item.decoder_id,
                "decoder_stochasticity": item.decoder_stochasticity,
                "model_seeds": list(item.model_seeds),
            }
            for item in decoders
        ],
    }
    (directory / "inventory.json").write_bytes(canonical(inventory))
    params = {
        "selector_snapshot": tmp_path / "snapshot",
        "service_manifest": tmp_path / "service.json",
        "service_binding": tmp_path / "binding.json",
        "scientific_requirements": tmp_path / "requirements.json",
        "prediction_directories": [tmp_path / "accepted"],
        "paired_directory": directory,
        "output_directory": tmp_path / "selected",
    }
    return SimpleNamespace(
        params=params,
        paired=paired,
        calls=calls,
        inventory=inventory,
        records=records,
        arguments=arguments,
        selector=selector,
    )


def test_default_plan_does_not_import_read_write_or_select(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("plan must do nothing")

    monkeypatch.setattr(worker, "execute", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    assert (
        worker.run(["--selector-snapshot", "not-present", "--paired-directory", "not-present"]) == 0
    )
    plan = json.loads(capsys.readouterr().out)
    assert plan["action"] == "plan"
    assert plan["required_numpy_version"] == "2.4.4"
    assert all(
        plan[key] is False
        for key in ("input_read", "write_performed", "scientific_computation_performed")
    )


def test_guard_precedes_runtime_and_input_loaders(file_case, monkeypatch):
    def blocked():
        raise worker.MinimumDeploymentWorkerError("not a compute context")

    monkeypatch.setattr(worker, "assert_cpu_compute_context", blocked)
    monkeypatch.setattr(
        worker, "load_approved_selector", lambda path: pytest.fail("runtime imported before guard")
    )
    with pytest.raises(worker.MinimumDeploymentWorkerError, match="compute context"):
        worker.execute(**file_case.params)
    assert not file_case.params["output_directory"].exists()


@pytest.mark.parametrize(
    "node,host", [("node007", "node007"), ("login", "login"), ("node004", "node003")]
)
def test_cpu_only_context(node, host, monkeypatch):
    guard = types.ModuleType("scripts.revision.hpc_compute_guard")
    guard.assert_slurm_compute_context = lambda: node
    monkeypatch.setitem(sys.modules, guard.__name__, guard)
    monkeypatch.setattr(worker.socket, "gethostname", lambda: host)
    with pytest.raises(worker.MinimumDeploymentWorkerError, match="CPU node001-node006"):
        worker.assert_cpu_compute_context()


def test_five_records_preserve_not_identified_and_publish_inventory_last(file_case, monkeypatch):
    writes = []
    original = worker._write_exclusive

    def write(path, payload):
        writes.append(path.name)
        return original(path, payload)

    monkeypatch.setattr(worker, "_write_exclusive", write)
    result = worker.execute(**file_case.params)
    assert result["completed_record_count"] == 5
    assert result["bootstrap_recomputed"] is False
    assert result["future_observations_accessed"] is False
    assert writes[-1] == "inventory.json" and len(writes) == 6
    assert len([call for call in file_case.calls if call[0] == "select"]) == 5
    not_identified = next(
        item for item in result["records"] if item["decoder_id"] == "train_only_graph_support"
    )
    assert not_identified["selection_status"] == "not_identified"
    assert not_identified["selected_k"] is None
    assert "winner" not in result


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "incomplete"),
        ("completed_package_count", 4),
        ("replicate_count", 100),
        ("service_requirements", []),
    ],
)
def test_incomplete_or_different_paired_design_is_rejected(file_case, field, value):
    file_case.inventory[field] = value
    (file_case.params["paired_directory"] / "inventory.json").write_bytes(
        canonical(file_case.inventory)
    )
    with pytest.raises(worker.MinimumDeploymentWorkerError):
        worker.execute(**file_case.params)
    assert not file_case.params["output_directory"].exists()
    assert not file_case.calls


def test_external_package_identity_is_used(file_case):
    path = file_case.params["paired_directory"] / file_case.records[0]["path"]
    package = json.loads(path.read_bytes())
    package["bundle"]["source_identity_sha256"] = "f" * 64
    path.write_bytes(canonical(package))
    with pytest.raises(worker.MinimumDeploymentWorkerError, match="file identity"):
        worker.execute(**file_case.params)
    assert not file_case.params["output_directory"].exists()


def test_binding_is_not_refilled_from_package(file_case):
    record = file_case.records[0]
    path = file_case.params["paired_directory"] / record["path"]
    package = json.loads(path.read_bytes())
    package["bundle"]["source_identity_sha256"] = "f" * 64
    raw = canonical(package)
    path.write_bytes(raw)
    record["file_sha256"] = hashlib.sha256(raw).hexdigest()
    (file_case.params["paired_directory"] / "inventory.json").write_bytes(
        canonical(file_case.inventory)
    )
    with pytest.raises(worker.MinimumDeploymentWorkerError, match="independent identity"):
        worker.execute(**file_case.params)
    assert not file_case.params["output_directory"].exists()


def test_failed_publication_is_retained_without_complete_inventory(file_case, monkeypatch):
    original = worker._write_exclusive

    def fail_second(path, payload):
        if len(list(path.parent.iterdir())) == 1:
            raise OSError("simulated write interruption")
        return original(path, payload)

    monkeypatch.setattr(worker, "_write_exclusive", fail_second)
    with pytest.raises(OSError, match="write interruption"):
        worker.execute(**file_case.params)
    output = file_case.params["output_directory"]
    assert output.exists() and len(list(output.iterdir())) == 1
    assert not (output / "inventory.json").exists()
    with pytest.raises(worker.MinimumDeploymentWorkerError, match="already exists"):
        worker.execute(**file_case.params)


def test_snapshot_adapts_only_root_before_execution(workspace_tmp, monkeypatch):
    tmp_path = workspace_tmp
    source = (
        "from pathlib import Path\n"
        + worker.CANONICAL_ROOT_ASSIGNMENT
        + '\nEXPECTED_NUMPY_VERSION = "2.4.4"\nobserved_root = REPOSITORY_ROOT\n'
    ).encode()
    path = tmp_path / worker.SELECTOR_RELATIVE
    path.parent.mkdir(parents=True)
    path.write_bytes(source)
    monkeypatch.setattr(worker, "APPROVED_SELECTOR_SHA256", hashlib.sha256(source).hexdigest())
    # Use the actual loader, not the file-case fixture's selector mock.
    loaded = worker.load_approved_selector(tmp_path)
    assert loaded.observed_root == tmp_path.resolve()
    assert loaded.EXPECTED_NUMPY_VERSION == "2.4.4"
    assert path.read_bytes() == source
    path.write_bytes(source + b"# changed\n")
    with pytest.raises(worker.MinimumDeploymentWorkerError, match="approved source"):
        worker.load_approved_selector(tmp_path)


def test_run_requires_all_bindings(capsys):
    with pytest.raises(SystemExit) as caught:
        worker.run(["--run"])
    assert caught.value.code == 2
    assert "--scientific-requirements" in capsys.readouterr().err
