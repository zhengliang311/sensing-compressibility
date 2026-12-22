"""Fit and seal Phase 2B canaries, score validation and reproduce the exports from disk."""
import argparse
import os
from pathlib import Path
import pickle
import sys
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.run_phase2a_canaries import _changes, _verify, threadpool_limits
from sensingcompress.v2 import data_loading as dl, phase2a as engine, phase2b
from sensingcompress.v2 import placement as pl, receipts as rc

RESULTS = "phase2b_results.json"


def fit_and_seal(out, splits, cache, panels, *, manifest_path=None, threads=1,
                 device="cpu", skip_d4=False):
    """Only training inputs are opened here. Both fitted states share one receipt."""
    manifest = dl.phase2b_manifest(splits, manifest_path)
    rc.verify_splits(splits, panels, ("meta", "train"), manifest)
    config = dict(panels=list(panels), threads=threads, device=device, skip_d4=skip_d4,
                  percent=engine.PERCENT, thresholds=engine.THRESHOLDS,
                  d4_percent=engine.D4_PERCENT, covariance_grid=pl.CV_GRID)
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    # The shared receipt format fixes the config filename within each run directory.
    rc.write(out / rc.CONFIG, config)
    parameters, designs, forecasts, representations, resources = {}, {}, {}, {}, {}
    states = []
    for panel in panels:
        operations = resources[panel] = []
        with engine.measured(operations, "load_training"):
            train = dl.load_training(panel, splits)
        params, design, forecasts[panel], state = engine.fit_panel(panel, train, config, operations)
        with engine.measured(operations, "fit_domain_state"):
            domain_state = phase2b.fit_domain_state(panel, train, state, design, params)
        name = panel + ".pkl"
        with engine.measured(operations, "checkpoint"):
            with (cache / name).open("wb") as stream:
                pickle.dump((state, domain_state), stream, protocol=5)
        states.append(name)
        parameters[panel] = dict(**params, states=[name])
        designs[panel] = design
        representations[panel] = state.basis.metrics
        del train, state, domain_state
        print(f"Fitted {panel}, supported {params['n_supported']}/{params['n']}", flush=True)
    for name, value in zip(rc.FIT_FILES, (parameters, designs, forecasts, representations, resources),
                           strict=True):
        rc.write(out / name, value)
    rc.seal(out, splits, cache, list(panels), states, manifest)
    print("Stage A sealed", flush=True)


def score_validation(out, splits, cache, *, manifest_path=None, panels=None, target=None):
    """Read the sealed fits and only the validation inputs bound by their manifest."""
    target = target or out
    manifest = dl.phase2b_manifest(splits, manifest_path)
    panels = _verify(out, splits, cache, manifest, panels)
    rc.verify_splits(splits, panels, ("val",), manifest)
    hashes = rc.load(manifest)["sha256"]
    config = rc.load(out / rc.CONFIG)
    parameters = rc.load(out / "chosen_parameters.json")
    designs = rc.load(out / "placement_orders.json")
    forecasts = rc.load(out / "forecast_arrays.json")
    scores, resources = {}, {}
    for panel in panels:
        operations = resources[panel] = []
        with engine.measured(operations, "load_checkpoint_and_validation"):
            name, = parameters[panel]["states"]
            with (cache / name).open("rb") as stream:
                state, domain_state = pickle.load(stream)
            val = dl.load_validation(panel, splits)
            flags = f"{panel}/val_flags.npz"
            aux = None
            if flags in hashes:
                rc.verify(splits / flags, hashes[flags])
                with np.load(splits / flags, allow_pickle=False) as data:
                    aux = dict(approved_clean_mask=data["approved_clean_mask"])
        design = designs[panel]
        result = engine.score_panel(state, val, design, forecasts[panel], config, operations)
        with engine.measured(operations, "domain_diagnostics"):
            result["domain_diagnostics"] = phase2b.score_domain_diagnostics(
                domain_state, state, val, design, result, val_aux=aux)
        scores[panel] = result
        del state, domain_state, val, aux
        print(f"Scored {panel}", flush=True)
    target.mkdir(parents=True, exist_ok=True)
    rc.write(target / rc.SCORES, dict(panels=scores, resources=resources))
    rc.seal_validation(out, target)
    print("Stage B sealed", flush=True)


def aggregate_and_summarize(out, splits, cache, *, manifest_path=None, panels=None, target=None):
    """Check both receipts before exporting the scientific and resource records."""
    start = perf_counter()
    target = target or out
    manifest = dl.phase2b_manifest(splits, manifest_path)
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
    rc.write(target / "phase2b_resources.json",
             dict(fit=rc.load(out / "fit_resources.json"), score=validated["resources"],
                  aggregate=dict(seconds=perf_counter() - start, peak_rss_mb=rc.peak_rss_mb())))
    print(f"Stage C exported {target / RESULTS}", flush=True)
    return result


def restart_check(out, splits, cache, *, manifest_path=None, panels=None):
    """Replay from sealed disk state without overwriting the original scores."""
    rc.verify_validation(out, out)
    original = rc.load(out / RESULTS)
    replay = out / "restart"
    args = dict(manifest_path=manifest_path, panels=panels, target=replay)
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
    parser.add_argument("--manifest-path", type=Path, help="Default: <splits-root>/manifest_phase2b.json")
    parser.add_argument("--checkpoint-root", type=Path, help="Default: <out-dir>/checkpoints")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2b")
    parser.add_argument("--panels", type=dl.parse_phase2b_panels,
                        help="Comma-separated subset of " + ", ".join(dl.PHASE2B))
    parser.add_argument("--stage", choices=("all", "fit", "score", "aggregate", "restart-check"),
                        default="all")
    parser.add_argument("--threads", type=int, help="BLAS and OpenMP threads, default 1 for fitting")
    parser.add_argument("--device", choices=("cpu", "cuda"), help="D4 device, default cpu for fitting")
    parser.add_argument("--skip-d4", action="store_true", help="Exclude D4 from this run at fit time")
    args = parser.parse_args(argv)
    out, splits = args.out_dir, args.splits_root
    paths = (out, splits, args.checkpoint_root or out / "checkpoints")
    stage = args.stage
    if stage in ("fit", "all"):
        threads = 1 if args.threads is None else args.threads
    else:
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
            fit_and_seal(*paths, args.panels or dl.PHASE2B, manifest_path=args.manifest_path,
                         threads=threads, device=args.device or "cpu", skip_d4=args.skip_d4)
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
