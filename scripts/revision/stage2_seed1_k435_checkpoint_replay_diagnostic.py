"""Replay the published seed-1 k=435 checkpoint without training or file output.

This diagnostic compares two validation inferences from one restored model with
an inference from a second fresh restore. It does not replace the unpublished
k=468 checkpoint or produce a scientific Stage 2 result.
"""

from __future__ import annotations

import argparse
import importlib
import json
import socket
import sys
from pathlib import Path
from typing import Any

import numpy as np
import torch

DECODER_ID = "train_only_graph_support"
MODEL_SEED = 1
K = 435
CHECKPOINT_NAME = "train_only_graph_support_k00435_seed1.checkpoint.pt"


def _difference_summary(
    reference: np.ndarray, comparison: np.ndarray, inputs: Any
) -> dict[str, int | float]:
    left = np.asarray(reference, dtype=np.float64)
    right = np.asarray(comparison, dtype=np.float64)
    if left.shape != right.shape:
        raise ValueError("replayed validation prediction shapes differ")
    absolute = np.abs(left - right)
    scaled = absolute / np.maximum(np.maximum(np.abs(left), np.abs(right)), 1.0)
    row, node = (int(value) for value in np.unravel_index(int(np.argmax(scaled)), scaled.shape))
    return {
        "max_scaled_difference": float(scaled[row, node]),
        "absolute_difference_at_max_scaled": float(absolute[row, node]),
        "validation_row": row,
        "node_index": node,
        "timestamp_us": int(inputs.validation_time_axis[row]),
        "detector_id": int(inputs.node_ids[node]),
    }


def execute_replay(
    *,
    inputs: Any,
    structure: Any,
    checkpoint_bytes: bytes,
    settings: Any,
    worker: Any,
    device: torch.device,
) -> dict[str, Any]:
    """Return scalar comparisons only; keep predictions in memory."""

    worker.configure_determinism(MODEL_SEED)
    deployment = worker.deployment_mask_from_prefix(inputs.complete_ranking, k=K)

    def restore() -> tuple[Any, torch.Tensor, torch.Tensor | None]:
        return worker._restore_checkpoint_model(  # noqa: SLF001
            checkpoint_bytes,
            decoder_id=DECODER_ID,
            model_seed=MODEL_SEED,
            k=K,
            settings=settings,
            structure=structure,
            device=device,
        )

    def predict(model: Any, spectral: torch.Tensor, graph: torch.Tensor | None) -> np.ndarray:
        return worker._predict_validation(  # noqa: SLF001
            model,
            inputs,
            structure,
            deployment,
            settings=settings,
            device=device,
            graph=graph,
            spectral=spectral,
        )

    first_model, first_spectral, first_graph = restore()
    reference = predict(first_model, first_spectral, first_graph)
    same_model = predict(first_model, first_spectral, first_graph)
    fresh_model, fresh_spectral, fresh_graph = restore()
    fresh_restore = predict(fresh_model, fresh_spectral, fresh_graph)
    return {
        "schema": "stage2_seed1_k435_checkpoint_replay_diagnostic_v1",
        "diagnostic_only": True,
        "scientific_result": False,
        "decoder_id": DECODER_ID,
        "model_seed": MODEL_SEED,
        "k": K,
        "comparison_basis": "original_unit_predictions_scaled_by_max_magnitude_or_one",
        "reference_tolerance": worker.RESTORE_SCALED_TOLERANCE,
        "same_model": _difference_summary(reference, same_model, inputs),
        "fresh_model": _difference_summary(reference, fresh_restore, inputs),
        "limitation": "failed_k468_checkpoint_was_not_published",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--training-graph-input", type=Path, required=True)
    parser.add_argument("--validation-visible", type=Path, required=True)
    parser.add_argument("--guidance-npz", type=Path, required=True)
    parser.add_argument("--guidance-manifest", type=Path, required=True)
    parser.add_argument("--normalized-laplacian", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args(argv)
    if socket.gethostname().split(".", 1)[0] != "node007":
        parser.error("checkpoint replay requires node007")
    if torch.cuda.device_count() != 1:
        parser.error("checkpoint replay requires one Slurm-visible GPU")
    if args.checkpoint.name != CHECKPOINT_NAME:
        parser.error(f"checkpoint must be {CHECKPOINT_NAME}")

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
    report = execute_replay(
        inputs=inputs,
        structure=structure,
        checkpoint_bytes=args.checkpoint.read_bytes(),
        settings=settings,
        worker=worker,
        device=torch.device("cuda:0"),
    )
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
