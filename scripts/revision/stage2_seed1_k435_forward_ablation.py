"""No-training, one-batch forward repeat for the seed-1 k=435 graph checkpoint.

Sparse and dense supports are separate conditions; only repeats within each
condition are compared. Nothing is written except a small JSON line on stdout.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import socket
import sys
from pathlib import Path
from typing import Any

import numpy as np
import torch

DECODER_ID = "train_only_graph_support"
MODEL_SEED = 1
K = 435
TARGET_ROW = 1200
CHECKPOINT_NAME = "train_only_graph_support_k00435_seed1.checkpoint.pt"


def _repeat_summary(left: np.ndarray, right: np.ndarray) -> dict[str, float | bool]:
    if left.shape != right.shape or left.dtype != right.dtype:
        raise ValueError("repeated forward outputs differ in shape or dtype")
    if not np.all(np.isfinite(left)) or not np.all(np.isfinite(right)):
        raise ValueError("repeated forward outputs contain non-finite values")
    a = left.astype(np.float64, copy=False)
    b = right.astype(np.float64, copy=False)
    scaled = np.abs(a - b) / np.maximum(np.maximum(np.abs(a), np.abs(b)), 1.0)
    return {
        "max_scaled_difference": float(np.max(scaled)),
        "bitwise_equal": left.tobytes(order="C") == right.tobytes(order="C"),
    }


def execute_ablation(
    *,
    inputs: Any,
    structure: Any,
    checkpoint_bytes: bytes,
    settings: Any,
    worker: Any,
    device: torch.device,
    isolate_graph_mm: bool = False,
) -> dict[str, Any]:
    """Restore once and compare two repeated forwards per graph representation."""

    worker.configure_determinism(MODEL_SEED)
    if TARGET_ROW >= len(inputs.validation_time_axis):
        raise ValueError("validation input does not contain row 1200")
    deployment = worker.deployment_mask_from_prefix(inputs.complete_ranking, k=K)
    model, spectral, sparse_graph = worker._restore_checkpoint_model(  # noqa: SLF001
        checkpoint_bytes,
        decoder_id=DECODER_ID,
        model_seed=MODEL_SEED,
        k=K,
        settings=settings,
        structure=structure,
        device=device,
    )
    if sparse_graph is None or not sparse_graph.is_sparse:
        raise ValueError("restored graph support is not sparse COO")
    dense_graph = sparse_graph.to_dense()
    batch_start = (TARGET_ROW // settings.batch_size) * settings.batch_size
    rows = np.arange(
        batch_start,
        min(batch_start + settings.batch_size, len(inputs.validation_time_axis)),
        dtype=np.int64,
    )
    values, available, times = worker._window_batch(  # noqa: SLF001
        inputs.validation_model_input_z,
        inputs.validation_observation_mask,
        structure.time_features_validation,
        structure.validation_windows,
        rows,
        deployment,
    )
    measurements = torch.as_tensor(values, dtype=torch.float32, device=device)
    availability = torch.as_tensor(available, dtype=torch.bool, device=device)
    deployed = torch.as_tensor(deployment, dtype=torch.bool, device=device)
    time_features = torch.as_tensor(times, dtype=torch.float32, device=device)
    model.eval()

    def predict(graph: torch.Tensor) -> np.ndarray:
        with torch.no_grad():
            normalized = model(
                measurements, availability, deployed, time_features, spectral, graph
            )[:, -1, :].cpu().numpy()
        return worker._inverse_original(  # noqa: SLF001
            normalized,
            center=inputs.training_center_transformed,
            scale=inputs.training_scale_transformed,
        )

    sparse_first, sparse_second = predict(sparse_graph), predict(sparse_graph)
    dense_first, dense_second = predict(dense_graph), predict(dense_graph)
    report: dict[str, Any] = {
        "schema": "stage2_seed1_k435_forward_ablation_v1",
        "diagnostic_only": True,
        "model_seed": MODEL_SEED,
        "k": K,
        "target_validation_row": TARGET_ROW,
        "batch_start": batch_start,
        "batch_size": len(rows),
        "comparison_basis": "within_condition_original_units_scaled_by_max_magnitude_or_one",
        "sparse_coo": _repeat_summary(sparse_first, sparse_second),
        "dense_support": _repeat_summary(dense_first, dense_second),
    }
    if isolate_graph_mm:
        graph_module = importlib.import_module(
            "sensingcompress.nn.causal_graph_temporal_transformer"
        )
        with torch.no_grad():
            batch, steps, nodes = measurements.shape
            deployed_expanded = (
                deployed.to(measurements.dtype)
                .view(1, 1, nodes)
                .expand(batch, steps, nodes)
                .unsqueeze(-1)
            )
            projected_input = torch.cat(
                (
                    measurements.unsqueeze(-1),
                    availability.to(measurements.dtype).unsqueeze(-1),
                    deployed_expanded,
                    time_features[:, :, None, :].expand(batch, steps, nodes, -1),
                    spectral[None, None, :, :].expand(batch, steps, nodes, -1),
                ),
                dim=-1,
            )
            hidden = model.input_projection(projected_input)

            def graph_mm(graph: torch.Tensor) -> np.ndarray:
                return graph_module.sparse_graph_mm(graph, hidden).cpu().numpy()

            sparse_a, sparse_b = graph_mm(sparse_graph), graph_mm(sparse_graph)
            dense_a, dense_b = graph_mm(dense_graph), graph_mm(dense_graph)
        report["isolated_graph_mm"] = {
            "comparison_basis": "within_condition_hidden_float32_scaled_by_max_magnitude_or_one",
            "sparse_coo": _repeat_summary(sparse_a, sparse_b),
            "dense_support": _repeat_summary(dense_a, dense_b),
        }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--training-graph-input", type=Path, required=True)
    parser.add_argument("--validation-visible", type=Path, required=True)
    parser.add_argument("--guidance-npz", type=Path, required=True)
    parser.add_argument("--guidance-manifest", type=Path, required=True)
    parser.add_argument("--normalized-laplacian", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--isolate-graph-mm", action="store_true")
    args = parser.parse_args(argv)
    if socket.gethostname().split(".", 1)[0] != "node007":
        parser.error("forward ablation requires node007")
    if (
        not os.environ.get("SLURM_JOB_ID")
        or not os.environ.get("CUDA_VISIBLE_DEVICES")
        or not torch.cuda.is_available()
        or torch.cuda.device_count() != 1
    ):
        parser.error("forward ablation requires one Slurm-visible GPU")
    if args.checkpoint.name != CHECKPOINT_NAME:
        parser.error(f"checkpoint must be {CHECKPOINT_NAME}")
    source_worker = (
        args.source_root / "scripts/revision/stage2_train_only_transformer_file_worker.py"
    )
    if not source_worker.is_file():
        parser.error("source root lacks the pinned Transformer worker")

    sys.path.insert(0, str(args.source_root))
    input_core = importlib.import_module(
        "scripts.revision.stage2_train_only_sample_lmmse_file_worker"
    )
    worker = importlib.import_module("scripts.revision.stage2_train_only_transformer_file_worker")
    inputs = input_core.load_inputs(
        args.training_graph_input,
        args.validation_visible,
        args.guidance_npz,
        args.guidance_manifest,
    )
    settings = worker.TrainingSettings()
    structure = worker.prepare_structure(
        inputs,
        decoder_id=DECODER_ID,
        settings=settings,
        guidance_manifest_path=args.guidance_manifest,
        normalized_laplacian_path=args.normalized_laplacian,
    )
    report = execute_ablation(
        inputs=inputs,
        structure=structure,
        checkpoint_bytes=args.checkpoint.read_bytes(),
        settings=settings,
        worker=worker,
        device=torch.device("cuda:0"),
        isolate_graph_mm=args.isolate_graph_mm,
    )
    print(json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
