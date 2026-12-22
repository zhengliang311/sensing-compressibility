"""Local-only execution contract for formal Stage 2 Transformer validation.

This module creates a deterministic plan and stops.  It does not import a
training framework, launch a process, open a network connection, solve an
eigenproblem, load a checkpoint, or write a scientific result.  The plan is
valid only when it can fully reverify the formal Stage 1-guided retention-
service manifest and bind the materialized training/validation observations
and their real-observation masks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core

CONTRACT = "stage2_transformer_formal_validation_plan_v1"
ARTIFACT_ENVELOPE_SCHEMA = "stage2_transformer_artifact_envelope_v1"
VALIDATION_RESULT_SCHEMA = "stage2_transformer_validation_result_v1"
DECODER_IDS = ("true_none", "spectral_only", "train_only_graph_support")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_REQUEST_TOKENS = (
    "future",
    "holdout",
    "test",
    "legacy",
    "full_window",
    "k_frac",
    "selection",
    "checkpoint",
    "eigensolve",
    "eigen_solver",
    "force",
    "upload",
    "remote",
    "launcher",
)
PLAN_FIELDS = {
    "schema",
    "phase",
    "scientific_launch",
    "service_manifest_identity_sha256",
    "service_manifest_bytes_sha256",
    "service_plan_identity_sha256",
    "scale_id",
    "n_nodes",
    "data_binding",
    "feature_binding",
    "stage1_guidance",
    "budget_binding",
    "decoder_dependencies",
    "hyperparameters",
    "code_environment",
    "execution_contract",
    "artifact_contract",
    "plan_identity_sha256",
    "runs",
    "contract_identity_sha256",
}


class ContractError(ValueError):
    """A formal Transformer validation proposal violates the frozen contract."""


@dataclass(frozen=True, slots=True)
class TransformerHyperparameters:
    """Complete train/validation settings expected by the future worker."""

    history_steps: int
    prediction_horizon: int
    train_stride: int
    validation_stride: int
    validation_every_epochs: int
    d_model: int
    n_heads: int
    n_layers: int
    dim_feedforward: int
    dropout: float
    batch_size: int
    max_epochs: int
    early_stopping_patience: int
    learning_rate: float
    weight_decay: float
    gradient_clip_norm: float
    artificial_mask_fraction: float
    artificial_mask_policy: Literal["uniform_observed_targets_without_replacement"] = (
        "uniform_observed_targets_without_replacement"
    )
    artificial_mask_seed_derivation: Literal["sha256_run_seed_epoch_batch"] = (
        "sha256_run_seed_epoch_batch"
    )
    normalization: Literal["training_observed_nodewise_zscore"] = (
        "training_observed_nodewise_zscore"
    )
    checkpoint_selection_metric: Literal["validation_observed_rmse"] = "validation_observed_rmse"
    optimizer: Literal["adamw"] = "adamw"
    scheduler: Literal["none"] = "none"
    loss: Literal["observed_target_mse"] = "observed_target_mse"
    precision: Literal["float32"] = "float32"
    deterministic_algorithms: Literal[True] = True
    artificial_mask_scope: Literal["training_inputs_only"] = "training_inputs_only"
    validation_target_scope: Literal["real_observation_mask_only"] = "real_observation_mask_only"

    def __post_init__(self) -> None:
        for name in (
            "history_steps",
            "prediction_horizon",
            "train_stride",
            "validation_stride",
            "validation_every_epochs",
            "d_model",
            "n_heads",
            "n_layers",
            "dim_feedforward",
            "batch_size",
            "max_epochs",
            "early_stopping_patience",
        ):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ContractError(f"hyperparameter {name} must be a positive plain integer")
        if self.d_model % self.n_heads:
            raise ContractError("d_model must be divisible by n_heads")
        if self.early_stopping_patience >= self.max_epochs:
            raise ContractError("early_stopping_patience must be smaller than max_epochs")
        for name in (
            "dropout",
            "learning_rate",
            "weight_decay",
            "gradient_clip_norm",
            "artificial_mask_fraction",
        ):
            value = getattr(self, name)
            if type(value) is not float or not math.isfinite(value):
                raise ContractError(f"hyperparameter {name} must be a finite plain float")
        if not 0.0 <= self.dropout < 1.0:
            raise ContractError("dropout must be in [0, 1)")
        if self.learning_rate <= 0.0 or self.weight_decay < 0.0:
            raise ContractError("learning_rate must be positive and weight_decay non-negative")
        if self.gradient_clip_norm <= 0.0:
            raise ContractError("gradient_clip_norm must be positive")
        if not 0.0 < self.artificial_mask_fraction < 1.0:
            raise ContractError("artificial_mask_fraction must be in (0, 1)")
        if self.optimizer != "adamw" or self.scheduler != "none":
            raise ContractError("optimizer/scheduler differ from the frozen contract")
        if self.loss != "observed_target_mse" or self.precision != "float32":
            raise ContractError("loss/precision differ from the frozen contract")
        if self.deterministic_algorithms is not True:
            raise ContractError("deterministic_algorithms must be true")
        if self.artificial_mask_scope != "training_inputs_only":
            raise ContractError("artificial masking is permitted only on training inputs")
        if self.validation_target_scope != "real_observation_mask_only":
            raise ContractError("validation targets must use the real observation mask only")
        if self.artificial_mask_policy != "uniform_observed_targets_without_replacement":
            raise ContractError("artificial-mask sampling policy differs from the contract")
        if self.artificial_mask_seed_derivation != "sha256_run_seed_epoch_batch":
            raise ContractError("artificial-mask RNG derivation differs from the contract")
        if self.normalization != "training_observed_nodewise_zscore":
            raise ContractError("normalization must use training observed values only")
        if self.checkpoint_selection_metric != "validation_observed_rmse":
            raise ContractError("checkpoint selection metric differs from the contract")


@dataclass(frozen=True, slots=True)
class CodeEnvironmentIdentity:
    """Immutable code/runtime identities; paths and mutable labels are excluded."""

    contract_source_sha256: str
    worker_source_sha256: str
    model_source_sha256: str
    dependency_lock_sha256: str
    python_runtime_sha256: str
    environment_manifest_sha256: str

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            _require_sha256(value, label=name)


def _require_sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256_PATTERN.fullmatch(value) is None:
        raise ContractError(f"{label} must be a lower-case SHA-256 digest")
    return value


def _require_plain_json_tree(value: object, *, path: str = "$") -> None:
    """Reject subclasses, tuples, non-string keys, and non-finite floats."""

    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ContractError(f"non-finite JSON number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _require_plain_json_tree(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ContractError(f"non-string JSON key at {path}")
            _require_plain_json_tree(item, path=f"{path}.{key}")
        return
    raise ContractError(f"non-canonical JSON type at {path}: {type(value).__name__}")


def canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    candidate = dict(payload)
    _require_plain_json_tree(candidate)
    return (
        json.dumps(
            candidate,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def _exact_json_equal(observed: object, expected: object) -> bool:
    return canonical_json_bytes({"value": observed}) == canonical_json_bytes({"value": expected})


def _reject_duplicate_key(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_canonical_json_bytes(raw: bytes) -> dict[str, Any]:
    """Parse strict canonical JSON bytes with duplicate and finite-number checks."""

    if type(raw) is not bytes:
        raise ContractError("canonical JSON input must be immutable bytes")
    try:
        payload = json.loads(
            raw,
            object_pairs_hook=_reject_duplicate_key,
            parse_constant=lambda token: (_ for _ in ()).throw(
                ContractError(f"non-finite JSON token: {token}")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("invalid JSON artifact") from exc
    if type(payload) is not dict:
        raise ContractError("JSON artifact must contain a plain object")
    _require_plain_json_tree(payload)
    if raw != canonical_json_bytes(payload):
        raise ContractError("JSON artifact is not in canonical encoding")
    return payload


def load_canonical_json_object(path: Path) -> dict[str, Any]:
    """Load one strict JSON object and reject duplicate/NaN/noncanonical bytes."""

    return load_canonical_json_bytes(path.read_bytes())


def _assert_request_has_no_protected_fields(value: object, *, path: str = "$") -> None:
    if type(value) is dict:
        for key, item in value.items():
            normalized = key.casefold().replace("-", "_").replace(" ", "_")
            if any(token in normalized for token in FORBIDDEN_REQUEST_TOKENS):
                raise ContractError(f"forbidden request field at {path}.{key}")
            if path == "$" and key in {"hyperparameters", "code_environment"}:
                continue
            _assert_request_has_no_protected_fields(item, path=f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _assert_request_has_no_protected_fields(item, path=f"{path}[{index}]")


def _canonical_array(values: object, *, label: str, require_bool: bool = False) -> np.ndarray:
    if type(values) is not np.ndarray:
        raise ContractError(f"{label} must be a plain numpy array")
    array = np.array(values, copy=True)
    if array.ndim != 2 or min(array.shape) <= 0:
        raise ContractError(f"{label} must be a non-empty two-dimensional array")
    if require_bool:
        if array.dtype != np.bool_:
            raise ContractError(f"{label} must have boolean dtype")
    elif array.dtype.kind not in "iufb" or array.dtype.hasobject:
        raise ContractError(f"{label} must be numeric and non-object")
    return array


def _array_record(values: np.ndarray, *, domain: str) -> dict[str, Any]:
    return {
        "sha256": service.array_sha256(values, domain=domain),
        "dtype": values.dtype.str,
        "shape": [int(item) for item in values.shape],
        "byte_count": int(values.nbytes),
    }


def _bind_validation_data(
    manifest: Mapping[str, Any],
    *,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
) -> dict[str, Any]:
    train = _canonical_array(train_observations, label="training observations")
    validation = _canonical_array(validation_observations, label="validation observations")
    train_mask = _canonical_array(
        train_observation_mask,
        label="training real-observation mask",
        require_bool=True,
    )
    validation_mask = _canonical_array(
        validation_observation_mask,
        label="validation real-observation mask",
        require_bool=True,
    )
    if train_mask.shape != train.shape or validation_mask.shape != validation.shape:
        raise ContractError("real-observation masks must match their observation arrays")
    split = manifest["split"]
    if train.shape[0] != split["train_count"] or validation.shape[0] != split["validation_count"]:
        raise ContractError("observation row counts differ from the formal split")
    if train.shape[1] != manifest["n_nodes"] or validation.shape[1] != manifest["n_nodes"]:
        raise ContractError("observation node count differs from the formal manifest")
    if not np.all(np.any(train_mask, axis=0)):
        raise ContractError("every node must have a real training observation")
    if not np.all(np.any(validation_mask, axis=0)):
        raise ContractError("every node must have a real validation observation")
    if np.any(train_mask & ~np.isfinite(train)):
        raise ContractError("training mask marks a non-finite value as observed")
    if np.any(validation_mask & ~np.isfinite(validation)):
        raise ContractError("validation mask marks a non-finite value as observed")
    if type(train_indices) is not np.ndarray or type(validation_indices) is not np.ndarray:
        raise ContractError("partition indices must be plain numpy arrays")
    raw_train_indices = np.asarray(train_indices)
    raw_validation_indices = np.asarray(validation_indices)
    if (
        raw_train_indices.ndim != 1
        or raw_validation_indices.ndim != 1
        or raw_train_indices.dtype.kind not in "iu"
        or raw_validation_indices.dtype.kind not in "iu"
    ):
        raise ContractError("partition indices must be integer arrays")
    train_idx = np.asarray(raw_train_indices, dtype=np.int64)
    validation_idx = np.asarray(raw_validation_indices, dtype=np.int64)
    if len(train_idx) != split["train_count"] or len(validation_idx) != split["validation_count"]:
        raise ContractError("partition index counts differ from the formal split")
    if service.index_sha256(train_idx, domain="training_indices_v2") != split.get(
        "train_index_sha256"
    ):
        raise ContractError("training indices differ from the formal manifest")
    if service.index_sha256(validation_idx, domain="validation_indices_v2") != split.get(
        "validation_index_sha256"
    ):
        raise ContractError("validation indices differ from the formal manifest")
    data = service.ValidationOnlyData(
        train_observations=train,
        validation_observations=validation,
        train_indices=train_idx,
        validation_indices=validation_idx,
        split_identity_sha256=str(split["split_identity_sha256"]),
        source_identity_sha256=str(manifest["source_identity_sha256"]),
        train_observation_mask=train_mask,
        validation_observation_mask=validation_mask,
    )
    actual = data.identity_record()
    for key, value in actual.items():
        if split.get(key) != value:
            raise ContractError(f"materialized data differ from manifest field {key}")
    return {
        "source_identity_sha256": manifest["source_identity_sha256"],
        "split_identity_sha256": split["split_identity_sha256"],
        "train_index_sha256": split["train_index_sha256"],
        "validation_index_sha256": split["validation_index_sha256"],
        "train_observations": _array_record(train, domain="training_observations_v1"),
        "validation_observations": _array_record(validation, domain="validation_observations_v1"),
        "train_real_observation_mask": _array_record(
            train_mask, domain="training_observation_mask_v1"
        ),
        "validation_real_observation_mask": _array_record(
            validation_mask, domain="validation_observation_mask_v1"
        ),
        "validation_targets": "real_observation_mask_only",
        "artificial_masking": "training_inputs_only",
    }


def _bind_materialized_features(
    manifest: Mapping[str, Any],
    *,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
) -> dict[str, Any]:
    train_time = _canonical_array(train_time_features, label="training time features")
    validation_time = _canonical_array(validation_time_features, label="validation time features")
    spectral = _canonical_array(spectral_node_features, label="spectral node features")
    graph = _canonical_array(graph_support, label="training graph support")
    split = manifest["split"]
    n_nodes = manifest["n_nodes"]
    if train_time.shape[0] != split["train_count"]:
        raise ContractError("training time-feature rows differ from the formal split")
    if validation_time.shape[0] != split["validation_count"]:
        raise ContractError("validation time-feature rows differ from the formal split")
    if train_time.shape[1] != validation_time.shape[1]:
        raise ContractError("training and validation time-feature widths differ")
    if spectral.shape[0] != n_nodes:
        raise ContractError("spectral node-feature rows differ from the formal node count")
    if graph.shape != (n_nodes, n_nodes):
        raise ContractError("graph support must be square in the formal node order")
    for label, array in (
        ("training time features", train_time),
        ("validation time features", validation_time),
        ("spectral node features", spectral),
        ("training graph support", graph),
    ):
        if not np.all(np.isfinite(array)):
            raise ContractError(f"{label} must be finite")
    records = {
        "train_time_features": _array_record(train_time, domain="stage2_training_time_features_v1"),
        "validation_time_features": _array_record(
            validation_time, domain="stage2_validation_time_features_v1"
        ),
        "spectral_node_features": _array_record(
            spectral, domain="stage2_training_spectral_node_features_v1"
        ),
        "graph_support": _array_record(graph, domain="stage2_training_graph_support_v1"),
    }
    expected = {
        "train_time_features": expected_train_time_features_sha256,
        "validation_time_features": expected_validation_time_features_sha256,
        "spectral_node_features": expected_spectral_node_features_sha256,
        "graph_support": expected_graph_support_sha256,
    }
    for name, expected_sha in expected.items():
        _require_sha256(expected_sha, label=f"expected {name} identity")
        if records[name]["sha256"] != expected_sha:
            raise ContractError(f"materialized {name} differs from its external identity")
    return {
        **records,
        "time_feature_width": int(train_time.shape[1]),
        "spectral_feature_width": int(spectral.shape[1]),
        "graph_node_order_sha256": manifest["budget_design"]["reference_guidance"][
            "ranking_manifest"
        ]["identities"]["node_order_sha256"],
        "manifest_graph_identity_sha256": manifest["train_graph_identity_sha256"],
        "manifest_spectral_identity_sha256": manifest["train_spectral_feature_identity_sha256"],
    }


def _decoder_dependencies(
    manifest: Mapping[str, Any],
    feature_binding: Mapping[str, Any],
    decoder_id: str,
) -> dict[str, Any]:
    spectral = manifest["train_spectral_feature_identity_sha256"]
    graph = manifest["train_graph_identity_sha256"]
    guidance = manifest["budget_design"]["reference_guidance"]["ranking_manifest"]
    basis_identity = guidance["identities"]["basis_content_sha256"]
    time_identity = canonical_sha256(
        {
            "train": feature_binding["train_time_features"],
            "validation": feature_binding["validation_time_features"],
        }
    )
    if decoder_id == "true_none":
        return {
            "time_features_sha256": time_identity,
            "spectral_feature_sha256": None,
            "low_frequency_basis_sha256": None,
            "graph_support_sha256": None,
            "graph_messages": False,
        }
    if decoder_id == "spectral_only":
        return {
            "time_features_sha256": time_identity,
            "spectral_feature_sha256": feature_binding["spectral_node_features"]["sha256"],
            "spectral_manifest_identity_sha256": spectral,
            "low_frequency_basis_sha256": basis_identity,
            "graph_support_sha256": None,
            "graph_messages": False,
        }
    if decoder_id == "train_only_graph_support":
        return {
            "time_features_sha256": time_identity,
            "spectral_feature_sha256": feature_binding["spectral_node_features"]["sha256"],
            "spectral_manifest_identity_sha256": spectral,
            "low_frequency_basis_sha256": basis_identity,
            "graph_support_sha256": feature_binding["graph_support"]["sha256"],
            "graph_manifest_identity_sha256": graph,
            "graph_messages": True,
        }
    raise ContractError(f"unsupported decoder arm: {decoder_id}")


def _validated_hyperparameters(
    values: Mapping[str, TransformerHyperparameters],
) -> dict[str, dict[str, Any]]:
    if type(values) is not dict or set(values) != set(DECODER_IDS):
        raise ContractError("hyperparameters must cover exactly the three decoder arms")
    result: dict[str, dict[str, Any]] = {}
    for decoder_id in DECODER_IDS:
        value = values[decoder_id]
        if type(value) is not TransformerHyperparameters:
            raise ContractError(f"{decoder_id} hyperparameters have an invalid type")
        result[decoder_id] = asdict(value)
    return result


def _artifact_name(
    *, decoder_id: str, model_seed: int, k: int, run_identity: str, kind: str
) -> str:
    suffix = "checkpoint.pt" if kind == "checkpoint" else "validation_result.json"
    return f"{decoder_id}__seed{model_seed}__k{k}__{run_identity[:16]}__{suffix}"


def build_validation_plan(
    *,
    validation_manifest: Mapping[str, Any],
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
    hyperparameters: Mapping[str, TransformerHyperparameters],
    code_environment: CodeEnvironmentIdentity,
) -> dict[str, Any]:
    """Build a fully bound, non-executing formal validation plan."""

    if type(validation_manifest) is not dict:
        raise ContractError("validation manifest must be a plain dictionary")
    _require_plain_json_tree(validation_manifest)
    try:
        service.verify_manifest_identity(
            validation_manifest,
            stage1_guided_basis=stage1_guided_basis,
            expected_node_order_sha256=expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        )
    except (service.ContractError, ranking_core.RankingContractError) as exc:
        raise ContractError(f"invalid formal validation manifest: {exc}") from exc
    if validation_manifest.get("schema") != service.CONTRACT:
        raise ContractError("validation manifest schema is not formal Stage 2 validation")
    if validation_manifest.get("phase") != "validation_only":
        raise ContractError("only the validation partition is permitted")
    if validation_manifest.get("budget_design", {}).get("mode") != service.FORMAL_BUDGET_DESIGN:
        raise ContractError("legacy or arbitrary retention budgets are forbidden")
    if validation_manifest.get("placement", {}).get("method") != "stage1_guided_primary":
        raise ContractError("formal Transformer validation requires Stage 1-guided placement")
    if (
        tuple(
            record.get("decoder_id") for record in validation_manifest.get("decoder_contracts", ())
        )
        != DECODER_IDS
    ):
        raise ContractError("formal Transformer plan requires all three decoder arms")
    materialized_fields = {
        "train_observation_sha256",
        "validation_observation_sha256",
        "train_observation_mask_sha256",
        "validation_observation_mask_sha256",
    }
    if not materialized_fields.issubset(validation_manifest.get("split", {})):
        raise ContractError("formal manifest lacks materialized data identities")
    data_binding = _bind_validation_data(
        validation_manifest,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
    )
    feature_binding = _bind_materialized_features(
        validation_manifest,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
    )
    hparams = _validated_hyperparameters(hyperparameters)
    if type(code_environment) is not CodeEnvironmentIdentity:
        raise ContractError("code_environment has an invalid type")
    observed_contract_source = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if code_environment.contract_source_sha256 != observed_contract_source:
        raise ContractError("contract source identity differs from the executing local source")
    guidance = validation_manifest["budget_design"]["reference_guidance"]["ranking_manifest"]
    identities = guidance["identities"]
    K_op = validation_manifest["budget_design"]["reference_K_op"]
    stage1_binding = {
        "scale_id": identities["scale_id"],
        "K_op": K_op,
        "basis_content_sha256": identities["basis_content_sha256"],
        "node_order_sha256": identities["node_order_sha256"],
        "graph_sha256": identities["graph_sha256"],
        "actionable_bandwidth_sha256": identities["actionable_bandwidth_sha256"],
        "complete_ranking_sha256": validation_manifest["placement"]["ranking_sha256"],
        "complete_ranking": list(validation_manifest["placement"]["ranking"]),
        "all_budgets_use_ranking_prefix": True,
    }
    budget_binding = {
        "mode": service.FORMAL_BUDGET_DESIGN,
        "q_grid": list(validation_manifest["budget_design"]["q_grid"]),
        "n_s_over_K_op_grid": list(validation_manifest["budget_design"]["n_s_over_K_op_grid"]),
        "rounding_policy": validation_manifest["budget_design"]["rounding_policy"],
        "reference_K_op": K_op,
        "retention_grid": list(validation_manifest["retention_grid"]),
    }
    manifest_sha = canonical_sha256(validation_manifest)
    plan_basis: dict[str, Any] = {
        "schema": CONTRACT,
        "phase": "validation_only",
        "scientific_launch": False,
        "service_manifest_identity_sha256": validation_manifest["manifest_identity_sha256"],
        "service_manifest_bytes_sha256": manifest_sha,
        "service_plan_identity_sha256": validation_manifest["plan_identity_sha256"],
        "scale_id": validation_manifest["scale_id"],
        "n_nodes": validation_manifest["n_nodes"],
        "data_binding": data_binding,
        "feature_binding": feature_binding,
        "stage1_guidance": stage1_binding,
        "budget_binding": budget_binding,
        "decoder_dependencies": {
            decoder_id: _decoder_dependencies(validation_manifest, feature_binding, decoder_id)
            for decoder_id in DECODER_IDS
        },
        "hyperparameters": hparams,
        "code_environment": asdict(code_environment),
        "execution_contract": {
            "local_plan_only": True,
            "network_access": False,
            "training_started": False,
            "validation_started": False,
            "checkpoint_loaded": False,
            "on_the_fly_eigensolve": False,
            "overwrite_allowed": False,
        },
        "artifact_contract": {
            "creation_mode": "O_CREAT|O_EXCL",
            "checkpoint_extension": ".pt",
            "result_extension": ".json",
            "filename_contains_run_identity_prefix": True,
            "existing_destination_is_error": True,
        },
    }
    plan_identity = canonical_sha256(plan_basis)
    service_runs = validation_manifest["runs"]
    runs: list[dict[str, Any]] = []
    for service_run in service_runs:
        decoder_id = service_run["decoder_id"]
        run_basis = {
            "schema": CONTRACT,
            "plan_identity_sha256": plan_identity,
            "service_run_checkpoint_identity_sha256": service_run["checkpoint_identity_sha256"],
            "service_run_output_identity_sha256": service_run["output_identity_sha256"],
            "decoder_id": decoder_id,
            "model_seed": service_run["model_seed"],
            "q": service_run["q"],
            "k": service_run["k"],
            "prefix_sha256": service_run["prefix_sha256"],
            "dependency_identity_sha256": canonical_sha256(
                plan_basis["decoder_dependencies"][decoder_id]
            ),
            "hyperparameter_identity_sha256": canonical_sha256(hparams[decoder_id]),
        }
        run_identity = canonical_sha256(run_basis)
        runs.append(
            {
                **run_basis,
                "run_identity_sha256": run_identity,
                "checkpoint_filename": _artifact_name(
                    decoder_id=decoder_id,
                    model_seed=service_run["model_seed"],
                    k=service_run["k"],
                    run_identity=run_identity,
                    kind="checkpoint",
                ),
                "validation_result_filename": _artifact_name(
                    decoder_id=decoder_id,
                    model_seed=service_run["model_seed"],
                    k=service_run["k"],
                    run_identity=run_identity,
                    kind="validation_result",
                ),
            }
        )
    plan = {**plan_basis, "plan_identity_sha256": plan_identity, "runs": runs}
    plan["contract_identity_sha256"] = canonical_sha256(plan)
    verify_validation_plan(
        plan,
        validation_manifest=validation_manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
        expected_hyperparameters=hyperparameters,
        expected_code_environment=code_environment,
    )
    return plan


def verify_validation_plan(
    plan: Mapping[str, Any],
    *,
    validation_manifest: Mapping[str, Any],
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
    expected_hyperparameters: Mapping[str, TransformerHyperparameters],
    expected_code_environment: CodeEnvironmentIdentity,
) -> None:
    """Reverify a plan against all materialized inputs without executing it."""

    if type(plan) is not dict:
        raise ContractError("validation plan must be a plain dictionary")
    _require_plain_json_tree(plan)
    if set(plan) != PLAN_FIELDS:
        raise ContractError("validation plan differs from the frozen top-level schema")
    if plan.get("schema") != CONTRACT or plan.get("phase") != "validation_only":
        raise ContractError("validation plan schema or phase is invalid")
    if plan.get("scientific_launch") is not False:
        raise ContractError("this module cannot authorize a scientific launch")
    claimed = _require_sha256(plan.get("contract_identity_sha256"), label="contract identity")
    outer = dict(plan)
    del outer["contract_identity_sha256"]
    if canonical_sha256(outer) != claimed:
        raise ContractError("validation contract identity mismatch")
    basis = dict(outer)
    runs = basis.pop("runs")
    plan_identity = basis.pop("plan_identity_sha256")
    _require_sha256(plan_identity, label="plan identity")
    if canonical_sha256(basis) != plan_identity:
        raise ContractError("validation plan identity mismatch")
    try:
        service.verify_manifest_identity(
            validation_manifest,
            stage1_guided_basis=stage1_guided_basis,
            expected_node_order_sha256=expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        )
    except service.ContractError as exc:
        raise ContractError(f"invalid formal validation manifest: {exc}") from exc
    if validation_manifest["budget_design"]["mode"] != service.FORMAL_BUDGET_DESIGN:
        raise ContractError("validation plan cannot consume a legacy budget manifest")
    if validation_manifest["placement"]["method"] != "stage1_guided_primary":
        raise ContractError("validation plan requires Stage 1-guided placement")
    if (
        tuple(record.get("decoder_id") for record in validation_manifest["decoder_contracts"])
        != DECODER_IDS
    ):
        raise ContractError("validation plan requires all three decoder arms")
    if plan["service_manifest_identity_sha256"] != validation_manifest[
        "manifest_identity_sha256"
    ] or plan["service_manifest_bytes_sha256"] != canonical_sha256(validation_manifest):
        raise ContractError("validation plan is bound to another service manifest")
    if plan["service_plan_identity_sha256"] != validation_manifest["plan_identity_sha256"]:
        raise ContractError("validation plan is bound to another service plan")
    if plan["scale_id"] != validation_manifest["scale_id"]:
        raise ContractError("validation plan scale differs from its service manifest")
    if type(plan["n_nodes"]) is not int or plan["n_nodes"] != validation_manifest["n_nodes"]:
        raise ContractError("validation plan node count differs from its service manifest")
    actual_binding = _bind_validation_data(
        validation_manifest,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
    )
    if canonical_json_bytes({"value": plan["data_binding"]}) != canonical_json_bytes(
        {"value": actual_binding}
    ):
        raise ContractError("validation plan data binding mismatch")
    actual_feature_binding = _bind_materialized_features(
        validation_manifest,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
    )
    if not _exact_json_equal(plan["feature_binding"], actual_feature_binding):
        raise ContractError("validation plan materialized feature binding mismatch")
    guidance = validation_manifest["budget_design"]["reference_guidance"]["ranking_manifest"]
    identities = guidance["identities"]
    expected_stage1 = {
        "scale_id": identities["scale_id"],
        "K_op": validation_manifest["budget_design"]["reference_K_op"],
        "basis_content_sha256": identities["basis_content_sha256"],
        "node_order_sha256": identities["node_order_sha256"],
        "graph_sha256": identities["graph_sha256"],
        "actionable_bandwidth_sha256": identities["actionable_bandwidth_sha256"],
        "complete_ranking_sha256": validation_manifest["placement"]["ranking_sha256"],
        "complete_ranking": list(validation_manifest["placement"]["ranking"]),
        "all_budgets_use_ranking_prefix": True,
    }
    if not _exact_json_equal(plan["stage1_guidance"], expected_stage1):
        raise ContractError("Stage 1 guidance binding differs from the formal manifest")
    expected_budget = {
        "mode": service.FORMAL_BUDGET_DESIGN,
        "q_grid": list(validation_manifest["budget_design"]["q_grid"]),
        "n_s_over_K_op_grid": list(validation_manifest["budget_design"]["n_s_over_K_op_grid"]),
        "rounding_policy": validation_manifest["budget_design"]["rounding_policy"],
        "reference_K_op": validation_manifest["budget_design"]["reference_K_op"],
        "retention_grid": list(validation_manifest["retention_grid"]),
    }
    if not _exact_json_equal(plan["budget_binding"], expected_budget):
        raise ContractError("dual-grid budget binding differs from the formal manifest")
    expected_execution = {
        "local_plan_only": True,
        "network_access": False,
        "training_started": False,
        "validation_started": False,
        "checkpoint_loaded": False,
        "on_the_fly_eigensolve": False,
        "overwrite_allowed": False,
    }
    if not _exact_json_equal(plan["execution_contract"], expected_execution):
        raise ContractError("execution contract differs from the local plan-only contract")
    expected_artifact_contract = {
        "creation_mode": "O_CREAT|O_EXCL",
        "checkpoint_extension": ".pt",
        "result_extension": ".json",
        "filename_contains_run_identity_prefix": True,
        "existing_destination_is_error": True,
    }
    if not _exact_json_equal(plan["artifact_contract"], expected_artifact_contract):
        raise ContractError("artifact contract differs from the exclusive-write contract")
    decoder_dependencies = plan.get("decoder_dependencies")
    if type(decoder_dependencies) is not dict or set(decoder_dependencies) != set(DECODER_IDS):
        raise ContractError("decoder dependency records are incomplete")
    for decoder_id in DECODER_IDS:
        if not _exact_json_equal(
            decoder_dependencies[decoder_id],
            _decoder_dependencies(validation_manifest, actual_feature_binding, decoder_id),
        ):
            raise ContractError(f"{decoder_id} dependency isolation mismatch")
    hparams = plan.get("hyperparameters")
    if type(hparams) is not dict or set(hparams) != set(DECODER_IDS):
        raise ContractError("hyperparameter records are incomplete")
    for decoder_id in DECODER_IDS:
        if type(hparams[decoder_id]) is not dict:
            raise ContractError(f"{decoder_id} hyperparameter record is invalid")
        try:
            checked = TransformerHyperparameters(**hparams[decoder_id])
        except TypeError as exc:
            raise ContractError(f"{decoder_id} hyperparameter schema is invalid") from exc
        if not _exact_json_equal(asdict(checked), hparams[decoder_id]):
            raise ContractError(f"{decoder_id} hyperparameters are not canonical")
    authoritative_hparams = _validated_hyperparameters(expected_hyperparameters)
    if not _exact_json_equal(hparams, authoritative_hparams):
        raise ContractError("hyperparameters differ from the independently supplied contract")
    code_record = plan.get("code_environment")
    if type(code_record) is not dict:
        raise ContractError("code/environment record is invalid")
    try:
        code_identity = CodeEnvironmentIdentity(**code_record)
    except TypeError as exc:
        raise ContractError("code/environment schema is invalid") from exc
    if not _exact_json_equal(asdict(code_identity), code_record):
        raise ContractError("code/environment record is not canonical")
    if type(expected_code_environment) is not CodeEnvironmentIdentity:
        raise ContractError("expected code/environment identity has an invalid type")
    observed_contract_source = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if expected_code_environment.contract_source_sha256 != observed_contract_source:
        raise ContractError("expected contract source differs from the executing local source")
    if not _exact_json_equal(code_record, asdict(expected_code_environment)):
        raise ContractError(
            "code/environment identity differs from the independently supplied contract"
        )
    if type(runs) is not list or len(runs) != len(validation_manifest["runs"]):
        raise ContractError("validation run records are incomplete")
    for record, service_run in zip(runs, validation_manifest["runs"], strict=True):
        if type(record) is not dict:
            raise ContractError("validation run record is invalid")
        expected_fields = {
            "schema",
            "plan_identity_sha256",
            "service_run_checkpoint_identity_sha256",
            "service_run_output_identity_sha256",
            "decoder_id",
            "model_seed",
            "q",
            "k",
            "prefix_sha256",
            "dependency_identity_sha256",
            "hyperparameter_identity_sha256",
            "run_identity_sha256",
            "checkpoint_filename",
            "validation_result_filename",
        }
        if set(record) != expected_fields:
            raise ContractError("validation run differs from the frozen schema")
        decoder_id = record["decoder_id"]
        if type(decoder_id) is not str or decoder_id not in DECODER_IDS:
            raise ContractError("validation run decoder arm is invalid")
        expected_basis = {
            "schema": CONTRACT,
            "plan_identity_sha256": plan_identity,
            "service_run_checkpoint_identity_sha256": service_run["checkpoint_identity_sha256"],
            "service_run_output_identity_sha256": service_run["output_identity_sha256"],
            "decoder_id": service_run["decoder_id"],
            "model_seed": service_run["model_seed"],
            "q": service_run["q"],
            "k": service_run["k"],
            "prefix_sha256": service_run["prefix_sha256"],
            "dependency_identity_sha256": canonical_sha256(decoder_dependencies[decoder_id]),
            "hyperparameter_identity_sha256": canonical_sha256(hparams[decoder_id]),
        }
        run_identity = canonical_sha256(expected_basis)
        expected = {
            **expected_basis,
            "run_identity_sha256": run_identity,
            "checkpoint_filename": _artifact_name(
                decoder_id=decoder_id,
                model_seed=record["model_seed"],
                k=record["k"],
                run_identity=run_identity,
                kind="checkpoint",
            ),
            "validation_result_filename": _artifact_name(
                decoder_id=decoder_id,
                model_seed=record["model_seed"],
                k=record["k"],
                run_identity=run_identity,
                kind="validation_result",
            ),
        }
        if canonical_json_bytes({"value": record}) != canonical_json_bytes({"value": expected}):
            raise ContractError("validation run identity or artifact name mismatch")


def verify_frozen_validation_plan(
    frozen_plan_bytes: bytes,
    *,
    expected_contract_identity_sha256: str,
    validation_manifest: Mapping[str, Any],
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
    expected_hyperparameters: Mapping[str, TransformerHyperparameters],
    expected_code_environment: CodeEnvironmentIdentity,
) -> dict[str, Any]:
    """Reparse frozen bytes and fully verify them against independent inputs."""

    plan = load_canonical_json_bytes(frozen_plan_bytes)
    _require_sha256(expected_contract_identity_sha256, label="expected plan contract identity")
    if plan.get("contract_identity_sha256") != expected_contract_identity_sha256:
        raise ContractError("frozen plan differs from the independently expected identity")
    verify_validation_plan(
        plan,
        validation_manifest=validation_manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
        expected_hyperparameters=expected_hyperparameters,
        expected_code_environment=expected_code_environment,
    )
    return plan


def validate_artifact_destination(
    path: Path,
    *,
    run: Mapping[str, Any],
    kind: Literal["checkpoint", "validation_result"],
) -> None:
    """Validate a future worker destination without creating or reserving it."""

    if kind not in ("checkpoint", "validation_result"):
        raise ContractError("unsupported artifact kind")
    field = "checkpoint_filename" if kind == "checkpoint" else "validation_result_filename"
    if type(run) is not dict or type(run.get(field)) is not str:
        raise ContractError("run record lacks its frozen artifact name")
    path = _require_repository_output_path(path, label=f"{kind} destination")
    if path.name != run[field]:
        raise ContractError("artifact destination name differs from the frozen run identity")
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing artifact: {path}")


def _verify_validation_result_payload(
    content_bytes: bytes,
    *,
    plan: Mapping[str, Any],
    run: Mapping[str, Any],
    validation_observation_mask: object,
) -> None:
    payload = load_canonical_json_bytes(content_bytes)
    expected_fields = {
        "schema",
        "partition",
        "scientific_result",
        "plan_contract_identity_sha256",
        "plan_identity_sha256",
        "service_manifest_identity_sha256",
        "run_identity_sha256",
        "decoder_id",
        "model_seed",
        "q",
        "k",
        "prefix_sha256",
        "validation_real_observation_mask_sha256",
        "metrics",
        "result_identity_sha256",
    }
    if set(payload) != expected_fields:
        raise ContractError("validation result differs from the frozen result schema")
    basis = dict(payload)
    claimed = basis.pop("result_identity_sha256", None)
    _require_sha256(claimed, label="validation result identity")
    if canonical_sha256(basis) != claimed:
        raise ContractError("validation result identity mismatch")
    expected_provenance = {
        "schema": VALIDATION_RESULT_SCHEMA,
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
    }
    for name, value in expected_provenance.items():
        if not _exact_json_equal(payload.get(name), value):
            raise ContractError(f"validation result provenance mismatch: {name}")
    metrics = payload.get("metrics")
    if type(metrics) is not dict:
        raise ContractError("validation result metrics must be a plain object")
    try:
        service._verify_service_metric_record(metrics, label="validation result metrics")
    except service.ContractError as exc:
        raise ContractError(str(exc)) from exc
    for name in service.SERVICE_METRIC_NAMES:
        if type(metrics[name]) is not float or not math.isfinite(metrics[name]):
            raise ContractError(f"validation result metric {name!r} must be a finite float")
    for name in (
        "r2_node_count",
        "node_count",
        "observation_count",
        "target_observation_count",
        "minimum_target_observations_per_node",
        "maximum_target_observations_per_node",
    ):
        if type(metrics[name]) is not int:
            raise ContractError(f"validation result count {name!r} must be a plain integer")
    if type(metrics["target_observation_fraction"]) is not float:
        raise ContractError("validation target-observation fraction must be a plain float")
    mask = _canonical_array(
        validation_observation_mask,
        label="validation real-observation mask",
        require_bool=True,
    )
    ranking = np.asarray(plan["stage1_guidance"]["complete_ranking"], dtype=np.int64)
    target_nodes = ranking[run["k"] :]
    observed_per_target = np.sum(mask[:, target_nodes], axis=0, dtype=np.int64)
    expected_node_count = int(len(target_nodes))
    expected_observation_count = int(mask.shape[0])
    expected_target_count = int(np.sum(observed_per_target))
    expected_fraction = expected_target_count / (expected_node_count * expected_observation_count)
    if metrics["node_count"] != expected_node_count:
        raise ContractError("validation result node count differs from the unretained budget")
    if metrics["observation_count"] != expected_observation_count:
        raise ContractError("validation result observation count differs from validation data")
    if metrics["target_observation_count"] != expected_target_count:
        raise ContractError("validation result target count differs from the real mask")
    if metrics["r2_node_count"] != int(np.sum(observed_per_target > 0)):
        raise ContractError("validation result evaluable-node count differs from the real mask")
    if metrics["minimum_target_observations_per_node"] != int(np.min(observed_per_target)):
        raise ContractError("validation result minimum target count differs from the real mask")
    if metrics["maximum_target_observations_per_node"] != int(np.max(observed_per_target)):
        raise ContractError("validation result maximum target count differs from the real mask")
    if not math.isclose(
        metrics["target_observation_fraction"],
        expected_fraction,
        rel_tol=0.0,
        abs_tol=1e-15,
    ):
        raise ContractError("validation result target fraction differs from the real mask")


def verify_artifact_envelope(
    envelope: Mapping[str, Any],
    *,
    frozen_plan_bytes: bytes,
    expected_contract_identity_sha256: str,
    run_identity_sha256: str,
    kind: Literal["checkpoint", "validation_result"],
    content_bytes: bytes,
    validation_manifest: Mapping[str, Any],
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
    expected_hyperparameters: Mapping[str, TransformerHyperparameters],
    expected_code_environment: CodeEnvironmentIdentity,
) -> dict[str, Any]:
    """Fully reverify frozen plan bytes, one run, and the artifact content."""

    if type(envelope) is not dict:
        raise ContractError("artifact envelope must be a plain dictionary")
    if type(content_bytes) is not bytes:
        raise ContractError("artifact content must be immutable bytes")
    if kind not in ("checkpoint", "validation_result"):
        raise ContractError("unsupported artifact kind")
    _require_sha256(run_identity_sha256, label="expected artifact run identity")
    plan = verify_frozen_validation_plan(
        frozen_plan_bytes,
        expected_contract_identity_sha256=expected_contract_identity_sha256,
        validation_manifest=validation_manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
        expected_hyperparameters=expected_hyperparameters,
        expected_code_environment=expected_code_environment,
    )
    matches = [run for run in plan["runs"] if run["run_identity_sha256"] == run_identity_sha256]
    if len(matches) != 1:
        raise ContractError("artifact run is not a unique member of the verified validation plan")
    run = matches[0]
    _require_plain_json_tree(envelope)
    filename_field = "checkpoint_filename" if kind == "checkpoint" else "validation_result_filename"
    expected_fields = {
        "schema",
        "artifact_kind",
        "filename",
        "run_identity_sha256",
        "content_sha256",
        "partition_scope",
        "scientific_result",
        "content_interpretation",
        "envelope_identity_sha256",
    }
    if set(envelope) != expected_fields:
        raise ContractError("artifact envelope differs from the frozen schema")
    expected_scope = (
        "opaque_checkpoint_bytes_not_scientific_result"
        if kind == "checkpoint"
        else "validation_real_observation_mask_only"
    )
    basis = {
        "schema": ARTIFACT_ENVELOPE_SCHEMA,
        "artifact_kind": kind,
        "filename": run.get(filename_field),
        "run_identity_sha256": run.get("run_identity_sha256"),
        "content_sha256": hashlib.sha256(content_bytes).hexdigest(),
        "partition_scope": expected_scope,
        "scientific_result": kind == "validation_result",
        "content_interpretation": (
            "opaque_byte_container" if kind == "checkpoint" else VALIDATION_RESULT_SCHEMA
        ),
    }
    _require_sha256(basis["content_sha256"], label="artifact content identity")
    _require_sha256(basis["run_identity_sha256"], label="artifact run identity")
    expected = {**basis, "envelope_identity_sha256": canonical_sha256(basis)}
    if not _exact_json_equal(envelope, expected):
        raise ContractError("artifact envelope identity or scope mismatch")
    if kind == "validation_result":
        _verify_validation_result_payload(
            content_bytes,
            plan=plan,
            run=run,
            validation_observation_mask=validation_observation_mask,
        )
    return run


def write_artifact_o_excl(
    path: Path,
    content_bytes: bytes,
    *,
    envelope: Mapping[str, Any],
    frozen_plan_bytes: bytes,
    expected_contract_identity_sha256: str,
    run_identity_sha256: str,
    kind: Literal["checkpoint", "validation_result"],
    validation_manifest: Mapping[str, Any],
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
    expected_hyperparameters: Mapping[str, TransformerHyperparameters],
    expected_code_environment: CodeEnvironmentIdentity,
) -> str:
    """Atomically create a future worker artifact after identity verification."""

    run = verify_artifact_envelope(
        envelope,
        frozen_plan_bytes=frozen_plan_bytes,
        expected_contract_identity_sha256=expected_contract_identity_sha256,
        run_identity_sha256=run_identity_sha256,
        kind=kind,
        content_bytes=content_bytes,
        validation_manifest=validation_manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
        expected_hyperparameters=expected_hyperparameters,
        expected_code_environment=expected_code_environment,
    )
    validate_artifact_destination(path, run=run, kind=kind)
    path = _require_repository_output_path(path, label=f"{kind} destination")
    _exclusive_write_with_fixed_parent(path, content_bytes)
    return hashlib.sha256(content_bytes).hexdigest()


def write_plan_o_excl(
    path: Path,
    plan: Mapping[str, Any],
    *,
    expected_contract_identity_sha256: str,
    validation_manifest: Mapping[str, Any],
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    train_observations: object,
    validation_observations: object,
    train_observation_mask: object,
    validation_observation_mask: object,
    train_indices: object,
    validation_indices: object,
    train_time_features: object,
    validation_time_features: object,
    spectral_node_features: object,
    graph_support: object,
    expected_train_time_features_sha256: str,
    expected_validation_time_features_sha256: str,
    expected_spectral_node_features_sha256: str,
    expected_graph_support_sha256: str,
    expected_hyperparameters: Mapping[str, TransformerHyperparameters],
    expected_code_environment: CodeEnvironmentIdentity,
) -> str:
    """Write only the non-scientific local plan using exclusive creation."""

    if type(plan) is not dict:
        raise ContractError("only a plain validation plan may be written")
    raw = canonical_json_bytes(plan)
    frozen = verify_frozen_validation_plan(
        raw,
        expected_contract_identity_sha256=expected_contract_identity_sha256,
        validation_manifest=validation_manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        train_observations=train_observations,
        validation_observations=validation_observations,
        train_observation_mask=train_observation_mask,
        validation_observation_mask=validation_observation_mask,
        train_indices=train_indices,
        validation_indices=validation_indices,
        train_time_features=train_time_features,
        validation_time_features=validation_time_features,
        spectral_node_features=spectral_node_features,
        graph_support=graph_support,
        expected_train_time_features_sha256=expected_train_time_features_sha256,
        expected_validation_time_features_sha256=expected_validation_time_features_sha256,
        expected_spectral_node_features_sha256=expected_spectral_node_features_sha256,
        expected_graph_support_sha256=expected_graph_support_sha256,
        expected_hyperparameters=expected_hyperparameters,
        expected_code_environment=expected_code_environment,
    )
    if frozen["scientific_launch"] is not False:
        raise ContractError("only a verified non-scientific plan may be written")
    path = _require_repository_output_path(path, label="local plan destination")
    identity = hashlib.sha256(raw).hexdigest()
    _exclusive_write_with_fixed_parent(path, raw)
    return identity


def _load_hyperparameters(payload: object) -> dict[str, TransformerHyperparameters]:
    if type(payload) is not dict or set(payload) != set(DECODER_IDS):
        raise ContractError("hyperparameter request must contain exactly three frozen decoder arms")
    result: dict[str, TransformerHyperparameters] = {}
    for decoder_id in DECODER_IDS:
        record = payload[decoder_id]
        if type(record) is not dict:
            raise ContractError(f"{decoder_id} hyperparameter request is invalid")
        try:
            result[decoder_id] = TransformerHyperparameters(**record)
        except TypeError as exc:
            raise ContractError(f"{decoder_id} hyperparameter request schema is invalid") from exc
    return result


def _visible_local_path(value: object, *, label: str) -> Path:
    if type(value) is not str or not value:
        raise ContractError(f"{label} must be a non-empty local path string")
    normalized = value.casefold().replace("-", "_")
    protected = FORBIDDEN_REQUEST_TOKENS
    if any(token in normalized for token in protected):
        raise ContractError(f"{label} names a forbidden partition or legacy artifact")
    if value.startswith(("\\\\", "//")) or "://" in value:
        raise ContractError(f"{label} must not name a network or URI path")
    if Path(value).suffix.casefold() not in {".json", ".npy"}:
        raise ContractError(f"{label} must be a canonical JSON or NPY artifact")
    return Path(value)


def _reject_remote_drive(path: Path, *, label: str) -> None:
    if os.name != "nt":
        return
    import ctypes

    drive_type_remote = 4
    if ctypes.windll.kernel32.GetDriveTypeW(str(Path(path.anchor))) == drive_type_remote:
        raise ContractError(f"{label} must not use a mapped network drive")


def _reject_reparse_components(path: Path, *, label: str) -> None:
    absolute = path.absolute()
    candidates = [*reversed(absolute.parents), absolute]
    for candidate in candidates:
        if not candidate.exists():
            continue
        info = os.lstat(candidate)
        attributes = getattr(info, "st_file_attributes", 0)
        reparse = bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
        if stat.S_ISLNK(info.st_mode) or reparse:
            raise ContractError(f"{label} must not traverse a symlink or reparse point")


def _require_repository_input_path(value: object, *, label: str) -> Path:
    path = _visible_local_path(value, label=label)
    _reject_remote_drive(path.absolute(), label=label)
    _reject_reparse_components(path, label=label)
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(REPOSITORY_ROOT)
    except (FileNotFoundError, ValueError) as exc:
        raise ContractError(
            f"{label} must be an existing file inside the canonical repository"
        ) from exc
    if not resolved.is_file():
        raise ContractError(f"{label} must be a regular repository file")
    return resolved


def _require_repository_output_path(path: Path, *, label: str) -> Path:
    text = str(path)
    if not text or text.startswith(("\\\\", "//")) or "://" in text:
        raise ContractError(f"{label} must name a local filesystem path")
    lexical = Path(text)
    if lexical.suffix.casefold() not in {".json", ".pt"}:
        raise ContractError(f"{label} must use the frozen JSON or PT extension")
    _reject_remote_drive(lexical.absolute(), label=label)
    _reject_reparse_components(lexical.parent, label=label)
    try:
        parent = lexical.parent.resolve(strict=True)
        parent.relative_to(REPOSITORY_ROOT)
    except (FileNotFoundError, ValueError) as exc:
        raise ContractError(
            f"{label} parent must be an existing directory inside the canonical repository"
        ) from exc
    if not parent.is_dir():
        raise ContractError(f"{label} parent must be a regular repository directory")
    return parent / lexical.name


_fixed_parent_write_hook: Callable[[Path], None] | None = None


def _write_and_verify_descriptor(descriptor: int, raw: bytes) -> None:
    with os.fdopen(descriptor, "w+b") as handle:
        if handle.write(raw) != len(raw):
            raise OSError("short exclusive artifact write")
        handle.flush()
        os.fsync(handle.fileno())
        info = os.fstat(handle.fileno())
        if info.st_size != len(raw) or not stat.S_ISREG(info.st_mode):
            raise OSError("exclusive artifact file identity or length is invalid")
        handle.seek(0)
        readback = hashlib.sha256()
        while chunk := handle.read(1024 * 1024):
            readback.update(chunk)
        if readback.hexdigest() != hashlib.sha256(raw).hexdigest():
            raise OSError("exclusive artifact byte verification failed")


def _exclusive_write_posix(path: Path, raw: bytes) -> None:
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    directory_fd = os.open(path.parent, directory_flags)
    try:
        initial = os.fstat(directory_fd)
        if not stat.S_ISDIR(initial.st_mode):
            raise ContractError("artifact parent handle is not a directory")
        initial_identity = (initial.st_dev, initial.st_ino, initial.st_mode)
        if _fixed_parent_write_hook is not None:
            _fixed_parent_write_hook(path.parent)
        current = os.stat(path.parent, follow_symlinks=False)
        if (current.st_dev, current.st_ino, current.st_mode) != initial_identity:
            raise ContractError("artifact parent directory changed before exclusive creation")
        flags = (
            os.O_RDWR
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
        )
        descriptor = os.open(path.name, flags, 0o640, dir_fd=directory_fd)
        _write_and_verify_descriptor(descriptor, raw)
        final = os.fstat(directory_fd)
        if (final.st_dev, final.st_ino, final.st_mode) != initial_identity:
            raise ContractError("artifact parent directory identity changed during creation")
        final_path = os.stat(path.parent, follow_symlinks=False)
        if (final_path.st_dev, final_path.st_ino, final_path.st_mode) != initial_identity:
            raise ContractError("artifact parent directory path was replaced during creation")
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def _exclusive_write_windows(path: Path, raw: bytes) -> None:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class FileInformation(ctypes.Structure):
        _fields_ = [
            ("attributes", wintypes.DWORD),
            ("creation_low", wintypes.DWORD),
            ("creation_high", wintypes.DWORD),
            ("access_low", wintypes.DWORD),
            ("access_high", wintypes.DWORD),
            ("write_low", wintypes.DWORD),
            ("write_high", wintypes.DWORD),
            ("volume_serial", wintypes.DWORD),
            ("size_high", wintypes.DWORD),
            ("size_low", wintypes.DWORD),
            ("links", wintypes.DWORD),
            ("index_high", wintypes.DWORD),
            ("index_low", wintypes.DWORD),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    get_info = kernel.GetFileInformationByHandle
    get_info.argtypes = (wintypes.HANDLE, ctypes.POINTER(FileInformation))
    get_info.restype = wintypes.BOOL
    close_handle = kernel.CloseHandle
    close_handle.argtypes = (wintypes.HANDLE,)
    close_handle.restype = wintypes.BOOL
    flush = kernel.FlushFileBuffers
    flush.argtypes = (wintypes.HANDLE,)
    flush.restype = wintypes.BOOL

    generic_read = 0x80000000
    generic_write = 0x40000000
    share_read_write = 0x00000001 | 0x00000002
    open_existing = 3
    create_new = 1
    normal = 0x00000080
    backup_semantics = 0x02000000
    open_reparse = 0x00200000
    invalid = wintypes.HANDLE(-1).value

    def open_directory(value: Path) -> int:
        handle = create_file(
            str(value),
            generic_read | generic_write,
            share_read_write,
            None,
            open_existing,
            backup_semantics | open_reparse,
            None,
        )
        if handle == invalid:
            raise OSError(ctypes.get_last_error(), "cannot lock artifact parent directory")
        return int(handle)

    def identity(handle: int) -> tuple[int, int, int]:
        info = FileInformation()
        if not get_info(handle, ctypes.byref(info)):
            raise OSError(ctypes.get_last_error(), "cannot read directory identity")
        if info.attributes & 0x00000400:
            raise ContractError("artifact parent handle is a reparse point")
        if not info.attributes & 0x00000010:
            raise ContractError("artifact parent handle is not a directory")
        return (info.volume_serial, info.index_high, info.index_low)

    parent_handle = open_directory(path.parent)
    try:
        initial_identity = identity(parent_handle)
        if _fixed_parent_write_hook is not None:
            _fixed_parent_write_hook(path.parent)
        check_handle = open_directory(path.parent)
        try:
            if identity(check_handle) != initial_identity:
                raise ContractError("artifact parent directory changed before exclusive creation")
        finally:
            close_handle(check_handle)
        file_handle = create_file(
            str(path),
            generic_read | generic_write,
            0,
            None,
            create_new,
            normal | open_reparse,
            None,
        )
        if file_handle == invalid:
            error = ctypes.get_last_error()
            if error in (80, 183):
                raise FileExistsError(error, f"refusing to overwrite existing artifact: {path}")
            raise OSError(error, f"exclusive artifact creation failed: {path}")
        descriptor = msvcrt.open_osfhandle(int(file_handle), os.O_RDWR | os.O_BINARY)
        _write_and_verify_descriptor(descriptor, raw)
        if identity(parent_handle) != initial_identity:
            raise ContractError("artifact parent directory identity changed during creation")
        final_handle = open_directory(path.parent)
        try:
            if identity(final_handle) != initial_identity:
                raise ContractError("artifact parent directory path was replaced during creation")
        finally:
            close_handle(final_handle)
        if not flush(parent_handle):
            raise OSError(ctypes.get_last_error(), "artifact parent directory flush failed")
    finally:
        close_handle(parent_handle)


def _exclusive_write_with_fixed_parent(path: Path, raw: bytes) -> None:
    if type(raw) is not bytes:
        raise ContractError("exclusive artifact content must be immutable bytes")
    if os.name == "nt":
        _exclusive_write_windows(path, raw)
    else:
        _exclusive_write_posix(path, raw)


def build_plan_from_request(request: Mapping[str, Any]) -> dict[str, Any]:
    """Local CLI adapter; the exact request schema has no protected-partition input."""

    if type(request) is not dict:
        raise ContractError("request must be a plain dictionary")
    _require_plain_json_tree(request)
    _assert_request_has_no_protected_fields(request)
    expected = {
        "validation_manifest_path",
        "stage1_guided_basis_path",
        "train_observations_path",
        "validation_observations_path",
        "train_observation_mask_path",
        "validation_observation_mask_path",
        "train_indices_path",
        "validation_indices_path",
        "train_time_features_path",
        "validation_time_features_path",
        "spectral_node_features_path",
        "graph_support_path",
        "expected_node_order_sha256",
        "expected_actionable_bandwidth_sha256",
        "expected_train_time_features_sha256",
        "expected_validation_time_features_sha256",
        "expected_spectral_node_features_sha256",
        "expected_graph_support_sha256",
        "hyperparameters",
        "code_environment",
    }
    if set(request) != expected:
        raise ContractError("request differs from the frozen local-plan schema")
    manifest = load_canonical_json_object(
        _require_repository_input_path(
            request["validation_manifest_path"], label="validation manifest"
        )
    )
    arrays = {
        name: np.load(
            _require_repository_input_path(request[f"{name}_path"], label=f"{name} artifact"),
            allow_pickle=False,
        )
        for name in (
            "stage1_guided_basis",
            "train_observations",
            "validation_observations",
            "train_observation_mask",
            "validation_observation_mask",
            "train_indices",
            "validation_indices",
            "train_time_features",
            "validation_time_features",
            "spectral_node_features",
            "graph_support",
        )
    }
    try:
        code_environment = CodeEnvironmentIdentity(**request["code_environment"])
    except TypeError as exc:
        raise ContractError("code/environment request schema is invalid") from exc
    return build_validation_plan(
        validation_manifest=manifest,
        expected_node_order_sha256=request["expected_node_order_sha256"],
        expected_actionable_bandwidth_sha256=request["expected_actionable_bandwidth_sha256"],
        expected_train_time_features_sha256=request["expected_train_time_features_sha256"],
        expected_validation_time_features_sha256=request[
            "expected_validation_time_features_sha256"
        ],
        expected_spectral_node_features_sha256=request["expected_spectral_node_features_sha256"],
        expected_graph_support_sha256=request["expected_graph_support_sha256"],
        hyperparameters=_load_hyperparameters(request["hyperparameters"]),
        code_environment=code_environment,
        **arrays,
    )


def default_local_plan() -> dict[str, Any]:
    """Return the zero-action plan emitted when no formal request is supplied."""

    basis = {
        "schema": "stage2_transformer_validation_local_default_v1",
        "formal_contract_schema": CONTRACT,
        "mode": "awaiting_explicit_formal_request",
        "scientific_launch": False,
        "training_started": False,
        "validation_started": False,
        "network_access": False,
        "files_written": False,
    }
    return {**basis, "local_plan_identity_sha256": canonical_sha256(basis)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=str)
    args = parser.parse_args(argv)
    if args.request is None:
        print(canonical_json_bytes(default_local_plan()).decode("utf-8"), end="")
        return
    request_path = _require_repository_input_path(args.request, label="local request")
    request = load_canonical_json_object(request_path)
    plan = build_plan_from_request(request)
    print(canonical_json_bytes(plan).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
