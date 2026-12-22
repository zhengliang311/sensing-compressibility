"""Run or print the SimBench European power unified-pipeline commands."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = sys.executable

SCALE_KEYS = ("L0", "L1", "L2")
SCALE_IDS = ("simbench_power_L0", "simbench_power_L1", "simbench_power_L2")
STAGE1_PREFIX = "stage1_simbench_power"
L5_PREFIX = "stage1_l5_simbench_power"
STAGE2_OUT = "stage2_masked_st_transformer_simbench_power_dim8.csv"


def quote(text: str) -> str:
    if not text or any(ch.isspace() for ch in text):
        return '"' + text.replace('"', '\\"') + '"'
    return text


def cmd_to_text(cmd: list[str]) -> str:
    return " ".join(quote(x) for x in cmd)


def run(cmd: list[str], *, dry_run: bool) -> None:
    print(cmd_to_text(cmd), flush=True)
    if not dry_run:
        subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def cache_commands(args: argparse.Namespace) -> list[list[str]]:
    out: list[list[str]] = []
    for scale in SCALE_KEYS:
        cmd = [
            PYTHON,
            "scripts/revision/simbench_power_cache.py",
            "--scale",
            scale,
            "--min-completeness",
            str(args.min_completeness),
            "--layer-k",
            str(args.layer_k),
            "--mi-mode",
            args.mi_mode,
            "--pearson-screen-k",
            str(args.pearson_screen_k),
            "--n-jobs",
            str(args.n_jobs),
            "--update-registry",
        ]
        if args.max_steps:
            cmd.extend(["--max-steps", str(args.max_steps)])
        for item in args.scale_code or []:
            cmd.extend(["--scale-code", item])
        out.append(cmd)
    return out


def stage1_command(args: argparse.Namespace) -> list[str]:
    cmd = [
        PYTHON,
        "scripts/revision/stage1_fullscale_sweep.py",
        "--out-prefix",
        STAGE1_PREFIX,
        "--n-modes-max",
        str(args.n_modes_max),
        "--solver",
        args.solver,
    ]
    for scale_id in SCALE_IDS:
        cmd.extend(["--scale-id", scale_id])
    return cmd


def l5_command(args: argparse.Namespace) -> list[str]:
    cmd = [
        PYTHON,
        "scripts/revision/stage1_l5_ablation.py",
        "--best-summary",
        f"figures/revision/stage1_fullscale/{STAGE1_PREFIX}_best_summary.csv",
        "--summary-prefix",
        L5_PREFIX,
        "--layer5-collapse",
        "stable",
        "--n-modes-max",
        str(args.n_modes_max),
        "--solver",
        args.solver,
    ]
    for scale_id in SCALE_IDS:
        cmd.extend(["--scale-id", scale_id])
    return cmd


def stage2_commands(args: argparse.Namespace) -> list[list[str]]:
    common = [
        PYTHON,
        "scripts/revision/stage2_masked_st_transformer.py",
        "--out",
        STAGE2_OUT,
        "--stage1-l5-summary",
        f"figures/revision/stage1_l5_ablation/{L5_PREFIX}_best_summary.csv",
        "--stage1-l5-all-configs",
        f"figures/revision/stage1_l5_ablation/{L5_PREFIX}_all_configs.csv",
        "--k-frac",
        str(args.k_frac),
        "--seed",
        *[str(seed) for seed in args.seeds],
        "--window",
        str(args.window),
        "--train-stride",
        str(args.train_stride),
        "--eval-stride",
        str(args.eval_stride),
        "--batch-size",
        str(args.batch_size),
        "--epochs",
        str(args.epochs),
        "--patience",
        str(args.patience),
        "--d-model",
        str(args.d_model),
        "--n-layers",
        str(args.n_layers),
        "--n-heads",
        str(args.n_heads),
        "--device",
        args.device,
    ]
    for scale_id in SCALE_IDS:
        common.extend(["--scale-id", scale_id])
    return [
        [*common, "--graph-mode", "none", "--node-embedding-dim", "0"],
        [*common, "--graph-mode", "none", "--node-embedding-dim", "8"],
        [*common, "--graph-mode", "stage1", "--node-embedding-dim", "8"],
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["cache", "stage1", "l5", "stage2", "all"], default="all")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--scale-code", action="append", help="Override SimBench code, e.g. L0=1-LV-rural1--0-sw")
    parser.add_argument("--max-steps", type=int, default=None, help="Smoke-test profile step cap for cache phase.")
    parser.add_argument("--min-completeness", type=float, default=0.95)
    parser.add_argument("--layer-k", type=int, default=8)
    parser.add_argument("--mi-mode", choices=["screened", "full"], default="screened")
    parser.add_argument("--pearson-screen-k", type=int, default=32)
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--n-modes-max", type=int, default=800)
    parser.add_argument("--solver", choices=["eigsh-sm", "dense-subset", "shift-invert"], default="eigsh-sm")
    parser.add_argument("--k-frac", type=float, default=0.20)
    parser.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    parser.add_argument("--window", type=int, default=48)
    parser.add_argument("--train-stride", type=int, default=24)
    parser.add_argument("--eval-stride", type=int, default=48)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--d-model", type=int, default=64)
    parser.add_argument("--n-layers", type=int, default=2)
    parser.add_argument("--n-heads", type=int, default=4)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()

    phases = ("cache", "stage1", "l5", "stage2") if args.phase == "all" else (args.phase,)
    for phase in phases:
        print(f"\n# === SimBench power phase: {phase} ===", flush=True)
        if phase == "cache":
            for cmd in cache_commands(args):
                run(cmd, dry_run=args.dry_run)
        elif phase == "stage1":
            run(stage1_command(args), dry_run=args.dry_run)
        elif phase == "l5":
            run(l5_command(args), dry_run=args.dry_run)
        elif phase == "stage2":
            for cmd in stage2_commands(args):
                run(cmd, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
