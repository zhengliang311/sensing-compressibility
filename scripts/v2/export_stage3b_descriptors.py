"""Freeze Stage 3B panel descriptors using only training data and static metadata."""

import argparse
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.build_stage3b_roster_and_crosswalk import canonical_sha256, load_manifests, load_panel
from sensingcompress.v2 import phase2a, phase2c_controls as controls, placement, receipts
from sensingcompress.v2.scaling_protocol import CANONICAL_BUDGET_CONVENTION, canonical_budget_grid


def _rotations(train, meta, roster):
    """Use the committed full-network split before filtering candidates by support."""
    panel = meta["panel_id"]
    ids = np.asarray(train.site_ids, str)
    groups = meta.get("voltage_group_ids", meta.get("group_ids"))
    draws = None
    if roster is not None:
        target = roster["prior_use_crosswalk"].get(panel)
        if (target is None or target["eligible_site_count"] != len(ids)
                or [site["station_id"] for site in target["sites"]] != ids.tolist()
                or any(target[key] != meta[key] for key in
                       ("panel_id", "variable", "window_start", "window_end", "raw_roster_count"))):
            raise ValueError(f"{panel}: roster does not match the target panel and window")
        draws = roster["novel_sentinel_rotations"].get(panel)
        if target["role"] == "incremental_novel_target" and not draws:
            raise ValueError(f"{panel}: missing committed novel sentinel rotations")
    if draws is None:
        return placement.sentinel_rotations(ids, train.W_phys, train.coords,
                                            stratify_all=True, group_ids=groups)

    if [draw["rotation"] for draw in draws] != [0, 1, 2]:
        raise ValueError(f"{panel}: expected three committed rotations")
    unused = set(target["novel_target_site_ids"])
    pairs = []
    for draw in draws:
        held = np.asarray(draw["held_indices"], int)
        pool = np.asarray(draw["pool_indices"], int)
        if (not len(held) or not np.array_equal(np.sort(np.r_[pool, held]), np.arange(len(ids)))
                or ids[held].tolist() != draw["held_site_ids"]
                or ids[pool].tolist() != draw["candidate_site_ids"]
                or not unused.issuperset(ids[held])):
            raise ValueError(f"{panel}: invalid or reused committed sentinel assignment")
        if groups is not None and np.intersect1d(np.asarray(groups)[held], np.asarray(groups)[pool]).size:
            raise ValueError(f"{panel}: committed sentinel assignment splits a group")
        unused.difference_update(ids[held])
        pairs.append((pool, held))
    return pairs


def export_panel(train, meta, hashes, *, roster=None, sparse_layers=False):
    panel = meta["panel_id"]
    # Bind the existing opaque commitment without resolving a validation path.
    partition = hashes.get(f"{panel}/val.npz")
    if not partition:
        raise ValueError(f"{panel}: missing manifest partition commitment")
    pairs = _rotations(train, meta, roster)
    t, n = train.y.shape
    train.mask = train.mask & np.isfinite(train.y)
    stops, _ = controls.calendar_plan(t)
    if issue := controls._variation_issue(train, [t, *stops[:-1]]):
        raise ValueError(f"{panel}: {issue['reason']}")
    # As in the mechanistic controls, select once on the first draw and reuse
    # the joint placement covariance for all three objectives and rotations.
    selection = phase2a.select_models(train, pairs[0][0], stops, sparse_graph_layers=sparse_layers)
    fit = phase2a._refit(train, t, selection, final=True)
    fit.decoder = fit.cov.std
    ids = np.asarray(train.site_ids, str)
    scales = fit.sd[fit.support]
    denominator = t * len(scales)
    missing = denominator - int(train.mask.sum(axis=0)[fit.support].sum())
    identity = {key: meta[key] for key in (
        "panel_id", "variable", "window_start", "window_end", "domain", "level",
        "dataset", "provider", "family", "parent_group", "ladder_id", "window_id",
        "exposure_status", "embargo_status", "original_embargo_status",
        "raw_roster_count") if key in meta}
    shared = dict(
        **identity, unit=train.unit, t_train=t,
        supported_site_ids=ids[fit.support].tolist(), d_eff=fit.basis.metrics["d_eff"],
        c_sigma=float(scales.std() / scales.mean()), missing_cells=missing,
        missing_denominator=denominator, missing_rate=missing / denominator,
        partition_commitment_sha256=partition,
        mask_rule_id=meta.get("mask_rule_id", "observed_finite_sentinels_supported_standardized"),
        budget_convention=CANONICAL_BUDGET_CONVENTION)
    if roster is not None:
        target = roster["prior_use_crosswalk"][panel]
        if not np.array_equal(fit.support, [site["supported"] for site in target["sites"]]):
            raise ValueError(f"{panel}: training support changed since roster commitment")
        shared.update(roster_sha256=roster["roster_sha256"], role=target["role"])
    rows = []
    for rotation, (pool, held) in enumerate(pairs):
        candidates = placement.eligible_candidates(pool, fit.support)
        grid = canonical_budget_grid(len(candidates), n_supported=len(scales), n_nominal=n)
        ranking = phase2a._rank(fit, pool, [grid["max_budget_cap"]], layouts=("P2_phys", "P2_std", "MI"))
        baseline = phase2a._service(fit, train.y, train.mask, held, np.empty(0, dtype=int))
        row = dict(
            **shared, **grid, rotation=rotation, installation_capacity=len(candidates),
            budgets=[0, *grid["effective_budgets"]], baseline_scale=baseline["rmse"],
            standardized_baseline_scale=baseline["equal_site_standardized_rmse"],
            standardized_baseline_sites=baseline["standardized_sites"],
            held_site_ids=ids[held].tolist(), candidate_site_ids=ids[candidates].tolist(),
            installation_order={name: ids[order].tolist() for name, order in ranking["orders"].items()})
        row["descriptor_sha256"] = canonical_sha256(row)
        rows.append(row)
    return dict(**identity, n_supported=len(scales), rotations=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-root", type=Path, action="append", required=True)
    parser.add_argument("--manifest-path", type=Path, action="append", required=True)
    parser.add_argument("--panels", required=True)
    parser.add_argument("--roster-json", type=Path)
    parser.add_argument("--sparse-layers", action="store_true")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.threads < 1:
        parser.error("--threads must be positive")
    manifests = load_manifests(args.manifest_path)
    panels = [name.strip() for name in args.panels.split(",")]
    if len(set(panels)) != len(panels) or not set(panels) <= manifests.keys():
        raise ValueError("Choose distinct panels from the supplied manifests")
    roster = None
    if args.roster_json is not None:
        roster = receipts.load(args.roster_json)
        if roster.get("roster_sha256") != canonical_sha256(
                {k: v for k, v in roster.items() if k != "roster_sha256"}):
            raise ValueError("Roster commitment mismatch")
    result = dict(panels={}, val_files_opened=0)
    with threadpool_limits(limits=args.threads):
        for panel in panels:
            result["panels"][panel] = export_panel(
                *load_panel(panel, args.splits_root, manifests), roster=roster,
                sparse_layers=args.sparse_layers)
    result["export_sha256"] = canonical_sha256(result)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    receipts.write(args.out_json, result)


if __name__ == "__main__":
    main()
