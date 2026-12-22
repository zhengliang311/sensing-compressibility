"""Run targeted Parseval-v2 configuration shards without shard-local summary."""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from scripts.revision.stage1_fullscale_sweep import (
        REGISTRY,
        parse_config_spec,
        read_registry,
        run_scale,
    )
except ImportError:
    from stage1_fullscale_sweep import (
        REGISTRY,
        parse_config_spec,
        read_registry,
        run_scale,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default=str(REGISTRY))
    parser.add_argument("--scale-id", required=True)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--n-modes-max", required=True, type=int)
    parser.add_argument(
        "--solver",
        choices=("eigsh-sm", "dense-subset", "shift-invert"),
        default="eigsh-sm",
    )
    parser.add_argument("--only-config", action="append", type=parse_config_spec, default=[])
    parser.add_argument("--config-timeout-s", type=float, default=0.0)
    args = parser.parse_args()

    rows = [
        row for row in read_registry(Path(args.registry))
        if row["scale_id"] == args.scale_id
    ]
    if len(rows) != 1:
        raise SystemExit(f"expected one registry row for {args.scale_id}, found {len(rows)}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    run_scale(
        rows[0],
        out_dir=args.out_dir,
        n_modes_max=args.n_modes_max,
        only_configs=set(args.only_config),
        config_timeout_s=(args.config_timeout_s or None),
        solver=args.solver,
    )
    print("Continuation shard complete; merge it with the immutable base shard.", flush=True)


if __name__ == "__main__":
    main()
