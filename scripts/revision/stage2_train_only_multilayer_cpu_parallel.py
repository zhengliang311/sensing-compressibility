"""Run the Stage-2 multilayer dependence shards in local CPU processes.

This is a drop-in execution wrapper around ``stage2_train_only_multilayer_v2``.
It keeps that module's input, graph, metadata, and publication semantics, but
computes its six mutual-information and six Granger target shards concurrently.
The command-line write path is restricted to the CPU hosts node001--node006.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import socket
import sys
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# The dedicated runner must set these before NumPy, SciPy, or scikit-learn is
# imported.  Each process therefore owns one native numerical thread.
for _thread_variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_thread_variable] = "1"

if __package__ in {None, ""}:
    _repo_root = Path(__file__).resolve().parents[2]
    if str(_repo_root) not in sys.path:
        sys.path.insert(0, str(_repo_root))

import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402

from scripts.revision import stage2_train_only_multilayer_v2 as builder  # noqa: E402

CPU_NODES = frozenset(f"node00{index}" for index in range(1, 7))
SHARD_COUNT = 6
DEFAULT_PROCESS_COUNT = 2 * SHARD_COUNT
LAYERS = ("mutual_information", "granger")


@dataclass(frozen=True, slots=True)
class DependenceContext:
    mode: str
    detector_ids: np.ndarray
    fit_signal: np.ndarray
    candidates: tuple[np.ndarray, ...]
    upstream: Mapping[str, str]
    plans: Mapping[str, tuple[builder.TargetShard, ...]]
    graph_policy: builder.GraphPolicy


_WORKER_CONTEXT: DependenceContext | None = None


def _algorithm_policy(layer: str, policy: builder.GraphPolicy) -> dict[str, Any]:
    if layer == "mutual_information":
        return {
            "estimator": "sklearn_mutual_info_regression_ksg_average_both_directions",
            "neighbors": policy.mi_neighbors,
            "random_state": 0,
        }
    if layer == "granger":
        return {
            "test": "pairwise_linear_f_test_with_intercept",
            "lag": policy.granger_lag,
            "multiple_testing": "global_bh_deferred_to_exact_shard_merge",
        }
    raise builder.ContractError(f"unsupported dependence layer {layer!r}")


def build_dependence_context(
    boundary: builder.TrainingBoundary,
    *,
    mode: str,
    graph_policy: builder.GraphPolicy,
    physical_policy: builder.PhysicalPolicy,
) -> DependenceContext:
    """Reproduce the serial builder's dependence inputs without graph duplication."""

    if mode not in builder.MODES:
        raise builder.ContractError(f"unsupported artifact mode {mode!r}")
    graph_policy.validate()
    physical_policy.validate()
    builder.validate_boundary_semantics(boundary)
    arrays = boundary.arrays
    detector_ids = np.ascontiguousarray(arrays["detector_ids.npy"], dtype=np.int64)
    if detector_ids.size < SHARD_COUNT:
        raise builder.ContractError("six target shards require at least six detectors")
    fit_stop = builder.TRAINING_ROWS if mode == "deployment_all_train" else builder.WEEK_ROWS
    fit_rows = np.arange(fit_stop, dtype=np.int64)
    fit_signal, _impute = builder._filled_log_signal(
        arrays["train_target_flow.npy"],
        arrays["train_observation_mask.npy"],
        fit_rows,
        fit_rows,
    )
    road, spatial = builder.build_physical_layers(
        detector_ids,
        arrays["detector_freeway.npy"],
        arrays["detector_direction.npy"],
        arrays["detector_absolute_postmile.npy"],
        arrays["detector_latitude.npy"],
        arrays["detector_longitude.npy"],
        policy=physical_policy,
    )
    candidate_rows, _candidate_identity = builder.candidate_sets(
        fit_signal,
        detector_ids,
        (road, spatial),
        pearson_screen_k=graph_policy.pearson_screen_k,
    )
    candidates = tuple(np.ascontiguousarray(row, dtype=np.int64) for row in candidate_rows)
    upstream: dict[str, str] = {}
    plans: dict[str, tuple[builder.TargetShard, ...]] = {}
    for layer in LAYERS:
        upstream[layer] = builder.dependence_upstream_identity(
            fit_signal,
            detector_ids,
            candidates,
            layer=layer,
            algorithm_policy=_algorithm_policy(layer, graph_policy),
        )
        plans[layer] = builder.make_target_shards(
            detector_ids,
            layer=layer,
            shard_count=SHARD_COUNT,
            upstream_identity_sha256=upstream[layer],
        )
    return DependenceContext(
        mode=mode,
        detector_ids=detector_ids,
        fit_signal=fit_signal,
        candidates=candidates,
        upstream=upstream,
        plans=plans,
        graph_policy=graph_policy,
    )


def _initialize_worker(context: DependenceContext) -> None:
    global _WORKER_CONTEXT
    for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[variable] = "1"
    _WORKER_CONTEXT = context


def _compute_shard(layer: str, shard_index: int) -> builder.DependenceRowShard:
    context = _WORKER_CONTEXT
    if context is None:
        raise RuntimeError("dependence worker was not initialized")
    plan = context.plans[layer][shard_index]
    if layer == "mutual_information":
        return builder.compute_mutual_information_row_shard(
            context.fit_signal,
            context.detector_ids,
            context.candidates,
            plan,
            neighbors=context.graph_policy.mi_neighbors,
            random_state=0,
        )
    return builder.compute_granger_row_shard(
        context.fit_signal,
        context.detector_ids,
        context.candidates,
        plan,
        lag=context.graph_policy.granger_lag,
    )


def _process_context() -> multiprocessing.context.BaseContext:
    # Fork shares the large read-only fit arrays copy-on-write on the Linux CPU
    # nodes.  Spawn keeps the same function testable on Windows workstations.
    return multiprocessing.get_context("fork" if sys.platform.startswith("linux") else "spawn")


def compute_parallel_dependence(
    context: DependenceContext,
    *,
    max_workers: int = DEFAULT_PROCESS_COUNT,
) -> tuple[sp.csr_matrix, sp.csr_matrix, Mapping[str, Any]]:
    """Compute and exactly merge all twelve dependence-row shards."""

    if type(max_workers) is not int or not 1 <= max_workers <= DEFAULT_PROCESS_COUNT:
        raise builder.ContractError("max_workers must lie in [1, 12]")
    jobs = [(layer, index) for layer in LAYERS for index in range(SHARD_COUNT)]
    completed: dict[tuple[str, int], builder.DependenceRowShard] = {}
    with ProcessPoolExecutor(
        max_workers=max_workers,
        mp_context=_process_context(),
        initializer=_initialize_worker,
        initargs=(context,),
    ) as executor:
        futures = {
            executor.submit(_compute_shard, layer, index): (layer, index) for layer, index in jobs
        }
        for future in as_completed(futures):
            completed[futures[future]] = future.result()

    mi_shards = tuple(completed[("mutual_information", index)] for index in range(SHARD_COUNT))
    granger_shards = tuple(completed[("granger", index)] for index in range(SHARD_COUNT))
    mi, _mi_audit = builder.merge_dependence_row_shards(
        context.detector_ids,
        context.candidates,
        mi_shards,
        layer="mutual_information",
        upstream_identity_sha256=context.upstream["mutual_information"],
        k=context.graph_policy.layer_k,
    )
    granger, granger_audit = builder.merge_dependence_row_shards(
        context.detector_ids,
        context.candidates,
        granger_shards,
        layer="granger",
        upstream_identity_sha256=context.upstream["granger"],
        k=context.graph_policy.layer_k,
        granger_alpha=context.graph_policy.granger_alpha,
    )
    return mi, granger, granger_audit


def _same_candidates(left: Sequence[np.ndarray], right: Sequence[np.ndarray]) -> bool:
    return len(left) == len(right) and all(
        np.array_equal(first, second) for first, second in zip(left, right, strict=True)
    )


def build_graph_artifact_parallel(
    boundary: builder.TrainingBoundary,
    *,
    mode: str,
    graph_policy: builder.GraphPolicy | None = None,
    physical_policy: builder.PhysicalPolicy | None = None,
    max_workers: int = DEFAULT_PROCESS_COUNT,
) -> dict[str, Any]:
    """Build a serial-compatible artifact with process-parallel dependence layers."""

    graph_policy = builder.GraphPolicy() if graph_policy is None else graph_policy
    physical_policy = builder.PhysicalPolicy() if physical_policy is None else physical_policy
    context = build_dependence_context(
        boundary,
        mode=mode,
        graph_policy=graph_policy,
        physical_policy=physical_policy,
    )
    mi, granger, granger_audit = compute_parallel_dependence(context, max_workers=max_workers)
    original_mi = builder.mutual_information_graph
    original_granger = builder.granger_graph

    def parallel_mi(
        signal: np.ndarray,
        detector_ids: np.ndarray,
        candidates: Sequence[np.ndarray],
        *,
        neighbors: int,
        k: int,
        random_state: int = 0,
        shard_count: int = 1,
    ) -> sp.csr_matrix:
        if (
            not np.array_equal(signal, context.fit_signal)
            or not np.array_equal(detector_ids, context.detector_ids)
            or not _same_candidates(candidates, context.candidates)
            or (neighbors, k, random_state, shard_count)
            != (graph_policy.mi_neighbors, graph_policy.layer_k, 0, SHARD_COUNT)
        ):
            raise builder.ContractError("serial builder requested different MI inputs")
        return mi.copy()

    def parallel_granger(
        signal: np.ndarray,
        detector_ids: np.ndarray,
        candidates: Sequence[np.ndarray],
        *,
        lag: int,
        alpha: float,
        k: int | None = None,
        shard_count: int = 1,
    ) -> tuple[sp.csr_matrix, Mapping[str, Any]]:
        if (
            not np.array_equal(signal, context.fit_signal)
            or not np.array_equal(detector_ids, context.detector_ids)
            or not _same_candidates(candidates, context.candidates)
            or (lag, alpha, k, shard_count)
            != (
                graph_policy.granger_lag,
                graph_policy.granger_alpha,
                graph_policy.layer_k,
                SHARD_COUNT,
            )
        ):
            raise builder.ContractError("serial builder requested different Granger inputs")
        return granger.copy(), dict(granger_audit)

    builder.mutual_information_graph = parallel_mi
    builder.granger_graph = parallel_granger
    try:
        artifact = builder.build_graph_artifact(
            boundary,
            mode=mode,
            graph_policy=graph_policy,
            physical_policy=physical_policy,
        )
    finally:
        builder.mutual_information_graph = original_mi
        builder.granger_graph = original_granger
    builder.validate_graph_artifact(artifact)
    return artifact


def _self_sha256() -> str:
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _builder_sha256() -> str:
    return hashlib.sha256(Path(builder.__file__).read_bytes()).hexdigest()


def _require_cpu_host() -> None:
    hostname = socket.gethostname().split(".", 1)[0].lower()
    if hostname not in CPU_NODES:
        raise builder.ContractError("write execution is restricted to node001-node006")


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--expected-self-sha256")
    parser.add_argument("--expected-builder-sha256")
    parser.add_argument("--expected-input-manifest-sha256")
    return parser


def _emit_json(payload: Mapping[str, Any]) -> None:
    print(json.dumps(dict(payload), sort_keys=True), flush=True)


def run(argv: Sequence[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    mutation_intent = False
    try:
        if args.write:
            _require_cpu_host()
        boundary = builder.load_training_boundary(args.training_graph_input)
        if not args.write:
            _emit_json(
                {
                    "event": "stage2_train_only_multilayer_v2_verified_plan",
                    "artifact_modes": list(builder.MODES),
                    "file_count": len(builder.TRAINING_ARRAY_NAMES) + 1,
                    "manifest_sha256": boundary.manifest_file_sha256,
                    "scientific_computation_performed": False,
                    "write_performed": False,
                }
            )
            return 0
        expected_self = builder._require_sha256(args.expected_self_sha256, "expected self identity")
        if _self_sha256() != expected_self:
            raise builder.ContractError("runner differs from the caller-reviewed identity")
        expected_builder = builder._require_sha256(
            args.expected_builder_sha256, "expected serial builder identity"
        )
        if _builder_sha256() != expected_builder:
            raise builder.ContractError("serial builder differs from the caller-reviewed identity")
        expected_manifest = builder._require_sha256(
            args.expected_input_manifest_sha256,
            "expected training input manifest identity",
        )
        if boundary.manifest_file_sha256 != expected_manifest:
            raise builder.ContractError(
                "training input manifest differs from the caller-reviewed identity"
            )
        if args.output_directory is None:
            raise builder.ContractError("--write requires --output-directory")
        outputs: list[dict[str, str]] = []
        for mode in builder.MODES:
            artifact = build_graph_artifact_parallel(boundary, mode=mode)
            mutation_intent = True
            path = builder.publish_artifact_exclusive(args.output_directory, artifact)
            outputs.append(
                {
                    "mode": mode,
                    "graph_fingerprint": artifact["meta"]["graph_fingerprint"],
                    "path": str(path),
                }
            )
        _emit_json(
            {
                "event": "stage2_train_only_multilayer_v2_complete",
                "outputs": outputs,
                "write_performed": True,
            }
        )
        return 0
    except BaseException as exc:
        if mutation_intent and not isinstance(exc, builder.PartialArtifactError):
            exc = builder.PartialArtifactError(
                "dual-artifact publication is UNKNOWN_OR_PARTIAL; do not retry"
            )
        event = "stage2_train_only_multilayer_v2_blocked"
        if isinstance(exc, builder.PartialArtifactError):
            event = "stage2_train_only_multilayer_v2_unknown_or_partial"
        try:
            _emit_json({"event": event, "error_type": type(exc).__name__})
        except BaseException:
            pass
        return 2


__all__ = [
    "CPU_NODES",
    "DEFAULT_PROCESS_COUNT",
    "DependenceContext",
    "SHARD_COUNT",
    "build_dependence_context",
    "build_graph_artifact_parallel",
    "compute_parallel_dependence",
    "make_parser",
    "run",
]


if __name__ == "__main__":
    sys.exit(run())
