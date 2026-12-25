"""Run Phase 2C mechanistic or D4 diagnostics on materialized training and validation windows.

Use --splits-root for a common panel directory or repeat it for separate materializations.
By default the task-specific directories from materialize_phase2c_controls.py are used.
"""

import argparse
from decimal import Decimal, InvalidOperation
from math import ceil
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from scipy.sparse.csgraph import laplacian
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.run_phase2c_l0_controls import (
    STAGE3A_MANIFEST, _add_stage3c_arguments, _authorize_stage3c, _check_frozen_design,
    _manifest_metadata, _panel_levels, _require_stage3c_inputs, _stage3c_arguments, _training,
    _validation, _weather_graphs,
)
from sensingcompress.v2 import data_loading as dl, phase2a, phase2c_controls as controls
from sensingcompress.v2 import decoders, placement, receipts
from sensingcompress.v2.scaling_protocol import LEGACY_BUDGET_CONVENTION, canonical_budget_grid


USGS = "usgs_huc05_L0_q"
LAMAH = "lamah_ce_L0_q_aspub"
FEEDER = ("feederbw_4ch_p_mean", "feederbw_4ch_abs_p_mean")
OPTION_A_ANCHORS = (dl.PEMS, "epa_ca_L0", FEEDER[0], LAMAH)
MECHANISTIC = (USGS, LAMAH, "lamah_ce_L0_q_qc_strict", FEEDER[0], "feederbw_4ch_s_mean")
SEEDS = (20261222, 20261223, 20261224)


def _split_root(panel, roots):
    folders = list(roots)
    if panel in MECHANISTIC or panel in FEEDER:
        label = ("usgs_det" if panel == USGS else
                 "lamah_qc" if panel.startswith("lamah_") else "feederbw4ch")
        folders.extend(root / f"v2_splits_phase2c_{label}" for root in roots)
    matches = [folder for folder in folders if (folder / panel / "train.npz").is_file()]
    if len(matches) != 1:
        raise ValueError(f"Expected one materialized split for {panel}, found {matches}")
    return matches[0]


def _weather(panel, root, train):
    if controls.is_feederbw(train, panel):
        return _weather_graphs(receipts.load(root / "origin_weather_graphs.json"), panel, train)


def _split_manifest(panel, root, manifest_path):
    """Use the controls runner's manifest precedence, including per-panel hydrology splits."""
    if manifest_path is not None:
        path = Path(manifest_path)
        if not path.is_file():
            raise ValueError(f"Missing split manifest {path}")
        return receipts.load(path)
    if root is None:
        return None
    paths = [*root.glob("manifest_phase2c_*.json"), root / STAGE3A_MANIFEST, root / panel / "manifest.json"]
    matches = [p for p in paths if p.is_file()]
    if not matches:
        matches = [p for p in (dl.phase2b_manifest(root), dl.phase2a_manifest(root)) if p.is_file()]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous split manifest in {root}. Specify --manifest-path")
    return receipts.load(matches[0]) if matches else None


def _panel_context(panel, root, train, *, manifest=None, **authorization):
    """Use static metadata and the same window convention as the blind exporter."""
    # Stage 3A also writes a digest-only manifest.json. It cannot authorize a
    # withdrawn L2 split, even if the older copy still lists all three files.
    data = manifest or {}
    if manifest is None and root is not None and (root / "manifest.json").is_file():
        data = receipts.load(root / "manifest.json")
    hashes = data.get("sha256", {})
    info = _manifest_metadata(data, panel)
    roster, predictions = _authorize_stage3c(panel, train.metadata, info, **authorization)
    if roster is not None:
        if manifest is None:
            raise ValueError(f"Missing split manifest in {root}. Specify --manifest-path")
        for name in ("train.npz", "meta.npz", "val.npz"):
            if not hashes.get(f"{panel}/{name}"):
                raise ValueError(f"Missing {panel}/{name} in active split manifest")
        partition = hashes[f"{panel}/val.npz"]
        if any(p.get("partition_commitment_sha256") != partition for p in predictions):
            raise ValueError(f"{panel}: validation partition differs from frozen commitment")
        for name in ("train.npz", "meta.npz"):
            receipts.verify(root / panel / name, hashes[f"{panel}/{name}"])
    elif authorization.get("roster_json") is not None:
        from scripts.v2.build_stage3b_roster_and_crosswalk import verify_roster
        source = authorization["roster_json"]
        roster = verify_roster(source if isinstance(source, dict) else receipts.load(source))
        target = roster.get("prior_use_crosswalk", {}).get(panel)
        if target is not None and hashes.get(f"{panel}/val.npz"):
            if target.get("partition_commitment_sha256") != hashes[f"{panel}/val.npz"]:
                raise ValueError(f"{panel}: validation partition differs from roster commitment")
        for name in ("train.npz", "meta.npz"):
            if hashes.get(f"{panel}/{name}"):
                receipts.verify(root / panel / name, hashes[f"{panel}/{name}"])
    meta = dict(train.metadata, **info)
    levels = _panel_levels(panel, meta)
    # Lower cutoff panels need the same date and variable normalization as their
    # prior-use records. Older diagnostics can lack an evaluation window or level.
    window = meta.get("val_date_range") or meta.get("window_end") or meta.get("val_end")
    if roster is not None or (levels and meta.get("variable") and (window or panel in dl.PHASE2A)):
        from scripts.v2.build_stage3b_roster_and_crosswalk import panel_metadata
        meta = panel_metadata(panel, train, info, roster=roster)
    elif len(levels) == 1:
        meta["level"] = levels.pop()
    return meta, roster, predictions


def _verify_design_and_validation(panel, root, manifest, predictions, grids):
    # Even hashing validation must wait until the training design is authorized.
    _check_frozen_design(panel, predictions, grids)
    receipts.verify(root / panel / "val.npz", manifest["sha256"][f"{panel}/val.npz"])


def mechanistic(panel, root, *, sparse_graph_layers: bool = False, allow_l2=False,
                roster_json=None, stage3c_allowlist_json=None, frozen_predictions_json=None,
                expected_freeze_sha256=None, manifest_path=None):
    train = _training(panel, root)
    manifest = _split_manifest(panel, root, manifest_path)
    meta, roster, predictions = _panel_context(
        panel, root, train, manifest=manifest, allow_l2=allow_l2, roster_json=roster_json,
        stage3c_allowlist_json=stage3c_allowlist_json, frozen_predictions_json=frozen_predictions_json,
        expected_freeze_sha256=expected_freeze_sha256)
    trial = controls.fit_prescale_mechanisms(train, _weather(panel, root, train), panel=panel,
                                            roster=roster, meta=meta, scaling_grid=canonical_budget_grid,
                                            sparse_graph_layers=sparse_graph_layers)
    if predictions:
        grids = [draw["scaling_grid"] for draw in trial.rotations]
        _verify_design_and_validation(panel, root, manifest, predictions, grids)
    elif roster is not None and manifest is not None and manifest.get("sha256", {}).get(f"{panel}/val.npz"):
        receipts.verify(root / panel / "val.npz", manifest["sha256"][f"{panel}/val.npz"])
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


def _budget_fractions(text):
    try:
        values = tuple(Decimal(f) for f in text.split(","))
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("Expected comma-separated budget fractions") from exc
    if not all(f.is_finite() and 0 < f <= 1 for f in values):
        raise argparse.ArgumentTypeError("Budget fractions must be in (0, 1]")
    return sorted(set(values))


def _rotations(text):
    try:
        indices = tuple(int(r) for r in text.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Expected comma-separated rotation numbers") from exc
    if len(set(indices)) != len(indices) or not set(indices) <= {0, 1, 2}:
        raise argparse.ArgumentTypeError("Choose distinct rotations from 0,1,2")
    return indices


def _loss(pred, val, subset):
    observed = val.mask[:, subset]
    error = pred[:, subset][observed] - val.y[:, subset][observed]
    sse = float(error @ error)
    return dict(n_cells=error.size, sse=sse, rmse=float(np.sqrt(sse / error.size)) if error.size else None)


def _aligned_score(comparison, pred, val, model, seed=None):
    row = dict(model=model, seed=seed)
    for kind in ("constrained", "fallback"):
        loss = _loss(pred, val, comparison[kind + "_sentinels"])
        row.update({f"{kind}_only_{key}": value for key, value in loss.items()})
    comparison["scores"].append(row)
    return row


def _score_baselines(models, val, held, sites, comparisons):
    """Use exactly the observed sentinel cells and retained inputs used by D4."""
    results = []
    for comparison in comparisons:
        b = comparison["b"]
        retained = sites[:b]
        for name, (model, params) in models.items():
            start = perf_counter()
            pred = model.predict(retained, val.y[:, retained], val.mask[:, retained])
            results.append(dict(b=b, model=name, params=params, **_loss(pred, val, held),
                                score_seconds=perf_counter() - start))
            _aligned_score(comparison, pred, val, name)
    return results


def _score_with_topology(fits, val, fit, lap, sites, held, nonnegative, device):
    """Score each fitted head once, retaining both native and topology-aligned errors.

    The suite summary discards the per-site predictions. Score topology first to
    recover its actual masks at each budget, then reduce all heads on those cells.
    Naturally full support belongs to neither subset.
    """
    import torch
    from sensingcompress.v2 import transformer_d4 as d4

    if np.intersect1d(sites, held).size:
        raise ValueError("D4 sentinels overlap retained sites")
    cuda = device.startswith("cuda")
    comparisons = {}
    rows = [None] * len(fits)
    topology_first = sorted(enumerate(fits), key=lambda pair: pair[1]["model"] != d4.TOPOLOGY_CONSTRAINED)
    for i, fitted in topology_first:
        row = rows[i] = fitted.copy()
        b, name = row["b"], row["model"]
        start = perf_counter()
        if cuda:
            torch.cuda.reset_peak_memory_stats(device)
        pred, cost = d4.score_d4(row.pop("state"), val.y, val.mask, fit.mu, fit.sd, lap, sites[:b],
                                 name, nonnegative=nonnegative, device=device, sentinels=held)
        constrained = cost.pop("constrained_sites")
        fallback = cost.pop("fallback_sites")
        if b not in comparisons:
            comparisons[b] = dict(b=b, constrained_sentinels=constrained,
                                  fallback_sentinels=fallback, scores=[])
        aligned = _aligned_score(comparisons[b], pred, val, name, row["seed"])
        # The matched random head shuffles support within rows, preserving both
        # subsets. Unrestricted heads retain their empty native mask diagnostics.
        for kind, subset in (("constrained", constrained), ("fallback", fallback)):
            for key, empty in (("n_cells", 0), ("rmse", None)):
                field = f"{kind}_only_{key}"
                row[field] = aligned[field] if subset else empty
        row.update(**_loss(pred, val, held), score_high_water_mb=cost.pop("peak_rss_mb"),
                   stop_epoch=row["epochs"], wall_seconds=row["train_seconds"] + (perf_counter() - start),
                   **cost)
        if cuda:
            row["cuda_peak_mb"] = max(row["cuda_peak_mb"], torch.cuda.max_memory_allocated(device) / 2**20)
    groups = {}
    for row in rows:
        groups.setdefault((row["b"], row["model"]), []).append(row)
    summary = []
    for (b, name), group in groups.items():
        rmses = [r["rmse"] for r in group]
        summary.append(dict(b=b, model=name, n_seeds=len(group), n_cells=group[0]["n_cells"],
                            mean_rmse=float(np.mean(rmses)), std_rmse=float(np.std(rmses)),
                            mean_train_seconds=float(np.mean([r["train_seconds"] for r in group])),
                            mean_latency_ms=float(np.mean([r["latency_ms"] for r in group])),
                            max_cuda_peak_mb=max(r["cuda_peak_mb"] for r in group)))
    return dict(per_seed=rows, summary=summary, subset_aligned_comparison=list(comparisons.values()))


def _cpu_parity(primary, cpu):
    """Pair each model, retained prefix and optimization seed across devices."""
    by_key = {(r["b"], r["model"], r["seed"]): r for r in cpu}
    comparisons = []
    for row in primary:
        b, model, seed = row["b"], row["model"], row["seed"]
        other = by_key[b, model, seed]
        comparison = dict(b=b, model=model, seed=seed, stop_epoch=row["stop_epoch"],
                          cpu_stop_epoch=other["stop_epoch"])
        for key in ("rmse", "constrained_only_rmse", "fallback_only_rmse"):
            comparison[key + "_difference"] = (
                row[key] - other[key] if row[key] is not None else None)
        comparisons.append(comparison)
    return comparisons


def _d4_group(panels, roots, args, rotation=0, *, roster_json=None, stage3c_allowlist_json=None,
              frozen_predictions_json=None, expected_freeze_sha256=None, manifest_path=None):
    """Resolve the full training design once for all requested D4 rotations."""
    trains = {p: _training(p, roots[p]) for p in panels}
    committed = {}
    for panel, train in trains.items():
        manifest = _split_manifest(panel, roots[panel], manifest_path)
        meta, roster, predictions = _panel_context(
            panel, roots[panel], train, manifest=manifest, allow_l2=args.allow_l2, roster_json=roster_json,
            stage3c_allowlist_json=stage3c_allowlist_json, frozen_predictions_json=frozen_predictions_json,
            expected_freeze_sha256=expected_freeze_sha256)
        train.mask = train.mask & np.isfinite(train.y)
        if predictions:
            from scripts.v2.export_stage3b_descriptors import export_panel
            grids = export_panel(train, meta, manifest["sha256"], roster=roster,
                                 sparse_layers=args.sparse_layers)["rotations"]
            _verify_design_and_validation(panel, roots[panel], manifest, predictions, grids)
            committed[panel] = grids
        elif roster is not None:
            from scripts.v2.export_stage3b_descriptors import export_panel
            hashes = manifest["sha256"] if manifest else {}
            committed[panel] = export_panel(train, meta, hashes,
                                            roster=roster, sparse_layers=args.sparse_layers)["rotations"]
            if hashes.get(f"{panel}/val.npz"):
                receipts.verify(roots[panel] / panel / "val.npz", hashes[f"{panel}/val.npz"])

    def evaluate(i):
        draws = {panel: grids[i] for panel, grids in committed.items()}
        return _d4_rotation(panels, roots, args, i, trains, draws)

    if isinstance(rotation, int):
        return evaluate(rotation)
    return ((i, evaluate(i)) for i in rotation)


def _d4_rotation(panels, roots, args, rotation, trains, committed):
    """Hold the signed-power placement fixed across both FeederBW channels and heads."""
    from sensingcompress.v2 import transformer_d4 as d4

    start = perf_counter()
    feeder = panels == FEEDER
    option_a = args.mode == "option-a-d4"
    seven_heads = option_a or args.mode == "grouped-d4-canary"
    variants = (d4.D4_OPTION_A_7_NAMES if seven_heads else
                ("D4_full", d4.SIGNED_READOUT) if feeder else
                ("D4_full", "D4_temporal_only", d4.TOPOLOGY_CONSTRAINED,
                 d4.MATCHED_RANDOM_MASK, d4.SIGNED_READOUT))
    compare_masks = d4.TOPOLOGY_CONSTRAINED in variants
    seeds = tuple(SEEDS[0] + i for i in range(args.seeds))
    devices = (args.device, "cpu") if args.compare_cpu else (args.device,)
    first = trains[panels[0]]
    if committed:
        draw = next(iter(committed.values()))
        if any(other["held_site_ids"] != draw["held_site_ids"] or
               other["installation_order"]["P2_phys"] != draw["installation_order"]["P2_phys"]
               for other in committed.values()):
            raise ValueError("D4 panels have different committed designs")
        index = {sid: i for i, sid in enumerate(first.site_ids)}
        held = np.array([index[sid] for sid in draw["held_site_ids"]])
        pool = np.setdiff1d(np.arange(len(index)), held)
    else:
        weather = _weather(panels[0], roots[panels[0]], first)
        _, pairs = controls.selection_cohort(first, weather)
        pool, held = pairs[rotation]
    if feeder or (option_a and controls.is_feederbw(first, panels[0])):
        groups = first.metadata.get("voltage_group_ids", first.metadata.get("group_ids"))
        if groups is None or (not option_a and len(held) != 28):
            raise ValueError("FeederBW needs the Phase 2C grouped sentinel split")
    if feeder:
        other = trains[panels[1]]
        other_groups = other.metadata.get("voltage_group_ids", other.metadata.get("group_ids"))
        if not np.array_equal(groups, other_groups):
            raise ValueError("FeederBW grouping differs between channels")
        if (not np.array_equal(first.site_ids, other.site_ids) or not first.dates.equals(other.dates)
                or not np.array_equal(first.mask, other.mask) or (first.W_phys != other.W_phys).nnz):
            raise ValueError("FeederBW training cohorts, times, masks or graphs differ")
    prefixes = {p: phase2a._prefix(t, len(t.y)) for p, t in trains.items()}
    supported = np.logical_and.reduce([fit.support for fit in prefixes.values()])
    candidates = placement.eligible_candidates(pool, supported)
    # D4 uses the legacy fractions of total sites, including 50%.
    fractions = args.budget_fracs if seven_heads else (Decimal(".20"),)
    requested = [ceil(f * first.y.shape[1]) for f in fractions]
    budgets = sorted(set(requested))
    if len(candidates) < budgets[-1]:
        raise ValueError(f"Need {budgets[-1]} common supported candidates, found {len(candidates)}")
    graph = laplacian(first.W_phys, normed=True).tocsr()
    lap = graph.toarray()  # D3 smoothing and the torch spatial readout use dense operators.
    prior = graph if args.sparse_layers else lap
    reference = prefixes[panels[0]]
    params = dict(fusion="precision_raw", weight=.15, beta=.01)
    cov = placement.fit_covariance(reference.z, prior, params).std
    if committed:
        order = draw["installation_order"]["P2_phys"]
        # The matrix pool is in column order. Ordinary draws use sorted IDs.
        actual = set(first.site_ids[candidates])
        for other in committed.values():
            expected = other["candidate_site_ids"]
            if not (len(candidates) == len(expected) == len(actual) and actual == set(expected)):
                raise ValueError("D4 candidate_site_ids differ from the committed design")
        if len(order) < budgets[-1]:
            raise ValueError("D4 budget outside the committed P2_phys design")
        sites = np.array([index[sid] for sid in order[:budgets[-1]]])
    else:
        sites = placement.a_optimal(cov, candidates, max_budget=budgets[-1], target_weights=reference.target_var)
    fits, baselines, panel_seconds = {}, {}, {}
    for panel, train in trains.items():
        tick = perf_counter()
        fit = prefixes[panel]
        if compare_masks:
            decoder_cov = cov if fit is reference else placement.fit_covariance(fit.z, prior, params).std
            common = fit.filled, fit.mu, fit.sd, decoder_cov, lap, train.nonnegative
            ridge_params = dict(alpha_rel=.25, gamma=.02)
            ridge = decoders.Decoder(decoders.D3_GRAPH, *common, param=ridge_params)
            for b in budgets:
                ridge.fit_ridge(sites[:b])
            baselines[panel] = {"D1_graph_reg_lmmse": (decoders.Decoder("D1", *common), params),
                                decoders.D3_GRAPH: (ridge, ridge_params)}
        for device in devices:
            fits[panel, device] = d4.fit_d4_suite(
                train, fit.mu, fit.sd, lap, sites, budgets, variants=variants, seeds=seeds,
                epochs=args.epochs, batch_size=args.batch_size, k_hops=2, max_train_rows=None,
                device=device, threads=args.threads)
        panel_seconds[panel] = perf_counter() - tick
    results = {}
    for panel, train in trains.items():
        tick = perf_counter()
        val = _validation(panel, roots[panel])
        val.mask = val.mask & np.isfinite(val.y)
        if panel == panels[0]:
            dates, mask = val.dates, val.mask
        elif not dates.equals(val.dates) or not np.array_equal(mask, val.mask):
            raise ValueError("FeederBW validation times or masks differ")
        if not val.mask[:, held].any():
            raise ValueError(f"No observed validation sentinels for {panel}")
        fit = prefixes[panel]

        def score(device):
            if compare_masks:
                scores = _score_with_topology(fits[panel, device], val, fit, lap, sites, held,
                                              train.nonnegative, device)
            else:
                scores = d4.score_d4_suite(fits[panel, device], val, fit.mu, fit.sd, lap, sites, held,
                                           nonnegative=train.nonnegative, device=device, threads=args.threads)
            for row in scores["per_seed"]:
                row["reached_epoch_cap"] = row["epochs"] == args.epochs
            return scores

        scores = score(args.device)
        if compare_masks:
            comparisons = scores["subset_aligned_comparison"]
            scores["baselines"] = _score_baselines(baselines[panel], val, held, sites, comparisons)
            if args.compare_cpu:
                cpu = scores["cpu"] = score("cpu")
                # D1 and D3 are deterministic CPU controls shared by both device comparisons.
                for primary, paired in zip(comparisons, cpu["subset_aligned_comparison"], strict=True):
                    paired["scores"].extend(r for r in primary["scores"] if r["seed"] is None)
                scores["cpu_parity"] = _cpu_parity(scores["per_seed"], cpu["per_seed"])
        results[panel] = dict(budget_convention=LEGACY_BUDGET_CONVENTION,
                              unit=train.unit, train_rows=len(train.y), validation_rows=len(val.y),
                              wall_seconds=panel_seconds[panel] + (perf_counter() - tick),
                              cuda_peak_mb=max(r["cuda_peak_mb"] for r in scores["per_seed"]),
                              **scores)
    result = dict(budget_convention=LEGACY_BUDGET_CONVENTION,
                  n_fits=sum(len(v) for v in fits.values()), variants=variants, seeds=seeds,
                  max_epochs=args.epochs, batch_size=args.batch_size, device=args.device,
                  threads=args.threads, realized_backend="sparse_csr" if prior is graph else "dense",
                  placement="P2_phys", placement_panel=panels[0], covariance=params,
                  retained=sites, sentinels=held, sentinel_ids=first.site_ids[held], panels=results,
                  wall_seconds=perf_counter() - start, peak_rss_mb=receipts.peak_rss_mb(),
                  cuda_peak_mb=max(p["cuda_peak_mb"] for p in results.values()))
    if option_a:
        result["rotation"] = rotation
    if seven_heads:
        result.update(devices=devices, budgets=budgets, n_nominal=first.y.shape[1],
                      n_candidates=len(candidates), budget_fracs=[float(f) for f in fractions],
                      layouts=[dict(b=b, retained=sites[:b], retained_ids=first.site_ids[sites[:b]])
                               for b in budgets])
    else:
        result["budget"] = budgets[0]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("mechanistic", "d4-diagnostics", "grouped-d4-canary", "option-a-d4"),
                        required=True)
    parser.add_argument("--splits-root", type=Path, action="append", help="Repeat for separate roots")
    parser.add_argument("--manifest-path", type=Path, help="Override automatic split manifest discovery")
    parser.add_argument("--panels", help="Comma-separated panel names under the supplied split roots")
    _add_stage3c_arguments(parser)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2c_prescale")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--sparse-layers", action="store_true", help="Use CSR graph layers")
    parser.add_argument("--device", default="cuda", help="D4 device, e.g. cuda:0 or cpu")
    parser.add_argument("--compare-cpu", action="store_true",
                        help="Also fit each grouped CUDA model on CPU with identical seeds")
    parser.add_argument("--seeds", type=int, default=3, help="Number of seeds starting at 20261222")
    parser.add_argument("--rotations", type=_rotations, default="0,1,2",
                        help="Option A sentinel rotations (default 0,1,2)")
    parser.add_argument("--budget-fracs", type=_budget_fractions,
                        help="Retained fractions of total sites (Option A 0.10,0.20,0.50, canary 0.20,0.50)")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args(argv)
    authorization = _stage3c_arguments(args)
    option_a = args.mode == "option-a-d4"
    if args.budget_fracs is None:
        args.budget_fracs = _budget_fractions("0.10,0.20,0.50" if option_a else "0.20,0.50")
    if min(args.threads, args.epochs, args.batch_size, args.seeds) < 1:
        parser.error("Threads, epochs, batch size and seed count must be positive")
    if args.compare_cpu and (args.mode != "grouped-d4-canary" or not args.device.startswith("cuda")):
        parser.error("--compare-cpu requires grouped-d4-canary with a CUDA device")
    panels = (MECHANISTIC if args.mode == "mechanistic" else
              OPTION_A_ANCHORS if option_a else (*FEEDER, LAMAH))
    if args.panels is not None:
        panels = tuple(p.strip() for p in args.panels.split(","))
        if not all(panels) or len(set(panels)) != len(panels):
            parser.error("--panels requires distinct, nonempty names")
        for panel in panels:
            if "L2" in _panel_levels(panel, {}):
                _require_stage3c_inputs(panel, args.allow_l2, **authorization)
        if args.mode in ("grouped-d4-canary", "d4-diagnostics") and len(set(panels).intersection(FEEDER)) == 1:
            parser.error("The paired FeederBW D4 comparison requires both " + ", ".join(FEEDER))
    if args.mode != "mechanistic" and args.device.startswith("cuda"):
        import torch
        if not torch.cuda.is_available():
            parser.error("CUDA unavailable, use --device cpu for a CPU-only run")
    roots = {p: _split_root(p, args.splits_root or [dl.DATA]) for p in panels}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=args.threads):
        if args.mode == "mechanistic":
            for panel in panels:
                result = mechanistic(panel, roots[panel], sparse_graph_layers=args.sparse_layers,
                                     manifest_path=args.manifest_path, allow_l2=args.allow_l2, **authorization)
                receipts.write(args.out_dir / f"mechanistic_{panel}.json", result)
                print(f"Scored {panel}", flush=True)
        else:
            paired = set(FEEDER) <= set(panels)
            groups = [("feederbw", FEEDER)] if paired else []
            groups.extend(("lamah" if p == LAMAH else p, (p,)) for p in panels if not paired or p not in FEEDER)
            rotations = args.rotations if option_a else (0,)
            prefix = "grouped_d4_canary" if args.mode == "grouped-d4-canary" else "d4"
            for name, group in groups:
                for rotation, result in _d4_group(group, roots, args, rotations,
                                                  manifest_path=args.manifest_path, **authorization):
                    label = f"option_a_d4_{name}_r{rotation}" if option_a else f"{prefix}_{name}"
                    receipts.write(args.out_dir / f"{label}.json", result)
                    print(f"Scored {label if option_a else name} ({result['n_fits']} fits)", flush=True)


if __name__ == "__main__":
    main()
