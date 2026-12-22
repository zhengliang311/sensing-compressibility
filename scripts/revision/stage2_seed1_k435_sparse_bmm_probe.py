"""No-training sparse graph-operator probe for the seed-1 k=435 checkpoint.

The restored model supplies one fixed projected validation batch. Only graph
propagation and the candidate sparse-bmm input gradient are exercised. The
sole output is a compact JSON line on stdout.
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


def _comparison(left: torch.Tensor, right: torch.Tensor) -> dict[str, bool | float | None]:
    if left.shape != right.shape or left.dtype != right.dtype or left.dtype != torch.float32:
        raise ValueError("operator results must have matching float32 shape and dtype")
    a, b = left.detach().contiguous(), right.detach().contiguous()
    finite = bool(torch.isfinite(a).all().item() and torch.isfinite(b).all().item())
    return {
        "finite": finite,
        "bitwise_equal": bool(torch.equal(a.view(torch.int32), b.view(torch.int32))),
        "max_scaled_difference": (
            float((torch.abs(a - b) / torch.maximum(torch.maximum(torch.abs(a), torch.abs(b)), torch.ones_like(a))).max().item())
            if finite else None
        ),
    }


def _flatten_hidden(hidden: torch.Tensor) -> torch.Tensor:
    batch, steps, nodes, width = hidden.shape
    return hidden.permute(2, 0, 1, 3).reshape(nodes, batch * steps * width)


def _bmm(graph: torch.Tensor, flat: torch.Tensor) -> torch.Tensor:
    return torch.bmm(graph.unsqueeze(0).coalesce(), flat.unsqueeze(0)).squeeze(0)


def _input_gradient(graph: torch.Tensor, hidden: torch.Tensor) -> torch.Tensor:
    fixed = hidden.detach().clone().requires_grad_(True)
    propagated = _bmm(graph, _flatten_hidden(fixed))
    return torch.autograd.grad(propagated.square().sum(), fixed)[0]


def execute_probe(
    *,
    inputs: Any,
    structure: Any,
    checkpoint_bytes: bytes,
    settings: Any,
    worker: Any,
    device: torch.device,
) -> dict[str, Any]:
    worker.configure_determinism(MODEL_SEED)
    if TARGET_ROW >= len(inputs.validation_time_axis):
        raise ValueError("validation input does not contain row 1200")
    deployment = worker.deployment_mask_from_prefix(inputs.complete_ranking, k=K)
    model, spectral, graph = worker._restore_checkpoint_model(  # noqa: SLF001
        checkpoint_bytes,
        decoder_id=DECODER_ID,
        model_seed=MODEL_SEED,
        k=K,
        settings=settings,
        structure=structure,
        device=device,
    )
    if graph is None or graph.layout != torch.sparse_coo:
        raise ValueError("restored graph support is not sparse COO")
    batch_start = (TARGET_ROW // settings.batch_size) * settings.batch_size
    rows = np.arange(batch_start, min(batch_start + settings.batch_size, len(inputs.validation_time_axis)))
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
    with torch.no_grad():
        batch, steps, nodes = measurements.shape
        projected_input = torch.cat(
            (
                measurements.unsqueeze(-1),
                availability.to(torch.float32).unsqueeze(-1),
                deployed.to(torch.float32).view(1, 1, nodes).expand(batch, steps, nodes).unsqueeze(-1),
                time_features[:, :, None, :].expand(batch, steps, nodes, -1),
                spectral[None, None, :, :].expand(batch, steps, nodes, -1),
            ),
            dim=-1,
        )
        hidden = model.input_projection(projected_input)
        flat = _flatten_hidden(hidden)
        mm_first = torch.sparse.mm(graph, flat)
        mm_second = torch.sparse.mm(graph, flat)
    report: dict[str, Any] = {
        "schema": "stage2_seed1_k435_sparse_bmm_probe_v1",
        "diagnostic_only": True,
        "model_seed": MODEL_SEED,
        "k": K,
        "target_validation_row": TARGET_ROW,
        "batch_start": batch_start,
        "batch_size": len(rows),
        "comparison_basis": "projected_hidden_float32_scaled_by_max_magnitude_or_one",
        "sparse_mm_repeat": _comparison(mm_first, mm_second),
    }
    try:
        with torch.no_grad():
            bmm_first = _bmm(graph, flat)
            bmm_second = _bmm(graph, flat)
    except (RuntimeError, NotImplementedError) as exc:
        report["sparse_bmm"] = {"feasible": False, "error": str(exc)[:400]}
        return report
    report["sparse_bmm"] = {"feasible": True, "repeat": _comparison(bmm_first, bmm_second)}
    report["cross_operator"] = {
        "role": "numerical_equivalence_context_only",
        "max_scaled_difference": _comparison(mm_first, bmm_first)["max_scaled_difference"],
    }
    try:
        grad_first = _input_gradient(graph, hidden)
        grad_second = _input_gradient(graph, hidden)
    except (RuntimeError, NotImplementedError) as exc:
        report["bmm_input_gradient"] = {"feasible": False, "error": str(exc)[:400]}
    else:
        report["bmm_input_gradient"] = {
            "feasible": True,
            "repeat": _comparison(grad_first, grad_second),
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
    args = parser.parse_args(argv)
    if socket.gethostname().split(".", 1)[0] != "node007":
        parser.error("sparse-bmm probe requires node007")
    if (
        not os.environ.get("SLURM_JOB_ID")
        or not os.environ.get("CUDA_VISIBLE_DEVICES")
        or not torch.cuda.is_available()
        or torch.cuda.device_count() != 1
    ):
        parser.error("sparse-bmm probe requires one Slurm-visible GPU")
    if args.checkpoint.name != CHECKPOINT_NAME:
        parser.error(f"checkpoint must be {CHECKPOINT_NAME}")
    if not (args.source_root / "scripts/revision/stage2_train_only_transformer_file_worker.py").is_file():
        parser.error("source root lacks the pinned Transformer worker")

    sys.path.insert(0, str(args.source_root))
    input_core = importlib.import_module("scripts.revision.stage2_train_only_sample_lmmse_file_worker")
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
    report = execute_probe(
        inputs=inputs,
        structure=structure,
        checkpoint_bytes=args.checkpoint.read_bytes(),
        settings=settings,
        worker=worker,
        device=torch.device("cuda:0"),
    )
    print(json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
