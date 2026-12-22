"""Measure training-block spectral stability for PeMS L1 and SimBench L0.

The earlier block fixes the graph, preprocessing and node bandwidth.  The later
training block only evaluates that fixed subspace.  This is not deployment
selection: no validation/future observations or deployment guidance are loaded.
Scientific execution requires a compute node and an explicitly bound pair of
existing mechanism-graph and training-input assets.  The default is a no-I/O plan.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np

from scripts.revision import stage2_actionable_node_bandwidth as spectral
from scripts.revision import stage2_simbench_power_l0_guidance_file_worker as sim_guidance
from scripts.revision import stage2_simbench_power_l0_multilayer_graph as sim_graph
from scripts.revision import stage2_train_only_guidance_file_worker as pems_guidance
from scripts.revision import stage2_train_only_multilayer_v2 as pems_graph

SCHEMA = "stage2_roll_forward_node_spectral_stability_v1"
BINDING_SCHEMA = "stage2_roll_forward_mechanism_input_binding_v1"
SYSTEMS = (pems_graph.SCALE_ID, sim_graph.SCALE_ID)


class MechanismError(RuntimeError):
    """The mechanism inputs do not represent the intended chronological split."""


@dataclass(frozen=True)
class MechanismInputs:
    operator: Any
    fit_signal: np.ndarray
    held_signal: np.ndarray
    provenance: Mapping[str, Any]


def _bounds(indices: np.ndarray) -> list[int]:
    rows = np.asarray(indices)
    if rows.ndim != 1 or rows.dtype.kind not in "iu" or rows.size == 0:
        raise MechanismError("mechanism rows must be a nonempty integer vector")
    if np.any(np.diff(rows.astype(np.int64)) != 1):
        raise MechanismError("mechanism rows must be contiguous and chronological")
    return [int(rows[0]), int(rows[-1]) + 1]


def _join_rows(fit: np.ndarray, held: np.ndarray) -> tuple[list[int], list[int]]:
    fit_bounds, held_bounds = _bounds(fit), _bounds(held)
    if fit_bounds[0] != 0 or fit_bounds[1] != held_bounds[0]:
        raise MechanismError("earlier graph-fit rows must precede disjoint held rows")
    return fit_bounds, held_bounds


def pems_inputs(artifact: Mapping[str, Any], boundary: Any) -> MechanismInputs:
    """Reproduce both blocks using only the earlier-block log-flow imputation."""
    meta = artifact["meta"]
    if meta.get("artifact_mode") != "mechanism_w1_to_w2":
        raise MechanismError("PeMS requires its existing roll-forward mechanism graph")
    fit_rows = np.asarray(artifact["graph_fit_indices"])
    held_rows = np.asarray(artifact["train_indices"])
    fit_bounds, held_bounds = _join_rows(fit_rows, held_rows)
    held, reproduced_rows = pems_guidance._training_signal_from_boundary(boundary, artifact)
    fit, _ = pems_graph._filled_log_signal(
        boundary.arrays["train_target_flow.npy"],
        boundary.arrays["train_observation_mask.npy"],
        fit_rows,
        fit_rows,
    )
    if (
        not np.array_equal(reproduced_rows, held_rows)
        or not np.array_equal(held, artifact["X_raw"])
        or spectral.array_sha256(fit) != meta["identity_payload"]["graph_fit_signal_sha256"]
    ):
        raise MechanismError("PeMS fit/held signals differ from the mechanism graph")
    keys = tuple(meta["roll_forward"]["formal_mechanism_layer_keys"])
    collapsed = spectral.collapsed_node_laplacian_from_artifact(
        artifact, layer_keys=keys, audit_dense_limit=fit.shape[1]
    )
    return MechanismInputs(
        collapsed.operator,
        fit,
        held,
        {
            "scale_id": pems_graph.SCALE_ID,
            "graph_identity_sha256": meta["graph_fingerprint"],
            "training_manifest_identity_kind": "payload_sha256",
            "training_manifest_identity_sha256": boundary.manifest_payload_sha256,
            "fit_rows": fit_bounds,
            "held_rows": held_bounds,
            "layer_keys": list(keys),
            "preprocessing": "earlier_block_observed_median_log1p_imputation",
            "node_universe": "conditional_on_both_training_weeks_eligibility",
        },
    )


def simbench_inputs(artifact: Mapping[str, Any], training: Any) -> MechanismInputs:
    """Use the graph's earlier-block voltage location/scale for both blocks."""
    meta = artifact["meta"]
    if meta.get("artifact_mode") != "mechanism_roll_forward":
        raise MechanismError("SimBench requires its existing roll-forward mechanism graph")
    if meta["training_graph_input_manifest_sha256"] != training.manifest[
        "manifest_sha256"
    ] or not np.array_equal(artifact["bus_ids"], training.bus_ids):
        raise MechanismError("SimBench graph and training input identities differ")
    fit_rows = np.asarray(artifact["graph_fit_indices"])
    held_rows = np.asarray(artifact["analysis_indices"])
    fit_bounds, held_bounds = _join_rows(fit_rows, held_rows)
    fit_voltage = np.asarray(training.voltage_pu[fit_rows])
    center = fit_voltage.mean(axis=0, dtype=np.float64)
    scale = np.maximum(fit_voltage.std(axis=0, ddof=0), 1e-6)
    if not np.array_equal(center, artifact["graph_fit_center_voltage_pu"]) or not np.array_equal(
        scale, artifact["graph_fit_scale_voltage_pu"]
    ):
        raise MechanismError("SimBench voltage preprocessing was not fit on the earlier block")
    fit = np.ascontiguousarray((fit_voltage - center[None, :]) / scale[None, :])
    held = np.ascontiguousarray((training.voltage_pu[held_rows] - center[None, :]) / scale[None, :])
    if (
        spectral.array_sha256(fit) != meta["graph_fit_signal_sha256"]
        or not np.array_equal(held, artifact["X_raw"])
        or not np.array_equal(
            training.timestamps_us[held_rows].astype("datetime64[us]"), artifact["dates"]
        )
    ):
        raise MechanismError("SimBench fit/held signals or dates differ from the mechanism graph")
    collapsed, _ = sim_guidance._collapsed_normalized_laplacian(artifact)
    return MechanismInputs(
        collapsed.operator,
        fit,
        held,
        {
            "scale_id": sim_graph.SCALE_ID,
            "graph_identity_sha256": meta["graph_identity_sha256"],
            "training_manifest_identity_kind": "manifest_sha256",
            "training_manifest_identity_sha256": training.manifest["manifest_sha256"],
            "fit_rows": fit_bounds,
            "held_rows": held_bounds,
            "layer_keys": list(sim_guidance.LAYER_KEYS),
            "preprocessing": "earlier_block_per_bus_voltage_mean_and_population_std",
            "node_universe": "fixed_training_boundary_bus_set",
        },
    )


def analyze_mechanism(
    operator: Any, fit_signal: np.ndarray, held_signal: np.ndarray, *, epsilon: float = 0.05
) -> dict[str, Any]:
    """Freeze K from fit data, then evaluate held energy in that same node basis."""
    fit, held = np.asarray(fit_signal), np.asarray(held_signal)
    if (
        fit.ndim != 2
        or held.ndim != 2
        or fit.shape[1] != held.shape[1]
        or min(fit.shape) == 0
        or held.shape[0] == 0
        or fit.dtype != np.float64
        or held.dtype != np.float64
        or not np.isfinite(fit).all()
        or not np.isfinite(held).all()
    ):
        raise MechanismError("fit/held signals must be finite float64 time-by-node matrices")
    n = fit.shape[1]
    basis = spectral.compute_low_frequency_basis(operator, solver="dense", dense_limit=n)
    # Per-block centering follows the existing spectral-energy convention.  The
    # held mean removes a block level only: it cannot alter the graph, basis or K.
    fit_centered = fit - fit.mean(axis=0, keepdims=True)
    fit_curve = spectral.spectral_energy_curve(
        fit_centered, basis, epsilon=epsilon, operator=operator, audit_dense_limit=n
    )
    held_centered = held - held.mean(axis=0, keepdims=True)
    held_total = float(np.einsum("ij,ij->", held_centered, held_centered))
    if not np.isfinite(held_total) or held_total <= 0.0:
        raise MechanismError("held training block has zero or invalid centered energy")
    coefficients = held_centered @ basis.eigenvectors
    held_modal = np.einsum("ij,ij->j", coefficients, coefficients)
    held_cumulative = np.cumsum(held_modal, dtype=np.float64)
    if not np.isclose(held_cumulative[-1], held_total, rtol=1e-8, atol=1e-8):
        raise MechanismError("held projection violates complete-basis Parseval equality")
    ends = fit_curve.certified_block_ends
    held_fraction = np.asarray([held_cumulative[end - 1] / held_total for end in ends])
    held_fraction[-1] = 1.0  # Complete symmetric basis, with Parseval checked above.
    projector_errors = fit_curve.block_projector_error_bounds
    held_lower = np.maximum(0.0, held_fraction - projector_errors)
    held_upper = np.minimum(1.0, held_fraction + projector_errors)
    k = fit_curve.K_op
    position = ends.index(k) if k is not None else None
    return {
        "schema": SCHEMA,
        "node_count": n,
        "fit_observation_count": fit.shape[0],
        "held_training_observation_count": held.shape[0],
        "epsilon": float(epsilon),
        "fit_K_op": k,
        "fit_K_resolved": fit_curve.resolved,
        "analysis_scope": "centered_training_block_energy_not_mean_shift_or_service_performance",
        "centering": "each_training_block_per_node_mean_removed_for_energy_only",
        "fit_energy_total": fit_curve.energy_total,
        "held_energy_total": held_total,
        "certified_block_ends": list(ends),
        "fit_captured_energy_fraction": (
            fit_curve.block_cumulative_energy / fit_curve.energy_total
        ).tolist(),
        "fit_tail_energy_fraction": (fit_curve.block_tail_energy / fit_curve.energy_total).tolist(),
        "fit_captured_energy_fraction_lower": (
            fit_curve.block_captured_energy_lower_bounds / fit_curve.energy_total
        ).tolist(),
        "fit_captured_energy_fraction_upper": (
            fit_curve.block_captured_energy_upper_bounds / fit_curve.energy_total
        ).tolist(),
        "held_captured_energy_fraction": held_fraction.tolist(),
        "held_tail_energy_fraction": (1.0 - held_fraction).tolist(),
        "held_captured_energy_fraction_lower": held_lower.tolist(),
        "held_captured_energy_fraction_upper": held_upper.tolist(),
        "held_captured_fraction_at_fit_K": None
        if position is None
        else float(held_fraction[position]),
        "held_lower_fraction_at_fit_K": None if position is None else float(held_lower[position]),
        "held_meets_energy_target_at_fit_K": None
        if position is None
        else bool(held_lower[position] >= 1.0 - epsilon),
        "maximum_eigenpair_residual": basis.maximum_residual,
        "basis_orthogonality_error": basis.orthogonality_error,
        "eigensolver": basis.solver,
        "spectrum_complete": basis.spectrum_complete,
        "validation_observations_read": False,
        "future_observations_read": False,
    }


def _validate_binding(binding: Mapping[str, Any]) -> None:
    if binding.get("schema") != BINDING_SCHEMA or binding.get("scale_id") not in SYSTEMS:
        raise MechanismError("binding must identify one of the two supported mechanism systems")
    for key in ("graph_artifact", "training_graph_input"):
        if not isinstance(binding.get(key), str) or not Path(binding[key]).is_absolute():
            raise MechanismError(f"binding requires an exact absolute {key} path")
    if Path(binding["training_graph_input"]).name != "training_graph_input":
        raise MechanismError("binding must name the training-only input directory")
    identity_kind = (
        "payload_sha256" if binding["scale_id"] == pems_graph.SCALE_ID else "manifest_sha256"
    )
    if binding.get("training_manifest_identity_kind") != identity_kind:
        raise MechanismError(f"binding requires training manifest identity kind {identity_kind}")
    identity_keys = ["training_manifest_identity_sha256"]
    if binding["scale_id"] == sim_graph.SCALE_ID:
        identity_keys.append("graph_identity_sha256")
    else:
        # The retained PeMS directory has no small graph inventory.  Bind its
        # observed filename prefix, then obtain the full original graph identity
        # through the normal semantic validator during this new calculation.
        prefix = binding.get("graph_identity_prefix")
        if (
            not isinstance(prefix, str)
            or len(prefix) != 16
            or any(c not in "0123456789abcdef" for c in prefix)
            or Path(binding["graph_artifact"]).name
            != f"{pems_graph.SCALE_ID}__mechanism_w1_to_w2__{prefix}.pkl"
        ):
            raise MechanismError("PeMS binding requires its exact observed mechanism filename")
    for key in identity_keys:
        value = binding.get(key)
        if (
            not isinstance(value, str)
            or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)
        ):
            raise MechanismError(f"binding lacks the existing {key}")
    for key in ("fit_rows", "held_rows"):
        value = binding.get(key)
        if not isinstance(value, list) or len(value) != 2 or any(type(v) is not int for v in value):
            raise MechanismError(f"binding requires exact {key} half-open row bounds")
    if binding.get("epsilon") != 0.05:
        raise MechanismError("this work order retains epsilon 0.05")


def load_bound_inputs(binding: Mapping[str, Any]) -> MechanismInputs:
    _validate_binding(binding)
    with Path(binding["graph_artifact"]).open("rb") as handle:
        artifact = pickle.load(handle)  # noqa: S301 - existing project-produced graph
    identity_key = (
        "graph_fingerprint"
        if binding["scale_id"] == pems_graph.SCALE_ID
        else "graph_identity_sha256"
    )
    observed_identity = artifact["meta"].get(identity_key)
    identity_matches = (
        observed_identity == binding["graph_identity_sha256"]
        if binding["scale_id"] == sim_graph.SCALE_ID
        else isinstance(observed_identity, str)
        and observed_identity[:16] == binding["graph_identity_prefix"]
    )
    if not identity_matches:
        raise MechanismError("existing graph identity differs from the supplied binding")
    if binding["scale_id"] == pems_graph.SCALE_ID:
        pems_graph.validate_graph_artifact(artifact)
        result = pems_inputs(
            artifact, pems_graph.load_training_boundary(binding["training_graph_input"])
        )
    else:
        sim_graph.validate_graph_artifact(artifact)
        result = simbench_inputs(
            artifact, sim_graph.load_training_input(binding["training_graph_input"])
        )
    for key in (
        "scale_id",
        "training_manifest_identity_kind",
        "training_manifest_identity_sha256",
        "fit_rows",
        "held_rows",
    ):
        if result.provenance[key] != binding[key]:
            raise MechanismError(f"loaded mechanism inputs differ from the supplied binding: {key}")
    return result


def run(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding-json", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    if not args.run:
        print(
            json.dumps(
                {
                    "action": "plan",
                    "binding_json": str(args.binding_json),
                    "output_directory": str(args.output_directory),
                    "schema": SCHEMA,
                }
            )
        )
        return 0
    host = socket.gethostname().split(".", 1)[0].lower()
    if (
        host not in {f"node{i:03d}" for i in range(1, 7)}
        or os.getuid() != 1004
        or os.getgid() != 1008
    ):
        raise MechanismError("scientific execution requires node001--006 and UID1004/GID1008")
    binding = json.loads(args.binding_json.read_text(encoding="utf-8"))
    _validate_binding(binding)
    # A partial attempt remains occupied, so a scheduler replay cannot recompute.
    args.output_directory.mkdir()
    (args.output_directory / "input_binding.json").write_text(
        json.dumps(binding, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    inputs = load_bound_inputs(binding)
    result = analyze_mechanism(
        inputs.operator, inputs.fit_signal, inputs.held_signal, epsilon=binding["epsilon"]
    )
    result["provenance"] = dict(inputs.provenance)
    with (args.output_directory / "result.json").open("x", encoding="utf-8") as handle:
        json.dump(result, handle, sort_keys=True, allow_nan=False)
        handle.write("\n")
    print(
        json.dumps(
            {
                "status": "complete",
                "fit_K_op": result["fit_K_op"],
                "held_captured_fraction_at_fit_K": result["held_captured_fraction_at_fit_K"],
                "result": str(args.output_directory / "result.json"),
            }
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
