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
from sensingcompress.v2 import placement, receipts as rc

RESULTS = "phase2c_results.json"
STAGE3A_MANIFEST = "stage3a_hpc_manifest.json"
# The Stage 3A TAMU materializer names its panels by bus count, without an L0/L1/L2 suffix.
TAMU_LEVELS = {"tamu_load_N1125": "L0", "tamu_voltage_N2000": "L1", "tamu_voltage_N10000": "L2"}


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
    levels.update(TAMU_LEVELS[name] for name in names if name in TAMU_LEVELS)
    return levels


def _check_l2(panel, metadata, allow_l2):
    is_l2 = "L2" in _panel_levels(panel, metadata)
    if is_l2 and not allow_l2:
        raise ValueError(f"L2 panel {panel} requires explicit --allow-l2")
    return is_l2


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
                 allow_l2=False):
    """Open only static metadata, training windows and optional origin graphs."""
    manifest = _manifest(splits, manifest_path)
    panels = _select_panels(manifest, panels, allow_l2=allow_l2)
    rc.verify_splits(splits, panels, ("meta", "train"), manifest)
    expected = rc.load(manifest)["sha256"].get("origin_weather_graphs.json")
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
            # A hash-only manifest may omit a level recorded solely in meta.npz.
            # Keep that classification for cold scoring without reopening training inputs.
            if _check_l2(panel, train.metadata, allow_l2):
                config.setdefault("l2_panels", []).append(panel)
            params, designs[panel], forecasts[panel], state = controls.fit_panel(
                train, panel=panel, n_random_seeds=n_random_seeds,
                sparse_graph_layers=sparse_graph_layers,
                allow_fixed_power_weather=allow_fixed_power_weather,
                origin_weather_graphs=_weather_graphs(weather, panel, train))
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
                     allow_l2=False):
    """Score validation using only the fitted checkpoint and sealed design and forecasts."""
    target = target or out
    manifest = _manifest(splits, manifest_path)
    frozen = _verify(out, splits, cache, manifest, panels)
    panels = _select_panels(manifest, panels, allow_l2=allow_l2, default=frozen)
    config = rc.load(out / rc.CONFIG)
    if config.get("l2_panels") and not allow_l2:
        raise ValueError(f"Scoring L2 panels {config['l2_panels']} requires explicit --allow-l2")
    rc.verify_splits(splits, panels, ("val",), manifest)
    hashes = rc.load(manifest)["sha256"]
    parameters = rc.load(out / "chosen_parameters.json")
    designs = rc.load(out / "placement_orders.json")
    forecasts = rc.load(out / "forecast_arrays.json")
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


def restart_check(out, splits, cache, *, manifest_path=None, panels=None, allow_l2=False):
    """Replay scoring and aggregation in a separate directory from sealed fit files."""
    rc.verify_validation(out, out)
    original = rc.load(out / RESULTS)
    replay = out / "restart"
    args = dict(manifest_path=manifest_path, panels=panels, target=replay, allow_l2=allow_l2)
    score_validation(out, splits, cache, **args)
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
    parser.add_argument("--allow-l2", action="store_true", help="Permit explicitly selected L2 panels")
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
            fit_and_seal(*paths, **shared, **settings, origin_weather_graphs=args.origin_weather_graphs,
                         sparse_graph_layers=args.sparse_layers,
                         allow_fixed_power_weather=args.allow_fixed_power_weather)
        if stage in ("score", "all"):
            score_validation(*paths, **shared)
        if stage in ("aggregate", "all"):
            result = aggregate_and_summarize(*paths, **shared)
            if stage == "all":
                restart_check(*paths, **shared)
            return result
        if stage == "restart-check":
            return restart_check(*paths, **shared)


if __name__ == "__main__":
    main()
