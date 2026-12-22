"""Plan targeted Parseval-v2 Stage 1 continuation without touching source shards."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

try:
    from scripts.revision.merge_stage1_parseval_shards import merge_rows
except ImportError:
    from merge_stage1_parseval_shards import merge_rows


def is_true(value: object) -> bool:
    return str(value).strip().lower() in {"true", "1"}


def build_plan(rows: list[dict[str, str]], epsilon: float) -> list[dict[str, object]]:
    rho_key = f"rho@{epsilon}"
    resolved_key = f"resolved@{epsilon}"
    plan: list[dict[str, object]] = []
    for scale_id in sorted({row["scale_id"] for row in rows}):
        scale_rows = [row for row in rows if row["scale_id"] == scale_id]
        resolved = [row for row in scale_rows if is_true(row.get(resolved_key, False))]
        best_rho = max((float(row[rho_key]) for row in resolved), default=math.nan)
        for row in scale_rows:
            if is_true(row.get(resolved_key, False)):
                continue
            rho_upper = float(row[rho_key])
            can_beat_best = math.isnan(best_rho) or rho_upper > best_rho + 1e-12
            if not can_beat_best:
                continue
            subset_size = int(float(row["subset_size"]))
            n = int(float(row["N"]))
            modes_to_prune = (
                ""
                if math.isnan(best_rho)
                else int(math.ceil((1.0 - best_rho) * n * subset_size))
            )
            plan.append({
                "scale_id": scale_id,
                "subset": row["subset"],
                "subset_size": subset_size,
                "omega": float(row["omega"]),
                "current_n_modes_max": int(float(row["n_modes_max"])),
                "captured_energy_fraction": float(row["captured_energy_fraction"]),
                "rho_upper": rho_upper,
                "best_resolved_rho": best_rho,
                "modes_to_prune_at_current_best": modes_to_prune,
            })
    return sorted(
        plan,
        key=lambda row: (
            str(row["scale_id"]),
            -float(row["rho_upper"]),
            -int(row["subset_size"]),
            str(row["subset"]),
            float(row["omega"]),
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--epsilon", type=float, default=0.05)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    rows = merge_rows(args.inputs)
    plan = build_plan(rows, args.epsilon)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "scale_id", "subset", "subset_size", "omega", "current_n_modes_max",
        "captured_energy_fraction", "rho_upper", "best_resolved_rho",
        "modes_to_prune_at_current_best",
    ]
    with args.out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(plan)
    print(f"wrote {args.out} with {len(plan)} continuation candidates")


if __name__ == "__main__":
    main()
