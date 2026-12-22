"""In-memory conversion of the existing sample-LMMSE fitted state.

This preparation interface neither fits nor predicts, and has no file, scheduler
or execution entry. It preserves the existing two fitted arrays and five scalar
fields. Node order, ranking, training normalization and input provenance remain
separate required bindings of a later independently reviewed execution bundle.
An accepted prediction inventory is not a fitted-state object: this interface
cannot reconstruct a missing fit or authorize refitting an accepted run.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Any


SCHEMA = "stage2_sample_lmmse_fitted_state_20261008"
SCALAR_FIELDS = (
    "shrinkage_alpha",
    "spherical_variance",
    "dimensionless_delta",
    "dimensionless_beta",
    "covariance_rcond_lower_bound",
)
ARRAY_FIELDS = ("mean_z", "covariance")


class FittedStateError(ValueError):
    """The byte conversion does not preserve the existing fitted-state contract."""


@dataclass(frozen=True, slots=True)
class FittedStateBytes:
    metadata_bytes: bytes
    array_payload_bytes: bytes


def _modules():
    # No numerical imports occur merely by importing this preparation module.
    import numpy as np
    from scripts.revision import stage2_train_only_sample_lmmse_validation as core

    return np, core


def _validate_arrays(mean: Any, covariance: Any, np: Any) -> int:
    if (
        type(mean) is not np.ndarray
        or type(covariance) is not np.ndarray
        or mean.dtype != np.dtype("float64")
        or covariance.dtype != np.dtype("float64")
        or mean.ndim != 1
        or mean.size < 2
        or covariance.shape != (mean.size, mean.size)
    ):
        raise FittedStateError("fit requires float64 mean[N] and covariance[N,N]")
    if not np.all(np.isfinite(mean)) or not np.all(np.isfinite(covariance)):
        raise FittedStateError("fitted arrays must be finite")
    return int(mean.size)


def _validate_scalars(scalars: dict[str, Any], core: Any) -> None:
    if set(scalars) != set(SCALAR_FIELDS) or any(
        type(value) is not float or not math.isfinite(value)
        for value in scalars.values()
    ):
        raise FittedStateError("fit requires the five original finite float scalars")
    if not 0.0 <= scalars["shrinkage_alpha"] <= 1.0:
        raise FittedStateError("shrinkage_alpha differs from its original domain")
    if scalars["spherical_variance"] <= 0.0 or any(
        scalars[name] < 0.0 for name in ("dimensionless_delta", "dimensionless_beta")
    ):
        raise FittedStateError("variance and shrinkage diagnostics differ from their domains")
    if not core.COVARIANCE_RCOND_LOWER_BOUND_MIN <= scalars["covariance_rcond_lower_bound"] <= 1.0:
        raise FittedStateError("fit violates the unchanged reciprocal-condition bound")


def export_fitted_state(fit: Any) -> FittedStateBytes:
    """Serialize an already existing fit without training, tuning or prediction."""
    np, core = _modules()
    if type(fit) is not core.ShrinkageCovarianceFit:
        raise FittedStateError("an existing ShrinkageCovarianceFit is required")
    node_count = _validate_arrays(fit.mean_z, fit.covariance, np)
    scalars = {name: getattr(fit, name) for name in SCALAR_FIELDS}
    _validate_scalars(scalars, core)
    metadata = {
        "schema": SCHEMA,
        "decoder_id": core.DECODER_ID,
        "estimator_contract": core.CONTRACT,
        "shrinkage_policy": core.SHRINKAGE_POLICY,
        "precision": core.PRECISION,
        "node_count": node_count,
        "fit_scalars": scalars,
    }
    stream = io.BytesIO()
    np.savez(stream, mean_z=fit.mean_z, covariance=fit.covariance)
    return FittedStateBytes(core.canonical_json_bytes(metadata), stream.getvalue())


def restore_fitted_state(state: FittedStateBytes) -> Any:
    """Restore the original immutable fit; do not recompute its statistics."""
    if type(state) is not FittedStateBytes or any(
        type(value) is not bytes
        for value in (state.metadata_bytes, state.array_payload_bytes)
    ):
        raise FittedStateError("state requires immutable metadata and array bytes")
    np, core = _modules()
    try:
        metadata = core.load_canonical_json_bytes(state.metadata_bytes)
    except core.ContractError as exc:
        raise FittedStateError("invalid fitted-state metadata") from exc
    expected = {
        "schema": SCHEMA,
        "decoder_id": core.DECODER_ID,
        "estimator_contract": core.CONTRACT,
        "shrinkage_policy": core.SHRINKAGE_POLICY,
        "precision": core.PRECISION,
    }
    if set(metadata) != set(expected) | {"node_count", "fit_scalars"} or any(
        metadata.get(name) != value for name, value in expected.items()
    ):
        raise FittedStateError("fitted-state estimator or precision differs")
    scalars = metadata["fit_scalars"]
    if type(scalars) is not dict:
        raise FittedStateError("fit_scalars must be the original scalar record")
    _validate_scalars(scalars, core)
    try:
        with np.load(io.BytesIO(state.array_payload_bytes), allow_pickle=False) as archive:
            if tuple(archive.files) != ARRAY_FIELDS:
                raise FittedStateError("state must contain only mean_z and covariance")
            mean = archive["mean_z"]
            covariance = archive["covariance"]
    except (ValueError, OSError, EOFError) as exc:
        raise FittedStateError("invalid fitted-state array payload") from exc
    node_count = _validate_arrays(mean, covariance, np)
    if type(metadata["node_count"]) is not int or metadata["node_count"] != node_count:
        raise FittedStateError("fitted-state node count differs")
    return core.ShrinkageCovarianceFit(mean_z=mean, covariance=covariance, **scalars)
