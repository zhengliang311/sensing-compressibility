"""Fit and seal development forecasts, score validation, or replay B and C from disk."""
import argparse
import os
from contextlib import nullcontext
from pathlib import Path
import pickle
import sys
from time import perf_counter

try:
    from threadpoolctl import threadpool_limits
except ImportError:
    def threadpool_limits(limits=None):
        return nullcontext()

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from sensingcompress.v2 import data_loading as dl, phase2a as engine
from sensingcompress.v2 import placement as pl, receipts as rc

RESULTS = "phase2a_results.json"


def fit_and_seal(out, splits, cache, panels, *, manifest_path=None, threads=1,
                 device="cpu", skip_d4=False):
    """Stage A opens only the manifest, training window and static metadata."""
    manifest = dl.phase2a_manifest(splits, manifest_path)
    config = dict(panels=list(panels), threads=threads, device=device, skip_d4=skip_d4,
                  percent=engine.PERCENT, thresholds=engine.THRESHOLDS,
                  d4_percent=engine.D4_PERCENT, covariance_grid=pl.CV_GRID)
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    rc.verify_splits(splits, panels, ("meta", "train"), manifest)
    rc.write(out / rc.CONFIG, config)
    parameters, orders, forecasts, representations, resources = {}, {}, {}, {}, {}
    states = []
    for panel in panels:
        operations = resources[panel] = []
        with engine.measured(operations, "load_training"):
            train = dl.load_training(panel, splits)
        params, orders[panel], forecasts[panel], state = engine.fit_panel(
            panel, train, config, operations)
        name = panel + ".pkl"
        with engine.measured(operations, "checkpoint"):
            with (cache / name).open("wb") as stream:
                pickle.dump(state, stream, protocol=5)
        states.append(name)
        parameters[panel] = dict(**params, states=[name])
        representations[panel] = state.basis.metrics
        del train, state
        print(f"Fitted {panel}, supported {params['n_supported']}/{params['n']}", flush=True)
    for name, value in zip(rc.FIT_FILES, (parameters, orders, forecasts, representations, resources),
                           strict=True):
        rc.write(out / name, value)
    rc.seal(out, splits, cache, list(panels), states, manifest)
    print("Stage A sealed", flush=True)


def _verify(out, splits, cache, manifest, panels):
    frozen = rc.verify_forecast(out, splits, cache, manifest)
    if panels is not None and list(panels) != frozen:
        raise ValueError("Requested panels differ from the sealed run")
    return frozen


def score_validation(out, splits, cache, *, manifest_path=None, panels=None, target=None):
    """Stage B can run in a new process using the sealed checkpoints alone."""
    target = target or out
    manifest = dl.phase2a_manifest(splits, manifest_path)
    panels = _verify(out, splits, cache, manifest, panels)
    rc.verify_splits(splits, panels, ("val",), manifest)
    config = rc.load(out / rc.CONFIG)
    parameters = rc.load(out / "chosen_parameters.json")
    orders = rc.load(out / "placement_orders.json")
    forecasts = rc.load(out / "forecast_arrays.json")
    scores, resources = {}, {}
    for panel in panels:
        operations = resources[panel] = []
        with engine.measured(operations, "load_checkpoint_and_validation"):
            name, = parameters[panel]["states"]
            with (cache / name).open("rb") as stream:
                state = pickle.load(stream)
            val = dl.load_validation(panel, splits)
        scores[panel] = engine.score_panel(state, val, orders[panel], forecasts[panel],
                                           config, operations)
        del state, val
        print(f"Scored {panel}", flush=True)
    target.mkdir(parents=True, exist_ok=True)
    rc.write(target / rc.SCORES, dict(panels=scores, resources=resources))
    rc.seal_validation(out, target)
    print("Stage B sealed", flush=True)


def aggregate_and_summarize(out, splits, cache, *, manifest_path=None, panels=None, target=None):
    """Stage C checks both receipts before creating any export."""
    start = perf_counter()
    target = target or out
    manifest = dl.phase2a_manifest(splits, manifest_path)
    panels = _verify(out, splits, cache, manifest, panels)
    rc.verify_validation(out, target)
    validated = rc.load(target / rc.SCORES)
    parameters = rc.load(out / "chosen_parameters.json")
    metrics = rc.load(out / "representation_metrics.json")
    result = {}
    for panel in panels:
        scores = validated["panels"][panel]
        result[panel] = dict(parameters=parameters[panel], representation=metrics[panel],
                             **scores, rotation_summary=engine.summarize_rotations(scores["rotations"]))
    rc.write(target / RESULTS, result)
    rc.write(target / "phase2a_resources.json",
             dict(fit=rc.load(out / "fit_resources.json"), score=validated["resources"],
                  aggregate=dict(seconds=perf_counter() - start, peak_rss_mb=rc.peak_rss_mb())))
    print(f"Stage C exported {target / RESULTS}", flush=True)
    return result


def _changes(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return len(a.keys() ^ b.keys()) + sum(_changes(a[k], b[k]) for k in a.keys() & b.keys())
    if isinstance(a, list) and isinstance(b, list):
        return abs(len(a) - len(b)) + sum(_changes(x, y) for x, y in zip(a, b))
    return int(a != b)


def restart_check(out, splits, cache, *, manifest_path=None, panels=None):
    """Leave the original score, receipts and exports intact during replay."""
    rc.verify_validation(out, out)
    original = rc.load(out / RESULTS)
    replay = out / "restart"
    args = dict(manifest_path=manifest_path, panels=panels, target=replay)
    score_validation(out, splits, cache, **args)
    aggregate_and_summarize(out, splits, cache, **args)
    changes = _changes(original, rc.load(replay / RESULTS))
    rc.write(replay / "restart_check.json", dict(changed_scientific_fields=changes))
    if changes:
        raise ValueError(f"Restart changed {changes} scientific fields")
    print("Restart reproduced all scientific fields", flush=True)
    return changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-root", type=Path, default=dl.SPLITS)
    parser.add_argument("--manifest-path", type=Path, help="Default: <splits-root>/manifest_phase2a.json")
    parser.add_argument("--checkpoint-root", type=Path, help="Default: <out-dir>/checkpoints")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2a")
    parser.add_argument("--panels", type=dl.parse_panels, help="Comma-separated subset of " + ", ".join(dl.PHASE2A))
    parser.add_argument("--stage", choices=("all", "fit", "score", "aggregate", "restart-check"), default="all")
    parser.add_argument("--threads", type=int, help="BLAS and OpenMP threads, default 1 for fitting")
    parser.add_argument("--device", choices=("cpu", "cuda"), help="D4 device, default cpu for fitting")
    parser.add_argument("--skip-d4", action="store_true", help="Exclude D4 from this run at fit time")
    args = parser.parse_args(argv)
    out, splits = args.out_dir, args.splits_root
    cache = args.checkpoint_root or out / "checkpoints"
    paths = (out, splits, cache)
    stage = args.stage
    if stage in ("fit", "all"):
        threads = 1 if args.threads is None else args.threads
    else:
        # Verify the settings before using them to configure the process.
        rc.verify(out / rc.CONFIG, rc.load(out / rc.FORECAST).get("config_sha256"))
        config = rc.load(out / rc.CONFIG)
        threads = config["threads"]
        if args.threads is not None and args.threads != threads:
            parser.error("--threads differs from the frozen fit")
        if (args.device and args.device != config["device"]) or (args.skip_d4 and not config["skip_d4"]):
            parser.error("The selected D4 settings differ from the frozen fit")
    if threads < 1:
        parser.error("--threads must be positive")
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[key] = str(threads)
    shared = dict(manifest_path=args.manifest_path, panels=args.panels)
    with threadpool_limits(limits=threads):
        if stage in ("fit", "all"):
            fit_and_seal(*paths, args.panels or dl.PHASE2A, manifest_path=args.manifest_path,
                         threads=threads, device=args.device or "cpu", skip_d4=args.skip_d4)
        if stage in ("score", "all"):
            score_validation(*paths, **shared)
        if stage in ("aggregate", "all"):
            return aggregate_and_summarize(*paths, **shared)
        if stage == "restart-check":
            return restart_check(*paths, **shared)


if __name__ == "__main__":
    main()
