"""Run Phase 2C mechanistic or D4 diagnostics on materialized training and validation windows.

Use --splits-root for a common panel directory or repeat it for separate materializations.
By default the task-specific directories from materialize_phase2c_controls.py are used.
"""

import argparse
from pathlib import Path
import sys

import numpy as np
from scipy.sparse.csgraph import laplacian
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.run_phase2c_l0_controls import _training, _validation, _weather_graphs
from sensingcompress.v2 import data_loading as dl, phase2a, phase2c_controls as controls
from sensingcompress.v2 import placement, receipts
from sensingcompress.v2.scaling_protocol import LEGACY_BUDGET_CONVENTION, canonical_budget_grid


USGS = "usgs_huc05_L0_q"
LAMAH = "lamah_ce_L0_q_aspub"
FEEDER = ("feederbw_4ch_p_mean", "feederbw_4ch_abs_p_mean")
MECHANISTIC = (USGS, LAMAH, "lamah_ce_L0_q_qc_strict", FEEDER[0], "feederbw_4ch_s_mean")
SEEDS = (20261222, 20261223, 20261224)


def _split_root(panel, roots):
    label = ("usgs_det" if panel == USGS else
             "lamah_qc" if panel.startswith("lamah_") else "feederbw4ch")
    matches = [folder for root in roots for folder in (root, root / f"v2_splits_phase2c_{label}")
               if (folder / panel / "train.npz").is_file()]
    if len(matches) != 1:
        raise ValueError(f"Expected one materialized split for {panel}, found {matches}")
    return matches[0]


def _weather(panel, root, train):
    if train.domain == "power":
        return _weather_graphs(receipts.load(root / "origin_weather_graphs.json"), panel, train)


def mechanistic(panel, root):
    train = _training(panel, root)
    trial = controls.fit_prescale_mechanisms(train, _weather(panel, root, train),
                                            scaling_grid=canonical_budget_grid)
    val = _validation(panel, root)
    scores = controls.score_prescale_mechanisms(trial, val)
    q3 = scores["q3"]
    q3["budget_convention"] = LEGACY_BUDGET_CONVENTION
    if "budget_sufficiency" in q3:
        q3["recency_equivalence"] = {
            row["predictor"]: row.pop("recency_equivalence")
            for row in q3["budget_sufficiency"] if "recency_equivalence" in row}
    return dict(budget_convention=LEGACY_BUDGET_CONVENTION, panel=panel, unit=train.unit,
                train_rows=len(train.y), validation_rows=len(val.y),
                n_supported=int(trial.fit.support.sum()), **scores)


def _d4_group(panels, roots, args):
    """Hold the signed-power placement fixed across both FeederBW channels and heads."""
    from sensingcompress.v2 import transformer_d4 as d4

    feeder = panels == FEEDER
    variants = (("D4_full", d4.SIGNED_READOUT) if feeder else
                ("D4_full", "D4_temporal_only", d4.TOPOLOGY_CONSTRAINED,
                 d4.MATCHED_RANDOM_MASK, d4.SIGNED_READOUT))
    trains = {p: _training(p, roots[p]) for p in panels}
    first = trains[panels[0]]
    weather = _weather(panels[0], roots[panels[0]], first)
    _, pairs = controls.selection_cohort(first, weather)
    pool, held = pairs[0]
    if feeder:
        other = trains[panels[1]]
        groups = first.metadata.get("voltage_group_ids", first.metadata.get("group_ids"))
        other_groups = other.metadata.get("voltage_group_ids", other.metadata.get("group_ids"))
        if groups is None or len(held) != 28 or not np.array_equal(groups, other_groups):
            raise ValueError("FeederBW needs the Phase 2C grouped 28-sentinel split")
        if (not np.array_equal(first.site_ids, other.site_ids) or not first.dates.equals(other.dates)
                or not np.array_equal(first.mask, other.mask) or (first.W_phys != other.W_phys).nnz):
            raise ValueError("FeederBW training cohorts, times, masks or graphs differ")
    prefixes = {}
    for panel, train in trains.items():
        train.mask = train.mask & np.isfinite(train.y)
        prefixes[panel] = phase2a._prefix(train, len(train.y))
    supported = np.logical_and.reduce([fit.support for fit in prefixes.values()])
    candidates = placement.eligible_candidates(pool, supported)
    budget = (first.y.shape[1] + 4) // 5
    if len(candidates) < budget:
        raise ValueError("Insufficient common supported candidates for the 20% D4 budget")
    # Match the existing D4 canary's physical prior and fixed P2_phys covariance.
    lap = laplacian(first.W_phys, normed=True).toarray()
    reference = prefixes[panels[0]]
    params = dict(fusion="precision_raw", weight=.15, beta=.01)
    cov = placement.fit_covariance(reference.z, lap, params).std
    sites = placement.a_optimal(cov, candidates, max_budget=budget, target_weights=reference.target_var)
    options = dict(device=args.device, threads=args.threads)
    fits = {}
    for panel, train in trains.items():
        fit = prefixes[panel]
        fits[panel] = d4.fit_d4_suite(
            train, fit.mu, fit.sd, lap, sites, [budget], variants=variants, seeds=SEEDS,
            epochs=args.epochs, batch_size=args.batch_size, k_hops=2, max_train_rows=None, **options)
    results = {}
    for panel, train in trains.items():
        val = _validation(panel, roots[panel])
        val.mask = val.mask & np.isfinite(val.y)
        if panel == panels[0]:
            dates, mask = val.dates, val.mask
        elif not dates.equals(val.dates) or not np.array_equal(mask, val.mask):
            raise ValueError("FeederBW validation times or masks differ")
        if not val.mask[:, held].any():
            raise ValueError(f"No observed validation sentinels for {panel}")
        fit = prefixes[panel]
        scores = d4.score_d4_suite(fits[panel], val, fit.mu, fit.sd, lap, sites, held,
                                  nonnegative=train.nonnegative, **options)
        for row in scores["per_seed"]:
            row["reached_epoch_cap"] = row["epochs"] == args.epochs
        results[panel] = dict(budget_convention=LEGACY_BUDGET_CONVENTION,
                              unit=train.unit, train_rows=len(train.y), validation_rows=len(val.y),
                              **scores)
    return dict(budget_convention=LEGACY_BUDGET_CONVENTION,
                n_fits=sum(len(v) for v in fits.values()), variants=variants, seeds=SEEDS,
                max_epochs=args.epochs, batch_size=args.batch_size, device=args.device,
                placement="P2_phys", placement_panel=panels[0], covariance=params, budget=budget,
                retained=sites, sentinels=held, sentinel_ids=first.site_ids[held], panels=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("mechanistic", "d4-diagnostics"), required=True)
    parser.add_argument("--splits-root", type=Path, action="append", help="Repeat for separate roots")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2c_prescale")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--device", default="cuda", help="D4 device, e.g. cuda:0 or cpu")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args(argv)
    if min(args.threads, args.epochs, args.batch_size) < 1:
        parser.error("Threads, epochs and batch size must be positive")
    panels = MECHANISTIC if args.mode == "mechanistic" else (*FEEDER, LAMAH)
    roots = {p: _split_root(p, args.splits_root or [dl.DATA]) for p in panels}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=args.threads):
        if args.mode == "mechanistic":
            for panel in panels:
                result = mechanistic(panel, roots[panel])
                receipts.write(args.out_dir / f"mechanistic_{panel}.json", result)
                print(f"Scored {panel}", flush=True)
        else:
            for name, group in (("feederbw", FEEDER), ("lamah", (LAMAH,))):
                result = _d4_group(group, roots, args)
                receipts.write(args.out_dir / f"d4_{name}.json", result)
                print(f"Scored {name} ({result['n_fits']} fits)", flush=True)


if __name__ == "__main__":
    main()
