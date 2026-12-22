"""Run checkpointed Stage 2 fullscale temporal-holdout experiments.

The launcher is intentionally thin: each experiment delegates to
stage2_temporal_split.py, whose per-selection checkpoints and per-k CSV resume
make the whole batch safe to rerun after interruption.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
STAGE2 = REPO_ROOT / "scripts" / "revision" / "stage2_temporal_split.py"

FULL_GRID = ["0.05", "0.10", "0.20", "0.30", "0.50", "0.70"]
LOW_GRID = ["0.05", "0.10", "0.20"]


@dataclass(frozen=True)
class Experiment:
    name: str
    phase: str
    cache: str
    split_args: tuple[str, ...]
    methods: tuple[str, ...] = ("mi_greedy", "gsp_qr", "random")
    k_frac: tuple[str, ...] = tuple(FULL_GRID)
    out: str | None = None

    @property
    def output_name(self) -> str:
        return self.out or f"{self.name}.csv"


EXPERIMENTS: tuple[Experiment, ...] = (
    Experiment(
        name="pems_l0_week_holdout",
        phase="phase1",
        cache="data/path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl",
        split_args=("--split-mode", "week", "--train-weeks", "1,2,3", "--test-weeks", "4"),
    ),
    Experiment(
        name="epa_ca_2024_summer_holdout",
        phase="phase1",
        cache="data/path_b_cache/epa_ca_2024_N103.pkl",
        split_args=("--split-mode", "season", "--train-seasons", "winter,spring,fall", "--test-seasons", "summer"),
    ),
    Experiment(
        name="tamu_load_full2016_chronological",
        phase="phase1",
        cache="data/path_b_cache_fullscale/tamu_full2016_N1125.pkl",
        split_args=("--split-mode", "chronological", "--train-frac", "0.70"),
    ),
    Experiment(
        name="epa_us_2024_summer_holdout",
        phase="phase1",
        cache="data/path_b_cache/epa_us_2024_N807.pkl",
        split_args=("--split-mode", "season", "--train-seasons", "winter,spring,fall", "--test-seasons", "summer"),
    ),
    Experiment(
        name="pems_l1_week_holdout",
        phase="phase2",
        cache="data/path_b_cache_fullscale/pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl",
        split_args=("--split-mode", "week", "--train-weeks", "1,2,3", "--test-weeks", "4"),
    ),
    Experiment(
        name="tamu_v2k_full2016_chronological",
        phase="phase2",
        cache="data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl",
        split_args=("--split-mode", "chronological", "--train-frac", "0.70"),
    ),
    Experiment(
        name="epa_us_multiyear_year_holdout",
        phase="phase2",
        cache="data/path_b_cache/epa_us_multiyear_N689.pkl",
        split_args=("--split-mode", "year", "--train-years", "2018-2022", "--test-years", "2023-2024"),
    ),
    Experiment(
        name="pems_l2_week_holdout_primary",
        phase="phase3",
        cache="data/path_b_cache_fullscale/pems_04050607_mainline_20260413_20260510_N5295.pkl",
        split_args=("--split-mode", "week", "--train-weeks", "1,2,3", "--test-weeks", "4"),
        k_frac=tuple(LOW_GRID),
        out="pems_l2_week_holdout.csv",
    ),
    Experiment(
        name="tamu_v10k_full2016_chronological_primary",
        phase="phase3",
        cache="data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl",
        split_args=("--split-mode", "chronological", "--train-frac", "0.70"),
        k_frac=tuple(LOW_GRID),
        out="tamu_v10k_full2016_chronological.csv",
    ),
)


def select_experiments(phases: set[str], names: set[str]) -> list[Experiment]:
    selected = []
    for exp in EXPERIMENTS:
        if phases and exp.phase not in phases:
            continue
        if names and exp.name not in names:
            continue
        selected.append(exp)
    return selected


def build_command(exp: Experiment, args: argparse.Namespace) -> list[str]:
    return [
        args.python,
        str(STAGE2),
        "--cache",
        exp.cache,
        *exp.split_args,
        "--methods",
        *exp.methods,
        "--k-frac",
        *exp.k_frac,
        "--random-seeds",
        args.random_seeds,
        "--out-dir",
        str(args.out_dir),
        "--out",
        exp.output_name,
        "--gsp-graph-k",
        str(args.gsp_graph_k),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", action="append", choices=["phase1", "phase2", "phase3"], help="run one or more phases")
    parser.add_argument("--name", action="append", help="run one or more exact experiment names")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "figures" / "revision" / "stage2_fullscale_split")
    parser.add_argument("--random-seeds", default="0-9")
    parser.add_argument("--gsp-graph-k", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--continue-on-error", action="store_true")
    args = parser.parse_args()

    phases = set(args.phase or [])
    names = set(args.name or [])
    selected = select_experiments(phases, names)
    if not selected:
        valid = ", ".join(exp.name for exp in EXPERIMENTS)
        raise SystemExit(f"no experiments selected; valid names: {valid}")

    print(f"repo: {REPO_ROOT}", flush=True)
    print(f"stage2: {STAGE2}", flush=True)
    print(f"out_dir: {args.out_dir}", flush=True)
    print(f"selected experiments: {len(selected)}", flush=True)

    failures: list[str] = []
    for i, exp in enumerate(selected, start=1):
        cmd = build_command(exp, args)
        printable = " ".join(shlex.quote(part) for part in cmd)
        print(f"\n[{i}/{len(selected)}] {exp.phase} {exp.name}", flush=True)
        print(printable, flush=True)
        if args.dry_run:
            continue
        t0 = time.time()
        completed = subprocess.run(cmd, cwd=REPO_ROOT)
        elapsed = time.time() - t0
        print(f"[{exp.name}] exit={completed.returncode} elapsed={elapsed:.1f}s", flush=True)
        if completed.returncode != 0:
            failures.append(exp.name)
            if not args.continue_on_error:
                raise SystemExit(completed.returncode)

    if failures:
        raise SystemExit("failed experiments: " + ", ".join(failures))
    print("\nall selected experiments finished", flush=True)


if __name__ == "__main__":
    main()
