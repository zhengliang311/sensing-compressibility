"""Merge Stage 1 Parseval-v2 configuration shards and certify the optimum.

Large scales are sometimes extended with targeted higher-mode jobs.  This
utility keeps exactly one row per physical configuration, preferring the row
with the largest computed eigenspace, and delegates certification to the same
summary implementation used by the primary Stage 1 runner.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

try:
    from scripts.revision.stage1_fullscale_sweep import (
        SPECTRAL_CONTRACT,
        read_csv_rows,
        summarize,
        write_csv,
    )
except ImportError:
    from stage1_fullscale_sweep import (
        SPECTRAL_CONTRACT,
        read_csv_rows,
        summarize,
        write_csv,
    )


def physical_config_key(row: dict[str, str]) -> tuple[str, str, str]:
    return (
        str(row["scale_id"]),
        str(row["subset"]),
        f"{float(row['omega']):.12g}",
    )


def validate_row(row: dict[str, str], source: Path) -> None:
    required = {
        "scale_id", "subset", "omega", "n_modes_max", "spectral_contract",
        "N", "T",
    }
    missing = sorted(required.difference(row))
    if missing:
        raise ValueError(f"{source}: missing columns {missing}")
    if row["spectral_contract"] != SPECTRAL_CONTRACT:
        raise ValueError(
            f"{source}: {row['scale_id']} {row['subset']} uses "
            f"{row['spectral_contract']!r}, expected {SPECTRAL_CONTRACT!r}"
        )


def rows_equivalent(a: dict[str, str], b: dict[str, str]) -> bool:
    identity = ("system", "scale_id", "N", "T", "subset", "subset_size", "omega")
    if any(str(a.get(k, "")) != str(b.get(k, "")) for k in identity):
        return False
    for key in a:
        if key.startswith(("rho@", "k_star@", "captured_energy_fraction")):
            try:
                av, bv = float(a[key]), float(b[key])
            except (TypeError, ValueError, KeyError):
                return False
            if math.isnan(av) and math.isnan(bv):
                continue
            if not math.isclose(av, bv, rel_tol=1e-9, abs_tol=1e-10):
                return False
    return True


def merge_rows(paths: list[Path]) -> list[dict[str, str]]:
    chosen: dict[tuple[str, str, str], tuple[dict[str, str], Path]] = {}
    for path in paths:
        for row in read_csv_rows(path):
            validate_row(row, path)
            key = physical_config_key(row)
            current = chosen.get(key)
            if current is None:
                chosen[key] = (row, path)
                continue
            old, old_path = current
            old_modes = int(float(old["n_modes_max"]))
            new_modes = int(float(row["n_modes_max"]))
            if new_modes > old_modes:
                chosen[key] = (row, path)
            elif new_modes == old_modes and not rows_equivalent(old, row):
                raise ValueError(
                    "non-equivalent duplicate at equal n_modes_max for "
                    f"{key}: {old_path} versus {path}"
                )
    return [item[0] for _, item in sorted(chosen.items())]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Merge Parseval-v2 Stage 1 shards using the largest eigenspace per configuration."
    )
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args()

    rows = merge_rows(args.inputs)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    merged = args.out_dir / f"{args.out_prefix}_deduplicated_configs.csv"
    write_csv(merged, rows)
    summarize([merged], args.out_dir, args.out_prefix)


if __name__ == "__main__":
    main()
