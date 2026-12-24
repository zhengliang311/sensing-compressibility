"""Freeze Stage 3B panel descriptors using only training data and static metadata."""

import argparse
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.build_stage3b_roster_and_crosswalk import (
    canonical_sha256, load_manifests, load_panel, panel_metadata, verify_roster)
from sensingcompress.v2 import phase2a, phase2c_controls as controls, placement, receipts
from sensingcompress.v2.scaling_protocol import canonical_budget_grid, expand_descriptor_targets


def export_panel(train, meta, hashes, *, roster=None, sparse_layers=False):
    panel = meta["panel_id"]
    meta = panel_metadata(panel, train, meta, roster=roster)
    # Bind the existing opaque commitment without resolving a validation path.
    partition = hashes.get(f"{panel}/val.npz")
    if not partition:
        raise ValueError(f"{panel}: missing manifest partition commitment")
    if meta.get("partition_commitment_sha256", partition) != partition:
        raise ValueError(f"{panel}: partition commitment differs from roster")
    meta["partition_commitment_sha256"] = partition
    _, pairs = controls.selection_cohort(train, None, panel=panel, roster=roster, meta=meta)
    t = len(train.y)
    train.mask = train.mask & np.isfinite(train.y)
    stops, _ = controls.calendar_plan(t)
    if issue := controls._variation_issue(train, [t, *stops[:-1]]):
        raise ValueError(f"{panel}: {issue['reason']}")
    selection = phase2a.select_models(train, pairs[0][0], stops, sparse_graph_layers=sparse_layers)
    fit = phase2a._refit(train, t, selection, final=True)
    fit.decoder = fit.cov.std
    controls.check_roster_support(fit, panel, roster)
    rotations = []
    for pool, held in pairs:
        candidates = placement.eligible_candidates(pool, fit.support)
        grid = canonical_budget_grid(len(candidates))
        cap = grid["max_budget_cap"]
        # Match the two unpermuted endpoints in the mechanistic evaluator.
        p2 = controls.alpha_objective_sweep(fit.placement, fit.sd, fit.support, pool, cap, alphas=(0., 1.))
        orders = dict(P2_phys=p2[1.], P2_std=p2[0.], MI=placement.mi_greedy(fit.placement, candidates, cap))
        rotations.append(dict(scaling_grid=grid, orders=orders))
    rows = controls.scaling_descriptors(train, fit, pairs, rotations, meta)
    identity = {key: meta[key] for key in (
        "panel_id", "variable", "window_start", "window_end", "domain", "level",
        "dataset", "provider", "family", "parent_group", "ladder_id", "window_id",
        "exposure_status", "embargo_status", "original_embargo_status", "is_l2_derived_thinning",
        "raw_roster_count") if key in meta}
    return dict(**identity, n_supported=int(fit.support.sum()), rotations=rows, val_files_opened=0)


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
        roster = verify_roster(receipts.load(args.roster_json))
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
