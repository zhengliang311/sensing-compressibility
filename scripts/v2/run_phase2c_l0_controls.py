"""Fit, seal, score and independently replay Phase 2C L0 mechanistic controls."""
import argparse
import json
import os
from pathlib import Path
import pickle
import sys
from time import perf_counter

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.run_phase2a_canaries import _changes, _verify, threadpool_limits
from sensingcompress.v2 import data_loading as dl, phase2a, phase2c_controls as controls
from sensingcompress.v2 import exposure_ledger, placement, receipts as rc, scaling_protocol

RESULTS = "phase2c_results.json"
STAGE3A_MANIFEST = "stage3a_hpc_manifest.json"
# The Stage 3A TAMU and Phase 2C FeederBW 4-channel materializers name panels without an L0/L1/L2 suffix.
TAMU_LEVELS = {"tamu_load_N1125": "L0", "tamu_voltage_N2000": "L1", "tamu_voltage_N10000": "L2"}
KNOWN_PANEL_LEVELS = {
    **TAMU_LEVELS,
    "feederbw_4ch_p_mean": "L0",
    "feederbw_4ch_s_mean": "L0",
    "feederbw_4ch_abs_p_mean": "L0",
    "feederbw_4ch_mean_abs_p": "L0",
}


def _manifest(splits, manifest_path):
    if manifest_path is not None:
        return Path(manifest_path)
    matches = sorted(splits.glob("manifest_phase2c_*.json"))
    if (splits / STAGE3A_MANIFEST).is_file():
        matches.append(splits / STAGE3A_MANIFEST)
    if not matches:
        matches = [p for p in (dl.phase2b_manifest(splits), dl.phase2a_manifest(splits)) if p.is_file()]
    if len(matches) != 1:
        problem = "Ambiguous" if matches else "Missing"
        raise ValueError(f"{problem} split manifest in {splits}. Specify --manifest-path")
    return matches[0]


def _panel_levels(panel, metadata):
    names = (panel, metadata.get("panel_id"), metadata.get("panel"), metadata.get("level"))
    levels = {part for name in names if name for part in str(name).upper().split("_")
              if part in ("L0", "L1", "L2")}
    levels.update(KNOWN_PANEL_LEVELS[name] for name in names if name in KNOWN_PANEL_LEVELS)
    return levels


def _canonical_level(panel, *sources):
    levels = set().union(*(_panel_levels(panel, source) for source in sources))
    if len(levels) != 1:
        raise ValueError(f"{panel}: missing or ambiguous panel level {sorted(levels)}")
    return levels.pop()


def _check_l2(panel, metadata, allow_l2):
    is_l2 = "L2" in _panel_levels(panel, metadata)
    if is_l2 and not allow_l2:
        raise ValueError(f"L2 panel {panel} requires explicit --allow-l2")
    return is_l2


def _add_stage3c_arguments(parser):
    parser.add_argument("--allow-l2", action="store_true", help="Opt in to authorized L2 development")
    parser.add_argument("--roster-json", type=Path, help="Committed Stage 3B roster")
    parser.add_argument("--stage3c-allowlist-json", type=Path, help="Approved development windows and roles")
    parser.add_argument("--frozen-predictions-json", type=Path, help="Stage 3B predictions or prediction suite")
    parser.add_argument("--expected-freeze-sha256", help="Independently retained prediction digest")


def _stage3c_arguments(args):
    return {key: getattr(args, key, None) for key in (
        "roster_json", "stage3c_allowlist_json", "frozen_predictions_json", "expected_freeze_sha256")}


def _manifest_metadata(data, panel):
    panels = data.get("panels")
    return panels.get(panel, {}) if isinstance(panels, dict) else data


def _require_stage3c_inputs(panel, allow_l2, roster_json, stage3c_allowlist_json,
                            frozen_predictions_json, expected_freeze_sha256):
    if not allow_l2:
        raise ValueError(f"L2 panel {panel} requires explicit --allow-l2")
    if (roster_json is None or stage3c_allowlist_json is None or frozen_predictions_json is None
            or not expected_freeze_sha256):
        raise ValueError(f"{panel}: --allow-l2 requires Stage 3C authorization with --roster-json, "
                         "--stage3c-allowlist-json, --frozen-predictions-json and --expected-freeze-sha256")


def _authorize_stage3c(panel, metadata, info, *, allow_l2, roster_json=None,
                      stage3c_allowlist_json=None, frozen_predictions_json=None,
                      expected_freeze_sha256=None):
    """Authorize a panel and its outcome window before any validation read, including hashing."""
    levels = _panel_levels(panel, metadata) | _panel_levels(panel, info)
    if "L2" not in levels:
        return None, []
    _require_stage3c_inputs(panel, allow_l2, roster_json, stage3c_allowlist_json,
                           frozen_predictions_json, expected_freeze_sha256)
    if levels != {"L2"}:
        raise ValueError(f"{panel}: ambiguous panel level")
    from scripts.v2.build_stage3b_roster_and_crosswalk import verify_roster

    def load(value):
        if isinstance(value, (list, dict)):
            return value
        try:
            return rc.load(value)
        except OSError as exc:
            raise ValueError(f"Missing Stage 3C authorization input {value}") from exc

    roster = verify_roster(load(roster_json))
    target = roster.get("prior_use_crosswalk", {}).get(panel)
    record = exposure_ledger.stage3c_record(panel, target, metadata, info)
    exposure_ledger.check_stage3c_dev_eligibility([record], load(stage3c_allowlist_json))
    predictions = scaling_protocol.verify_frozen_predictions(
        load(frozen_predictions_json), expected_freeze_sha256=expected_freeze_sha256)
    rows = [p for p in predictions if p.get("panel_id") == panel]
    identity = dict(level="L2", roster_sha256=roster["roster_sha256"], role=target["role"],
                    window_start=target["window_start"], window_end=target["window_end"])
    if not rows or any(p.get(k) != v for p in rows for k, v in identity.items()):
        raise ValueError(f"{panel}: missing or mismatched frozen panel, window, role or roster")
    return roster, rows


def _check_frozen_design(panel, predictions, grids):
    """Match every frozen placement to the actual training-only design on its rotation."""
    if len(grids) != 3 or {row.get("rotation") for row in predictions} != {0, 1, 2}:
        raise ValueError(f"{panel}: expected frozen predictions on all three rotations")
    for row in predictions:
        grid = grids[row["rotation"]]
        for key in ("supported_site_ids", "held_site_ids", "candidate_site_ids", "effective_budgets",
                    "partition_commitment_sha256", "descriptor_sha256", "d_eff", "c_sigma", "missing_rate"):
            if key not in grid or not np.array_equal(grid[key], row.get(key)):
                raise ValueError(f"{panel}: frozen {key} differs from training design")
        order = grid["installation_order"].get(row.get("placement"))
        if order is None or not np.array_equal(order, row.get("installation_order")):
            raise ValueError(f"{panel}: frozen installation_order differs from training design")
        scale = ("standardized_baseline_scale" if row.get("metric") == "equal_site_standardized"
                 else "baseline_scale")
        if row.get("baseline_scale") != grid[scale]:
            raise ValueError(f"{panel}: frozen {scale} differs from training design")


def _select_panels(manifest, panels, *, allow_l2=False, default=None):
    """Require explicit selection before opening any Stage 3A panel windows."""
    data = rc.load(manifest)
    available = [key.split("/")[0] for key in data["sha256"] if key.endswith("/train.npz")]
    metadata = data.get("panels", {})
    if not isinstance(metadata, dict):  # Earlier manifests list panel names only.
        metadata = {}
    stage3a = manifest.name == STAGE3A_MANIFEST or (
        manifest.name == "manifest.json" and (manifest.parent / STAGE3A_MANIFEST).is_file())
    if panels is None:
        levels = {level for p in available for level in _panel_levels(p, metadata.get(p, data))}
        if stage3a or len(levels) > 1:
            raise ValueError("Stage 3A and multi-level manifests require explicit --panels")
        panels = available if default is None else default
    panels = list(panels)
    if not panels or len(set(panels)) != len(panels) or not set(panels) <= set(available):
        raise ValueError("Choose distinct panels from " + ", ".join(available))
    for panel in panels:
        _check_l2(panel, metadata.get(panel, data), allow_l2)
    return panels


def _training(panel, splits):
    if panel in dl.PHASE2B:
        return dl.load_training(panel, splits)
    # The frozen loader's panel registry predates the Phase 2C split manifests.
    root = splits / panel
    with np.load(root / "meta.npz") as meta, np.load(root / "train.npz") as train:
        def graph(key):
            return csr_matrix((meta[key + "_data"], meta[key + "_indices"],
                               meta[key + "_indptr"]), shape=tuple(meta[key + "_shape"]))

        return dl.Training(
            train["Y_train_raw"], train["mask_train"],
            pd.DatetimeIndex(train["dates_train_ns"].view("datetime64[ns]")),
            graph("W_phys_sym"), meta.get("coords"), meta["domain"].item(), meta["unit"].item(),
            meta["nonnegative"].item(), meta["n_test_locked"].item(),
            json.loads(meta["metadata_json"].item()), graph("W_phys_directed"), meta["site_ids"])


def _validation(panel, splits):
    if panel in dl.PHASE2B:
        return dl.load_validation(panel, splits)
    with np.load(splits / panel / "val.npz") as val:
        return dl.Window(val["Y_val_raw"], val["mask_val"],
                         pd.DatetimeIndex(val["dates_val_ns"].view("datetime64[ns]")))


def _clean_mask(panel, splits, hashes):
    # Stage 3A USGS stores the approved mask in the already verified validation archive.
    with np.load(splits / panel / "val.npz") as val:
        if "approved_clean_mask" in val.files:
            return val["approved_clean_mask"]
    # Both LamaH arms share one cohort. The materializer stores its mask with the strict arm.
    qc = f"{panel}/val_qc_mask.npz"
    if panel == "lamah_ce_L0_q_aspub" and qc not in hashes:
        qc = "lamah_ce_L0_q_qc_strict/val_qc_mask.npz"
    flags = f"{panel}/val_flags.npz"
    if qc in hashes:
        rc.verify(splits / qc, hashes[qc])
        with np.load(splits / qc) as data:
            return data["qc_clean_mask"] if "qc_clean_mask" in data else data["val_qc_mask"]
    if flags in hashes:
        rc.verify(splits / flags, hashes[flags])
        with np.load(splits / flags) as data:
            return data["approved_clean_mask"]


def _weather_graphs(source, panel, train):
    """Map exclusive row stops or ISO UTC cutoffs to graphs in training site order.

    JSON maps each stop to a dense matrix or {"edges": [[i, j, weight], ...]}
    with zero-based endpoints. A shared mapping may also be keyed by panel.
    """
    if source is None or not controls.is_feederbw(train, panel):
        return None
    source = source.get(panel, source)
    if "site_ids" in source and not np.array_equal(np.asarray(source["site_ids"], str), train.site_ids):
        raise ValueError(f"Weather site order differs from {panel}")
    graphs = {}
    for key, item in source.get("origins", source).items():
        if key.isdecimal():
            stop = int(key)
        else:
            cutoff = pd.to_datetime(key, utc=True).tz_localize(None)
            stop = int(train.dates.searchsorted(cutoff))
        if not 0 < stop < len(train.y) or stop in graphs:
            raise ValueError(f"Invalid or duplicate weather graph cutoff {key}")
        if isinstance(item, dict):
            if "origin_stop" in item:
                cutoff = pd.to_datetime(item["origin_stop"], utc=True).tz_localize(None)
                if cutoff != train.dates[stop]:
                    raise ValueError(f"Weather cutoff differs from training row {stop}")
            u, v, weights = np.asarray(item["edges"], float).reshape(-1, 3).T
            graph = csr_matrix((weights, (u, v)), shape=train.W_phys.shape)
        else:
            graph = csr_matrix(item, dtype=float)
        if (graph.shape != train.W_phys.shape or not np.isfinite(graph.data).all()
                or (graph.data < 0).any()):
            raise ValueError(f"Invalid weather graph for {panel} at {key}")
        graphs[stop] = graph.maximum(graph.T).tocsr()
    if not graphs:
        raise ValueError(f"No origin graphs for {panel}")
    return graphs


def fit_and_seal(out, splits, cache, panels=None, *, manifest_path=None, threads=1,
                 n_rewire_seeds=25, n_random_seeds=10, origin_weather_graphs=None,
                 allow_fixed_power_weather=False, sparse_graph_layers: bool = False,
                 allow_l2=False, roster_json=None, stage3c_allowlist_json=None,
                 frozen_predictions_json=None, expected_freeze_sha256=None, stage="fit"):
    """Open only static metadata, training windows and optional origin graphs."""
    manifest = _manifest(splits, manifest_path)
    panels = _select_panels(manifest, panels, allow_l2=allow_l2)
    rc.verify_splits(splits, panels, ("meta", "train"), manifest)
    data = rc.load(manifest)
    expected = data["sha256"].get("origin_weather_graphs.json")
    if origin_weather_graphs is None and expected and any(p.startswith("feederbw_") for p in panels):
        path = splits / "origin_weather_graphs.json"
        if path.is_file() or not allow_fixed_power_weather:
            origin_weather_graphs = path
    if origin_weather_graphs is not None and not Path(origin_weather_graphs).is_file():
        raise ValueError(f"Missing weather graphs at {origin_weather_graphs}")
    config = dict(panels=panels, threads=threads, sparse_graph_layers=sparse_graph_layers,
                  n_rewire_seeds=n_rewire_seeds,
                  n_random_seeds=n_random_seeds, percent=phase2a.PERCENT,
                  thresholds=phase2a.THRESHOLDS, covariance_grid=placement.CV_GRID,
                  weather_sha256=rc.digest(origin_weather_graphs) if origin_weather_graphs else None)
    if origin_weather_graphs and expected and expected != config["weather_sha256"]:
        raise ValueError("SHA-256 mismatch for origin_weather_graphs.json")
    weather = rc.load(origin_weather_graphs) if origin_weather_graphs else None
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    parameters, designs, forecasts, representations, resources = {}, {}, {}, {}, {}
    states = []
    for panel in panels:
        operations = resources[panel] = []
        with phase2a.measured(operations, "fit_controls"):
            train = _training(panel, splits)
            info = _manifest_metadata(data, panel)
            roster, meta = None, None
            if _check_l2(panel, train.metadata, allow_l2) or _check_l2(panel, info, allow_l2):
                config.setdefault("l2_panels", []).append(panel)
                # An isolated training-only fit can still be made without a freeze.
                # Only a design fitted against the committed roster can be scored.
                if stage == "all" or any(arg is not None for arg in (
                        roster_json, stage3c_allowlist_json, frozen_predictions_json, expected_freeze_sha256)):
                    from scripts.v2.build_stage3b_roster_and_crosswalk import panel_metadata
                    roster, predictions = _authorize_stage3c(
                        panel, train.metadata, info, allow_l2=allow_l2, roster_json=roster_json,
                        stage3c_allowlist_json=stage3c_allowlist_json,
                        frozen_predictions_json=frozen_predictions_json,
                        expected_freeze_sha256=expected_freeze_sha256)
                    meta = panel_metadata(panel, train, info, roster=roster)
            params, designs[panel], forecasts[panel], state = controls.fit_panel(
                train, panel=panel, n_random_seeds=n_random_seeds, roster=roster, meta=meta,
                sparse_graph_layers=sparse_graph_layers,
                allow_fixed_power_weather=allow_fixed_power_weather,
                origin_weather_graphs=_weather_graphs(weather, panel, train))
            if roster is not None:
                grids = [r["scaling_grid"] for r in designs[panel]["rotations"]]
                _check_frozen_design(panel, predictions, grids)
        name = panel + ".pkl"
        with (cache / name).open("wb") as stream:
            pickle.dump(state, stream, protocol=5)
        states.append(name)
        parameters[panel] = dict(**params, states=[name])
        if "realized_backend" in params:
            config["realized_backend"] = params["realized_backend"]
        representations[panel] = state.basis.metrics if designs[panel]["rotations"] else None
        del train, state
        print(f"{panel} {params.get('status', 'fitted')}, supported {params['n_supported']}/{params['n']}",
              flush=True)
    rc.write(out / rc.CONFIG, config)
    for name, value in zip(rc.FIT_FILES, (parameters, designs, forecasts, representations, resources),
                           strict=True):
        rc.write(out / name, value)
    rc.seal(out, splits, cache, panels, states, manifest)


def score_validation(out, splits, cache, *, manifest_path=None, panels=None, target=None,
                     allow_l2=False, roster_json=None, stage3c_allowlist_json=None,
                     frozen_predictions_json=None, expected_freeze_sha256=None):
    """Score validation using only the fitted checkpoint and sealed design and forecasts."""
    target = target or out
    manifest = _manifest(splits, manifest_path)
    frozen = _verify(out, splits, cache, manifest, panels)
    panels = _select_panels(manifest, panels, allow_l2=allow_l2, default=frozen)
    config = rc.load(out / rc.CONFIG)
    if config.get("l2_panels") and not allow_l2:
        raise ValueError(f"Scoring L2 panels {config['l2_panels']} requires explicit --allow-l2")
    data = rc.load(manifest)
    hashes = data["sha256"]
    parameters = rc.load(out / "chosen_parameters.json")
    designs = rc.load(out / "placement_orders.json")
    forecasts = rc.load(out / "forecast_arrays.json")
    for panel in panels:
        info = _manifest_metadata(data, panel)
        if panel in config.get("l2_panels", ()) or "L2" in _panel_levels(panel, info):
            rc.verify_splits(splits, [panel], ("meta",), manifest)
            with np.load(splits / panel / "meta.npz") as static:
                metadata = json.loads(static["metadata_json"].item())
            _, predictions = _authorize_stage3c(
                panel, metadata, info, allow_l2=allow_l2, roster_json=roster_json,
                stage3c_allowlist_json=stage3c_allowlist_json, frozen_predictions_json=frozen_predictions_json,
                expected_freeze_sha256=expected_freeze_sha256)
            grids = [r.get("scaling_grid", {}) for r in designs[panel]["rotations"]]
            _check_frozen_design(panel, predictions, grids)
            if any(grid["partition_commitment_sha256"] != hashes[f"{panel}/val.npz"] for grid in grids):
                raise ValueError(f"{panel}: validation partition differs from frozen commitment")
    rc.verify_splits(splits, panels, ("val",), manifest)
    scores, resources = {}, {}
    for panel in panels:
        operations = resources[panel] = []
        with phase2a.measured(operations, "score_controls"):
            name, = parameters[panel]["states"]
            with (cache / name).open("rb") as stream:
                state = pickle.load(stream)
            scores[panel] = controls.score_panel(
                state, _validation(panel, splits), designs[panel], forecasts[panel],
                n_rewire_seeds=config["n_rewire_seeds"], qc_clean_mask=_clean_mask(panel, splits, hashes))
            del state
        print(f"Scored {panel}", flush=True)
    target.mkdir(parents=True, exist_ok=True)
    rc.write(target / rc.SCORES, dict(panels=scores, resources=resources))
    rc.seal_validation(out, target)


def _rotation_summary(rows):
    # On small panels several percentages request the same sensor count.
    unique = {(r["rotation"], r["placement"], r["requested_b"]): r for r in rows}
    targeted = {r["placement"]: r["target_aware_upper_bound"] for r in unique.values()}
    return [dict(row, target_aware_upper_bound=targeted[row["placement"]])
            for row in phase2a.summarize_rotations(unique.values())]


def aggregate_and_summarize(out, splits, cache, *, manifest_path=None, panels=None, target=None,
                            allow_l2=False):
    """Verify both receipts and keep runtime measurements separate from scientific fields."""
    start = perf_counter()
    target = target or out
    manifest = _manifest(splits, manifest_path)
    frozen = _verify(out, splits, cache, manifest, panels)
    panels = _select_panels(manifest, panels, allow_l2=allow_l2, default=frozen)
    rc.verify_validation(out, target)
    validated = rc.load(target / rc.SCORES)
    parameters = rc.load(out / "chosen_parameters.json")
    metrics = rc.load(out / "representation_metrics.json")
    result = {}
    for panel in panels:
        scores = validated["panels"][panel]
        result[panel] = dict(parameters=parameters[panel], representation=metrics[panel],
                             **scores, rotation_summary=_rotation_summary(scores["rotations"]))
        if "matched_qc_clean_rotations" in scores:
            result[panel]["matched_qc_clean_summary"] = _rotation_summary(scores["matched_qc_clean_rotations"])
    rc.write(target / RESULTS, result)
    rc.write(target / "phase2c_resources.json",
             dict(fit=rc.load(out / "fit_resources.json"), score=validated["resources"],
                  aggregate=dict(seconds=perf_counter() - start, peak_rss_mb=rc.peak_rss_mb())))
    print(f"Exported {target / RESULTS}", flush=True)
    return result


def restart_check(out, splits, cache, *, manifest_path=None, panels=None, allow_l2=False,
                  roster_json=None, stage3c_allowlist_json=None, frozen_predictions_json=None,
                  expected_freeze_sha256=None):
    """Replay scoring and aggregation in a separate directory from sealed fit files."""
    rc.verify_validation(out, out)
    original = rc.load(out / RESULTS)
    replay = out / "restart"
    args = dict(manifest_path=manifest_path, panels=panels, target=replay, allow_l2=allow_l2)
    score_validation(out, splits, cache, **args, roster_json=roster_json,
                     stage3c_allowlist_json=stage3c_allowlist_json,
                     frozen_predictions_json=frozen_predictions_json,
                     expected_freeze_sha256=expected_freeze_sha256)
    aggregate_and_summarize(out, splits, cache, **args)
    changes = _changes(original, rc.load(replay / RESULTS))
    rc.write(replay / "restart_check.json", dict(changed_scientific_fields=changes))
    print(f"Restart changed {changes} scientific fields", flush=True)
    if changes:
        raise ValueError(f"Restart changed {changes} scientific fields")
    return changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-root", type=Path, default=dl.SPLITS)
    parser.add_argument("--manifest-path", type=Path, help="Override automatic split manifest discovery")
    parser.add_argument("--checkpoint-root", type=Path, help="Default <out-dir>/checkpoints")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2c")
    parser.add_argument("--panels", help="Comma-separated names, required for Stage 3A or mixed levels")
    _add_stage3c_arguments(parser)
    parser.add_argument("--stage", choices=("all", "fit", "score", "aggregate", "restart-check"),
                        default="all")
    parser.add_argument("--threads", type=int, help="BLAS and OpenMP threads (default 1)")
    parser.add_argument("--sparse-layers", action="store_true",
                        help="Use CSR graph layers for selection, final fitting and calibration")
    parser.add_argument("--n-rewire-seeds", type=int, help="Matched physical rewires (default 25)")
    parser.add_argument("--n-random-seeds", type=int, help="Random layouts (default 10)")
    parser.add_argument("--origin-weather-graphs", type=Path, help="FeederBW graphs by origin (JSON)")
    parser.add_argument("--allow-fixed-power-weather", action="store_true",
                        help="Allow non-strict FeederBW replay when origin graphs are unavailable")
    args = parser.parse_args(argv)
    out, stage = args.out_dir, args.stage
    paths = (out, args.splits_root, args.checkpoint_root or out / "checkpoints")
    panels = [p.strip() for p in args.panels.split(",")] if args.panels is not None else None
    shared = dict(manifest_path=args.manifest_path, panels=panels, allow_l2=args.allow_l2)
    authorization = _stage3c_arguments(args)
    fitting = stage in ("fit", "all")
    settings = dict(threads=1, n_rewire_seeds=25, n_random_seeds=10)
    if not fitting:
        rc.verify(out / rc.CONFIG, rc.load(out / rc.FORECAST)["config_sha256"])
        config = rc.load(out / rc.CONFIG)
        if args.sparse_layers and not config.get("sparse_graph_layers", False):
            parser.error("--sparse-layers must match the sealed fit")
        if args.origin_weather_graphs:
            rc.verify(args.origin_weather_graphs, config["weather_sha256"])
        settings = {key: config[key] for key in settings}
    for key, value in settings.items():
        requested = getattr(args, key)
        if requested is not None:
            if requested < 1 or (not fitting and requested != value):
                parser.error(f"--{key.replace('_', '-')} must be positive and match the sealed fit")
            settings[key] = requested
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = str(settings["threads"])
    with threadpool_limits(limits=settings["threads"]):
        if fitting:
            fit_and_seal(*paths, **shared, **settings, **authorization, stage=stage,
                         origin_weather_graphs=args.origin_weather_graphs,
                         sparse_graph_layers=args.sparse_layers,
                         allow_fixed_power_weather=args.allow_fixed_power_weather)
        if stage in ("score", "all"):
            score_validation(*paths, **shared, **authorization)
        if stage in ("aggregate", "all"):
            result = aggregate_and_summarize(*paths, **shared)
            if stage == "all":
                restart_check(*paths, **shared, **authorization)
            return result
        if stage == "restart-check":
            return restart_check(*paths, **shared, **authorization)


if __name__ == "__main__":
    main()
