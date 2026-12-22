"""Command runner for the unified masked-ST-transformer Stage 2 refresh.

The script is intentionally thin: it does not change algorithms. It only
generates reproducible command lines for the agreed refresh phases:

1. true-none decoder baselines for the five completed diagnostic systems;
2. PeMS L1/L2 decoder-level L5 ablations;
3. the remaining four-scale expansion under the unified three-variant design.
"""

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

CURRENT_FIVE = [
    "pems_d4_all_mainline_L1",
    "pems_d4d7_mainline_L2",
    "tamu_voltage_N10000",
    "epa_us_2024_N807",
    "tamu_load_N1125",
]

PEMS_L5_SCALES = [
    "pems_d4_all_mainline_L1",
    "pems_d4d7_mainline_L2",
]

REMAINING_FOUR = [
    "pems_d4_us101_L0",
    "tamu_voltage_N2000",
    "epa_ca_2024_N103",
    "epa_us_multiyear_N689",
]


def parse_seeds(text: str) -> list[str]:
    out: list[int] = []
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = part.split("-", 1)
            out.extend(range(int(lo), int(hi) + 1))
        else:
            out.append(int(part))
    return [str(x) for x in sorted(set(out))]


def base_cmd(args: argparse.Namespace, out: str, scales: list[str]) -> list[str]:
    cmd = [
        args.python,
        str(DRIVER),
        "--out",
        out,
        "--device",
        args.device,
        "--seed",
        *parse_seeds(args.seeds),
        "--k-frac",
        str(args.k_frac),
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
    ]
    for scale in scales:
        cmd.extend(["--scale-id", scale])
    if args.no_tqdm:
        cmd.append("--no-tqdm")
    if args.force:
        cmd.append("--force")
    return cmd


def safe_token(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text).strip("_")


def phase_current5_true_none(args: argparse.Namespace) -> list[list[str]]:
    if args.shard_output:
        commands = []
        for scale in CURRENT_FIVE:
            cmd = base_cmd(args, f"shards/current5_true_none__{scale}__graphnone_node0.csv", [scale])
            cmd.extend(["--graph-mode", "none", "--node-embedding-dim", "0"])
            commands.append(cmd)
        return commands
    cmd = base_cmd(args, "stage2_masked_st_transformer_current5_true_none.csv", CURRENT_FIVE)
    cmd.extend(["--graph-mode", "none", "--node-embedding-dim", "0"])
    return [cmd]


def phase_pems_l5_ablation(args: argparse.Namespace) -> list[list[str]]:
    commands: list[list[str]] = []
    subsets = ["L4", "L4+L5", "L1+L2+L3+L4+L5"]
    for subset in subsets:
        scales = PEMS_L5_SCALES if not args.shard_output else None
        for scale_group in ([scales] if scales is not None else [[scale] for scale in PEMS_L5_SCALES]):
            out = "stage2_masked_st_transformer_pems_l5_decoder_ablation.csv"
            if args.shard_output:
                out = f"shards/pems_l5_decoder_ablation__{scale_group[0]}__{safe_token(subset)}.csv"
            cmd = base_cmd(args, out, scale_group)
            cmd.extend([
                "--graph-mode",
                "stage1",
                "--node-embedding-dim",
                "8",
                "--stage1-subset-override",
                subset,
            ])
            commands.append(cmd)
    return commands


def phase_remaining4(args: argparse.Namespace) -> list[list[str]]:
    variants = [
        ("none", "0"),
        ("none", "8"),
        ("stage1", "8"),
    ]
    commands: list[list[str]] = []
    for graph_mode, node_dim in variants:
        scales = REMAINING_FOUR if not args.shard_output else None
        for scale_group in ([scales] if scales is not None else [[scale] for scale in REMAINING_FOUR]):
            out = "stage2_masked_st_transformer_remaining4_unified.csv"
            if args.shard_output:
                out = f"shards/remaining4_unified__{scale_group[0]}__graph{graph_mode}_node{node_dim}.csv"
            cmd = base_cmd(args, out, scale_group)
            cmd.extend(["--graph-mode", graph_mode, "--node-embedding-dim", node_dim])
            commands.append(cmd)
    return commands


def commands_for_phase(args: argparse.Namespace) -> list[list[str]]:
    commands: list[list[str]] = []
    phases = ["current5_true_none", "pems_l5_ablation", "remaining4"] if args.phase == "all" else [args.phase]
    for phase in phases:
        if phase == "current5_true_none":
            commands.extend(phase_current5_true_none(args))
        elif phase == "pems_l5_ablation":
            commands.extend(phase_pems_l5_ablation(args))
        elif phase == "remaining4":
            commands.extend(phase_remaining4(args))
        else:
            raise ValueError(f"unknown phase: {phase}")
    return commands


def command_label(cmd: list[str]) -> str:
    out = "job"
    scale = "scale"
    if "--out" in cmd:
        out = Path(cmd[cmd.index("--out") + 1]).stem
    if "--scale-id" in cmd:
        scale = cmd[cmd.index("--scale-id") + 1]
    return safe_token(f"{out}__{scale}")[:160]


def run_parallel(commands: list[list[str]], args: argparse.Namespace) -> None:
    devices = [d.strip() for d in args.cuda_devices.split(",") if d.strip()]
    if not devices:
        devices = ["0"]
    max_workers = max(1, min(args.parallel, len(devices), len(commands)))
    log_dir = REPO_ROOT / "logs" / "stage2_masked_st_transformer_shards"
    log_dir.mkdir(parents=True, exist_ok=True)
    active: list[tuple[int, subprocess.Popen, object, Path]] = []

    def wait_one() -> None:
        while True:
            for idx, (job_i, proc, handle, log_path) in enumerate(active):
                code = proc.poll()
                if code is None:
                    continue
                handle.close()
                active.pop(idx)
                print(f"completed job {job_i} code={code} log={log_path}", flush=True)
                if code != 0:
                    raise subprocess.CalledProcessError(code, proc.args)
                return
            time.sleep(10)

    for job_i, cmd in enumerate(commands, start=1):
        while len(active) >= max_workers:
            wait_one()
        device = devices[(job_i - 1) % len(devices)]
        label = command_label(cmd)
        log_path = log_dir / f"{job_i:03d}__{label}.log"
        env = os.environ.copy()
        env["CUDA_VISIBLE_DEVICES"] = device
        env.setdefault("PYTHONPATH", str(REPO_ROOT))
        print(f"launch job {job_i}/{len(commands)} gpu={device} log={log_path}", flush=True)
        handle = log_path.open("a", encoding="utf-8")
        handle.write(f"\n===== launch job {job_i}/{len(commands)} gpu={device} =====\n")
        handle.write(subprocess.list2cmdline(cmd) + "\n")
        handle.flush()
        proc = subprocess.Popen(cmd, cwd=REPO_ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT)
        active.append((job_i, proc, handle, log_path))

    while active:
        wait_one()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["current5_true_none", "pems_l5_ablation", "remaining4", "all"], required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--seeds", default="0-4")
    parser.add_argument("--k-frac", type=float, default=0.20)
    parser.add_argument("--window", type=int, default=48)
    parser.add_argument("--train-stride", type=int, default=24)
    parser.add_argument("--eval-stride", type=int, default=48)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=10)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-tqdm", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--shard-output", action="store_true")
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--cuda-devices", default="0,1,2,3")
    args = parser.parse_args()

    if args.run:
        if args.force:
            parser.error("--force is forbidden with --run")
        assert_slurm_compute_context()

    commands = commands_for_phase(args)
    print(f"commands: {len(commands)}", flush=True)
    for i, cmd in enumerate(commands, start=1):
        printable = subprocess.list2cmdline(cmd)
        print(f"\n[{i}/{len(commands)}] {printable}", flush=True)
    if args.run:
        if args.parallel > 1:
            run_parallel(commands, args)
        else:
            for cmd in commands:
                subprocess.run(cmd, cwd=REPO_ROOT, check=True)


if __name__ == "__main__":
    main()
