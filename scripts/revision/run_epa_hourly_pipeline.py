
"""Run or print the EPA hourly PM2.5 three-scale commands."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = sys.executable

SCALE_KEYS = ("L0", "L1", "L2")
SCALE_IDS = (
    "epa_hourly_pm25_california_L0",
    "epa_hourly_pm25_west_us_L1",
    "epa_hourly_pm25_us_L2",
)
STAGE1_PREFIX = "stage1_epa_hourly"
L5_PREFIX = "stage1_l5_epa_hourly"
STAGE2_OUT = "stage2_masked_st_transformer_epa_hourly_dim8.csv"


def quote(text: str) -> str:
    if not text or any(ch.isspace() for ch in text):
        return '"' + text.replace('"', '\\"') + '"'
    return text


def cmd_to_text(cmd: list[str]) -> str:
    return " ".join(quote(x) for x in cmd)


def run(cmd: list[str], *, dry_run: bool) -> None:
    print(cmd_to_text(cmd), flush=True)
    if dry_run:
        return
    subprocess.run(cmd, cwd=REPO_ROOT, check=True)


def cache_commands(args: argparse.Namespace) -> list[list[str]]:
    out = []
    for scale in SCALE_KEYS:
        cmd = [
            PYTHON,
            "scripts/revision/epa_pm25_hourly_cache.py",
            "--scale", scale,
            "--years", args.years,
            "--time-basis", args.time_basis,
            "--min-completeness", str(args.min_completeness),
            "--max-gap-hours", str(args.max_gap_hours),
            "--sensitivity-thresholds", args.sensitivity_thresholds,
            "--dependence-max-rows", str(args.dependence_max_rows),
            "--n-jobs", str(args.n_jobs),
            "--update-registry",
        ]
        if args.max_sites:
            cmd.extend(["--max-sites", str(args.max_sites)])
        if args.no_download:
            cmd.append("--no-download")
        if args.refresh_downloads:
            cmd.append("--refresh-downloads")
        if args.refresh_series:
            cmd.append("--refresh-series")
        if args.insecure_ssl:
            cmd.append("--insecure-ssl")
        out.append(cmd)
    return out


def stage1_command(args: argparse.Namespace) -> list[str]:
    cmd = [
        PYTHON,
        "scripts/revision/stage1_fullscale_sweep.py",
        "--out-prefix", STAGE1_PREFIX,
        "--n-modes-max", str(args.n_modes_max),
        "--solver", args.solver,
    ]
    for scale_id in SCALE_IDS:
        cmd.extend(["--scale-id", scale_id])
    if args.config_timeout_s:
        cmd.extend(["--config-timeout-s", str(args.config_timeout_s)])
    return cmd


def l5_command(args: argparse.Namespace) -> list[str]:
    cmd = [
        PYTHON,
        "scripts/revision/stage1_l5_ablation.py",
        "--best-summary", f"figures/revision/stage1_fullscale/{STAGE1_PREFIX}_best_summary.csv",
        "--summary-prefix", L5_PREFIX,
        "--layer5-collapse", "stable",
        "--n-modes-max", str(args.n_modes_max),
        "--solver", args.solver,
    ]
    for scale_id in SCALE_IDS:
        cmd.extend(["--scale-id", scale_id])
    if args.config_timeout_s:
        cmd.extend(["--config-timeout-s", str(args.config_timeout_s)])
    return cmd


def stage2_commands(args: argparse.Namespace) -> list[list[str]]:
    common = [
        PYTHON,
        "scripts/revision/stage2_masked_st_transformer.py",
        "--out", STAGE2_OUT,
        "--stage1-l5-summary", f"figures/revision/stage1_l5_ablation/{L5_PREFIX}_best_summary.csv",
        "--stage1-l5-all-configs", f"figures/revision/stage1_l5_ablation/{L5_PREFIX}_all_configs.csv",
        "--k-frac", str(args.k_frac),
        "--seed", *[str(s) for s in args.seeds],
        "--window", str(args.window),
        "--train-stride", str(args.train_stride),
        "--eval-stride", str(args.eval_stride),
        "--batch-size", str(args.batch_size),
        "--epochs", str(args.epochs),
        "--patience", str(args.patience),
        "--d-model", str(args.d_model),
        "--n-layers", str(args.n_layers),
        "--n-heads", str(args.n_heads),
        "--device", args.device,
    ]
    for scale_id in SCALE_IDS:
        common.extend(["--scale-id", scale_id])
    return [
        [*common, "--graph-mode", "none", "--node-embedding-dim", "0"],
        [*common, "--graph-mode", "none", "--node-embedding-dim", "8"],
        [*common, "--graph-mode", "stage1", "--node-embedding-dim", "8"],
    ]


def metrics_commands(args: argparse.Namespace) -> list[list[str]]:
    audit = [
        PYTHON,
        "scripts/revision/stage2_metric_distribution_audit.py",
        "--results", f"figures/revision/stage2_masked_st_transformer/{STAGE2_OUT}",
        "--include-linear",
        "--include-transformer",
        "--device", args.device,
        "--out-dir", "figures/revision/stage2_metric_diagnostics_epa_hourly_dim8",
        "--stage1-l5-summary", f"figures/revision/stage1_l5_ablation/{L5_PREFIX}_best_summary.csv",
        "--stage1-l5-all-configs", f"figures/revision/stage1_l5_ablation/{L5_PREFIX}_all_configs.csv",
    ]
    for scale_id in SCALE_IDS:
        audit.extend(["--scale-id", scale_id])
    paper_ready = [PYTHON, "scripts/revision/build_epa_hourly_paper_ready.py"]
    return [audit, paper_ready]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["cache", "stage1", "l5", "stage2", "metrics", "all"], default="all")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--years", default="2018-2024")
    parser.add_argument("--time-basis", choices=["gmt", "local"], default="gmt")
    parser.add_argument("--min-completeness", type=float, default=0.50)
    parser.add_argument("--max-gap-hours", type=int, default=720)
    parser.add_argument("--sensitivity-thresholds", default="0.70,0.50,0.20")
    parser.add_argument("--dependence-max-rows", type=int, default=20000)
    parser.add_argument("--max-sites", type=int, default=None)
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--refresh-downloads", action="store_true")
    parser.add_argument("--refresh-series", action="store_true")
    parser.add_argument("--insecure-ssl", action="store_true")
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--n-modes-max", type=int, default=800)
    parser.add_argument("--solver", choices=["eigsh-sm", "dense-subset", "shift-invert"], default="eigsh-sm")
    parser.add_argument("--config-timeout-s", type=float, default=0.0)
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

    phases = ("cache", "stage1", "l5", "stage2", "metrics") if args.phase == "all" else (args.phase,)
    for phase in phases:
        print(f"\n# === EPA hourly phase: {phase} ===", flush=True)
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
        elif phase == "metrics":
            for cmd in metrics_commands(args):
                run(cmd, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
