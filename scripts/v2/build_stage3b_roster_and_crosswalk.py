"""Build the Stage 3B sampling frame and prior-use audit from training splits only."""

import argparse
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.run_phase2c_l0_controls import _canonical_level, _training
from scripts.v2.run_phase2c_prescale_diagnostics import _split_root
from sensingcompress.v2 import data_loading as dl, exposure_ledger as ledger, phase2a
from sensingcompress.v2 import phase2c_controls, placement, receipts
from sensingcompress.v2.scaling_protocol import canonical_sha256


FAMILIES = {
    "F1": ("pems",), "F2": ("webtris",), "F3": ("epa",), "F4": ("eea",),
    "F5": ("tamu",), "F6": ("simbench",), "F7": ("usgs",),
    "F8": ("lamah", "hubeau", "ukea", "estreams"),
}


def verify_roster(roster):
    if not isinstance(roster, dict) or roster.get("roster_sha256") != canonical_sha256(
            {k: v for k, v in roster.items() if k != "roster_sha256"}):
        raise ValueError("Roster commitment mismatch")
    return roster


def load_manifests(paths):
    """Index both Stage 3A multi-panel manifests and per-panel hydrology receipts."""
    manifests = {}
    for path in paths:
        data = receipts.load(path)
        hashes = data.get("sha256", {})
        panels = data.get("panels", {})
        if isinstance(panels, list):
            panels = {p: {} for p in panels}
        if panel := data.get("panel_id", data.get("panel")):
            panels = {panel: data}
        names = set(panels) | {k.split("/")[0] for k in hashes if k.endswith("/train.npz")}
        for name in sorted(names):
            if name in manifests:
                raise ValueError(f"Multiple manifests for {name}")
            manifests[name] = panels.get(name, {}), hashes
    return manifests


def load_panel(panel, roots, manifests):
    """Resolve one training split without listing, testing or opening any validation file."""
    info, hashes = manifests[panel]
    root = _split_root(panel, roots)
    for filename in ("train.npz", "meta.npz"):
        key = f"{panel}/{filename}"
        if key in hashes:
            receipts.verify(root / key, hashes[key])
    train = _training(panel, root)
    return train, panel_metadata(panel, train, info), hashes


def panel_metadata(panel, train, info=None, *, roster=None):
    """Recover the same evaluation window and sampling frame without reading outcomes."""
    meta = phase2c_controls.scaling_metadata(train, panel, info, roster)
    meta["level"] = _canonical_level(panel, train.metadata, meta)
    n = len(train.site_ids)
    if (meta.get("panel_id", panel) != panel or meta.get("panel", panel) != panel
            or meta.get("n_sites", n) != n or n != train.y.shape[1]):
        raise ValueError(f"{panel}: inconsistent panel or station registry")
    if meta["raw_roster_count"] < n:
        raise ValueError(f"{panel}: raw roster smaller than eligible roster")
    start, end = meta["window_start"], meta["window_end"]
    if start is None and len(getattr(train, "dates", ())) >= 2:
        start = (train.dates[-1] + (train.dates[-1] - train.dates[-2])).isoformat()
    # Earlier cutoff-only traffic manifests predate val_date_range.
    if end is None and panel in dl.PHASE2A:
        end = "2024-03-03" if panel == dl.PHASE2A[0] else "2026-05-03"
    if not start or not end or start > end or not meta.get("variable"):
        raise ValueError(f"{panel}: missing evaluation window or variable")
    meta.update(window_start=start, window_end=end)
    if meta["variable"] == "qobs" and _family(meta) == "F8":
        meta["variable"] = "daily_mean_discharge"
    return meta


def _family(meta):
    ladder = meta.get("ladder_id", meta.get("family", "")).split("_")[0]
    if ladder in FAMILIES:
        return ladder
    providers = set(ledger._providers(meta))
    return next((k for k, names in FAMILIES.items() if providers.intersection(names)), None)


def _sampling_frame(rosters, lower):
    frame = {}
    for family, providers in FAMILIES.items():
        panels = [p for p, r in rosters.items() if _family(r) == family]
        parents = sorted({rosters[p].get("parent_group") or
                          next(ledger._providers(rosters[p]), family) for p in panels})
        counts = {p: dict(raw_roster_count=rosters[p]["raw_roster_count"],
                          eligible_site_count=len(rosters[p]["site_ids"]),
                          n_supported=len(rosters[p]["supported_site_ids"])) for p in panels}
        frame[family] = dict(
            providers=providers, system="synthetic" if family in ("F5", "F6") else "real",
            materialized_count=len(panels), site_counts=counts,
            lower_panels=[p for p in panels if p in lower], target_panels=[p for p in panels if p not in lower],
            parent_groups=parents, parent_group_count=len(parents),
            development_fits_this_run=0, fresh_outcomes_this_run=0)
    return frame


def _read_rosters(panels, roots, manifests, rosters, target_graphs):
    """Stream large power panels through the bounded profile audit as each one is loaded."""
    for panel in panels:
        train, meta, hashes = load_panel(panel, roots, manifests)
        support = dl.supported_inputs(train.y, train.mask, min_coverage=phase2a.MIN_SUPPORT_COVERAGE,
                                      min_active_blocks=3 if len(train.y) >= 25 else 1)
        ids = np.asarray(train.site_ids, str)
        roster = {k: meta[k] for k in ("panel_id", "dataset", "source", "provider", "family", "ladder_id",
                  "parent_group", "variable", "window_start", "window_end", "unit", "domain",
                  "level", "is_l2_derived_thinning", "raw_roster_count", "window_id",
                  "status", "exposure_status", "embargo_status",
                  "original_embargo_status", "provider_ids", "alias_components",
                  "reach_ids", "drainage_area_km2", "role", "roles") if k in meta}
        roster.update(site_ids=ids.tolist(), supported_site_ids=ids[support].tolist(),
                      partition_commitment_sha256=hashes.get(f"{panel}/val.npz"),
                      group_ids=meta.get("voltage_group_ids", meta.get("group_ids")), coords=train.coords)
        rosters[panel] = roster
        if panel in target_graphs:
            target_graphs[panel] = train.W_phys
        if train.domain == "power":
            yield panel, (ids, train.y, dict(meta, dates_train_ns=train.dates.asi8, mask_train=train.mask))


def build_roster(lower, targets, roots, manifests):
    selected = [*lower, *targets]
    if not targets or len(set(selected)) != len(selected) or not set(selected) <= manifests.keys():
        raise ValueError("Choose distinct lower and target panels from the supplied manifests")
    rosters = {}
    graphs = dict.fromkeys(targets)
    power = ledger.audit_power_profile_ancestry(_read_rosters(selected, roots, manifests, rosters, graphs))
    ledger.validate_panel_harmonization(rosters.values())
    prior = {p: rosters[p] for p in lower}
    for row in prior.values():
        if "roles" not in row and "role" not in row:
            row["role"] = "whole_field_diagnostic"
    crosswalk = ledger.build_prior_use_crosswalk(prior, {p: rosters[p] for p in targets})
    rotations, ordinary = {}, {}
    for panel, target in crosswalk.items():
        roster = rosters[panel]
        target.update({k: roster[k] for k in ("site_ids", "level", "is_l2_derived_thinning", "window_id",
                                              "partition_commitment_sha256", "status", "exposure_status",
                                              "embargo_status", "original_embargo_status") if k in roster})
        family = _family(roster)
        nested = bool(target["prior_used_site_ids"]) or any(
            family and _family(r) == family and r["variable"] == roster["variable"]
            for r in prior.values())
        if roster.get("exposure_status") == "DEV_EXPOSED" or (
                family == "F3" and target["window_start"][:4] == "2022"):
            target["role"] = "retrospective_dev_exposed"
        elif nested and roster["domain"] != "power":
            target["role"] = "incremental_novel_target"
            rotations[panel] = ledger.select_novel_sentinel_rotations(
                roster["site_ids"], target["novel_target_site_ids"], group_ids=roster["group_ids"])
            continue
        else:
            target["role"] = "descriptive_nested"
        # Retrospective and descriptive panels keep the original grouped spatial draw.
        ids = np.asarray(roster["site_ids"])
        pairs = placement.sentinel_rotations(ids, graphs[panel], roster["coords"],
                                             stratify_all=True, group_ids=roster["group_ids"])
        ordinary[panel] = [dict(rotation=i, held_indices=held.tolist(), pool_indices=pool.tolist(),
                                held_site_ids=ids[held].tolist(), candidate_site_ids=ids[pool].tolist())
                           for i, (pool, held) in enumerate(pairs)]
    result = dict(sampling_frame=_sampling_frame(rosters, lower),
                  lower_panel_rosters={p: {k: v for k, v in r.items() if k != "coords"}
                                       for p, r in prior.items()},
                  prior_use_crosswalk=crosswalk, novel_sentinel_rotations=rotations,
                  sentinel_rotations=ordinary,
                  power_profile_ancestry=power, val_files_opened=0)
    result["roster_sha256"] = canonical_sha256(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--splits-root", type=Path, action="append", required=True)
    parser.add_argument("--lower-panels", required=True)
    parser.add_argument("--target-panels", required=True)
    parser.add_argument("--out-json", type=Path, required=True)
    args = parser.parse_args(argv)
    lower = [p.strip() for p in args.lower_panels.split(",") if p.strip()]
    targets = [p.strip() for p in args.target_panels.split(",") if p.strip()]
    with threadpool_limits(limits=1):
        result = build_roster(lower, targets, args.splits_root, load_manifests(args.manifest))
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    receipts.write(args.out_json, result)


if __name__ == "__main__":
    main()
