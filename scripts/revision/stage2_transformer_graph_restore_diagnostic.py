"""Run one non-scientific graph-Transformer checkpoint-restore diagnostic.

The diagnostic trains seed 0 only at the first prespecified Stage 2 budget,
serializes the checkpoint, restores it into a fresh model, and records the
restore comparison performed by the formal worker.  It never emits a
validation prediction payload or a scientific artifact inventory.
"""

from __future__ import annotations

import argparse
import socket
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import torch

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.revision import stage2_train_only_sample_lmmse_file_worker as input_core  # noqa: E402
from scripts.revision import stage2_train_only_transformer_file_worker as worker  # noqa: E402

SCHEMA = "stage2_transformer_graph_restore_diagnostic_v1"
DECODER_ID = "train_only_graph_support"
MODEL_SEED = 0
EXPECTED_PEMS_L1_FIRST_BUDGET = 19
CHECKPOINT_FILENAME = "graph_seed0_first_budget.restore_diagnostic.checkpoint.pt"
REPORT_FILENAME = "diagnostic.json"


def execute_diagnostic(
    *,
    inputs: input_core.LoadedInputs,
    service_binding: dict[str, str],
    guidance_manifest_path: Path,
    normalized_laplacian_path: Path,
    output_directory: Path,
    settings: worker.TrainingSettings,
    device: torch.device,
    run_cuda_probe: bool,
) -> dict[str, Any]:
    """Execute exactly one seed-0/first-budget diagnostic without predictions."""

    if output_directory.exists():
        raise worker.TransformerWorkerError(
            f"diagnostic output directory already exists: {output_directory}"
        )
    structure = worker.prepare_structure(
        inputs,
        decoder_id=DECODER_ID,
        settings=settings,
        guidance_manifest_path=guidance_manifest_path,
        normalized_laplacian_path=normalized_laplacian_path,
    )
    plan = worker.formal_shard_plan(
        inputs,
        decoder_id=DECODER_ID,
        model_seed=MODEL_SEED,
        budget_mode=worker.BUDGET_MODE_ALL,
    )
    if not plan:
        raise worker.TransformerWorkerError("formal Transformer plan has no budget")
    point = plan[0]
    k = int(point["k"])
    if inputs.scale_id == worker.PEMS_L1_SCALE_ID and k != EXPECTED_PEMS_L1_FIRST_BUDGET:
        raise worker.TransformerWorkerError("PeMS L1 first formal budget is not k=19")

    probe: dict[str, int | str] | None = None
    if run_cuda_probe:
        worker.configure_determinism(MODEL_SEED)
        probe = worker.cuda_feasibility_probe(
            decoder_id=DECODER_ID,
            settings=settings,
            structure=structure,
            n_nodes=len(inputs.node_ids),
            device=device,
        )
    report_identity = {
        "schema": SCHEMA,
        "diagnostic_only": True,
        "scientific_result": False,
        "eligible_for_scientific_evidence": False,
        "prediction_payload_published": False,
        "decoder_id": DECODER_ID,
        "model_seed": MODEL_SEED,
        "k": k,
        "prefix_sha256": point["prefix_sha256"],
        "scale_id": inputs.scale_id,
        "placement_id": service_binding["placement_id"],
        "stage1_guidance_identity_sha256": inputs.stage1_guidance_identity_sha256,
        "graph_operator_sha256": structure.graph_operator_sha256,
        "settings": asdict(settings),
        "cuda_feasibility_probe": probe,
    }
    try:
        trained = worker.train_budget(
            inputs,
            structure,
            decoder_id=DECODER_ID,
            model_seed=MODEL_SEED,
            k=k,
            settings=settings,
            device=device,
        )
    except worker.RestorationValidationError as exc:
        report = {
            **report_identity,
            "status": "RESTORE_DIAGNOSTIC_FAILED",
            "failure_type": "restoration_validation_tolerance_exceeded",
            "failure_message": str(exc),
            "restoration_validation": exc.diagnostics,
            "checkpoint_emitted": False,
            "files": {"report": REPORT_FILENAME},
        }
        try:
            output_directory.mkdir(parents=True, exist_ok=False)
        except FileExistsError as directory_error:
            raise worker.TransformerWorkerError(
                f"diagnostic output directory already exists: {output_directory}"
            ) from directory_error
        worker._write_exclusive(  # noqa: SLF001
            output_directory / REPORT_FILENAME,
            worker._canonical_bytes(report),  # noqa: SLF001
        )
        raise
    report = {
        **report_identity,
        "status": "RESTORE_DIAGNOSTIC_PASSED",
        "best_epoch": trained.best_epoch,
        "completed_epochs": trained.completed_epochs,
        "best_validation_rmse_original": trained.best_validation_rmse_original,
        "restoration_validation": trained.restoration_validation,
        "checkpoint_contract": {
            "model_state_dict": "exact_tensor_equality_after_strict_load",
            "spectral_node_features": "embedded_exact_training_time_array",
            "graph_support_csr": "embedded_exact_training_time_csr",
            "published_prediction_source": "none_diagnostic_only",
        },
        "files": {
            "checkpoint": CHECKPOINT_FILENAME,
            "report": REPORT_FILENAME,
        },
    }
    try:
        output_directory.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise worker.TransformerWorkerError(
            f"diagnostic output directory already exists: {output_directory}"
        ) from exc
    worker._write_exclusive(  # noqa: SLF001
        output_directory / CHECKPOINT_FILENAME,
        trained.checkpoint_bytes,
    )
    worker._write_exclusive(  # noqa: SLF001
        output_directory / REPORT_FILENAME,
        worker._canonical_bytes(report),  # noqa: SLF001
    )
    return report


def run_file_diagnostic(
    *,
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
    normalized_laplacian: Path,
    service_binding: Path,
    output_directory: Path,
    device_index: int,
) -> dict[str, Any]:
    """Load formal inputs and execute the fixed diagnostic on one node007 GPU."""

    if worker.NODE007.fullmatch(socket.gethostname().split(".", 1)[0]) is None:
        raise worker.TransformerWorkerError("restore diagnostic requires node007")
    if type(device_index) is not int or not 0 <= device_index < 4:
        raise worker.TransformerWorkerError("device_index must be one of 0,1,2,3")
    if output_directory.exists():
        raise worker.TransformerWorkerError(
            f"diagnostic output directory already exists: {output_directory}"
        )
    inputs = input_core.load_inputs(
        training_graph_input,
        validation_visible,
        guidance_npz,
        guidance_manifest,
    )
    binding = input_core._load_service_binding(service_binding)  # noqa: SLF001
    return execute_diagnostic(
        inputs=inputs,
        service_binding=binding,
        guidance_manifest_path=guidance_manifest,
        normalized_laplacian_path=normalized_laplacian,
        output_directory=output_directory,
        settings=worker.TrainingSettings(),
        device=torch.device(f"cuda:{device_index}"),
        run_cuda_probe=True,
    )


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path)
    parser.add_argument("--validation-visible", type=Path)
    parser.add_argument("--guidance-npz", type=Path)
    parser.add_argument("--guidance-manifest", type=Path)
    parser.add_argument("--normalized-laplacian", type=Path)
    parser.add_argument("--service-binding", type=Path)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument("--device-index", type=int, choices=range(4), default=0)
    parser.add_argument("--run", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "mode": "run" if args.run else "plan",
        "diagnostic_computation": bool(args.run),
        "scientific_result": False,
        "eligible_for_scientific_evidence": False,
        "execution_node": "node007",
        "device_index": args.device_index,
        "decoder_id": DECODER_ID,
        "model_seed": MODEL_SEED,
        "budget_selection": "first_formal_dual_grid_budget",
        "expected_pems_l1_k": EXPECTED_PEMS_L1_FIRST_BUDGET,
        "settings": asdict(worker.TrainingSettings()),
        "output_directory": (
            str(args.output_directory) if args.output_directory is not None else None
        ),
    }
    if not args.run:
        print(worker._canonical_bytes(plan).decode("utf-8"), end="")  # noqa: SLF001
        return 0
    required = {
        "training_graph_input": args.training_graph_input,
        "validation_visible": args.validation_visible,
        "guidance_npz": args.guidance_npz,
        "guidance_manifest": args.guidance_manifest,
        "normalized_laplacian": args.normalized_laplacian,
        "service_binding": args.service_binding,
        "output_directory": args.output_directory,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        parser.error(
            "--run requires " + ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        )
    report = run_file_diagnostic(
        training_graph_input=args.training_graph_input,
        validation_visible=args.validation_visible,
        guidance_npz=args.guidance_npz,
        guidance_manifest=args.guidance_manifest,
        normalized_laplacian=args.normalized_laplacian,
        service_binding=args.service_binding,
        output_directory=args.output_directory,
        device_index=args.device_index,
    )
    summary = {
        "schema": SCHEMA,
        "mode": "completed",
        "status": report["status"],
        "scientific_result": False,
        "decoder_id": DECODER_ID,
        "model_seed": MODEL_SEED,
        "k": report["k"],
        "output_directory": str(args.output_directory),
    }
    print(worker._canonical_bytes(summary).decode("utf-8"), end="")  # noqa: SLF001
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DECODER_ID",
    "EXPECTED_PEMS_L1_FIRST_BUDGET",
    "MODEL_SEED",
    "SCHEMA",
    "execute_diagnostic",
    "main",
    "make_parser",
    "run_file_diagnostic",
]
