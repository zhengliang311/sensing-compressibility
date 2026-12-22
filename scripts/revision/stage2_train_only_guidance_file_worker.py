"""Materialize compact training-only spectral guidance for Stage 2.

The worker joins the published multilayer graph artifact, its exact
``training_graph_input`` closure, the actionable node-bandwidth analysis, and
the Stage 1-guided detector-ranking rule.  It emits a compact low-frequency
basis and a complete detector ranking for downstream reconstruction workers.

The default command only prints the proposed calculation.  ``--run`` performs
the local calculation; scientific use is intended for a CPU node on the HPC
system.  The output directory must not already exist.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_retention_service_validation as service_contract
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_train_only_multilayer_v2 as multilayer

SCHEMA = "stage2_train_only_guidance_bundle_v1"
GUIDANCE_FILENAME = "guidance.npz"
RANKING_FILENAME = "complete_ranking.npy"
MANIFEST_FILENAME = "manifest.json"
NORMALIZED_LAPLACIAN_FILENAME = "normalized_laplacian.npz"
DEPLOYMENT_ARTIFACT_MODE = "deployment_all_train"
NODE_INDEX_COORDINATE = "zero_based_row_index_into_node_ids"


class GuidanceError(RuntimeError):
    """The training-only guidance inputs or output violate their contract."""


@dataclass(frozen=True, slots=True)
class GuidanceBundle:
    """Compact arrays and scientific metadata consumed by Stage 2 workers."""

    node_ids: np.ndarray
    low_frequency_basis: np.ndarray
    complete_ranking: np.ndarray
    ranked_node_ids: np.ndarray
    K_op: int  # noqa: N815 - mathematical notation
    deployable_capacity: int
    normalized_laplacian: sp.csr_matrix
    manifest: dict[str, Any]

    def __post_init__(self) -> None:
        arrays = {
            "node_ids": (self.node_ids, np.dtype(np.int64), 1),
            "low_frequency_basis": (self.low_frequency_basis, np.dtype(np.float64), 2),
            "complete_ranking": (self.complete_ranking, np.dtype(np.int64), 1),
            "ranked_node_ids": (self.ranked_node_ids, np.dtype(np.int64), 1),
        }
        for name, (value, dtype, ndim) in arrays.items():
            array = np.array(value, dtype=dtype, order="C", copy=True)
            if array.ndim != ndim:
                raise GuidanceError(f"{name} has the wrong number of dimensions")
            array.setflags(write=False)
            object.__setattr__(self, name, array)
        n_nodes = len(self.node_ids)
        if n_nodes == 0 or not np.all(np.diff(self.node_ids) > 0):
            raise GuidanceError("node_ids must be non-empty, unique, and increasing")
        if type(self.K_op) is not int or not 1 <= self.K_op <= n_nodes:
            raise GuidanceError("K_op must be an integer in [1, N]")
        if self.low_frequency_basis.shape != (n_nodes, self.K_op):
            raise GuidanceError("low_frequency_basis shape must be (N, K_op)")
        try:
            validated_ranking = ranking_core.validate_complete_ranking(
                self.complete_ranking,
                n_nodes=n_nodes,
            )
        except ranking_core.RankingContractError as exc:
            raise GuidanceError("complete_ranking is not a permutation of node indices") from exc
        if not np.array_equal(self.ranked_node_ids, self.node_ids[validated_ranking]):
            raise GuidanceError("ranked_node_ids does not match node_ids[complete_ranking]")
        if (
            type(self.deployable_capacity) is not int
            or not self.K_op <= self.deployable_capacity <= n_nodes
        ):
            raise GuidanceError("deployable_capacity must lie in [K_op, N]")
        if (
            type(self.normalized_laplacian) is not sp.csr_matrix
            or self.normalized_laplacian.dtype != np.dtype(np.float64)
            or self.normalized_laplacian.shape != (n_nodes, n_nodes)
        ):
            raise GuidanceError("normalized_laplacian must be an N-by-N float64 CSR matrix")


@dataclass(frozen=True, slots=True)
class PublishedGuidance:
    guidance: Path
    ranking: Path
    normalized_laplacian: Path
    manifest: Path


def load_published_graph_artifact(path: Path | str) -> Mapping[str, Any]:
    """Load one project-produced pickle and apply the existing full validator."""

    artifact_path = Path(path)
    if not artifact_path.is_file():
        raise GuidanceError(f"graph artifact is not a file: {artifact_path}")
    try:
        with artifact_path.open("rb") as stream:
            artifact = pickle.load(stream)  # noqa: S301 - trusted project artifact
    except (OSError, pickle.PickleError, EOFError) as exc:
        raise GuidanceError("graph artifact could not be loaded") from exc
    if not isinstance(artifact, Mapping):
        raise GuidanceError("graph artifact must contain a mapping")
    try:
        multilayer.validate_graph_artifact(artifact)
    except (multilayer.ContractError, KeyError, TypeError, ValueError) as exc:
        raise GuidanceError("graph artifact failed its scientific contract") from exc
    if artifact["meta"].get("artifact_mode") != DEPLOYMENT_ARTIFACT_MODE:
        raise GuidanceError(
            "detector-placement guidance requires the deployment_all_train graph artifact"
        )
    return artifact


def _training_signal_from_boundary(
    boundary: multilayer.TrainingBoundary,
    graph_artifact: Mapping[str, Any],
) -> tuple[np.ndarray, np.ndarray]:
    """Reconstruct the graph artifact's model signal from training target/mask arrays."""

    metadata = graph_artifact["meta"]
    if metadata.get("training_graph_input_manifest_sha256") != boundary.manifest_file_sha256:
        raise GuidanceError("graph artifact and training graph input refer to different manifests")
    if (
        metadata.get("training_graph_input_manifest_payload_sha256")
        != boundary.manifest_payload_sha256
    ):
        raise GuidanceError("graph artifact and training graph input payload identities differ")

    node_ids = np.asarray(graph_artifact["detector_ids"])
    boundary_ids = boundary.arrays["detector_ids.npy"]
    if not np.array_equal(node_ids, boundary_ids):
        raise GuidanceError("graph artifact and training graph input use different detector order")

    fit_rows = np.asarray(graph_artifact["graph_fit_indices"], dtype=np.int64)
    analysis_rows = np.asarray(graph_artifact["train_indices"], dtype=np.int64)
    target = boundary.arrays["train_target_flow.npy"]
    observation_mask = boundary.arrays["train_observation_mask.npy"]
    try:
        training_model_signal, _impute = multilayer._filled_log_signal(
            target,
            observation_mask,
            fit_rows,
            analysis_rows,
        )
    except (multilayer.ContractError, IndexError, TypeError, ValueError) as exc:
        raise GuidanceError("training target/mask could not reproduce the graph signal") from exc
    return training_model_signal, np.ascontiguousarray(analysis_rows, dtype=np.int64)


def _detector_ids_to_indices(
    values: Sequence[int] | np.ndarray,
    *,
    node_ids: np.ndarray,
    label: str,
) -> np.ndarray:
    raw = np.asarray(values)
    if raw.size == 0:
        return np.empty(0, dtype=np.int64)
    if raw.ndim != 1 or raw.dtype.kind not in "iu" or raw.dtype.kind == "b":
        raise GuidanceError(f"{label} detector IDs must be a one-dimensional integer vector")
    requested = raw.astype(np.int64, copy=False)
    if len(np.unique(requested)) != len(requested):
        raise GuidanceError(f"{label} detector IDs contain duplicates")
    lookup = {int(detector_id): index for index, detector_id in enumerate(node_ids)}
    missing = sorted(
        int(detector_id) for detector_id in requested if int(detector_id) not in lookup
    )
    if missing:
        raise GuidanceError(f"{label} detector IDs are outside the graph node set: {missing}")
    return np.asarray([lookup[int(detector_id)] for detector_id in requested], dtype=np.int64)


def _actionable_bandwidth_record(
    result: actionable.ActionableBandwidthResult,
) -> dict[str, Any]:
    if result.K_op is None or not result.resolved:
        raise GuidanceError("actionable node bandwidth is unresolved")
    try:
        block_index = result.certified_block_ends.index(result.K_op)
    except ValueError as exc:
        raise GuidanceError("K_op is not a certified eigenspace-block endpoint") from exc
    lower_fraction = float(
        result.block_captured_energy_lower_bounds[block_index] / result.energy_total
    )
    upper_fraction = float(
        result.block_captured_energy_upper_bounds[block_index] / result.energy_total
    )
    next_eigenvalue = (
        float(result.basis.eigenvalues[result.K_op])
        if result.K_op < result.basis.mode_count
        else None
    )
    return {
        "schema": actionable.CONTRACT,
        "K_op": result.K_op,
        "K_op_definition": actionable.K_OP_DEFINITION,
        "epsilon": result.epsilon,
        "node_count": result.node_count,
        "training_observation_count": result.training_observation_count,
        "captured_spectral_energy_fraction_lower_bound": lower_fraction,
        "captured_spectral_energy_fraction_upper_bound": upper_fraction,
        "operator_sha256": result.operator_sha256,
        "graph_sha256": result.graph_sha256,
        "cutoff_projector_identity_sha256": result.projector_identity_sha256,
        "maximum_eigenpair_residual": result.basis.maximum_residual,
        "eigensolver": result.basis.solver,
        "spectral_boundary_evidence": {
            "low_frequency_mode_count": result.K_op,
            "cutoff_eigenvalue": float(result.basis.eigenvalues[result.K_op - 1]),
            "next_eigenvalue": next_eigenvalue,
            "count_method": "complete_symmetric_eigensolve",
            "spectrum_complete": result.basis.spectrum_complete,
            "low_frequency_prefix_certified": (result.basis.low_frequency_prefix_certified),
            "operator_sha256": result.operator_sha256,
        },
    }


def build_train_only_guidance(
    graph_artifact: Mapping[str, Any],
    training_boundary: multilayer.TrainingBoundary,
    *,
    epsilon: float = 0.05,
    mandatory_detector_ids: Sequence[int] | np.ndarray = (),
    reserved_detector_ids: Sequence[int] | np.ndarray = (),
) -> GuidanceBundle:
    """Compute compact Stage 1 guidance from loader-validated training inputs."""

    metadata = graph_artifact["meta"]
    if metadata.get("artifact_mode") != DEPLOYMENT_ARTIFACT_MODE:
        raise GuidanceError(
            "detector-placement guidance requires the deployment_all_train graph artifact"
        )
    node_ids = np.asarray(graph_artifact["detector_ids"])
    if node_ids.dtype != np.dtype(np.int64) or node_ids.ndim != 1:
        raise GuidanceError("graph detector IDs must be a one-dimensional int64 array")
    training_signal, train_indices = _training_signal_from_boundary(
        training_boundary,
        graph_artifact,
    )
    layer_keys = tuple(metadata["roll_forward"]["formal_mechanism_layer_keys"])
    try:
        bandwidth = actionable.analyze_actionable_node_bandwidth(
            graph_artifact,
            training_signal,
            train_indices,
            epsilon=epsilon,
            layer_keys=layer_keys,
            solver="dense",
            # This worker already requires the complete dense eigensystem for
            # detector placement.  Use the same deterministic dense path for
            # the preceding PSD audit; the default sparse ARPACK extremal
            # check can fail to converge on otherwise valid mid-sized graph
            # Laplacians before the requested dense solve is reached.
            dense_limit=int(node_ids.size),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise GuidanceError("actionable node-bandwidth analysis failed") from exc
    if bandwidth.K_op is None or not bandwidth.resolved:
        raise GuidanceError("actionable node bandwidth is unresolved")
    k_op = int(bandwidth.K_op)
    low_frequency_basis = np.ascontiguousarray(
        bandwidth.basis.eigenvectors[:, :k_op],
        dtype=np.float64,
    )
    mandatory_indices = _detector_ids_to_indices(
        mandatory_detector_ids,
        node_ids=node_ids,
        label="mandatory",
    )
    reserved_indices = _detector_ids_to_indices(
        reserved_detector_ids,
        node_ids=node_ids,
        label="reserved",
    )

    actionable_identity = bandwidth.identity()
    actionable_bandwidth_sha256 = ranking_core.canonical_sha256(actionable_identity)
    identities = ranking_core.TrainingBasisIdentities(
        scale_id=str(metadata["scale_id"]),
        basis_content_sha256=ranking_core.basis_content_sha256(low_frequency_basis),
        training_partition_sha256=service_contract.index_sha256(
            train_indices,
            domain="training_indices_v2",
        ),
        node_order_sha256=str(metadata["detector_ids_sha256"]),
        graph_sha256=bandwidth.graph_sha256,
        actionable_bandwidth_sha256=actionable_bandwidth_sha256,
    )
    try:
        ranking = ranking_core.build_stage1_guided_complete_ranking(
            low_frequency_basis,
            identities=identities,
            mandatory_nodes=mandatory_indices,
            reserved_nodes=reserved_indices,
        )
    except ranking_core.RankingContractError as exc:
        raise GuidanceError("Stage 1-guided detector ranking failed") from exc
    deployable_capacity = int(ranking.manifest["node_policy"]["deployable_count"])
    ranked_node_ids = np.ascontiguousarray(node_ids[ranking.ranking], dtype=np.int64)
    bandwidth_record = _actionable_bandwidth_record(bandwidth)
    collapsed = actionable.collapsed_node_laplacian_from_artifact(
        graph_artifact,
        layer_keys=layer_keys,
        laplacian_type="normalized",
        audit_dense_limit=int(node_ids.size),
    )
    if collapsed.operator_sha256 != bandwidth.operator_sha256:
        raise GuidanceError("reconstructed normalized Laplacian differs from spectral guidance")
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "scientific_scope": "training_only_spectral_guidance_for_detector_placement",
        "scale_id": str(metadata["scale_id"]),
        "graph_artifact": {
            "mode": DEPLOYMENT_ARTIFACT_MODE,
            "graph_fingerprint": str(metadata["graph_fingerprint"]),
            "training_graph_input_manifest_sha256": str(
                metadata["training_graph_input_manifest_sha256"]
            ),
            "layer_keys": list(layer_keys),
        },
        "actionable_bandwidth": {
            **bandwidth_record,
            "identity_sha256": actionable_bandwidth_sha256,
            "identity_preimage": actionable_identity,
        },
        "detector_placement": {
            "coordinate_system": NODE_INDEX_COORDINATE,
            "deployable_capacity": deployable_capacity,
            "mandatory_detector_ids": node_ids[mandatory_indices].tolist(),
            "reserved_detector_ids": node_ids[reserved_indices].tolist(),
            "ranking_manifest": ranking.manifest,
        },
        "artifacts": {
            GUIDANCE_FILENAME: {
                "arrays": {
                    "node_ids": {"dtype": "int64", "shape": [len(node_ids)]},
                    "low_frequency_basis": {
                        "dtype": "float64",
                        "shape": [len(node_ids), k_op],
                    },
                    "complete_ranking": {"dtype": "int64", "shape": [len(node_ids)]},
                    "ranked_node_ids": {"dtype": "int64", "shape": [len(node_ids)]},
                    "K_op": {"dtype": "int64", "shape": []},
                    "deployable_capacity": {"dtype": "int64", "shape": []},
                }
            },
            RANKING_FILENAME: {
                "dtype": "int64",
                "shape": [len(node_ids)],
                "coordinate_system": NODE_INDEX_COORDINATE,
            },
            NORMALIZED_LAPLACIAN_FILENAME: {
                "format": "scipy_sparse_npz",
                "dtype": "float64",
                "shape": [len(node_ids), len(node_ids)],
                "operator_sha256": bandwidth.operator_sha256,
            },
        },
    }
    return GuidanceBundle(
        node_ids=node_ids,
        low_frequency_basis=low_frequency_basis,
        complete_ranking=ranking.ranking,
        ranked_node_ids=ranked_node_ids,
        K_op=k_op,
        deployable_capacity=deployable_capacity,
        normalized_laplacian=collapsed.operator,
        manifest=manifest,
    )


def _write_exclusive(path: Path, writer: Any) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            writer(stream)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def publish_guidance_exclusive(
    output_directory: Path | str,
    bundle: GuidanceBundle,
) -> PublishedGuidance:
    """Write a new guidance directory without replacing any existing object."""

    if not isinstance(bundle, GuidanceBundle):
        raise GuidanceError("bundle must be GuidanceBundle")
    output = Path(output_directory)
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise GuidanceError(f"output directory already exists: {output}") from exc
    guidance_path = output / GUIDANCE_FILENAME
    ranking_path = output / RANKING_FILENAME
    laplacian_path = output / NORMALIZED_LAPLACIAN_FILENAME
    manifest_path = output / MANIFEST_FILENAME
    try:
        _write_exclusive(
            guidance_path,
            lambda stream: np.savez_compressed(
                stream,
                node_ids=bundle.node_ids,
                low_frequency_basis=bundle.low_frequency_basis,
                complete_ranking=bundle.complete_ranking,
                ranked_node_ids=bundle.ranked_node_ids,
                K_op=np.asarray(bundle.K_op, dtype=np.int64),
                deployable_capacity=np.asarray(bundle.deployable_capacity, dtype=np.int64),
            ),
        )
        _write_exclusive(
            ranking_path,
            lambda stream: np.save(stream, bundle.complete_ranking, allow_pickle=False),
        )
        _write_exclusive(
            laplacian_path,
            lambda stream: sp.save_npz(stream, bundle.normalized_laplacian, compressed=True),
        )
        manifest_bytes = ranking_core.canonical_json_bytes(bundle.manifest)
        _write_exclusive(manifest_path, lambda stream: stream.write(manifest_bytes))
    except BaseException as exc:
        raise GuidanceError(f"guidance publication is incomplete; preserve {output}") from exc
    return PublishedGuidance(guidance_path, ranking_path, laplacian_path, manifest_path)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-artifact", type=Path, required=True)
    parser.add_argument("--training-graph-input", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--epsilon", type=float, default=0.05)
    parser.add_argument("--mandatory-detector-id", type=int, action="append", default=[])
    parser.add_argument("--reserved-detector-id", type=int, action="append", default=[])
    parser.add_argument(
        "--run",
        action="store_true",
        help="perform the dense training-only spectral calculation and publish outputs",
    )
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "action": "run" if args.run else "plan",
        "graph_artifact": str(args.graph_artifact),
        "training_graph_input": str(args.training_graph_input),
        "output_directory": str(args.output_directory),
        "epsilon": args.epsilon,
        "eigensolver": "dense_symmetric",
        "mandatory_detector_ids": args.mandatory_detector_id,
        "reserved_detector_ids": args.reserved_detector_id,
        "output_filenames": [
            GUIDANCE_FILENAME,
            RANKING_FILENAME,
            NORMALIZED_LAPLACIAN_FILENAME,
            MANIFEST_FILENAME,
        ],
    }
    if not args.run:
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
        return 0
    if args.output_directory.exists():
        raise GuidanceError(f"output directory already exists: {args.output_directory}")
    graph_artifact = load_published_graph_artifact(args.graph_artifact)
    try:
        boundary = multilayer.load_training_boundary(args.training_graph_input)
    except (multilayer.ContractError, OSError, ValueError) as exc:
        raise GuidanceError("training graph input could not be loaded") from exc
    bundle = build_train_only_guidance(
        graph_artifact,
        boundary,
        epsilon=args.epsilon,
        mandatory_detector_ids=args.mandatory_detector_id,
        reserved_detector_ids=args.reserved_detector_id,
    )
    published = publish_guidance_exclusive(args.output_directory, bundle)
    result = {
        **plan,
        "K_op": bundle.K_op,
        "deployable_capacity": bundle.deployable_capacity,
        "node_count": len(bundle.node_ids),
        "published": {
            "guidance": str(published.guidance),
            "ranking": str(published.ranking),
            "normalized_laplacian": str(published.normalized_laplacian),
            "manifest": str(published.manifest),
        },
    }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(argv)
    except GuidanceError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEPLOYMENT_ARTIFACT_MODE",
    "GUIDANCE_FILENAME",
    "MANIFEST_FILENAME",
    "NORMALIZED_LAPLACIAN_FILENAME",
    "NODE_INDEX_COORDINATE",
    "RANKING_FILENAME",
    "SCHEMA",
    "GuidanceBundle",
    "GuidanceError",
    "PublishedGuidance",
    "build_train_only_guidance",
    "load_published_graph_artifact",
    "main",
    "make_parser",
    "publish_guidance_exclusive",
    "run",
]
