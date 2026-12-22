from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_transformer_validation_contract as contract


def digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def hyperparameters() -> contract.TransformerHyperparameters:
    return contract.TransformerHyperparameters(
        history_steps=12,
        prediction_horizon=12,
        train_stride=1,
        validation_stride=12,
        validation_every_epochs=1,
        d_model=64,
        n_heads=4,
        n_layers=3,
        dim_feedforward=128,
        dropout=0.1,
        batch_size=16,
        max_epochs=100,
        early_stopping_patience=12,
        learning_rate=0.001,
        weight_decay=0.0001,
        gradient_clip_norm=1.0,
        artificial_mask_fraction=0.2,
    )


def all_hyperparameters() -> dict[str, contract.TransformerHyperparameters]:
    return {decoder_id: hyperparameters() for decoder_id in contract.DECODER_IDS}


def code_identity() -> contract.CodeEnvironmentIdentity:
    return contract.CodeEnvironmentIdentity(
        contract_source_sha256=hashlib.sha256(Path(contract.__file__).read_bytes()).hexdigest(),
        worker_source_sha256=digest("worker"),
        model_source_sha256=digest("model"),
        dependency_lock_sha256=digest("lock"),
        python_runtime_sha256=digest("python"),
        environment_manifest_sha256=digest("environment"),
    )


def formal_case() -> dict[str, object]:
    generator = np.random.default_rng(17)
    basis, _ = np.linalg.qr(generator.normal(size=(20, 5)))
    split = service.ValidationSplitContract(
        source_row_count=12,
        policy_id="synthetic_three_way",
        policy_sha256=digest("split-policy"),
        train_indices=np.arange(6),
        validation_indices=np.arange(6, 9),
        future_holdout_indices=np.arange(9, 12),
    )
    graph_identity = digest("training-graph")
    node_order_identity = digest("node-order")
    bandwidth_identity = digest("actionable-bandwidth")
    identities = ranking_core.TrainingBasisIdentities(
        scale_id="synthetic_scale",
        basis_content_sha256=ranking_core.basis_content_sha256(basis),
        training_partition_sha256=service.index_sha256(
            split.train_indices, domain="training_indices_v2"
        ),
        node_order_sha256=node_order_identity,
        graph_sha256=graph_identity,
        actionable_bandwidth_sha256=bandwidth_identity,
    )
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities,
        reserved_nodes=(18, 19),
    )
    train = generator.normal(size=(6, 20)).astype(np.float32)
    validation = generator.normal(size=(3, 20)).astype(np.float32)
    train_mask = np.ones(train.shape, dtype=np.bool_)
    validation_mask = np.ones(validation.shape, dtype=np.bool_)
    train_mask[0, 0] = False
    validation_mask[0, 1] = False
    train[0, 0] = np.nan
    validation[0, 1] = np.nan
    train_time = generator.normal(size=(6, 4)).astype(np.float32)
    validation_time = generator.normal(size=(3, 4)).astype(np.float32)
    spectral_features = generator.normal(size=(20, 5)).astype(np.float32)
    graph_support = np.eye(20, dtype=np.float32)
    source_identity = digest("visible-source")
    data = service.ValidationOnlyData(
        train_observations=train,
        validation_observations=validation,
        train_indices=split.train_indices,
        validation_indices=split.validation_indices,
        split_identity_sha256=split.identity_sha256,
        source_identity_sha256=source_identity,
        train_observation_mask=train_mask,
        validation_observation_mask=validation_mask,
    )
    manifest = service.build_validation_manifest(
        scale_id="synthetic_scale",
        ranking=guided.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        split=split,
        source_identity_sha256=source_identity,
        stage1_guided_result=guided,
        stage1_guided_basis=basis,
        expected_node_order_sha256=node_order_identity,
        expected_actionable_bandwidth_sha256=bandwidth_identity,
        budget_design=service.FORMAL_BUDGET_DESIGN,
        model_seeds=(7,),
        sentinel=service.SentinelInterface((18, 19)),
        train_graph_identity_sha256=graph_identity,
        train_spectral_feature_identity_sha256=digest("spectral-features"),
        validation_data=data,
    )
    return {
        "validation_manifest": manifest,
        "stage1_guided_basis": basis,
        "expected_node_order_sha256": node_order_identity,
        "expected_actionable_bandwidth_sha256": bandwidth_identity,
        "train_observations": train,
        "validation_observations": validation,
        "train_observation_mask": train_mask,
        "validation_observation_mask": validation_mask,
        "train_indices": split.train_indices,
        "validation_indices": split.validation_indices,
        "train_time_features": train_time,
        "validation_time_features": validation_time,
        "spectral_node_features": spectral_features,
        "graph_support": graph_support,
        "expected_train_time_features_sha256": service.array_sha256(
            train_time, domain="stage2_training_time_features_v1"
        ),
        "expected_validation_time_features_sha256": service.array_sha256(
            validation_time, domain="stage2_validation_time_features_v1"
        ),
        "expected_spectral_node_features_sha256": service.array_sha256(
            spectral_features, domain="stage2_training_spectral_node_features_v1"
        ),
        "expected_graph_support_sha256": service.array_sha256(
            graph_support, domain="stage2_training_graph_support_v1"
        ),
        "hyperparameters": all_hyperparameters(),
        "code_environment": code_identity(),
    }


def build(case: dict[str, object] | None = None) -> dict:
    return contract.build_validation_plan(**(formal_case() if case is None else case))


def verification_inputs(case: dict[str, object]) -> dict[str, object]:
    inputs = dict(case)
    inputs["expected_hyperparameters"] = inputs.pop("hyperparameters")
    inputs["expected_code_environment"] = inputs.pop("code_environment")
    return inputs


def verify(plan: dict, case: dict[str, object]) -> None:
    contract.verify_validation_plan(plan, **verification_inputs(case))


def rehash_plan(plan: dict) -> None:
    plan_basis = dict(plan)
    plan_basis.pop("contract_identity_sha256", None)
    plan_basis.pop("plan_identity_sha256", None)
    plan_basis.pop("runs", None)
    plan_identity = contract.canonical_sha256(plan_basis)
    plan["plan_identity_sha256"] = plan_identity
    for run in plan["runs"]:
        decoder_id = run["decoder_id"]
        run_basis = {
            "schema": contract.CONTRACT,
            "plan_identity_sha256": plan_identity,
            "service_run_checkpoint_identity_sha256": run["service_run_checkpoint_identity_sha256"],
            "service_run_output_identity_sha256": run["service_run_output_identity_sha256"],
            "decoder_id": decoder_id,
            "model_seed": run["model_seed"],
            "q": run["q"],
            "k": run["k"],
            "prefix_sha256": run["prefix_sha256"],
            "dependency_identity_sha256": contract.canonical_sha256(
                plan["decoder_dependencies"][decoder_id]
            ),
            "hyperparameter_identity_sha256": contract.canonical_sha256(
                plan["hyperparameters"][decoder_id]
            ),
        }
        run_identity = contract.canonical_sha256(run_basis)
        run.update(run_basis)
        run["run_identity_sha256"] = run_identity
        run["checkpoint_filename"] = contract._artifact_name(
            decoder_id=decoder_id,
            model_seed=run["model_seed"],
            k=run["k"],
            run_identity=run_identity,
            kind="checkpoint",
        )
        run["validation_result_filename"] = contract._artifact_name(
            decoder_id=decoder_id,
            model_seed=run["model_seed"],
            k=run["k"],
            run_identity=run_identity,
            kind="validation_result",
        )
    outer = dict(plan)
    outer.pop("contract_identity_sha256", None)
    plan["contract_identity_sha256"] = contract.canonical_sha256(outer)


def artifact_kwargs(plan: dict, case: dict[str, object], run: dict) -> dict[str, object]:
    return {
        "frozen_plan_bytes": contract.canonical_json_bytes(plan),
        "expected_contract_identity_sha256": plan["contract_identity_sha256"],
        "run_identity_sha256": run["run_identity_sha256"],
        **verification_inputs(case),
    }


def validation_result_bytes(plan: dict, case: dict[str, object], run: dict) -> bytes:
    mask = case["validation_observation_mask"]
    ranking = np.asarray(plan["stage1_guidance"]["complete_ranking"])
    target_nodes = ranking[run["k"] :]
    counts = np.sum(mask[:, target_nodes], axis=0, dtype=np.int64)
    target_count = int(np.sum(counts))
    total = int(mask.shape[0] * len(target_nodes))
    metrics = {
        "r2_mean": 0.5,
        "r2_median": 0.5,
        "r2_pooled": 0.5,
        "negative_r2_fraction": 0.0,
        "rmse_original": 1.0,
        "mae_original": 0.8,
        "worst_decile_rmse_original": 1.2,
        "worst_decile_mae_original": 1.0,
        "r2_node_count": int(np.sum(counts > 0)),
        "node_count": int(len(target_nodes)),
        "observation_count": int(mask.shape[0]),
        "target_observation_count": target_count,
        "target_observation_fraction": float(target_count / total),
        "minimum_target_observations_per_node": int(np.min(counts)),
        "maximum_target_observations_per_node": int(np.max(counts)),
    }
    basis = {
        "schema": contract.VALIDATION_RESULT_SCHEMA,
        "partition": "validation",
        "scientific_result": True,
        "plan_contract_identity_sha256": plan["contract_identity_sha256"],
        "plan_identity_sha256": plan["plan_identity_sha256"],
        "service_manifest_identity_sha256": plan["service_manifest_identity_sha256"],
        "run_identity_sha256": run["run_identity_sha256"],
        "decoder_id": run["decoder_id"],
        "model_seed": run["model_seed"],
        "q": run["q"],
        "k": run["k"],
        "prefix_sha256": run["prefix_sha256"],
        "validation_real_observation_mask_sha256": plan["data_binding"][
            "validation_real_observation_mask"
        ]["sha256"],
        "metrics": metrics,
    }
    return contract.canonical_json_bytes(
        {**basis, "result_identity_sha256": contract.canonical_sha256(basis)}
    )


def artifact_envelope(plan: dict, run: dict, kind: str, content: bytes) -> dict:
    filename_field = "checkpoint_filename" if kind == "checkpoint" else "validation_result_filename"
    basis = {
        "schema": contract.ARTIFACT_ENVELOPE_SCHEMA,
        "artifact_kind": kind,
        "filename": run[filename_field],
        "run_identity_sha256": run["run_identity_sha256"],
        "content_sha256": hashlib.sha256(content).hexdigest(),
        "partition_scope": (
            "opaque_checkpoint_bytes_not_scientific_result"
            if kind == "checkpoint"
            else "validation_real_observation_mask_only"
        ),
        "scientific_result": kind == "validation_result",
        "content_interpretation": (
            "opaque_byte_container" if kind == "checkpoint" else contract.VALIDATION_RESULT_SCHEMA
        ),
    }
    return {**basis, "envelope_identity_sha256": contract.canonical_sha256(basis)}


def test_builds_local_only_plan_for_complete_formal_factorial() -> None:
    case = formal_case()
    plan = build(case)

    assert plan["scientific_launch"] is False
    assert plan["execution_contract"] == {
        "local_plan_only": True,
        "network_access": False,
        "training_started": False,
        "validation_started": False,
        "checkpoint_loaded": False,
        "on_the_fly_eigensolve": False,
        "overwrite_allowed": False,
    }
    assert len(plan["runs"]) == len(case["validation_manifest"]["runs"])
    assert {run["decoder_id"] for run in plan["runs"]} == set(contract.DECODER_IDS)
    verify(plan, case)


def test_binds_full_ranking_kop_and_both_budget_grids() -> None:
    case = formal_case()
    plan = build(case)
    manifest = case["validation_manifest"]

    assert plan["stage1_guidance"]["complete_ranking"] == manifest["placement"]["ranking"]
    assert plan["stage1_guidance"]["K_op"] == 5
    assert plan["budget_binding"]["q_grid"] == list(service.DEFAULT_Q_GRID)
    assert plan["budget_binding"]["n_s_over_K_op_grid"] == list(service.DEFAULT_K_RATIO_GRID)
    assert plan["budget_binding"]["retention_grid"] == manifest["retention_grid"]


def test_decoder_dependencies_are_strictly_isolated() -> None:
    plan = build()
    dependencies = plan["decoder_dependencies"]

    assert dependencies["true_none"] == {
        "time_features_sha256": dependencies["true_none"]["time_features_sha256"],
        "spectral_feature_sha256": None,
        "low_frequency_basis_sha256": None,
        "graph_support_sha256": None,
        "graph_messages": False,
    }
    assert dependencies["spectral_only"]["graph_support_sha256"] is None
    assert dependencies["spectral_only"]["low_frequency_basis_sha256"] is not None
    assert dependencies["train_only_graph_support"]["graph_support_sha256"] is not None
    assert dependencies["train_only_graph_support"]["graph_messages"] is True
    assert (
        dependencies["true_none"]["time_features_sha256"]
        == dependencies["spectral_only"]["time_features_sha256"]
    )


def test_real_validation_mask_is_required_and_content_bound() -> None:
    case = formal_case()
    case["validation_observation_mask"] = np.ones((3, 20), dtype=np.bool_)
    with pytest.raises(contract.ContractError, match="non-finite value"):
        build(case)


def test_non_boolean_real_mask_is_rejected() -> None:
    case = formal_case()
    case["validation_observation_mask"] = np.ones((3, 20), dtype=np.uint8)
    with pytest.raises(contract.ContractError, match="boolean dtype"):
        build(case)


def test_masked_nonfinite_value_cannot_be_marked_observed() -> None:
    case = formal_case()
    mask = case["validation_observation_mask"].copy()
    mask[0, 1] = True
    case["validation_observation_mask"] = mask
    with pytest.raises(contract.ContractError, match="non-finite value"):
        build(case)


def test_every_node_requires_a_real_validation_observation() -> None:
    case = formal_case()
    mask = case["validation_observation_mask"].copy()
    mask[:, 2] = False
    case["validation_observation_mask"] = mask
    with pytest.raises(contract.ContractError, match="every node"):
        build(case)


def test_observation_or_partition_change_breaks_binding() -> None:
    case = formal_case()
    changed = case["train_observations"].copy()
    changed[1, 1] += 1.0
    case["train_observations"] = changed
    with pytest.raises(contract.ContractError, match="materialized data differ"):
        build(case)


def test_observation_counts_and_node_dimension_match_formal_manifest() -> None:
    case = formal_case()
    case["train_observations"] = case["train_observations"][:, :19]
    case["train_observation_mask"] = case["train_observation_mask"][:, :19]
    with pytest.raises(contract.ContractError, match="node count"):
        build(case)

    case = formal_case()
    case["train_observations"] = case["train_observations"][:5]
    case["train_observation_mask"] = case["train_observation_mask"][:5]
    case["train_indices"] = case["train_indices"][:5]
    with pytest.raises(contract.ContractError, match="row counts"):
        build(case)


def test_materialized_feature_shapes_and_external_identities_are_bound() -> None:
    case = formal_case()
    case["graph_support"] = np.eye(19, dtype=np.float32)
    with pytest.raises(contract.ContractError, match="graph support"):
        build(case)

    case = formal_case()
    changed = case["spectral_node_features"].copy()
    changed[0, 0] += 1.0
    case["spectral_node_features"] = changed
    with pytest.raises(contract.ContractError, match="external identity"):
        build(case)

    case = formal_case()
    case["validation_time_features"] = np.ones((3, 3), dtype=np.float32)
    with pytest.raises(contract.ContractError, match="widths differ"):
        build(case)

    case = formal_case()
    case["train_indices"] = np.arange(1, 7)
    with pytest.raises(contract.ContractError, match="training indices differ"):
        build(case)


def test_wrong_basis_or_external_identity_is_rejected_upstream() -> None:
    case = formal_case()
    basis = case["stage1_guided_basis"].copy()
    basis[0, 0] += 0.01
    case["stage1_guided_basis"] = basis
    with pytest.raises(contract.ContractError, match="invalid formal validation manifest"):
        build(case)

    case = formal_case()
    case["expected_node_order_sha256"] = digest("wrong")
    with pytest.raises(contract.ContractError, match="invalid formal validation manifest"):
        build(case)


def test_legacy_budget_and_non_guided_placement_are_rejected() -> None:
    case = formal_case()
    manifest = deepcopy(case["validation_manifest"])
    manifest["budget_design"]["mode"] = service.LEGACY_BUDGET_DESIGN
    case["validation_manifest"] = manifest
    with pytest.raises(contract.ContractError, match="invalid formal validation manifest"):
        build(case)


def test_all_three_decoder_arms_are_mandatory() -> None:
    case = formal_case()
    manifest = deepcopy(case["validation_manifest"])
    manifest["decoder_contracts"].pop()
    case["validation_manifest"] = manifest
    with pytest.raises(contract.ContractError, match="invalid formal validation manifest"):
        build(case)


def test_hyperparameter_arms_and_plain_types_are_frozen() -> None:
    case = formal_case()
    case["hyperparameters"].pop("true_none")
    with pytest.raises(contract.ContractError, match="three decoder arms"):
        build(case)

    with pytest.raises(contract.ContractError, match="positive plain integer"):
        replace(hyperparameters(), history_steps=True)
    with pytest.raises(contract.ContractError, match="finite plain float"):
        replace(hyperparameters(), dropout=0)
    with pytest.raises(contract.ContractError, match="divisible"):
        replace(hyperparameters(), d_model=63)


def test_code_environment_requires_exact_sha256_fields() -> None:
    with pytest.raises(contract.ContractError, match="lower-case SHA-256"):
        replace(code_identity(), model_source_sha256="0" * 63)
    with pytest.raises(TypeError):
        contract.CodeEnvironmentIdentity(**{**asdict(code_identity()), "extra": digest("x")})


def test_plan_verifier_rejects_tampering_and_extra_fields() -> None:
    case = formal_case()
    plan = build(case)
    plan["runs"][0]["model_seed"] += 1
    with pytest.raises(contract.ContractError, match="contract identity mismatch"):
        verify(plan, case)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("execution_contract.network_access", 0, "execution contract"),
        ("stage1_guidance.K_op", 5.0, "Stage 1 guidance"),
        (
            "decoder_dependencies.true_none.graph_messages",
            0,
            "dependency isolation",
        ),
    ],
)
def test_semantic_exact_types_survive_full_rehash_attack(
    field: str, value: object, message: str
) -> None:
    case = formal_case()
    plan = build(case)
    target = plan
    parts = field.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value
    rehash_plan(plan)

    with pytest.raises(contract.ContractError, match=message):
        verify(plan, case)


def test_hyperparameters_and_code_environment_survive_full_rehash_attack() -> None:
    case = formal_case()
    plan = build(case)
    plan["hyperparameters"]["true_none"]["learning_rate"] = 0.002
    rehash_plan(plan)
    with pytest.raises(contract.ContractError, match="independently supplied"):
        verify(plan, case)

    plan = build(case)
    plan["code_environment"]["worker_source_sha256"] = digest("other-worker")
    rehash_plan(plan)
    with pytest.raises(contract.ContractError, match="independently supplied"):
        verify(plan, case)

    plan = build(case)
    plan["future_values"] = [1.0]
    with pytest.raises(contract.ContractError, match="top-level schema"):
        verify(plan, case)


def test_checkpoint_and_result_names_are_run_specific() -> None:
    plan = build()
    names = [run["checkpoint_filename"] for run in plan["runs"]]
    result_names = [run["validation_result_filename"] for run in plan["runs"]]

    assert len(names) == len(set(names))
    assert len(result_names) == len(set(result_names))
    assert all(
        run["run_identity_sha256"][:16] in name
        for run, name in zip(plan["runs"], names, strict=True)
    )


def test_artifact_destination_requires_exact_name_and_nonexistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    run = build()["runs"][0]
    good = tmp_path / run["checkpoint_filename"]
    contract.validate_artifact_destination(good, run=run, kind="checkpoint")
    with pytest.raises(contract.ContractError, match="name differs"):
        contract.validate_artifact_destination(tmp_path / "old.pt", run=run, kind="checkpoint")
    good.write_bytes(b"existing")
    with pytest.raises(FileExistsError, match="overwrite"):
        contract.validate_artifact_destination(good, run=run, kind="checkpoint")


@pytest.mark.parametrize("kind", ["checkpoint", "validation_result"])
def test_artifact_envelope_binds_content_run_name_and_scope(kind: str) -> None:
    case = formal_case()
    plan = build(case)
    run = plan["runs"][0]
    content = (
        b"opaque-checkpoint" if kind == "checkpoint" else validation_result_bytes(plan, case, run)
    )
    envelope = artifact_envelope(plan, run, kind, content)
    contract.verify_artifact_envelope(
        envelope,
        kind=kind,
        content_bytes=content,
        **artifact_kwargs(plan, case, run),
    )

    envelope["content_sha256"] = digest("changed")
    with pytest.raises(contract.ContractError, match="envelope identity"):
        contract.verify_artifact_envelope(
            envelope,
            kind=kind,
            content_bytes=content,
            **artifact_kwargs(plan, case, run),
        )


def test_artifact_envelope_rejects_fake_run_and_unmatched_content() -> None:
    case = formal_case()
    plan = build(case)
    run = plan["runs"][0]
    content = b"opaque-checkpoint"
    envelope = artifact_envelope(plan, run, "checkpoint", content)
    kwargs = artifact_kwargs(plan, case, run)
    kwargs["run_identity_sha256"] = digest("fake-run")
    with pytest.raises(contract.ContractError, match="not a unique member"):
        contract.verify_artifact_envelope(
            envelope,
            kind="checkpoint",
            content_bytes=content,
            **kwargs,
        )


def test_artifact_reverifies_frozen_plan_semantics_after_full_rehash() -> None:
    case = formal_case()
    plan = build(case)
    plan["execution_contract"]["training_started"] = True
    rehash_plan(plan)
    run = plan["runs"][0]
    content = b"opaque-checkpoint"
    envelope = artifact_envelope(plan, run, "checkpoint", content)
    with pytest.raises(contract.ContractError, match="execution contract"):
        contract.verify_artifact_envelope(
            envelope,
            kind="checkpoint",
            content_bytes=content,
            **artifact_kwargs(plan, case, run),
        )


@pytest.mark.parametrize(
    "content",
    [b"not-json", b'{"metric":NaN}\n'],
)
def test_validation_result_rejects_noncanonical_or_nonfinite_json(content: bytes) -> None:
    case = formal_case()
    plan = build(case)
    run = plan["runs"][0]
    envelope = artifact_envelope(plan, run, "validation_result", content)
    with pytest.raises(contract.ContractError):
        contract.verify_artifact_envelope(
            envelope,
            kind="validation_result",
            content_bytes=content,
            **artifact_kwargs(plan, case, run),
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("model_seed", 999, "provenance mismatch"),
        ("partition", "training", "provenance mismatch"),
        ("metrics.target_observation_count", 1, "metric"),
    ],
)
def test_validation_result_rejects_wrong_run_partition_or_metric_counts(
    field: str, value: object, message: str
) -> None:
    case = formal_case()
    plan = build(case)
    run = plan["runs"][0]
    payload = contract.load_canonical_json_bytes(validation_result_bytes(plan, case, run))
    target = payload
    parts = field.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value
    basis = dict(payload)
    basis.pop("result_identity_sha256")
    payload["result_identity_sha256"] = contract.canonical_sha256(basis)
    content = contract.canonical_json_bytes(payload)
    envelope = artifact_envelope(plan, run, "validation_result", content)
    with pytest.raises(contract.ContractError, match=message):
        contract.verify_artifact_envelope(
            envelope,
            kind="validation_result",
            content_bytes=content,
            **artifact_kwargs(plan, case, run),
        )


def test_checkpoint_envelope_cannot_claim_scientific_result() -> None:
    case = formal_case()
    plan = build(case)
    run = plan["runs"][0]
    content = b"opaque-checkpoint"
    envelope = artifact_envelope(plan, run, "checkpoint", content)
    envelope["scientific_result"] = True
    basis = dict(envelope)
    basis.pop("envelope_identity_sha256")
    envelope["envelope_identity_sha256"] = contract.canonical_sha256(basis)
    with pytest.raises(contract.ContractError, match="envelope identity"):
        contract.verify_artifact_envelope(
            envelope,
            kind="checkpoint",
            content_bytes=content,
            **artifact_kwargs(plan, case, run),
        )


def test_artifact_writer_is_atomic_o_excl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    case = formal_case()
    plan = build(case)
    run = plan["runs"][0]
    content = b"checkpoint-content"
    envelope = artifact_envelope(plan, run, "checkpoint", content)
    path = tmp_path / run["checkpoint_filename"]
    observed = contract.write_artifact_o_excl(
        path,
        content,
        envelope=envelope,
        kind="checkpoint",
        **artifact_kwargs(plan, case, run),
    )
    assert observed == hashlib.sha256(content).hexdigest()
    assert path.read_bytes() == content
    with pytest.raises(FileExistsError):
        contract.write_artifact_o_excl(
            path,
            content,
            envelope=envelope,
            kind="checkpoint",
            **artifact_kwargs(plan, case, run),
        )


def test_plan_write_is_canonical_o_excl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(hashlib, "file_digest", raising=False)
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    case = formal_case()
    plan = build(case)
    path = tmp_path / "local-plan.json"
    identity = contract.write_plan_o_excl(
        path,
        plan,
        expected_contract_identity_sha256=plan["contract_identity_sha256"],
        **verification_inputs(case),
    )

    assert path.read_bytes() == contract.canonical_json_bytes(plan)
    assert identity == hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(FileExistsError):
        contract.write_plan_o_excl(
            path,
            plan,
            expected_contract_identity_sha256=plan["contract_identity_sha256"],
            **verification_inputs(case),
        )


def test_plan_writer_freezes_bytes_before_mutable_object_can_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    case = formal_case()
    plan = build(case)
    frozen = contract.canonical_json_bytes(plan)
    original = contract.verify_frozen_validation_plan

    def mutate_after_freeze(raw: bytes, **kwargs: object) -> dict:
        plan["execution_contract"]["training_started"] = True
        return original(raw, **kwargs)

    monkeypatch.setattr(contract, "verify_frozen_validation_plan", mutate_after_freeze)
    path = tmp_path / "frozen-plan.json"
    contract.write_plan_o_excl(
        path,
        plan,
        expected_contract_identity_sha256=contract.load_canonical_json_bytes(frozen)[
            "contract_identity_sha256"
        ],
        **verification_inputs(case),
    )
    assert plan["execution_contract"]["training_started"] is True
    assert path.read_bytes() == frozen


def test_fixed_parent_rejects_or_prevents_directory_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    case = formal_case()
    plan = build(case)
    moved = tmp_path / "moved-output"

    def replace_parent(parent: Path) -> None:
        try:
            parent.rename(moved)
        except OSError as exc:
            raise contract.ContractError(
                "parent replacement was prevented by fixed handle"
            ) from exc
        parent.mkdir()

    monkeypatch.setattr(contract, "_fixed_parent_write_hook", replace_parent)
    with pytest.raises(contract.ContractError, match="parent"):
        contract.write_plan_o_excl(
            output_dir / "plan.json",
            plan,
            expected_contract_identity_sha256=plan["contract_identity_sha256"],
            **verification_inputs(case),
        )
    assert not (output_dir / "plan.json").exists()
    assert not (moved / "plan.json").exists()


def test_plan_writer_rejects_rehashed_wrong_semantics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    case = formal_case()
    plan = build(case)
    plan["execution_contract"]["training_started"] = True
    rehash_plan(plan)
    with pytest.raises(contract.ContractError, match="execution contract"):
        contract.write_plan_o_excl(
            tmp_path / "wrong.json",
            plan,
            expected_contract_identity_sha256=plan["contract_identity_sha256"],
            **verification_inputs(case),
        )


def test_plan_writer_rejects_self_hashed_non_contract(tmp_path: Path) -> None:
    fake = {"scientific_launch": False, "schema": contract.CONTRACT}
    fake["contract_identity_sha256"] = contract.canonical_sha256(fake)
    case = formal_case()
    with pytest.raises(contract.ContractError, match="top-level schema"):
        contract.write_plan_o_excl(
            tmp_path / "fake.json",
            fake,
            expected_contract_identity_sha256=fake["contract_identity_sha256"],
            **verification_inputs(case),
        )


def test_strict_json_loader_rejects_duplicate_nan_trailing_and_noncanonical(
    tmp_path: Path,
) -> None:
    cases = (
        b'{"a":1,"a":2}\n',
        b'{"a":NaN}\n',
        b'{"a":1}\n{}',
        b'{ "a": 1 }\n',
    )
    for index, raw in enumerate(cases):
        path = tmp_path / f"bad-{index}.json"
        path.write_bytes(raw)
        with pytest.raises(contract.ContractError):
            contract.load_canonical_json_object(path)


def test_request_schema_rejects_protected_keys_and_paths() -> None:
    contract._assert_request_has_no_protected_fields(
        {"hyperparameters": {"true_none": asdict(hyperparameters())}}
    )
    with pytest.raises(contract.ContractError, match="forbidden request field"):
        contract.build_plan_from_request({"force": True})
    with pytest.raises(contract.ContractError, match="forbidden partition"):
        contract._visible_local_path("cache/future_values.npy", label="array")
    with pytest.raises(contract.ContractError, match="legacy"):
        contract._visible_local_path("legacy_selection.npy", label="array")
    with pytest.raises(contract.ContractError, match="network"):
        contract._visible_local_path("//server/share/data.npy", label="array")
    with pytest.raises(contract.ContractError, match="JSON or NPY"):
        contract._visible_local_path("train.pkl", label="array")


def test_no_argument_main_emits_zero_action_local_plan(capsys: pytest.CaptureFixture[str]) -> None:
    contract.main([])
    payload = json.loads(capsys.readouterr().out)

    assert payload["scientific_launch"] is False
    assert payload["training_started"] is False
    assert payload["validation_started"] is False
    assert payload["network_access"] is False
    assert payload["files_written"] is False


def test_module_has_no_training_network_process_or_eigensolver_import() -> None:
    source = Path(contract.__file__).read_text(encoding="utf-8")
    tree = compile(source, contract.__file__, "exec", flags=0, dont_inherit=True)
    names = set(tree.co_names)

    assert "torch" not in names
    assert "subprocess" not in names
    assert "socket" not in names
    assert "requests" not in names
    assert "eigsh" not in names
    assert "eigh" not in names


def test_canonical_json_rejects_subclasses_and_nonfinite_numbers() -> None:
    class Text(str):
        pass

    with pytest.raises(contract.ContractError, match="non-canonical JSON type"):
        contract.canonical_json_bytes({"value": Text("x")})
    with pytest.raises(contract.ContractError, match="non-finite"):
        contract.canonical_json_bytes({"value": float("nan")})


def test_no_plan_field_can_authorize_force_or_scientific_execution() -> None:
    plan = build()
    encoded = json.loads(contract.canonical_json_bytes(plan))

    assert encoded["scientific_launch"] is False
    assert "force" not in encoded
    assert encoded["execution_contract"]["training_started"] is False
