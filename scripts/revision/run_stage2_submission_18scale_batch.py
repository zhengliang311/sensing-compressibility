"""Generate or run the strict 18-scale Stage 2 submission experiment matrix."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

try:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context
except ImportError:
    from hpc_compute_guard import assert_slurm_compute_context


REPO_ROOT = Path(__file__).resolve().parents[2]
DRIVER = REPO_ROOT / "scripts" / "revision" / "stage2_masked_st_transformer.py"

US_SCALES = (
    "tamu_load_N1125", "tamu_voltage_N2000", "tamu_voltage_N10000",
    "pems_d4_us101_L0", "pems_d4_all_mainline_L1", "pems_d4d7_mainline_L2",
    "epa_hourly_pm25_california_L0", "epa_hourly_pm25_west_us_L1",
    "epa_hourly_pm25_us_L2",
)
EU_SCALES = (
    "webtris_m25_L0", "webtris_major_motorways_L1", "webtris_all_active_L2",
    "eea_hourly_pm25_germany_L0", "eea_hourly_pm25_west_central_europe_L1",
    "eea_hourly_pm25_europe_L2", "simbench_power_L0", "simbench_power_L1",
    "simbench_power_L2",
)
VARIANTS = (("none", 0, "true_none"), ("none", 8, "spectral_only"), ("stage1", 8, "stage1_graph"))


def scales_for_phase(phase: str) -> tuple[str, ...]:
    if phase == "us":
        return US_SCALES
    if phase == "eu":
        return EU_SCALES
    if phase == "all":
        return US_SCALES + EU_SCALES
    selected = tuple(s for s in US_SCALES + EU_SCALES if phase in s)
    if not selected:
        raise ValueError(f"phase {phase!r} selected no scales")
    return selected


def build_commands(args: argparse.Namespace) -> list[list[str]]:
    out_dir = Path(args.out_dir)
    commands: list[list[str]] = []
    seeds = [str(i) for i in range(5)]
    for scale_id in scales_for_phase(args.phase):
        for graph_mode, node_dim, label in VARIANTS:
            out_name = f"shards/{scale_id}__{label}.csv"
            cmd = [
                args.python, str(DRIVER),
                "--scale-id", scale_id,
                "--selection-method", "stage1_guided_gsp_qr",
                "--graph-prior-contract", "train_only_v1",
                "--graph-mode", graph_mode,
                "--node-embedding-dim", str(node_dim),
                "--seed", *seeds,
                "--k-frac", str(args.k_frac),
                "--window", str(args.window),
                "--train-stride", str(args.train_stride),
                "--eval-stride", str(args.eval_stride),
                "--batch-size", str(args.batch_size),
                "--epochs", str(args.epochs),
                "--patience", str(args.patience),
                "--device", args.device,
                "--out-dir", str(out_dir),
                "--out", out_name,
                "--train-graph-dir", str(args.train_graph_dir),
                "--train-stage1-l5-summary", str(args.train_stage1_l5_summary),
                "--train-stage1-l5-all-configs", str(args.train_stage1_l5_all_configs),
                "--stage1-selection-checkpoint-dir", str(args.selection_checkpoint_dir),
            ]
            if args.no_tqdm:
                cmd.append("--no-tqdm")
            if args.force:
                cmd.append("--force")
            commands.append(cmd)
    return commands


def safe_token(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in text)


def run_commands(commands: list[list[str]], args: argparse.Namespace) -> None:
    devices = [d.strip() for d in args.cuda_devices.split(",") if d.strip()] or ["0"]
    limit = max(1, min(args.parallel, len(devices), len(commands)))
    log_dir = Path(args.out_dir) / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    active: list[tuple[subprocess.Popen, object, Path]] = []

    def reap_one() -> None:
        while True:
            for index, (proc, handle, log_path) in enumerate(active):
                code = proc.poll()
                if code is None:
                    continue
                handle.close()
                active.pop(index)
                if code != 0:
                    raise subprocess.CalledProcessError(code, proc.args)
                print(f"completed {log_path.name}", flush=True)
                return
            time.sleep(5)

    for number, cmd in enumerate(commands, start=1):
        while len(active) >= limit:
            reap_one()
        device = devices[(number - 1) % len(devices)]
        scale = cmd[cmd.index("--scale-id") + 1]
        output = Path(cmd[cmd.index("--out") + 1]).stem
        log_path = log_dir / f"{number:03d}__{safe_token(scale)}__{safe_token(output)}.log"
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES"] = device
        env.setdefault("PYTHONPATH", str(REPO_ROOT))
        handle = log_path.open("a", encoding="utf-8")
        handle.write(subprocess.list2cmdline(cmd) + "\n")
        handle.flush()
        proc = subprocess.Popen(cmd, cwd=REPO_ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT)
        active.append((proc, handle, log_path))
        print(f"launched {number}/{len(commands)} gpu={device} {scale} -> {output}", flush=True)
    while active:
        reap_one()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("us", "eu", "all", "pems", "webtris", "epa", "eea", "tamu", "simbench"), required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--k-frac", type=float, default=0.20)
    parser.add_argument("--window", type=int, default=48)
    parser.add_argument("--train-stride", type=int, default=24)
    parser.add_argument("--eval-stride", type=int, default=48)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "figures" / "revision" / "stage2_submission_train_only_v1")
    parser.add_argument("--train-graph-dir", type=Path, default=REPO_ROOT / "data" / "stage2_train_only_graphs")
    parser.add_argument("--train-stage1-l5-summary", type=Path, default=REPO_ROOT / "figures" / "revision" / "stage2_train_only" / "stage1_l5" / "stage2_train_l5_best_summary.csv")
    parser.add_argument("--train-stage1-l5-all-configs", type=Path, default=REPO_ROOT / "figures" / "revision" / "stage2_train_only" / "stage1_l5" / "stage2_train_l5_all_configs.csv")
    parser.add_argument("--selection-checkpoint-dir", type=Path, default=REPO_ROOT / "figures" / "revision" / "stage2_submission_train_only_v1" / "selection_checkpoints")
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--cuda-devices", default="0,1,2,3")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-tqdm", action="store_true")
    args = parser.parse_args()

    if args.run:
        if args.force:
            parser.error("--force is forbidden with --run")
        assert_slurm_compute_context()

    commands = build_commands(args)
    print(f"strict Stage 2 commands: {len(commands)}", flush=True)
    for number, cmd in enumerate(commands, start=1):
        print(f"[{number}/{len(commands)}] {subprocess.list2cmdline(cmd)}", flush=True)
    if args.run:
        run_commands(commands, args)


if __name__ == "__main__":
    main()
