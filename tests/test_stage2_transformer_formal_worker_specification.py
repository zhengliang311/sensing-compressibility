from __future__ import annotations

import hashlib
import importlib
import inspect
import sys
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_decoder_run_coordinate_contract as coordinate
from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking
from scripts.revision import stage2_transformer_formal_worker_specification as worker
from scripts.revision import stage2_transformer_validation_contract as transformer
from scripts.revision import stage2_validation_curve_resample_bundle as bundle


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def hyperparameters() -> transformer.TransformerHyperparameters:
    return transformer.TransformerHyperparameters(
        history_steps=4,
        prediction_horizon=3,
        train_stride=1,
        validation_stride=3,
        validation_every_epochs=1,
        d_model=16,
        n_heads=4,
        n_layers=2,
        dim_feedforward=32,
        dropout=0.1,
        batch_size=4,
        max_epochs=10,
        early_stopping_patience=3,
        learning_rate=0.001,
        weight_decay=0.0001,
        gradient_clip_norm=1.0,
        artificial_mask_fraction=0.2,
    )


def formal_case() -> dict[str, object]:
    rng = np.random.default_rng(71)
    n_nodes = 20
    train_count = 20
    validation_count = 10
    source_count = 40
    basis, _ = np.linalg.qr(rng.normal(size=(n_nodes, 5)))
    split = service.ValidationSplitContract(
        source_row_count=source_count,
        policy_id="synthetic_chronological_three_way",
        policy_sha256=digest("split-policy"),
        train_indices=np.arange(train_count),
        validation_indices=np.arange(train_count, train_count + validation_count),
        future_holdout_indices=np.arange(train_count + validation_count, source_count),
    )
    graph_identity = digest("training-graph")
    node_order_identity = digest("node-order")
    bandwidth_identity = digest("actionable-bandwidth")
    identities = ranking.TrainingBasisIdentities(
        scale_id="synthetic_scale",
        basis_content_sha256=ranking.basis_content_sha256(basis),
        training_partition_sha256=service.index_sha256(
            split.train_indices, domain="training_indices_v2"
        ),
        node_order_sha256=node_order_identity,
        graph_sha256=graph_identity,
        actionable_bandwidth_sha256=bandwidth_identity,
    )
    guided = ranking.build_stage1_guided_complete_ranking(
        basis,
        identities=identities,
        reserved_nodes=(18, 19),
    )
    train = rng.normal(size=(train_count, n_nodes)).astype(np.float32)
    validation = rng.normal(size=(validation_count, n_nodes)).astype(np.float32)
    train_mask = np.ones(train.shape, dtype=np.bool_)
    validation_mask = np.ones(validation.shape, dtype=np.bool_)
    train_mask[0, 0] = False
    validation_mask[0, 1] = False
    train[0, 0] = np.nan
    validation[0, 1] = np.nan
    train_time_features = rng.normal(size=(train_count, 4)).astype(np.float32)
    validation_time_features = rng.normal(size=(validation_count, 4)).astype(np.float32)
    spectral = rng.normal(size=(n_nodes, 5)).astype(np.float32)
    graph_support = np.eye(n_nodes, dtype=np.float32)
    source_identity = digest("visible-source")
    validation_data = service.ValidationOnlyData(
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
        model_seeds=(3, 7),
        sentinel=service.SentinelInterface((18, 19)),
        train_graph_identity_sha256=graph_identity,
        train_spectral_feature_identity_sha256=digest("spectral-features"),
        validation_data=validation_data,
    )
    hp = {decoder_id: hyperparameters() for decoder_id in transformer.DECODER_IDS}
    code = transformer.CodeEnvironmentIdentity(
        contract_source_sha256=hashlib.sha256(Path(transformer.__file__).read_bytes()).hexdigest(),
        worker_source_sha256=digest("formal-worker-implementation"),
        model_source_sha256=digest("formal-model-implementation"),
        dependency_lock_sha256=digest("dependency-lock"),
        python_runtime_sha256=digest("python-runtime"),
        environment_manifest_sha256=digest("environment-manifest"),
    )
    plan_inputs = {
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
        "train_time_features": train_time_features,
        "validation_time_features": validation_time_features,
        "spectral_node_features": spectral,
        "graph_support": graph_support,
        "expected_train_time_features_sha256": service.array_sha256(
            train_time_features, domain="stage2_training_time_features_v1"
        ),
        "expected_validation_time_features_sha256": service.array_sha256(
            validation_time_features, domain="stage2_validation_time_features_v1"
        ),
        "expected_spectral_node_features_sha256": service.array_sha256(
            spectral, domain="stage2_training_spectral_node_features_v1"
        ),
        "expected_graph_support_sha256": service.array_sha256(
            graph_support, domain="stage2_training_graph_support_v1"
        ),
        "expected_hyperparameters": hp,
        "expected_code_environment": code,
    }
    plan = transformer.build_validation_plan(
        hyperparameters=hp,
        code_environment=code,
        **{
            key: value
            for key, value in plan_inputs.items()
            if key not in {"expected_hyperparameters", "expected_code_environment"}
        },
    )
    train_ticks = (np.arange(train_count, dtype="<i8") * 300).astype("<i8")
    validation_ticks = (
        np.arange(train_count, train_count + validation_count, dtype="<i8") * 300
    ).astype("<i8")
    service_manifest_bytes = service.canonical_json_bytes(manifest)
    decoder_coordinate_source_bytes = Path(coordinate.__file__).read_bytes()
    decoder_coordinate_inputs = {
        "service_manifest_bytes": service_manifest_bytes,
        "expected_service_manifest_file_sha256": hashlib.sha256(service_manifest_bytes).hexdigest(),
        "expected_service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
        "expected_service_plan_identity_sha256": manifest["plan_identity_sha256"],
        "stage1_guided_basis": basis,
        "expected_node_order_sha256": node_order_identity,
        "expected_actionable_bandwidth_sha256": bandwidth_identity,
        "fixed_v3_source_bytes": decoder_coordinate_source_bytes,
        "expected_v3_source_sha256": hashlib.sha256(decoder_coordinate_source_bytes).hexdigest(),
        "decoder_run_specifications": [
            {
                "decoder_id": decoder_id,
                "decoder_stochasticity": coordinate.STOCHASTIC_DECODER,
                "model_run_coordinates": [3, 7],
            }
            for decoder_id in service.DECODER_CONTRACTS
        ]
        + [
            {
                "decoder_id": "train_only_sample_lmmse",
                "decoder_stochasticity": coordinate.DETERMINISTIC_DECODER,
                "model_run_coordinates": [0],
            }
        ],
        "additional_decoder_contracts": coordinate.registered_additional_decoder_contracts(),
    }
    decoder_coordinate_contract = (
        coordinate._build_decoder_run_coordinate_contract_from_source_assertion(
            service_manifest_bytes,
            expected_service_manifest_file_sha256=decoder_coordinate_inputs[
                "expected_service_manifest_file_sha256"
            ],
            expected_service_manifest_identity_sha256=decoder_coordinate_inputs[
                "expected_service_manifest_identity_sha256"
            ],
            expected_service_plan_identity_sha256=decoder_coordinate_inputs[
                "expected_service_plan_identity_sha256"
            ],
            stage1_guided_basis=decoder_coordinate_inputs["stage1_guided_basis"],
            expected_node_order_sha256=decoder_coordinate_inputs["expected_node_order_sha256"],
            expected_actionable_bandwidth_sha256=decoder_coordinate_inputs[
                "expected_actionable_bandwidth_sha256"
            ],
            asserted_v3_source_sha256=decoder_coordinate_inputs["expected_v3_source_sha256"],
            source_assertion_origin="external_fixed_source_consumer",
            decoder_run_specifications=decoder_coordinate_inputs["decoder_run_specifications"],
            additional_decoder_contracts=decoder_coordinate_inputs["additional_decoder_contracts"],
        )
    )
    decoder_coordinate_contract_bytes = coordinate._canonical_json_bytes(
        decoder_coordinate_contract
    )
    return {
        "plan": plan,
        "plan_bytes": transformer.canonical_json_bytes(plan),
        "plan_inputs": plan_inputs,
        "train_ticks": train_ticks,
        "validation_ticks": validation_ticks,
        "train": train,
        "train_mask": train_mask,
        "validation": validation,
        "validation_mask": validation_mask,
        "selected_input_slicer_source_bytes": b"# independently frozen slicer source\n",
        "selected_input_slicer_verifier_source_bytes": (
            b"# independently frozen slicer verifier source\n"
        ),
        "decoder_coordinate_inputs": decoder_coordinate_inputs,
        "decoder_coordinate_contract": decoder_coordinate_contract,
        "decoder_coordinate_contract_bytes": decoder_coordinate_contract_bytes,
        "decoder_coordinate_source_bytes": decoder_coordinate_source_bytes,
    }


def temporal(
    train_ticks: np.ndarray,
    validation_ticks: np.ndarray,
    *,
    target_semantics: str = worker.CORE_TARGET_SEMANTICS,
    boundary: str = "require_full_contiguous_context",
) -> worker.TemporalMaterialization:
    validation_axis = bundle.make_validation_time_axis_structure(
        validation_ticks.tolist(), nominal_step=300
    )
    if target_semantics == worker.CORE_TARGET_SEMANTICS:
        track = worker.CORE_ESTIMAND_TRACK
        target_policy = worker.CONCURRENT_TARGET_POLICY
        cutoff = worker.CONCURRENT_HISTORY_CUTOFF
        horizon = worker.CONCURRENT_HORIZON_OPERATOR
    else:
        track = worker.SECONDARY_ESTIMAND_TRACK
        target_policy = worker.FORECAST_TARGET_POLICY
        cutoff = worker.FORECAST_HISTORY_CUTOFF
        horizon = worker.FORECAST_HORIZON_OPERATOR
    return worker.TemporalMaterialization(
        estimand_track=track,
        target_semantics=target_semantics,
        nominal_step=300,
        expected_train_time_ticks_sha256=service.array_sha256(
            train_ticks, domain="stage2_transformer_training_time_ticks_v1"
        ),
        expected_validation_time_axis_sha256=validation_axis["identity_sha256"],
        time_feature_manifest_sha256=digest("explicit-calendar-time-feature-semantics"),
        split_semantics=worker.SPLIT_SEMANTICS,
        gap_policy=worker.GAP_POLICY,
        boundary_context_policy=boundary,
        target_measurement_policy=target_policy,
        history_cutoff=cutoff,
        horizon_operator=horizon,
        overlap_reduction="minimum_lead_then_earliest_anchor",
    )


def materialization(
    case: dict[str, object],
    *,
    temporal_value: worker.TemporalMaterialization | None = None,
) -> worker.WorkerMaterialization:
    slicer_source_sha256 = hashlib.sha256(case["selected_input_slicer_source_bytes"]).hexdigest()
    slicer_verifier_source_sha256 = hashlib.sha256(
        case["selected_input_slicer_verifier_source_bytes"]
    ).hexdigest()
    slicer_contract_identity_sha256 = digest("independently-frozen-slicer-contract")
    selected_input_receipts = worker.derive_selected_input_receipt_set(
        plan=case["plan"],
        train_observations=case["train"],
        train_real_observation_mask=case["train_mask"],
        validation_observations=case["validation"],
        validation_real_observation_mask=case["validation_mask"],
        slicer_source_sha256=slicer_source_sha256,
        slicer_verifier_source_sha256=slicer_verifier_source_sha256,
        slicer_contract_identity_sha256=slicer_contract_identity_sha256,
    )
    selected_input_receipt_manifest_bytes = worker.canonical_json_bytes(selected_input_receipts)
    case["selected_input_receipts"] = selected_input_receipts
    case["selected_input_receipt_manifest_bytes"] = selected_input_receipt_manifest_bytes
    decoder_coordinate_contract = case["decoder_coordinate_contract"]
    decoder_coordinate_inputs = case["decoder_coordinate_inputs"]
    return worker.WorkerMaterialization(
        training_regime=worker.PRIMARY_TRAINING_REGIME,
        temporal=temporal_value or temporal(case["train_ticks"], case["validation_ticks"]),
        artificial_mask=worker.ArtificialMaskMaterialization(
            candidate_scope="retained_real_observed_target_entries_per_batch",
            count_rounding="floor",
            sampling_algorithm=(
                "sha256_domain_run_seed_epoch_batch_then_numpy_pcg64_without_replacement_sorted"
            ),
            seed_integer_encoding="unsigned_64_bit_little_endian",
            deployment_mask="fixed_complete_ranking_prefix_node_block",
            loss_scope=(
                "real_observed_unretained_targets_union_artificially_hidden_retained_targets"
            ),
            validation_artificial_masking=False,
            natural_missing_policy="mask_false_zero_normalized_input_excluded_from_loss",
        ),
        normalization=worker.NormalizationMaterialization(
            bound_observation_units="original_measurement_units",
            estimator="per_node_training_real_observations_only",
            standard_deviation_ddof=0,
            standard_deviation_floor=1e-6,
            normalized_missing_fill=0.0,
            inverse_transform="prediction_times_training_scale_plus_training_mean",
        ),
        adamw=worker.AdamWMaterialization(
            beta1=0.9,
            beta2=0.999,
            epsilon=1e-8,
            amsgrad=False,
            maximize=False,
            foreach=False,
            capturable=False,
            fused=False,
        ),
        determinism=worker.DeterminismMaterialization(
            device_type="cuda",
            device_ordinal=0,
            dtype="float32",
            deterministic_algorithms=True,
            deterministic_debug_mode="error",
            cudnn_benchmark=False,
            cudnn_deterministic=True,
            matmul_allow_tf32=False,
            cudnn_allow_tf32=False,
            cublas_workspace_config=":4096:8",
            dataloader_num_workers=0,
            dataloader_persistent_workers=False,
            batch_order="epoch_specific_seeded_permutation_then_contiguous_batches",
            batch_permutation_seed_derivation=(
                "sha256_domain_run_identity_model_seed_epoch_then_numpy_pcg64_permutation"
            ),
            batch_seed_integer_encoding="unsigned_64_bit_little_endian",
            model_initialization_seed="frozen_run_model_seed",
            seeded_libraries="python_random_numpy_torch_cpu_torch_cuda_all",
            initialize_seed_before_model_construction=True,
            fail_on_nonfinite="inputs_loss_gradients_parameters_metrics_predictions",
        ),
        checkpoint=worker.CheckpointMaterialization(
            metric_space="original_units_unretained_real_observations",
            minimum_improvement=0.0,
            improvement_operator=("candidate_metric_less_than_best_minus_minimum_improvement"),
            epoch_numbering="one_based_completed_epochs",
            tie_break="earliest_epoch",
            validation_schedule="after_completed_epoch_multiple",
            patience_unit="completed_validation_evaluations_since_strict_improvement",
            stop_rule="stop_when_patience_count_reaches_patience",
            restore_rule="restore_unique_best_checkpoint_before_full_validation_prediction",
            validation_role=(
                "checkpoint_selection_and_early_stopping_only_no_service_or_ranking_adjustment"
            ),
        ),
        architecture=worker.ArchitectureMaterialization(
            architecture_id="explicit_synthetic_graph_temporal_transformer",
            architecture_manifest_sha256=digest("architecture-manifest"),
            worker_source_sha256=digest("formal-worker-implementation"),
            model_source_sha256=digest("formal-model-implementation"),
            input_layout="batch_time_node_feature",
            output_layout="batch_target_time_node_scalar",
            temporal_attention="strict_causal_attention_no_later_tick_access",
            value_output="decoder_prediction_no_retained_truth_substitution",
            parameter_initialization=(
                "model_source_defined_reset_after_global_and_run_seed_before_construction"
            ),
            graph_operator_manifest_sha256=digest("graph-operator-manifest"),
        ),
        selected_input_provenance=worker.SelectedInputProvenanceMaterialization(
            slicer_receipt_schema="stage2_selected_input_slicer_receipt_v1",
            slicer_receipt_set_schema="stage2_selected_input_slicer_receipt_set_v2",
            slicer_contract_identity_sha256=slicer_contract_identity_sha256,
            slicer_source_sha256=slicer_source_sha256,
            slicer_verifier_source_sha256=slicer_verifier_source_sha256,
            expected_receipt_manifest_file_sha256=hashlib.sha256(
                selected_input_receipt_manifest_bytes
            ).hexdigest(),
            expected_receipt_set_identity_sha256=selected_input_receipts[
                "receipt_set_identity_sha256"
            ],
            receipt_manifest_encoding="canonical_json_utf8_lf",
            column_order_rule="exact_complete_ranking_prefix_order",
            value_binding_rule=(
                "selected_values_and_real_masks_sliced_from_frozen_full_source_by_exact_columns"
            ),
            release_verification_rule=(
                "release_abi_rechecks_exact_arrays_but_does_not_attest_runtime_consumption"
            ),
            slicer_verifier_execution_status=(
                "identity_only_not_executed_by_nonexecuting_specification"
            ),
        ),
        decoder_coordinate=worker.DecoderCoordinateMaterialization(
            contract_schema="stage2_decoder_run_coordinate_contract_v3",
            source_sha256=hashlib.sha256(case["decoder_coordinate_source_bytes"]).hexdigest(),
            contract_file_sha256=hashlib.sha256(
                case["decoder_coordinate_contract_bytes"]
            ).hexdigest(),
            contract_identity_sha256=decoder_coordinate_contract["contract_identity_sha256"],
            plan_identity_sha256=decoder_coordinate_contract["plan_identity_sha256"],
            service_manifest_file_sha256=decoder_coordinate_inputs[
                "expected_service_manifest_file_sha256"
            ],
            service_manifest_identity_sha256=decoder_coordinate_inputs[
                "expected_service_manifest_identity_sha256"
            ],
            service_plan_identity_sha256=decoder_coordinate_inputs[
                "expected_service_plan_identity_sha256"
            ],
            required_additional_decoder_id="train_only_sample_lmmse",
            required_additional_decoder_stochasticity="deterministic_single_run",
            required_additional_model_run_coordinate=0,
        ),
    )


def build(case: dict[str, object] | None = None, **changes: object) -> dict:
    value = formal_case() if case is None else case
    materialized = materialization(value)
    kwargs = {
        "frozen_validation_plan_bytes": value["plan_bytes"],
        "expected_validation_contract_identity_sha256": value["plan"]["contract_identity_sha256"],
        "independently_expected_selected_input_receipt_set_identity_sha256": (
            materialized.selected_input_provenance.expected_receipt_set_identity_sha256
        ),
        "frozen_selected_input_receipt_manifest_bytes": value[
            "selected_input_receipt_manifest_bytes"
        ],
        "independently_expected_selected_input_receipt_manifest_file_sha256": (
            materialized.selected_input_provenance.expected_receipt_manifest_file_sha256
        ),
        "frozen_selected_input_slicer_source_bytes": value["selected_input_slicer_source_bytes"],
        "independently_expected_selected_input_slicer_source_sha256": (
            materialized.selected_input_provenance.slicer_source_sha256
        ),
        "frozen_selected_input_slicer_verifier_source_bytes": value[
            "selected_input_slicer_verifier_source_bytes"
        ],
        "independently_expected_selected_input_slicer_verifier_source_sha256": (
            materialized.selected_input_provenance.slicer_verifier_source_sha256
        ),
        "independently_expected_selected_input_slicer_contract_identity_sha256": (
            materialized.selected_input_provenance.slicer_contract_identity_sha256
        ),
        "frozen_decoder_coordinate_source_bytes": value["decoder_coordinate_source_bytes"],
        "frozen_decoder_coordinate_contract_bytes": value["decoder_coordinate_contract_bytes"],
        "independently_expected_decoder_coordinate_source_sha256": (
            materialized.decoder_coordinate.source_sha256
        ),
        "independently_expected_decoder_coordinate_contract_file_sha256": (
            materialized.decoder_coordinate.contract_file_sha256
        ),
        "independently_expected_decoder_coordinate_contract_identity_sha256": (
            materialized.decoder_coordinate.contract_identity_sha256
        ),
        "independently_expected_decoder_coordinate_plan_identity_sha256": (
            materialized.decoder_coordinate.plan_identity_sha256
        ),
        "decoder_coordinate_verification_inputs": value["decoder_coordinate_inputs"],
        "validation_plan_verification_inputs": value["plan_inputs"],
        "materialization": materialized,
        "train_time_ticks": value["train_ticks"],
        "validation_time_ticks": value["validation_ticks"],
    }
    kwargs.update(changes)
    return worker.build_worker_specification(**kwargs)


def verification_inputs(
    case: dict[str, object], materialized: worker.WorkerMaterialization | None = None
) -> dict[str, object]:
    chosen = materialization(case) if materialized is None else materialized
    return {
        "validation_plan_verification_inputs": case["plan_inputs"],
        "independently_expected_selected_input_receipt_set_identity_sha256": (
            chosen.selected_input_provenance.expected_receipt_set_identity_sha256
        ),
        "frozen_selected_input_receipt_manifest_bytes": case[
            "selected_input_receipt_manifest_bytes"
        ],
        "independently_expected_selected_input_receipt_manifest_file_sha256": (
            chosen.selected_input_provenance.expected_receipt_manifest_file_sha256
        ),
        "frozen_selected_input_slicer_source_bytes": case["selected_input_slicer_source_bytes"],
        "independently_expected_selected_input_slicer_source_sha256": (
            chosen.selected_input_provenance.slicer_source_sha256
        ),
        "frozen_selected_input_slicer_verifier_source_bytes": case[
            "selected_input_slicer_verifier_source_bytes"
        ],
        "independently_expected_selected_input_slicer_verifier_source_sha256": (
            chosen.selected_input_provenance.slicer_verifier_source_sha256
        ),
        "independently_expected_selected_input_slicer_contract_identity_sha256": (
            chosen.selected_input_provenance.slicer_contract_identity_sha256
        ),
        "selected_input_verification_arrays": {
            "train_observations": case["train"],
            "train_real_observation_mask": case["train_mask"],
            "validation_observations": case["validation"],
            "validation_real_observation_mask": case["validation_mask"],
        },
        "frozen_decoder_coordinate_source_bytes": case["decoder_coordinate_source_bytes"],
        "frozen_decoder_coordinate_contract_bytes": case["decoder_coordinate_contract_bytes"],
        "independently_expected_decoder_coordinate_source_sha256": (
            chosen.decoder_coordinate.source_sha256
        ),
        "independently_expected_decoder_coordinate_contract_file_sha256": (
            chosen.decoder_coordinate.contract_file_sha256
        ),
        "independently_expected_decoder_coordinate_contract_identity_sha256": (
            chosen.decoder_coordinate.contract_identity_sha256
        ),
        "independently_expected_decoder_coordinate_plan_identity_sha256": (
            chosen.decoder_coordinate.plan_identity_sha256
        ),
        "decoder_coordinate_verification_inputs": case["decoder_coordinate_inputs"],
        "train_time_ticks": case["train_ticks"],
        "validation_time_ticks": case["validation_ticks"],
    }


def certified_selected_inputs(case: dict[str, object], run: dict) -> dict[str, np.ndarray]:
    selected = np.asarray(
        case["plan"]["stage1_guidance"]["complete_ranking"][: run["k"]], dtype="<i8"
    )
    return {
        "selected_train_observations": np.ascontiguousarray(case["train"][:, selected]),
        "selected_train_real_observation_mask": np.ascontiguousarray(
            case["train_mask"][:, selected]
        ),
        "selected_validation_observations": np.ascontiguousarray(case["validation"][:, selected]),
        "selected_validation_real_observation_mask": np.ascontiguousarray(
            case["validation_mask"][:, selected]
        ),
    }


def valid_epoch_records() -> list[dict[str, object]]:
    return [
        {
            "epoch": epoch,
            "training_loss": float(2.0 / epoch),
        }
        for epoch in range(1, 5)
    ]


def checkpoint_evidence(
    case: dict[str, object], *, first_checkpoint: bytes = b"checkpoint-epoch-1"
) -> tuple[dict[int, np.ndarray], dict[int, dict[str, object]]]:
    truth = np.nan_to_num(case["validation"], nan=0.0).astype(np.float32)
    predictions = {
        epoch: np.ascontiguousarray(truth + np.float32(offset))
        for epoch, offset in enumerate((1.0, 1.1, 1.2, 1.3), start=1)
    }
    contents = {
        epoch: (first_checkpoint if epoch == 1 else f"checkpoint-epoch-{epoch}".encode())
        for epoch in range(1, 5)
    }
    file_records = {
        epoch: {
            "byte_count": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        for epoch, content in contents.items()
    }
    return predictions, file_records


def execution_provenance(
    specification: dict,
    case: dict[str, object],
    run: dict,
    prediction: np.ndarray,
    *,
    checkpoint_predictions: dict[int, np.ndarray] | None = None,
    checkpoint_file_records: dict[int, dict[str, object]] | None = None,
) -> dict:
    selected_receipt = next(
        item
        for item in specification["selected_input_provenance"]["receipts"]
        if item["k"] == run["k"]
    )
    if checkpoint_predictions is None or checkpoint_file_records is None:
        checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(case)
    return worker.derive_execution_provenance_receipts(
        specification=specification,
        plan=case["plan"],
        run=run,
        selected_input_receipt=selected_receipt,
        train_observations_original=case["train"],
        train_real_observation_mask=case["train_mask"],
        validation_observations_original=case["validation"],
        validation_real_observation_mask=case["validation_mask"],
        prediction_original=prediction,
        training_epoch_records=valid_epoch_records(),
        checkpoint_validation_predictions_by_epoch=checkpoint_predictions,
        checkpoint_file_records_by_epoch=checkpoint_file_records,
    )


def release_verification_kwargs(
    specification: dict,
    case: dict[str, object],
    run: dict,
    prediction: np.ndarray,
    *,
    provenance: dict | None = None,
    checkpoint_predictions: dict[int, np.ndarray] | None = None,
    checkpoint_file_records: dict[int, dict[str, object]] | None = None,
) -> dict[str, object]:
    if checkpoint_predictions is None or checkpoint_file_records is None:
        checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(case)
    if provenance is None:
        provenance = execution_provenance(
            specification,
            case,
            run,
            prediction,
            checkpoint_predictions=checkpoint_predictions,
            checkpoint_file_records=checkpoint_file_records,
        )
    manifest_bytes = worker.canonical_json_bytes(provenance)
    return {
        "specification": specification,
        "expected_specification_identity_sha256": specification["specification_identity_sha256"],
        "frozen_validation_plan_bytes": case["plan_bytes"],
        "worker_verification_inputs": verification_inputs(case),
        "run_identity_sha256": run["run_identity_sha256"],
        "train_observations_original": case["train"],
        "train_real_observation_mask": case["train_mask"],
        "validation_observations_original": case["validation"],
        "validation_real_observation_mask": case["validation_mask"],
        "certified_selected_inputs": certified_selected_inputs(case, run),
        "prediction_original": prediction,
        "checkpoint_validation_predictions_by_epoch": checkpoint_predictions,
        "checkpoint_file_records_by_epoch": checkpoint_file_records,
        "frozen_execution_receipt_manifest_bytes": manifest_bytes,
        "independently_expected_execution_receipt_manifest_file_sha256": (
            hashlib.sha256(manifest_bytes).hexdigest()
        ),
        "independently_expected_execution_receipt_set_identity_sha256": provenance[
            "receipt_set_identity_sha256"
        ],
        "independently_expected_execution_plan_identity_sha256": case["plan"][
            "plan_identity_sha256"
        ],
        "frozen_execution_verifier_source_bytes": worker.EXECUTION_VERIFIER_SOURCE_BYTES,
        "independently_expected_execution_verifier_source_sha256": (
            worker.EXECUTION_VERIFIER_SOURCE_SHA256
        ),
        "independently_expected_execution_verifier_implementation_identity_sha256": (
            worker.EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256
        ),
    }


def test_builds_core_later_block_concurrent_reconstruction_specification() -> None:
    case = formal_case()
    specification = build(case)
    coordinate_source_record = case["decoder_coordinate_contract"]["formal_source_execution"]
    assert coordinate_source_record["assertion_origin"] == "external_fixed_source_consumer"
    assert coordinate_source_record["authenticated"] is False
    assert coordinate_source_record["submission_eligible"] is False
    assert specification["scientific_launch"] is False
    assert specification["network_access"] is False
    assert specification["artifact_contract"]["artifact_publication_status"].startswith(
        "disabled_until"
    )
    assert (
        specification["artifact_contract"]["execution_receipt_verifier_source_sha256"]
        == worker.EXECUTION_VERIFIER_SOURCE_SHA256
    )
    selected_materialization = specification["architecture_and_training"][
        "selected_input_provenance"
    ]
    assert selected_materialization["slicer_verifier_execution_status"].startswith("identity_only")
    assert (
        "does_not_attest_runtime_consumption"
        in selected_materialization["release_verification_rule"]
    )
    assert specification["architecture_and_training"]["temporal"] == {
        **specification["architecture_and_training"]["temporal"],
        "estimand_track": worker.CORE_ESTIMAND_TRACK,
        "target_semantics": worker.CORE_TARGET_SEMANTICS,
        "target_measurement_policy": worker.CONCURRENT_TARGET_POLICY,
        "history_cutoff": worker.CONCURRENT_HISTORY_CUTOFF,
    }
    factorial = specification["factorial_binding"]
    assert factorial["decoder_ids"] == list(transformer.DECODER_IDS)
    assert factorial["one_model_per_decoder_seed_budget"] is True
    assert factorial["shared_physical_prefix_across_arms"] is True
    assert factorial["warm_start_or_parameter_sharing_across_budgets"] is False
    assert factorial["decoder_semantics"] == worker.DECODER_SEMANTICS
    assert factorial["decoder_dependencies"] == case["plan"]["decoder_dependencies"]
    assert len(factorial["run_bindings"]) == len(case["plan"]["runs"])
    assert specification["artifact_contract"]["complete_original_unit_shape"] == [10, 20]
    assert specification["artifact_contract"]["prediction_semantics"] == (
        "decoder_prediction_before_observed_retained_truth_substitution"
    )
    assert specification["secondary_boundary"] == {
        "authorized_by_this_specification": False,
        "curve_mixing_with_primary_forbidden": True,
        "minimum_budget_must_be_selected_separately": True,
        "required_regime": worker.SECONDARY_TRAINING_REGIME,
        "required_target_semantics": worker.SECONDARY_TARGET_SEMANTICS,
        "requires_distinct_plan_and_specification_identity": True,
        "status": "separate_secondary_contract_required",
    }
    assert specification["data_binding"]["visibility_contract"] == (worker.DATA_VISIBILITY_CONTRACT)
    assert specification["model_io_contract"] == worker.MODEL_IO_CONTRACT
    assert (
        specification["decoder_coordinate_binding"]["required_additional_decoder_id"]
        == "train_only_sample_lmmse"
    )
    assert (
        specification["decoder_coordinate_binding"]["required_additional_model_run_coordinate"] == 0
    )
    assert len(specification["decoder_coordinate_binding"]["transformer_run_mappings"]) == len(
        case["plan"]["runs"]
    )
    schedule = specification["temporal_schedules"]["true_none"]["validation"]
    assert schedule["input_rule"] == worker.CONCURRENT_TARGET_INPUT_RULE
    assert schedule["latest_input_offset_from_each_target"] == 0
    worker.verify_worker_specification(
        specification,
        expected_specification_identity_sha256=specification["specification_identity_sha256"],
        frozen_validation_plan_bytes=case["plan_bytes"],
        **verification_inputs(case),
    )


def test_no_materialization_and_v2_forecast_fail_closed_for_core() -> None:
    case = formal_case()
    with pytest.raises(worker.WorkerSpecificationError, match="explicitly materialized"):
        build(case, materialization=None)
    forecast = temporal(
        case["train_ticks"],
        case["validation_ticks"],
        target_semantics=worker.SECONDARY_TARGET_SEMANTICS,
    )
    with pytest.raises(worker.WorkerSpecificationError, match="distinct v2 specification"):
        build(case, materialization=materialization(case, temporal_value=forecast))
    with pytest.raises(worker.WorkerSpecificationError, match="target alignment contradicts"):
        replace(forecast, target_measurement_policy=worker.CONCURRENT_TARGET_POLICY)
    with pytest.raises(worker.WorkerSpecificationError, match="estimand track contradicts"):
        replace(forecast, estimand_track=worker.CORE_ESTIMAND_TRACK)
    forecast_schedule = worker._window_schedule(
        case["validation_ticks"],
        target_begin=0,
        target_end=len(case["validation_ticks"]),
        history_steps=4,
        prediction_horizon=3,
        stride=3,
        temporal=replace(forecast, boundary_context_policy="left_pad_zero_normalized_mask_false"),
        require_full_coverage=True,
    )
    assert forecast_schedule["input_rule"] == worker.FORECAST_TARGET_INPUT_RULE
    assert forecast_schedule["latest_input_offset_from_each_target"] == -1


def test_gap_is_never_crossed_and_boundary_policy_is_explicit() -> None:
    case = formal_case()
    gapped = case["validation_ticks"].copy()
    gapped[4:] += 300
    full_context = temporal(case["train_ticks"], gapped)
    with pytest.raises(
        worker.WorkerSpecificationError, match="does not cover every validation row"
    ):
        build(
            case,
            validation_time_ticks=gapped,
            materialization=materialization(case, temporal_value=full_context),
        )
    padded = replace(full_context, boundary_context_policy="left_pad_zero_normalized_mask_false")
    specification = build(
        case,
        validation_time_ticks=gapped,
        materialization=materialization(case, temporal_value=padded),
    )
    assert specification["data_binding"]["validation_time_axis"]["contiguous_segment_ids"] == [
        0,
        0,
        0,
        0,
        1,
        1,
        1,
        1,
        1,
        1,
    ]


def test_time_axis_identity_and_schedule_tampering_are_rejected() -> None:
    case = formal_case()
    specification = build(case)
    wrong_ticks = case["validation_ticks"].copy()
    wrong_ticks[-1] += 300
    with pytest.raises(worker.WorkerSpecificationError, match="validation time axis differs"):
        worker.verify_worker_specification(
            specification,
            expected_specification_identity_sha256=specification["specification_identity_sha256"],
            frozen_validation_plan_bytes=case["plan_bytes"],
            **{**verification_inputs(case), "validation_time_ticks": wrong_ticks},
        )
    attacked = deepcopy(specification)
    attacked["temporal_schedules"]["true_none"]["validation"]["record_count"] += 1
    with pytest.raises(worker.WorkerSpecificationError, match="identity mismatch"):
        worker.verify_worker_specification(
            attacked,
            expected_specification_identity_sha256=specification["specification_identity_sha256"],
            frozen_validation_plan_bytes=case["plan_bytes"],
            **verification_inputs(case),
        )


def test_int64_tick_order_and_gap_checks_do_not_overflow() -> None:
    increasing = np.asarray(
        [np.iinfo(np.int64).max - 2, np.iinfo(np.int64).max - 1, np.iinfo(np.int64).max],
        dtype="<i8",
    )
    checked = worker._ticks(
        increasing,
        expected_count=3,
        expected_sha256=service.array_sha256(increasing, domain="overflow-safe-ticks"),
        domain="overflow-safe-ticks",
        label="overflow-safe",
    )
    assert worker._segments(checked, 1) == [(0, 3)]

    wrapped = np.asarray([np.iinfo(np.int64).max, np.iinfo(np.int64).min], dtype="<i8")
    with pytest.raises(worker.WorkerSpecificationError, match="strictly increasing"):
        worker._ticks(
            wrapped,
            expected_count=2,
            expected_sha256=service.array_sha256(wrapped, domain="overflow-attack"),
            domain="overflow-attack",
            label="overflow-attack",
        )


def test_three_arms_share_prefix_but_have_distinct_deployment_models() -> None:
    case = formal_case()
    binding = worker._factorial_binding(case["plan"])
    assert binding["model_count"] == len(case["plan"]["runs"])
    attacked = deepcopy(case["plan"])
    attacked["runs"][0]["prefix_sha256"] = digest("other-prefix")
    with pytest.raises(worker.WorkerSpecificationError, match="same physical prefix"):
        worker._factorial_binding(attacked)
    attacked = deepcopy(case["plan"])
    attacked["runs"][1]["checkpoint_filename"] = attacked["runs"][0]["checkpoint_filename"]
    with pytest.raises(worker.WorkerSpecificationError, match="unique run/checkpoint"):
        worker._factorial_binding(attacked)


def test_artificial_mask_reference_is_exact_reproducible_and_training_only() -> None:
    case = formal_case()
    specification = build(case)
    run = case["plan"]["runs"][0]
    target_rows = np.arange(5, dtype="<i8")
    kwargs = {
        "specification": specification,
        "expected_specification_identity_sha256": specification["specification_identity_sha256"],
        "frozen_validation_plan_bytes": case["plan_bytes"],
        "worker_verification_inputs": verification_inputs(case),
        "run_identity_sha256": run["run_identity_sha256"],
        "training_real_observation_mask": case["train_mask"],
        "batch_target_row_indices": target_rows,
        "epoch_index": 2,
        "batch_index": 3,
    }
    first = worker.derive_artificial_mask_flat_indices(**kwargs)
    second = worker.derive_artificial_mask_flat_indices(**kwargs)
    assert np.array_equal(first, second)
    retained = np.asarray(
        case["plan"]["stage1_guidance"]["complete_ranking"][: run["k"]], dtype="<i8"
    )
    candidates = np.zeros((len(target_rows), case["plan"]["n_nodes"]), dtype=np.bool_)
    candidates[:, retained] = case["train_mask"][target_rows][:, retained]
    fraction = case["plan"]["hyperparameters"][run["decoder_id"]]["artificial_mask_fraction"]
    assert len(first) == np.floor(fraction * candidates.sum())
    assert np.all(np.diff(first) > 0)
    assert np.all(candidates.reshape(-1)[first])
    changed = worker.derive_artificial_mask_flat_indices(**{**kwargs, "epoch_index": 3})
    assert not np.array_equal(first, changed)
    attacked_mask = case["train_mask"].copy()
    attacked_mask[1, retained[0]] = ~attacked_mask[1, retained[0]]
    with pytest.raises(worker.WorkerSpecificationError, match="frozen validation plan"):
        worker.derive_artificial_mask_flat_indices(
            **{**kwargs, "training_real_observation_mask": attacked_mask}
        )
    with pytest.raises(TypeError):
        worker.derive_artificial_mask_flat_indices(  # type: ignore[call-arg]
            **kwargs, candidate_mask=np.ones((5, 8), dtype=np.bool_), fraction=0.99
        )


def test_batch_permutation_seed_is_exact_and_run_scoped() -> None:
    case = formal_case()
    deterministic = materialization(case).determinism
    kwargs = {
        "sample_count": 17,
        "run_identity_sha256": digest("run-a"),
        "model_seed": 7,
        "epoch_index": 2,
        "materialization": deterministic,
    }
    first = worker.derive_training_batch_permutation(**kwargs)
    second = worker.derive_training_batch_permutation(**kwargs)
    assert np.array_equal(first, second)
    assert sorted(first.tolist()) == list(range(17))
    assert not first.flags.writeable
    changed_run = worker.derive_training_batch_permutation(
        **{**kwargs, "run_identity_sha256": digest("run-b")}
    )
    changed_epoch = worker.derive_training_batch_permutation(**{**kwargs, "epoch_index": 3})
    assert not np.array_equal(first, changed_run)
    assert not np.array_equal(first, changed_epoch)


def test_selected_inputs_require_independent_pin_and_exact_prefix_order() -> None:
    case = formal_case()
    specification = build(case)
    with pytest.raises(worker.WorkerSpecificationError, match="independent expected"):
        worker.verify_worker_specification(
            specification,
            expected_specification_identity_sha256=specification["specification_identity_sha256"],
            frozen_validation_plan_bytes=case["plan_bytes"],
            **{
                **verification_inputs(case),
                "independently_expected_selected_input_receipt_set_identity_sha256": digest(
                    "wrong-external-slice-pin"
                ),
            },
        )

    wrong_arrays = verification_inputs(case)
    wrong_training = case["train"].copy()
    wrong_training[1, 1] += 0.5
    wrong_arrays["selected_input_verification_arrays"] = {
        **wrong_arrays["selected_input_verification_arrays"],
        "train_observations": wrong_training,
    }
    with pytest.raises(worker.WorkerSpecificationError, match="frozen validation plan"):
        worker.verify_worker_specification(
            specification,
            expected_specification_identity_sha256=specification["specification_identity_sha256"],
            frozen_validation_plan_bytes=case["plan_bytes"],
            **wrong_arrays,
        )
    with pytest.raises(worker.WorkerSpecificationError, match="independently fixed"):
        build(
            case,
            independently_expected_selected_input_receipt_set_identity_sha256=digest(
                "wrong-build-slice-pin"
            ),
        )


def test_decoder_coordinate_v3_is_rebuilt_and_rewrapped_registry_is_rejected() -> None:
    case = formal_case()
    materialized = materialization(case)
    attacked = deepcopy(case["decoder_coordinate_contract"])
    attacked["decoder_contracts"][-1]["decoder_id"] = "rewrapped_deterministic_decoder"
    attacked.pop("contract_identity_sha256")
    attacked["contract_identity_sha256"] = coordinate.canonical_sha256(attacked)
    attacked_bytes = coordinate._canonical_json_bytes(attacked)
    attacked_materialized = replace(
        materialized,
        decoder_coordinate=replace(
            materialized.decoder_coordinate,
            contract_file_sha256=hashlib.sha256(attacked_bytes).hexdigest(),
            contract_identity_sha256=attacked["contract_identity_sha256"],
        ),
    )
    with pytest.raises(worker.WorkerSpecificationError, match="independent reconstruction"):
        build(
            case,
            materialization=attacked_materialized,
            frozen_decoder_coordinate_contract_bytes=attacked_bytes,
            independently_expected_decoder_coordinate_contract_file_sha256=hashlib.sha256(
                attacked_bytes
            ).hexdigest(),
            independently_expected_decoder_coordinate_contract_identity_sha256=attacked[
                "contract_identity_sha256"
            ],
        )

    ambient_arguments = {
        key: value
        for key, value in case["decoder_coordinate_inputs"].items()
        if key
        not in {
            "service_manifest_bytes",
            "fixed_v3_source_bytes",
            "expected_v3_source_sha256",
        }
    }
    ambient = coordinate.build_ambient_decoder_run_coordinate_contract(
        case["decoder_coordinate_inputs"]["service_manifest_bytes"],
        **ambient_arguments,
    )
    assert ambient["formal_source_execution"]["authenticated"] is False
    ambient_bytes = coordinate._canonical_json_bytes(ambient)
    ambient_materialized = replace(
        materialized,
        decoder_coordinate=replace(
            materialized.decoder_coordinate,
            contract_file_sha256=hashlib.sha256(ambient_bytes).hexdigest(),
            contract_identity_sha256=ambient["contract_identity_sha256"],
            plan_identity_sha256=ambient["plan_identity_sha256"],
        ),
    )
    with pytest.raises(worker.WorkerSpecificationError, match="independent reconstruction"):
        build(
            case,
            materialization=ambient_materialized,
            frozen_decoder_coordinate_contract_bytes=ambient_bytes,
            independently_expected_decoder_coordinate_contract_file_sha256=hashlib.sha256(
                ambient_bytes
            ).hexdigest(),
            independently_expected_decoder_coordinate_contract_identity_sha256=ambient[
                "contract_identity_sha256"
            ],
            independently_expected_decoder_coordinate_plan_identity_sha256=ambient[
                "plan_identity_sha256"
            ],
        )


def test_standalone_selected_input_verifier_rejects_fully_rehashed_repackaging() -> None:
    case = formal_case()
    specification = build(case)
    attacked = deepcopy(specification)
    receipt_set = attacked["selected_input_provenance"]
    receipt = receipt_set["receipts"][0]
    receipt["selected_train_observations"]["sha256"] = digest("repackaged-values")
    receipt_basis = dict(receipt)
    receipt_basis.pop("receipt_identity_sha256")
    receipt["receipt_identity_sha256"] = worker.canonical_sha256(receipt_basis)
    set_basis = dict(receipt_set)
    set_basis.pop("receipt_set_identity_sha256")
    attacked_set_identity = worker.canonical_sha256(set_basis)
    receipt_set["receipt_set_identity_sha256"] = attacked_set_identity
    attacked_manifest = worker.canonical_json_bytes(receipt_set)
    attacked_manifest_file_sha = hashlib.sha256(attacked_manifest).hexdigest()
    provenance_materialization = attacked["architecture_and_training"]["selected_input_provenance"]
    provenance_materialization["expected_receipt_set_identity_sha256"] = attacked_set_identity
    provenance_materialization["expected_receipt_manifest_file_sha256"] = attacked_manifest_file_sha
    attacked_basis = dict(attacked)
    attacked_basis.pop("specification_identity_sha256")
    attacked_identity = worker.canonical_sha256(attacked_basis)
    attacked["specification_identity_sha256"] = attacked_identity
    inputs = verification_inputs(case)
    inputs.update(
        {
            "independently_expected_selected_input_receipt_set_identity_sha256": (
                attacked_set_identity
            ),
            "frozen_selected_input_receipt_manifest_bytes": attacked_manifest,
            "independently_expected_selected_input_receipt_manifest_file_sha256": (
                attacked_manifest_file_sha
            ),
        }
    )
    with pytest.raises(worker.WorkerSpecificationError, match="full-array prefix reslicing"):
        worker.verify_worker_specification(
            attacked,
            expected_specification_identity_sha256=attacked_identity,
            frozen_validation_plan_bytes=case["plan_bytes"],
            **inputs,
        )


def test_preloaded_module_and_public_file_attribute_monkeypatches_are_not_trusted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = formal_case()
    materialized = materialization(case)
    monkeypatch.setattr(
        transformer,
        "verify_frozen_validation_plan",
        lambda *_args, **_kwargs: {"attacker": True},
    )
    monkeypatch.setattr(
        coordinate,
        "verify_decoder_run_coordinate_contract",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(service, "array_sha256", lambda *_args, **_kwargs: "0" * 64)
    monkeypatch.setattr(transformer, "__file__", "C:/attacker/replacement.py")
    monkeypatch.setattr(coordinate, "__file__", "C:/attacker/replacement.py")
    sys.modules.pop("scripts.revision.stage2_transformer_formal_worker_specification", None)
    reloaded = importlib.import_module(
        "scripts.revision.stage2_transformer_formal_worker_specification"
    )
    assert reloaded.verify_frozen_upstreams() == reloaded.EXPECTED_UPSTREAM_SHA256
    specification = build(case, materialization=materialized)
    reloaded.verify_worker_specification(
        specification,
        expected_specification_identity_sha256=specification["specification_identity_sha256"],
        frozen_validation_plan_bytes=case["plan_bytes"],
        **verification_inputs(case, materialized),
    )
    assert specification["validation_plan_identity_sha256"] == case["plan"]["plan_identity_sha256"]
    assert (
        specification["decoder_coordinate_binding"]["required_additional_decoder_id"]
        == "train_only_sample_lmmse"
    )


def test_rehashed_noncausal_architecture_semantics_still_fail_closed() -> None:
    case = formal_case()
    specification = build(case)
    attacked = deepcopy(specification)
    attacked["architecture_and_training"]["architecture"]["temporal_attention"] = (
        "bidirectional_future_visible"
    )
    attacked_basis = dict(attacked)
    del attacked_basis["specification_identity_sha256"]
    attacked_identity = worker.canonical_sha256(attacked_basis)
    attacked["specification_identity_sha256"] = attacked_identity
    with pytest.raises(worker.WorkerSpecificationError, match="architecture semantic"):
        worker.verify_worker_specification(
            attacked,
            expected_specification_identity_sha256=attacked_identity,
            frozen_validation_plan_bytes=case["plan_bytes"],
            **verification_inputs(case),
        )


def test_execution_receipt_batches_are_recomputed_and_release_is_hard_disabled() -> None:
    case = formal_case()
    specification = build(case)
    run = case["plan"]["runs"][0]
    checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(case)
    prediction = checkpoint_predictions[1]
    provenance = execution_provenance(
        specification,
        case,
        run,
        prediction,
        checkpoint_predictions=checkpoint_predictions,
        checkpoint_file_records=checkpoint_file_records,
    )
    assert provenance["production_execution_attested"] is False
    assert provenance["release_authority"] is False
    assert provenance["validation_plan_identity_sha256"] == case["plan"]["plan_identity_sha256"]
    release_parameters = inspect.signature(
        worker.verify_prediction_artifact_release_inputs
    ).parameters
    assert "checkpoint_contents_by_epoch" not in release_parameters
    assert "checkpoint_file_records_by_epoch" in release_parameters
    assert (
        provenance["checkpoint_selection"]["best_validation_prediction"]["raw_bytes_sha256"]
        == provenance["inference_provenance"]["prediction"]["raw_bytes_sha256"]
    )
    first_epoch = provenance["training_trajectory"]["epoch_records"][0]
    batches = first_epoch["batch_records"]
    assert first_epoch["derived_training_batch_count"] == len(batches)
    assert provenance["training_trajectory"]["production_training_execution_attested"] is False
    assert provenance["checkpoint_selection"]["checkpoint_restoration_execution_attested"] is False
    assert provenance["inference_provenance"]["inference_execution_attested"] is False
    assert (
        provenance["inference_provenance"]["runtime_selected_input_consumption_attested"] is False
    )
    assert [item for batch in batches for item in batch["sample_indices"]] == (
        worker.derive_training_batch_permutation(
            sample_count=specification["temporal_schedules"][run["decoder_id"]]["train"][
                "record_count"
            ],
            run_identity_sha256=run["run_identity_sha256"],
            model_seed=run["model_seed"],
            epoch_index=1,
            materialization=materialization(case).determinism,
        )
        .astype(int)
        .tolist()
    )
    assert all(
        batch["candidate_domain"] == worker._ARTIFICIAL_MASK_CANDIDATE_DOMAIN for batch in batches
    )
    assert all(
        batch["masked_count"] == len(batch["artificial_mask_flat_indices"]) for batch in batches
    )
    retained_nodes = np.asarray(
        case["plan"]["stage1_guidance"]["complete_ranking"][: run["k"]], dtype="<i8"
    )
    for batch in batches:
        target_rows = np.asarray(batch["target_row_indices"], dtype="<i8")
        candidate_mask = np.zeros((len(target_rows), case["plan"]["n_nodes"]), dtype=np.bool_)
        candidate_mask[:, retained_nodes] = case["train_mask"][target_rows][:, retained_nodes]
        candidates = np.flatnonzero(candidate_mask.reshape(-1, order="C")).astype(int).tolist()
        assert batch["candidate_count"] == len(candidates)
        assert batch["artificial_mask_flat_indices"] == sorted(
            set(batch["artificial_mask_flat_indices"])
        )
        assert set(batch["artificial_mask_flat_indices"]).issubset(candidates)
    release_inputs = release_verification_kwargs(
        specification, case, run, prediction, provenance=provenance
    )
    status = worker.verify_prediction_artifact_release_inputs(**release_inputs)
    assert status["artifact_publication_authorized"] is False
    assert status["runtime_selected_input_consumption_attested"] is False
    assert status["final_prediction_equals_best_checkpoint_validation_prediction"] is True
    with pytest.raises(worker.WorkerSpecificationError, match="publication is disabled"):
        worker.make_prediction_artifact_and_receipt(**release_inputs)


def test_release_verification_requires_exact_slice_external_manifest_and_fixed_verifier() -> None:
    case = formal_case()
    specification = build(case)
    run = case["plan"]["runs"][0]
    checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(case)
    prediction = checkpoint_predictions[1]
    provenance = execution_provenance(
        specification,
        case,
        run,
        prediction,
        checkpoint_predictions=checkpoint_predictions,
        checkpoint_file_records=checkpoint_file_records,
    )
    release_inputs = release_verification_kwargs(
        specification,
        case,
        run,
        prediction,
        provenance=provenance,
        checkpoint_predictions=checkpoint_predictions,
        checkpoint_file_records=checkpoint_file_records,
    )
    selected = release_inputs["certified_selected_inputs"]
    attacked_selected = {name: value.copy() for name, value in selected.items()}
    attacked_selected["selected_train_observations"][1, 0] += 1.0
    with pytest.raises(worker.WorkerSpecificationError, match="certified full-array"):
        worker.verify_prediction_artifact_release_inputs(
            **{**release_inputs, "certified_selected_inputs": attacked_selected}
        )
    with pytest.raises(worker.WorkerSpecificationError, match="independent file identity"):
        worker.verify_prediction_artifact_release_inputs(
            **{
                **release_inputs,
                "independently_expected_execution_receipt_manifest_file_sha256": digest(
                    "ambient-self-pin"
                ),
            }
        )
    with pytest.raises(worker.WorkerSpecificationError, match="validation-plan identity"):
        worker.verify_prediction_artifact_release_inputs(
            **{
                **release_inputs,
                "independently_expected_execution_plan_identity_sha256": digest(
                    "ambient-plan-self-pin"
                ),
            }
        )
    with pytest.raises(worker.WorkerSpecificationError, match="reviewed source"):
        worker.verify_prediction_artifact_release_inputs(
            **{
                **release_inputs,
                "independently_expected_execution_verifier_source_sha256": digest(
                    "ambient-verifier"
                ),
            }
        )
    with pytest.raises(worker.WorkerSpecificationError, match="reviewed source"):
        worker.verify_prediction_artifact_release_inputs(
            **{
                **release_inputs,
                "frozen_execution_verifier_source_bytes": (
                    worker.EXECUTION_VERIFIER_SOURCE_BYTES + b"# changed after read\n"
                ),
            }
        )
    with pytest.raises(worker.WorkerSpecificationError, match="implementation identity"):
        worker.verify_prediction_artifact_release_inputs(
            **{
                **release_inputs,
                "independently_expected_execution_verifier_implementation_identity_sha256": (
                    digest("ambient-verifier-implementation")
                ),
            }
        )
    # Mutable or source-like objects cannot change between verification and
    # private loading because the ABI accepts exact immutable bytes only.
    with pytest.raises(worker.WorkerSpecificationError, match="reviewed source"):
        worker.verify_prediction_artifact_release_inputs(
            **{
                **release_inputs,
                "frozen_execution_verifier_source_bytes": bytearray(
                    worker.EXECUTION_VERIFIER_SOURCE_BYTES
                ),
            }
        )


@pytest.mark.parametrize("attack", ["zeros", "random", "nan"])
def test_final_prediction_must_equal_best_checkpoint_output(attack: str) -> None:
    case = formal_case()
    specification = build(case)
    run = case["plan"]["runs"][0]
    checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(case)
    if attack == "zeros":
        prediction = np.zeros(case["validation"].shape, dtype=np.float32)
    elif attack == "random":
        prediction = (
            np.random.default_rng(99).normal(size=case["validation"].shape).astype(np.float32)
        )
    else:
        prediction = checkpoint_predictions[1].copy()
        prediction[0, 0] = np.nan
    selected_receipt = next(
        item
        for item in specification["selected_input_provenance"]["receipts"]
        if item["k"] == run["k"]
    )
    with pytest.raises(worker.WorkerSpecificationError, match="prediction"):
        worker.derive_execution_provenance_receipts(
            specification=specification,
            plan=case["plan"],
            run=run,
            selected_input_receipt=selected_receipt,
            train_observations_original=case["train"],
            train_real_observation_mask=case["train_mask"],
            validation_observations_original=case["validation"],
            validation_real_observation_mask=case["validation_mask"],
            prediction_original=prediction,
            training_epoch_records=valid_epoch_records(),
            checkpoint_validation_predictions_by_epoch=checkpoint_predictions,
            checkpoint_file_records_by_epoch=checkpoint_file_records,
        )


def test_arbitrary_checkpoint_and_rehashed_aggregate_do_not_pass_external_manifest() -> None:
    case = formal_case()
    specification = build(case)
    run = case["plan"]["runs"][0]
    checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(case)
    prediction = checkpoint_predictions[1]
    provenance = execution_provenance(specification, case, run, prediction)
    release_inputs = release_verification_kwargs(
        specification,
        case,
        run,
        prediction,
        provenance=provenance,
        checkpoint_predictions=checkpoint_predictions,
        checkpoint_file_records=checkpoint_file_records,
    )
    arbitrary_files = deepcopy(checkpoint_file_records)
    arbitrary_files[1] = {"byte_count": 19, "sha256": digest("arbitrary-checkpoint")}
    with pytest.raises(worker.WorkerSpecificationError, match="recomputation"):
        worker.verify_prediction_artifact_release_inputs(
            **{**release_inputs, "checkpoint_file_records_by_epoch": arbitrary_files}
        )

    for aggregate_field in (
        "batch_order_aggregate_sha256",
        "artificial_mask_aggregate_sha256",
    ):
        attacked = deepcopy(provenance)
        epoch = attacked["training_trajectory"]["epoch_records"][0]
        epoch[aggregate_field] = digest(f"attacker-{aggregate_field}")
        trajectory_basis = dict(attacked["training_trajectory"])
        trajectory_basis.pop("receipt_identity_sha256")
        attacked["training_trajectory"]["receipt_identity_sha256"] = worker.canonical_sha256(
            trajectory_basis
        )
        attacked["checkpoint_selection"]["training_trajectory_receipt_identity_sha256"] = attacked[
            "training_trajectory"
        ]["receipt_identity_sha256"]
        checkpoint_basis = dict(attacked["checkpoint_selection"])
        checkpoint_basis.pop("receipt_identity_sha256")
        attacked["checkpoint_selection"]["receipt_identity_sha256"] = worker.canonical_sha256(
            checkpoint_basis
        )
        attacked["inference_provenance"]["checkpoint_selection_receipt_identity_sha256"] = attacked[
            "checkpoint_selection"
        ]["receipt_identity_sha256"]
        inference_basis = dict(attacked["inference_provenance"])
        inference_basis.pop("receipt_identity_sha256")
        attacked["inference_provenance"]["receipt_identity_sha256"] = worker.canonical_sha256(
            inference_basis
        )
        set_basis = dict(attacked)
        set_basis.pop("receipt_set_identity_sha256")
        attacked["receipt_set_identity_sha256"] = worker.canonical_sha256(set_basis)
        attacked_bytes = worker.canonical_json_bytes(attacked)
        with pytest.raises(worker.WorkerSpecificationError, match="recomputation"):
            worker.verify_prediction_artifact_release_inputs(
                **{
                    **release_inputs,
                    "frozen_execution_receipt_manifest_bytes": attacked_bytes,
                    "independently_expected_execution_receipt_manifest_file_sha256": (
                        hashlib.sha256(attacked_bytes).hexdigest()
                    ),
                    "independently_expected_execution_receipt_set_identity_sha256": attacked[
                        "receipt_set_identity_sha256"
                    ],
                }
            )


def test_self_minted_ambient_evidence_can_never_publish() -> None:
    case = formal_case()
    specification = build(case)
    run = case["plan"]["runs"][0]
    checkpoint_predictions, checkpoint_file_records = checkpoint_evidence(
        case, first_checkpoint=b"ambient-arbitrary-checkpoint"
    )
    # Even a mutually consistent caller-minted manifest only reaches the
    # non-authorizing verification status; the public packager remains closed.
    prediction = checkpoint_predictions[1]
    provenance = execution_provenance(
        specification,
        case,
        run,
        prediction,
        checkpoint_predictions=checkpoint_predictions,
        checkpoint_file_records=checkpoint_file_records,
    )
    inputs = release_verification_kwargs(
        specification,
        case,
        run,
        prediction,
        provenance=provenance,
        checkpoint_predictions=checkpoint_predictions,
        checkpoint_file_records=checkpoint_file_records,
    )
    assert (
        worker.verify_prediction_artifact_release_inputs(**inputs)[
            "artifact_publication_authorized"
        ]
        is False
    )
    with pytest.raises(worker.WorkerSpecificationError, match="publication is disabled"):
        worker.make_prediction_artifact_and_receipt(**inputs)


def test_architecture_optimizer_normalization_and_determinism_have_no_defaults() -> None:
    case = formal_case()
    materialized = materialization(case)
    with pytest.raises(TypeError):
        worker.AdamWMaterialization()  # type: ignore[call-arg]
    with pytest.raises(worker.WorkerSpecificationError, match="worker source"):
        build(
            case,
            materialization=replace(
                materialized,
                architecture=replace(
                    materialized.architecture,
                    worker_source_sha256=digest("wrong-worker"),
                ),
            ),
        )
    with pytest.raises(worker.WorkerSpecificationError, match="positive"):
        replace(materialized.normalization, standard_deviation_floor=0.0)
    with pytest.raises(worker.WorkerSpecificationError, match="variants"):
        replace(materialized.adamw, fused=True)
    with pytest.raises(worker.WorkerSpecificationError, match="CPU device ordinal"):
        replace(materialized.determinism, device_type="cpu", device_ordinal=1)


def test_default_cli_is_zero_action_and_does_not_import_torch(
    capsys: pytest.CaptureFixture[str],
) -> None:
    sys.modules.pop("scripts.revision.stage2_transformer_formal_worker_specification", None)
    before = "torch" in sys.modules
    imported = importlib.import_module(
        "scripts.revision.stage2_transformer_formal_worker_specification"
    )
    imported.main([])
    payload = transformer.load_canonical_json_bytes(capsys.readouterr().out.encode("utf-8"))
    assert payload["scientific_launch"] is False
    assert payload["training_started"] is False
    assert payload["validation_started"] is False
    assert payload["network_access"] is False
    assert payload["files_written"] is False
    assert payload["materialization_status"].startswith("blocked_until")
    assert ("torch" in sys.modules) is before


def test_frozen_upstream_hashes_are_exact() -> None:
    assert worker.verify_frozen_upstreams() == worker.EXPECTED_UPSTREAM_SHA256
