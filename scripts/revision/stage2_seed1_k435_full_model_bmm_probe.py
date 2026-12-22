"""No-training full-model sparse-bmm probe for the seed-1 k=435 checkpoint.

Run on one node007 Slurm GPU with the frozen row-1200 validation batch. The
candidate graph operator exists only in this diagnostic process; stdout is one
small JSON record, and no model state or predictions are written.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import socket
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import torch

DECODER_ID = "train_only_graph_support"
MODEL_SEED = 1
K = 435
TARGET_ROW = 1200
CHECKPOINT_NAME = "train_only_graph_support_k00435_seed1.checkpoint.pt"


def _comparison(left: torch.Tensor, right: torch.Tensor) -> dict[str, bool | float | None]:
    if left.shape != right.shape or left.dtype != right.dtype or left.dtype != torch.float32:
        raise ValueError("compared outputs must have matching float32 shape and dtype")
    a, b = left.detach().contiguous(), right.detach().contiguous()
    finite = bool(torch.isfinite(a).all().item() and torch.isfinite(b).all().item())
    return {
        "finite": finite,
        "bitwise_equal": bool(torch.equal(a.view(torch.int32), b.view(torch.int32))),
        "max_scaled_difference": (
            float((torch.abs(a - b) / torch.maximum(
                torch.maximum(torch.abs(a), torch.abs(b)), torch.ones_like(a)
            )).max().item()) if finite else None
        ),
    }


def _sparse_bmm_graph_mm(support: torch.Tensor, values: torch.Tensor) -> torch.Tensor:
    batch, steps, nodes, width = values.shape
    flat = values.permute(2, 0, 1, 3).reshape(nodes, batch * steps * width)
    propagated = torch.bmm(support.unsqueeze(0).coalesce(), flat.unsqueeze(0)).squeeze(0)
    return propagated.reshape(nodes, batch, steps, width).permute(1, 2, 0, 3).contiguous()


@contextmanager
def _candidate_graph_operator(graph_module: Any) -> Iterator[None]:
    original = graph_module.sparse_graph_mm
    graph_module.sparse_graph_mm = _sparse_bmm_graph_mm
    try:
        yield
    finally:
        graph_module.sparse_graph_mm = original


def execute_probe(
    *,
    inputs: Any,
    structure: Any,
    checkpoint_bytes: bytes,
    settings: Any,
    worker: Any,
    graph_module: Any,
    device: torch.device,
) -> dict[str, Any]:
    worker.configure_determinism(MODEL_SEED)
    if TARGET_ROW >= len(inputs.validation_time_axis):
        raise ValueError("validation input does not contain row 1200")
    deployment = worker.deployment_mask_from_prefix(inputs.complete_ranking, k=K)
    model, spectral, graph = worker._restore_checkpoint_model(  # noqa: SLF001
        checkpoint_bytes, decoder_id=DECODER_ID, model_seed=MODEL_SEED, k=K,
        settings=settings, structure=structure, device=device,
    )
    if graph is None or graph.layout != torch.sparse_coo:
        raise ValueError("restored graph support is not sparse COO")
    batch_start = (TARGET_ROW // settings.batch_size) * settings.batch_size
    rows = np.arange(batch_start, min(batch_start + settings.batch_size, len(inputs.validation_time_axis)))
    values, available, times = worker._window_batch(  # noqa: SLF001
        inputs.validation_model_input_z, inputs.validation_observation_mask,
        structure.time_features_validation, structure.validation_windows, rows, deployment,
    )
    measurements = torch.as_tensor(values, dtype=torch.float32, device=device)
    availability = torch.as_tensor(available, dtype=torch.bool, device=device)
    deployed = torch.as_tensor(deployment, dtype=torch.bool, device=device)
    time_features = torch.as_tensor(times, dtype=torch.float32, device=device)
    arguments = (measurements, availability, deployed, time_features, spectral, graph)
    report: dict[str, Any] = {
        "schema": "stage2_seed1_k435_full_model_bmm_probe_v1",
        "diagnostic_only": True,
        "model_seed": MODEL_SEED,
        "k": K,
        "target_validation_row": TARGET_ROW,
        "batch_start": batch_start,
        "batch_size": len(rows),
        "comparison_basis": "normalized_float32_scaled_by_max_magnitude_or_one",
    }

    with _candidate_graph_operator(graph_module):
        model.eval()
        try:
            with torch.no_grad():
                first = model(*arguments)
                second = model(*arguments)
            report["eval_forward_repeat"] = {"feasible": True, **_comparison(first, second)}
        except (RuntimeError, NotImplementedError) as exc:
            report["eval_forward_repeat"] = {"feasible": False, "error": str(exc)[:240]}
            return report
        del first, second

        model.train()

        def forward_backward() -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
            worker.configure_determinism(MODEL_SEED)
            model.zero_grad(set_to_none=True)
            fixed = measurements.detach().clone().requires_grad_(True)
            prediction = model(fixed, *arguments[1:])
            prediction[:, -1, :].square().mean().backward()
            if fixed.grad is None:
                raise RuntimeError("input gradient is missing")
            gradient = fixed.grad.detach().clone()
            parameter_gradients = []
            for name, parameter in model.named_parameters():
                if parameter.grad is None:
                    raise RuntimeError(f"parameter gradient is missing: {name}")
                parameter_gradients.append(parameter.grad.detach().reshape(-1))
            parameter_gradient = torch.cat(parameter_gradients).clone()
            model.zero_grad(set_to_none=True)
            return prediction.detach(), gradient, parameter_gradient

        try:
            training_first, gradient_first, parameter_first = forward_backward()
            training_second, gradient_second, parameter_second = forward_backward()
            report["train_forward_repeat"] = {"feasible": True, **_comparison(training_first, training_second)}
            report["input_gradient_repeat"] = {"feasible": True, **_comparison(gradient_first, gradient_second)}
            report["parameter_gradient_repeat"] = {"feasible": True, **_comparison(parameter_first, parameter_second)}
        except (RuntimeError, NotImplementedError) as exc:
            report["input_gradient_repeat"] = {"feasible": False, "error": str(exc)[:240]}
            report["parameter_gradient_repeat"] = {"feasible": False, "error": str(exc)[:240]}
        model.zero_grad(set_to_none=True)

        if device.type == "cuda":
            # The formal worker's synthetic worst-training-shape check, under
            # the same diagnostic-only operator substitution; no optimizer step.
            del model
            torch.cuda.empty_cache()
            try:
                report["worst_shape"] = {
                    "feasible": True,
                    **worker.cuda_feasibility_probe(
                        decoder_id=DECODER_ID, settings=settings, structure=structure,
                        n_nodes=len(inputs.node_ids), device=device,
                    ),
                }
            except (RuntimeError, NotImplementedError, worker.TransformerWorkerError) as exc:
                report["worst_shape"] = {"feasible": False, "error": str(exc)[:240]}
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
        parser.error("full-model sparse-bmm probe requires node007")
    if (
        not os.environ.get("SLURM_JOB_ID")
        or not os.environ.get("CUDA_VISIBLE_DEVICES")
        or not torch.cuda.is_available()
        or torch.cuda.device_count() != 1
    ):
        parser.error("full-model sparse-bmm probe requires one Slurm-visible GPU")
    if args.checkpoint.name != CHECKPOINT_NAME:
        parser.error(f"checkpoint must be {CHECKPOINT_NAME}")
    if not (args.source_root / "scripts/revision/stage2_train_only_transformer_file_worker.py").is_file():
        parser.error("source root lacks the pinned Transformer worker")
    if not (args.source_root / "sensingcompress/nn/causal_graph_temporal_transformer.py").is_file():
        parser.error("source root lacks the pinned Transformer model")

    sys.path.insert(0, str(args.source_root))
    input_core = importlib.import_module("scripts.revision.stage2_train_only_sample_lmmse_file_worker")
    worker = importlib.import_module("scripts.revision.stage2_train_only_transformer_file_worker")
    graph_module = importlib.import_module("sensingcompress.nn.causal_graph_temporal_transformer")
    inputs = input_core.load_inputs(
        args.training_graph_input, args.validation_visible, args.guidance_npz, args.guidance_manifest,
    )
    settings = worker.TrainingSettings()
    structure = worker.prepare_structure(
        inputs, decoder_id=DECODER_ID, settings=settings,
        guidance_manifest_path=args.guidance_manifest,
        normalized_laplacian_path=args.normalized_laplacian,
    )
    report = execute_probe(
        inputs=inputs, structure=structure, checkpoint_bytes=args.checkpoint.read_bytes(),
        settings=settings, worker=worker, graph_module=graph_module, device=torch.device("cuda:0"),
    )
    print(json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
