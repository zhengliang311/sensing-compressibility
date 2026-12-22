"""Read-only presence audit of registered caches in the canonical D-drive repository.

This utility validates registry structure and reports path presence, non-empty size,
and optional content hashes. It does not establish scientific lineage or authorize
reuse; those decisions require expected hashes and upstream-identity comparison.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGISTRY = REPO_ROOT / "configs" / "submission_systems_18scale_20260828.csv"
REQUIRED_FIELDS = {
    "panel",
    "domain",
    "scale_level",
    "scale_id",
    "registry_cache_path",
    "scientific_role",
    "independence_cluster",
    "operator_network_id",
    "real_or_synthetic",
    "data_role",
    "topology_provenance",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument(
        "--sha256",
        action="store_true",
        help="Hash every existing cache. This can take a long time for multi-gigabyte assets.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of CSV.")
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit(registry: Path, *, compute_hash: bool) -> list[dict[str, str | int | bool]]:
    registry_path = registry if registry.is_absolute() else REPO_ROOT / registry
    with registry_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing_fields = REQUIRED_FIELDS - set(reader.fieldnames or ())
        if missing_fields:
            missing = ", ".join(sorted(missing_fields))
            raise ValueError(f"registry is missing required fields: {missing}")
        rows = list(reader)

    scale_ids = [row["scale_id"] for row in rows]
    duplicate_ids = sorted({item for item in scale_ids if scale_ids.count(item) > 1})
    if duplicate_ids:
        raise ValueError(f"duplicate scale_id values: {', '.join(duplicate_ids)}")

    registered_paths = [row["registry_cache_path"] for row in rows]
    duplicate_paths = sorted(
        {item for item in registered_paths if registered_paths.count(item) > 1}
    )
    if duplicate_paths:
        raise ValueError(f"duplicate cache paths: {', '.join(duplicate_paths)}")

    audited: list[dict[str, str | int | bool]] = []
    for row in rows:
        relative_path = Path(row["registry_cache_path"])
        if relative_path.is_absolute():
            raise ValueError(f"cache path must be repository-relative: {relative_path}")
        cache_path = (REPO_ROOT / relative_path).resolve()
        try:
            cache_path.relative_to(REPO_ROOT.resolve())
        except ValueError as exc:
            raise ValueError(f"cache path escapes repository: {relative_path}") from exc

        exists = cache_path.is_file()
        size = cache_path.stat().st_size if exists else 0
        presence_state = (
            "missing"
            if not exists
            else "zero_byte"
            if size == 0
            else "present_nonempty"
        )
        audited.append(
            {
                "panel": row["panel"],
                "domain": row["domain"],
                "scale_level": row["scale_level"],
                "scale_id": row["scale_id"],
                "scientific_role": row["scientific_role"],
                "independence_cluster": row["independence_cluster"],
                "operator_network_id": row["operator_network_id"],
                "real_or_synthetic": row["real_or_synthetic"],
                "data_role": row["data_role"],
                "topology_provenance": row["topology_provenance"],
                "registry_cache_path": row["registry_cache_path"],
                "exists_on_canonical_d_drive": exists,
                "presence_state": presence_state,
                "bytes": size,
                "sha256": sha256_file(cache_path) if exists and compute_hash else "",
                "scientific_identity_verified": False,
                "reuse_decision": "not_evaluated_by_presence_audit",
            }
        )
    return audited


def emit_csv(rows: list[dict[str, str | int | bool]]) -> None:
    if not rows:
        return
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)


def main() -> int:
    args = parse_args()
    rows = audit(args.registry, compute_hash=args.sha256)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        emit_csv(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
