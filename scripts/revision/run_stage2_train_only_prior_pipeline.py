"""Run the leakage-safe Stage 2 graph-prior preparation in three phases.

The expensive graph build, static Stage 1 sweep and targeted stable-L5 sweep
are separate checkpointed phases so a scheduler interruption never requires a
completed phase to be repeated.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

try:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context
except ImportError:
    from hpc_compute_guard import assert_slurm_compute_context


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_OUT = REPO_ROOT / "figures" / "revision" / "stage2_train_only"
DEFAULT_REGISTRY = REPO_ROOT / "configs" / "stage2_train_only_systems_registry.csv"


def run(cmd: list[str]) -> None:
    print("+ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def scale_args(scale_ids: list[str]) -> list[str]:
    out: list[str] = []
    for scale_id in scale_ids:
        out.extend(["--scale-id", scale_id])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale-id", action="append", required=True)
    parser.add_argument(
        "--phase",
        nargs="+",
        choices=["build", "static", "l5"],
        default=["build", "static", "l5"],
    )
    parser.add_argument("--source-registry", type=Path, default=REPO_ROOT / "configs" / "fullscale_systems_registry.csv")
    parser.add_argument("--train-registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--n-jobs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--n-modes-max", type=int, default=1600)
    parser.add_argument("--solver", choices=["eigsh-sm", "dense-subset", "shift-invert"], default="eigsh-sm")
    parser.add_argument("--config-timeout-s", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.force:
        parser.error("--force is forbidden for this execution pipeline")
    assert_slurm_compute_context()

    common_scales = scale_args(args.scale_id)
    force = ["--force"] if args.force else []
    static_dir = args.out_dir / "stage1_static"
    l5_dir = args.out_dir / "stage1_l5"

    if "build" in args.phase:
        run([
            sys.executable,
            str(SCRIPT_DIR / "stage2_train_only_prior.py"),
            *common_scales,
            "--registry", str(args.source_registry),
            "--train-registry", str(args.train_registry),
            "--n-jobs", str(args.n_jobs),
            "--batch-size", str(args.batch_size),
            *force,
        ])

    if "static" in args.phase:
        run([
            sys.executable,
            str(SCRIPT_DIR / "stage1_fullscale_sweep.py"),
            "--registry", str(args.train_registry),
            "--out-dir", str(static_dir),
            "--out-prefix", "stage2_train_static",
            *common_scales,
            "--n-modes-max", str(args.n_modes_max),
            "--solver", args.solver,
            "--config-timeout-s", str(args.config_timeout_s),
            *force,
        ])

    if "l5" in args.phase:
        run([
            sys.executable,
            str(SCRIPT_DIR / "stage1_l5_ablation.py"),
            "--registry", str(args.train_registry),
            "--best-summary", str(static_dir / "stage2_train_static_best_summary.csv"),
            "--out-dir", str(l5_dir),
            "--summary-prefix", "stage2_train_l5",
            *common_scales,
            "--n-modes-max", str(args.n_modes_max),
            "--solver", args.solver,
            "--config-timeout-s", str(args.config_timeout_s),
            *force,
        ])


if __name__ == "__main__":
    main()
