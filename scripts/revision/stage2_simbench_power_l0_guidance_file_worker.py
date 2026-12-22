"""Publish Stage-1 spectral guidance for SimBench power L0 deployment.

This worker accepts the SimBench-specific multilayer graph artifact, constructs
one normalized physical-node Laplacian from the frozen electrical, Pearson,
mutual-information, Granger and temporal layers, and computes its complete
dense symmetric eigensystem.  Spectral energy is measured from the artifact's
training-fitted, analysis-centred voltage signal ``X`` at epsilon 0.05.

Only ``deployment_all_train`` may produce a complete bus placement ranking.
The lower-level spectral analysis also accepts ``mechanism_roll_forward`` for
later stability reporting, but never turns that artifact into a deployment
ranking.  The default command prints a plan without reading inputs.  ``--run``
is restricted to node001--node006 and publishes a new output directory with
``manifest.json`` written last.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp

if __package__ in {None, ""}:
    _repo_root = Path(__file__).resolve().parents[2]
    if str(_repo_root) not in sys.path:
        sys.path.insert(0, str(_repo_root))

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_retention_service_validation as service_contract
from scripts.revision import stage2_simbench_power_l0_multilayer_graph as simbench_graph
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "stage2_simbench_power_l0_stage1_guidance_v1"
SCALE_ID = "simbench_power_L0"
DEPLOYMENT_MODE = "deployment_all_train"
MECHANISM_MODE = "mechanism_roll_forward"
LAYER_KEYS = ("W_electrical", "W_corr", "W_mi", "W_gran", "W_layer5")
GUIDANCE_FILENAME = "guidance.npz"
RANKING_FILENAME = "ranking.npy"
NORMALIZED_LAPLACIAN_FILENAME = "normalized_laplacian.npz"
MANIFEST_FILENAME = "manifest.json"
EPSILON = 0.05
CPU_NODES = frozenset(f"node{index:03d}" for index in range(1, 7))


class GuidanceError(RuntimeError):
    """The SimBench graph, spectral result or publication is invalid."""


class PartialPublicationError(GuidanceError):
    """A new output directory exists but its manifest was not completed."""


@dataclass(frozen=True, slots=True)
class SpectralAnalysis:
    graph_artifact: Mapping[str, Any]
    collapsed: actionable.CollapsedNodeOperator
    basis: actionable.NodeBasis
    curve: actionable.SpectralEnergyCurve
    layer_records: tuple[Mapping[str, Any], ...]


@dataclass(frozen=True, slots=True)
class GuidanceBundle:
    bus_ids: np.ndarray
    low_frequency_basis: np.ndarray
    complete_ranking: np.ndarray
    ranked_bus_ids: np.ndarray
    K_op: int  # noqa: N815 - mathematical notation
    deployable_capacity: int
    normalized_laplacian: sp.csr_matrix
    eigenvalues: np.ndarray
    modal_energy: np.ndarray
    cumulative_energy: np.ndarray
    tail_energy: np.ndarray
    manifest: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class PublishedGuidance:
    guidance: Path
    ranking: Path
    normalized_laplacian: Path
    manifest: Path


def load_published_graph_artifact(path: Path | str) -> Mapping[str, Any]:
    """Load and apply the SimBench-specific graph validator."""

    source = Path(path)
    if not source.is_file():
        raise GuidanceError(f"graph artifact is not a file: {source}")
    try:
        with source.open("rb") as handle:
            artifact = pickle.load(handle)  # noqa: S301 - trusted project artifact
    except (OSError, pickle.PickleError, EOFError) as exc:
        raise GuidanceError("SimBench graph artifact cannot be loaded") from exc
    if not isinstance(artifact, Mapping):
        raise GuidanceError("SimBench graph artifact must contain a mapping")
    try:
        simbench_graph.validate_graph_artifact(artifact)
    except (simbench_graph.GraphError, KeyError, TypeError, ValueError) as exc:
        raise GuidanceError("SimBench graph artifact failed its scientific contract") from exc
    return artifact


def _validate_voltage_semantics(artifact: Mapping[str, Any]) -> None:
    metadata = artifact["meta"]
    preprocessing = metadata.get("signal_preprocessing")
    if not isinstance(preprocessing, Mapping):
        raise GuidanceError("SimBench graph lacks voltage preprocessing metadata")
    expected = {
        "source_signal": "bus_voltage_magnitude_pu",
        "location": "per_bus_graph_fit_mean_voltage_pu",
        "scale": "max(per_bus_graph_fit_population_std_voltage_pu,1e-6)",
        "graph_fit_transform": "(voltage_pu-location)/scale",
        "spectral_analysis_centering": ("subtract_per_bus_analysis_mean_after_standardization"),
        "missing_value_imputation": "none_all_training_values_finite",
    }
    for key, value in expected.items():
        if preprocessing.get(key) != value:
            raise GuidanceError(f"SimBench voltage preprocessing differs for {key}")
    raw = np.asarray(artifact["X_raw"])
    signal = np.asarray(artifact["X"])
    bus_ids = np.asarray(artifact["bus_ids"])
    if (
        bus_ids.dtype != np.int64
        or bus_ids.ndim != 1
        or not np.all(np.diff(bus_ids) > 0)
        or raw.dtype != np.float64
        or raw.ndim != 2
        or raw.shape[1] != bus_ids.size
        or signal.dtype != np.float64
        or signal.shape != raw.shape
        or not np.isfinite(raw).all()
        or not np.array_equal(signal, raw - raw.mean(axis=0, keepdims=True))
    ):
        raise GuidanceError("SimBench bus order or centred voltage signal differs")
    if not np.allclose(signal.mean(axis=0), 0.0, rtol=0.0, atol=2e-12):
        raise GuidanceError("SimBench spectral voltage signal is not analysis-centred")


def _collapsed_normalized_laplacian(
    artifact: Mapping[str, Any],
) -> tuple[actionable.CollapsedNodeOperator, tuple[Mapping[str, Any], ...]]:
    """Apply the existing Laplacian mathematics to the SimBench layer names."""

    node_count = len(artifact["bus_ids"])
    laplacians: list[sp.csr_matrix] = []
    layer_records: list[Mapping[str, Any]] = []
    for key in LAYER_KEYS:
        value = artifact[key]
        if key == "W_layer5":
            if not isinstance(value, (list, tuple)):
                raise GuidanceError("SimBench W_layer5 must contain temporal slices")
            try:
                adjacency, temporal_record = actionable._collapse_layer5_adjacencies(
                    value,
                    mode="stable",
                    symmetry_tolerance=1e-11,
                )
            except (TypeError, ValueError) as exc:
                raise GuidanceError("SimBench temporal layer cannot be collapsed") from exc
            layer_record: Mapping[str, Any] = {
                "logical_layer": key,
                **temporal_record,
            }
        else:
            adjacency = value
            layer_record = {"logical_layer": key, "reducer": "identity"}
        try:
            laplacian = actionable.normalized_laplacian(
                adjacency,
                audit_dense_limit=node_count,
            )
        except (TypeError, ValueError) as exc:
            raise GuidanceError(f"normalized Laplacian failed for {key}") from exc
        laplacians.append(laplacian)
        layer_records.append(
            {
                **layer_record,
                "laplacian_sha256": actionable.sparse_matrix_sha256(laplacian),
            }
        )
    try:
        collapsed = actionable.collapse_node_laplacians(
            laplacians,
            names=LAYER_KEYS,
            audit_dense_limit=node_count,
        )
    except (TypeError, ValueError) as exc:
        raise GuidanceError("SimBench normalized Laplacians cannot be collapsed") from exc
    return collapsed, tuple(layer_records)


def analyze_simbench_spectrum(
    artifact: Mapping[str, Any], *, epsilon: float = EPSILON
) -> SpectralAnalysis:
    """Compute a complete dense spectrum for either formal SimBench graph mode."""

    try:
        simbench_graph.validate_graph_artifact(artifact)
    except (simbench_graph.GraphError, KeyError, TypeError, ValueError) as exc:
        raise GuidanceError("SimBench graph artifact failed validation") from exc
    _validate_voltage_semantics(artifact)
    mode = artifact["meta"].get("artifact_mode")
    if mode not in {DEPLOYMENT_MODE, MECHANISM_MODE}:
        raise GuidanceError("unsupported SimBench graph mode")
    node_count = len(artifact["bus_ids"])
    collapsed, layer_records = _collapsed_normalized_laplacian(artifact)
    try:
        basis = actionable.compute_low_frequency_basis(
            collapsed.operator,
            solver="dense",
            dense_limit=node_count,
        )
        curve = actionable.spectral_energy_curve(
            np.asarray(artifact["X"], dtype=np.float64),
            basis,
            epsilon=epsilon,
            operator=collapsed.operator,
            audit_dense_limit=node_count,
        )
    except (TypeError, ValueError) as exc:
        raise GuidanceError("SimBench dense spectral analysis failed") from exc
    if (
        basis.solver != "dense-eigh"
        or not basis.spectrum_complete
        or not basis.low_frequency_prefix_certified
        or basis.mode_count != node_count
    ):
        raise GuidanceError("SimBench spectral analysis did not produce a complete dense basis")
    return SpectralAnalysis(artifact, collapsed, basis, curve, layer_records)


def _spectral_record(analysis: SpectralAnalysis) -> dict[str, Any]:
    curve = analysis.curve
    basis = analysis.basis
    selected_index = (
        curve.certified_block_ends.index(curve.K_op) if curve.K_op is not None else None
    )
    lower_fraction = (
        float(curve.block_captured_energy_lower_bounds[selected_index] / curve.energy_total)
        if selected_index is not None
        else None
    )
    upper_fraction = (
        float(curve.block_captured_energy_upper_bounds[selected_index] / curve.energy_total)
        if selected_index is not None
        else None
    )
    return {
        "epsilon": curve.epsilon,
        "K_op": curve.K_op,
        "resolved": curve.resolved,
        "K_op_definition": actionable.K_OP_DEFINITION,
        "energy_total": curve.energy_total,
        "captured_spectral_energy_fraction_lower_bound": lower_fraction,
        "captured_spectral_energy_fraction_upper_bound": upper_fraction,
        "certified_eigenspace_block_ends": list(curve.certified_block_ends),
        "cutoff_projector_identity_sha256": curve.projector_identity_sha256,
        "operator_sha256": analysis.collapsed.operator_sha256,
        "graph_sha256": analysis.collapsed.graph_sha256,
        "complete_spectrum": basis.spectrum_complete,
        "eigensolver": basis.solver,
        "maximum_eigenpair_residual": basis.maximum_residual,
        "basis_orthogonality_error": basis.orthogonality_error,
        "operator_audit": asdict(analysis.collapsed.audit),
    }


def _spectral_identity(analysis: SpectralAnalysis, spectral_record: Mapping[str, Any]) -> str:
    artifact = analysis.graph_artifact
    payload = {
        "schema": SCHEMA,
        "scale_id": SCALE_ID,
        "graph_identity_sha256": artifact["meta"]["graph_identity_sha256"],
        "analysis_indices_sha256": actionable.array_sha256(artifact["analysis_indices"]),
        "analysis_signal_sha256": actionable.array_sha256(artifact["X"]),
        "basis_eigenvalues_sha256": analysis.basis.eigenvalues_sha256,
        "basis_eigenvectors_sha256": analysis.basis.eigenvectors_sha256,
        "spectral_result": dict(spectral_record),
    }
    return ranking_core.canonical_sha256(payload)


def _validate_bundle(bundle: GuidanceBundle) -> None:
    n = len(bundle.bus_ids)
    if (
        bundle.bus_ids.dtype != np.int64
        or bundle.bus_ids.shape != (n,)
        or not np.all(np.diff(bundle.bus_ids) > 0)
        or bundle.low_frequency_basis.dtype != np.float64
        or bundle.low_frequency_basis.shape != (n, bundle.K_op)
        or bundle.complete_ranking.dtype != np.int64
        or bundle.complete_ranking.shape != (n,)
        or bundle.ranked_bus_ids.dtype != np.int64
        or not np.array_equal(bundle.ranked_bus_ids, bundle.bus_ids[bundle.complete_ranking])
        or not 1 <= bundle.K_op <= bundle.deployable_capacity <= n
    ):
        raise GuidanceError("SimBench guidance arrays or bus coordinates differ")
    try:
        ranking_core.verify_complete_ranking_result(
            ranking_core.CompleteRankingResult(
                bundle.complete_ranking,
                dict(bundle.manifest["detector_placement"]["ranking_manifest"]),
            ),
            low_frequency_basis=bundle.low_frequency_basis,
        )
    except (KeyError, TypeError, ranking_core.RankingContractError) as exc:
        raise GuidanceError("SimBench complete bus ranking differs") from exc
    if (
        type(bundle.normalized_laplacian) is not sp.csr_matrix
        or bundle.normalized_laplacian.dtype != np.float64
        or bundle.normalized_laplacian.shape != (n, n)
        or actionable.sparse_matrix_sha256(bundle.normalized_laplacian)
        != bundle.manifest["spectral_analysis"]["operator_sha256"]
    ):
        raise GuidanceError("SimBench normalized Laplacian differs")
    for values in (
        bundle.eigenvalues,
        bundle.modal_energy,
        bundle.cumulative_energy,
        bundle.tail_energy,
    ):
        if values.dtype != np.float64 or values.shape != (n,) or not np.isfinite(values).all():
            raise GuidanceError("SimBench spectral curve array differs")


def build_deployment_guidance(
    artifact: Mapping[str, Any], *, epsilon: float = EPSILON
) -> GuidanceBundle:
    """Resolve Stage-1 bandwidth and construct a complete deployment ranking."""

    if artifact.get("meta", {}).get("artifact_mode") != DEPLOYMENT_MODE:
        raise GuidanceError("complete bus ranking requires the deployment_all_train graph artifact")
    analysis = analyze_simbench_spectrum(artifact, epsilon=epsilon)
    if not analysis.curve.resolved or analysis.curve.K_op is None:
        raise GuidanceError("SimBench operational node bandwidth is unresolved")
    k_op = int(analysis.curve.K_op)
    low_frequency_basis = np.ascontiguousarray(
        analysis.basis.eigenvectors[:, :k_op], dtype=np.float64
    )
    bus_ids = np.ascontiguousarray(artifact["bus_ids"], dtype=np.int64)
    analysis_indices = np.ascontiguousarray(artifact["analysis_indices"], dtype=np.int64)
    spectral_record = _spectral_record(analysis)
    spectral_identity = _spectral_identity(analysis, spectral_record)
    identities = ranking_core.TrainingBasisIdentities(
        scale_id=SCALE_ID,
        basis_content_sha256=ranking_core.basis_content_sha256(low_frequency_basis),
        training_partition_sha256=service_contract.index_sha256(
            analysis_indices,
            domain="training_indices_v2",
        ),
        node_order_sha256=ranking_core.array_sha256(
            bus_ids,
            domain="simbench_power_L0_bus_order_v1",
        ),
        graph_sha256=analysis.collapsed.graph_sha256,
        actionable_bandwidth_sha256=spectral_identity,
    )
    try:
        ranking = ranking_core.build_stage1_guided_complete_ranking(
            low_frequency_basis,
            identities=identities,
        )
    except ranking_core.RankingContractError as exc:
        raise GuidanceError("SimBench Stage-1-guided bus ranking failed") from exc
    deployable_capacity = int(ranking.manifest["node_policy"]["deployable_count"])
    ranked_bus_ids = np.ascontiguousarray(bus_ids[ranking.ranking], dtype=np.int64)
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "scientific_scope": ("training_only_voltage_spectral_guidance_for_bus_sensor_placement"),
        "scale_id": SCALE_ID,
        "graph_artifact": {
            "mode": DEPLOYMENT_MODE,
            "graph_identity_sha256": artifact["meta"]["graph_identity_sha256"],
            "training_graph_input_manifest_sha256": artifact["meta"][
                "training_graph_input_manifest_sha256"
            ],
            "layer_keys": list(LAYER_KEYS),
            "layer_records": [dict(record) for record in analysis.layer_records],
            "collapsed_graph_construction": analysis.collapsed.construction_record,
        },
        "voltage_preprocessing": dict(artifact["meta"]["signal_preprocessing"]),
        "spectral_analysis": {
            **spectral_record,
            "identity_sha256": spectral_identity,
        },
        "detector_placement": {
            "coordinate_system": "zero_based_row_index_into_bus_ids",
            "deployable_capacity": deployable_capacity,
            "ranking_manifest": ranking.manifest,
        },
        "artifacts": {
            GUIDANCE_FILENAME: {
                "arrays": {
                    "bus_ids": {"dtype": "int64", "shape": [len(bus_ids)]},
                    "low_frequency_basis": {
                        "dtype": "float64",
                        "shape": [len(bus_ids), k_op],
                    },
                    "complete_ranking": {
                        "dtype": "int64",
                        "shape": [len(bus_ids)],
                    },
                    "ranked_bus_ids": {
                        "dtype": "int64",
                        "shape": [len(bus_ids)],
                    },
                    "K_op": {"dtype": "int64", "shape": []},
                    "deployable_capacity": {"dtype": "int64", "shape": []},
                    "eigenvalues": {"dtype": "float64", "shape": [len(bus_ids)]},
                    "modal_energy": {"dtype": "float64", "shape": [len(bus_ids)]},
                    "cumulative_energy": {
                        "dtype": "float64",
                        "shape": [len(bus_ids)],
                    },
                    "tail_energy": {"dtype": "float64", "shape": [len(bus_ids)]},
                }
            },
            RANKING_FILENAME: {
                "dtype": "int64",
                "shape": [len(bus_ids)],
                "coordinate_system": "zero_based_row_index_into_bus_ids",
            },
            NORMALIZED_LAPLACIAN_FILENAME: {
                "format": "scipy_sparse_npz",
                "dtype": "float64",
                "shape": [len(bus_ids), len(bus_ids)],
                "operator_sha256": analysis.collapsed.operator_sha256,
            },
        },
    }
    bundle = GuidanceBundle(
        bus_ids=bus_ids,
        low_frequency_basis=low_frequency_basis,
        complete_ranking=np.ascontiguousarray(ranking.ranking, dtype=np.int64),
        ranked_bus_ids=ranked_bus_ids,
        K_op=k_op,
        deployable_capacity=deployable_capacity,
        normalized_laplacian=analysis.collapsed.operator,
        eigenvalues=np.ascontiguousarray(analysis.basis.eigenvalues),
        modal_energy=np.ascontiguousarray(analysis.curve.modal_energy),
        cumulative_energy=np.ascontiguousarray(analysis.curve.cumulative_energy),
        tail_energy=np.ascontiguousarray(analysis.curve.tail_energy),
        manifest=manifest,
    )
    _validate_bundle(bundle)
    return bundle


def _write_exclusive(path: Path, writer: Any) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            writer(handle)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def publish_guidance_exclusive(
    output_directory: Path | str, bundle: GuidanceBundle
) -> PublishedGuidance:
    """Publish payloads into one new directory and write the manifest last."""

    _validate_bundle(bundle)
    output = Path(output_directory).absolute()
    if output.exists():
        raise GuidanceError(f"output directory already exists: {output}")
    if not output.parent.is_dir():
        raise GuidanceError("output parent directory does not exist")
    try:
        output.mkdir()
        guidance_path = output / GUIDANCE_FILENAME
        ranking_path = output / RANKING_FILENAME
        laplacian_path = output / NORMALIZED_LAPLACIAN_FILENAME
        manifest_path = output / MANIFEST_FILENAME
        _write_exclusive(
            guidance_path,
            lambda handle: np.savez_compressed(
                handle,
                bus_ids=bundle.bus_ids,
                low_frequency_basis=bundle.low_frequency_basis,
                complete_ranking=bundle.complete_ranking,
                ranked_bus_ids=bundle.ranked_bus_ids,
                K_op=np.asarray(bundle.K_op, dtype=np.int64),
                deployable_capacity=np.asarray(bundle.deployable_capacity, dtype=np.int64),
                eigenvalues=bundle.eigenvalues,
                modal_energy=bundle.modal_energy,
                cumulative_energy=bundle.cumulative_energy,
                tail_energy=bundle.tail_energy,
            ),
        )
        _write_exclusive(
            ranking_path,
            lambda handle: np.save(handle, bundle.complete_ranking, allow_pickle=False),
        )
        _write_exclusive(
            laplacian_path,
            lambda handle: sp.save_npz(handle, bundle.normalized_laplacian, compressed=True),
        )
        _write_exclusive(
            manifest_path,
            lambda handle: handle.write(ranking_core.canonical_json_bytes(bundle.manifest)),
        )
    except BaseException as exc:
        if output.exists():
            raise PartialPublicationError(
                f"partial guidance publication preserved for inspection: {output}"
            ) from exc
        raise
    return PublishedGuidance(
        guidance_path,
        ranking_path,
        laplacian_path,
        manifest_path,
    )


def _verify_cwd() -> None:
    if Path.cwd().resolve() != REPO_ROOT.resolve():
        raise GuidanceError("cwd must be the repository root containing this worker")


def _verify_cpu_node() -> None:
    hostname = socket.gethostname().split(".", 1)[0].lower()
    if hostname not in CPU_NODES:
        raise GuidanceError("guidance execution is restricted to node001--node006")


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-artifact", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--epsilon", type=float, default=EPSILON)
    parser.add_argument("--run", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    _verify_cwd()
    plan = {
        "schema": SCHEMA,
        "action": "run" if args.run else "plan",
        "graph_artifact": str(args.graph_artifact),
        "output_directory": str(args.output_directory),
        "epsilon": args.epsilon,
        "eigensolver": "complete_dense_symmetric",
        "layer_keys": list(LAYER_KEYS),
        "output_filenames": [
            GUIDANCE_FILENAME,
            RANKING_FILENAME,
            NORMALIZED_LAPLACIAN_FILENAME,
            MANIFEST_FILENAME,
        ],
    }
    if not args.run:
        print(json.dumps(plan, sort_keys=True), flush=True)
        return 0
    _verify_cpu_node()
    if args.output_directory.exists():
        raise GuidanceError(f"output directory already exists: {args.output_directory}")
    artifact = load_published_graph_artifact(args.graph_artifact)
    bundle = build_deployment_guidance(artifact, epsilon=args.epsilon)
    published = publish_guidance_exclusive(args.output_directory, bundle)
    result = {
        **plan,
        "K_op": bundle.K_op,
        "deployable_capacity": bundle.deployable_capacity,
        "node_count": len(bundle.bus_ids),
        "published": {
            "guidance": str(published.guidance),
            "ranking": str(published.ranking),
            "normalized_laplacian": str(published.normalized_laplacian),
            "manifest": str(published.manifest),
        },
    }
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(argv)
    except PartialPublicationError as exc:
        print(
            json.dumps(
                {
                    "status": "partial",
                    "error": str(exc),
                    "write_performed": "UNKNOWN_OR_PARTIAL",
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        return 3
    except GuidanceError as exc:
        print(
            json.dumps(
                {"status": "blocked", "error": str(exc), "write_performed": False},
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
