"""Fit and score Q5 panels or aggregate their paired results."""
import argparse
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.benchmark_phase2c_d4_and_l2 import _training
from scripts.v2.run_phase2c_prescale_diagnostics import (
    _budget_fractions, _rotations, _split_root, _weather,
)
from sensingcompress.v2 import phase2c_controls as controls, phase3_fault_robustness as q5, receipts
from sensingcompress.v2.phase3_fault_robustness import aggregate_q5_portfolio


def _write(path, result):
    receipt = path.with_suffix(".sha256")
    tmp = path.with_suffix(".json.tmp")
    digest = receipt.with_suffix(".sha256.tmp")
    receipts.write(tmp, result)
    digest.write_text(receipts.digest(tmp) + "\n", encoding="ascii")
    tmp.replace(path)
    digest.replace(receipt)


def _split_identity(folder, has_weather):
    identity = {f"{name}_npz_sha256": receipts.digest(folder / f"{name}.npz")
                for name in ("train", "meta", "val")}
    if has_weather:
        graph_file = folder.parent / "origin_weather_graphs.json"
        identity["origin_weather_graphs_sha256"] = receipts.digest(graph_file)
    return identity


def _run(panel, root, args):
    output = args.out_dir / f"q5_{panel}.json"
    folder = root / panel
    config = dict(rotations=list(args.rotations), fractions=list(map(float, args.fractions)),
                  sparse_layers=args.sparse_layers, max_budget_cap=args.max_budget_cap,
                  skip_qr_above=args.skip_qr_above)
    request = dict(**config, outage_seeds=args.outage_seeds, splits_root=str(root.resolve()))
    receipt = output.with_suffix(".sha256")
    if args.skip_existing and output.is_file() and receipt.is_file():
        if receipts.digest(output) == receipts.read(receipt).strip():
            existing = receipts.load(output)
            if existing["panel"] != panel or existing["config"] != request:
                raise ValueError(f"{output} contains a different Q5 request")
            identity = _split_identity(folder, "origin_weather_graphs_sha256" in existing)
            if any(existing.get(key) != value for key, value in identity.items()):
                raise ValueError(f"{output} was scored on different Q5 inputs")
            print(f"Skipped {panel}", flush=True)
            return

    started = perf_counter()
    train = _training(folder)
    weather = None
    if controls.is_feederbw(train, panel):
        # Only dated weather cutoffs need the training calendar.
        with np.load(folder / "train.npz") as data:
            if "dates_train_ns" in data:
                train.dates = pd.DatetimeIndex(data["dates_train_ns"].view("datetime64[ns]"))
        weather = _weather(panel, root, train)
    state = q5.fit_panel(train, panel, origin_weather_graphs=weather, **config)
    del train, state.fit.placement_cov, state.fit.std_placement_cov
    fit_seconds = perf_counter() - started
    # Even byte-level access to validation waits until training decisions are complete.
    identity = _split_identity(folder, bool(weather))
    with np.load(folder / "val.npz", allow_pickle=False) as data:
        val = SimpleNamespace(y=data["Y_val_raw"], mask=data["mask_val"])
    result = q5.score_panel(state, val, outage_seeds=args.outage_seeds)
    elapsed = perf_counter() - started
    result.update(identity)
    result["config"] = request
    result["resources"].update(threads=args.threads, fit_seconds=fit_seconds, wall_seconds=elapsed)
    _write(output, result)
    print(f"Scored {panel} in {elapsed:.3f}s, peak RSS {receipts.peak_rss_mb():.1f} MiB", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aggregate-dir", type=Path, help="Directory of completed q5_*.json panels")
    parser.add_argument("--aggregate-out", type=Path, help="Portfolio summary JSON")
    parser.add_argument("--splits-root", type=Path, action="append")
    parser.add_argument("--panels", help="Comma-separated development panel IDs")
    parser.add_argument("--rotations", type=_rotations, default="0")
    parser.add_argument("--fractions", type=_budget_fractions, default=q5.FRACTIONS,
                        help="Fractions of total sites, rounded up and capped at eligible capacity")
    parser.add_argument("--outage-seeds", type=int, default=10)
    parser.add_argument("--sparse-layers", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-budget-cap", type=int)
    parser.add_argument("--skip-qr-above", type=int, default=3500,
                        help="Upper size for legacy raw QR. Energy-weighted QR always runs.")
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args(argv)
    if args.aggregate_dir or args.aggregate_out:
        if not (args.aggregate_dir and args.aggregate_out):
            parser.error("Specify both --aggregate-dir and --aggregate-out")
        if args.panels or args.splits_root or args.out_dir:
            parser.error("Run aggregation separately from panel fitting")
        inputs = sorted(args.aggregate_dir.glob("q5_*.json"))
        if args.aggregate_out.resolve() in {p.resolve() for p in inputs}:
            parser.error("Choose a portfolio output distinct from q5_*.json inputs")
        portfolio = aggregate_q5_portfolio(inputs)
        args.aggregate_out.parent.mkdir(parents=True, exist_ok=True)
        receipts.write(args.aggregate_out, portfolio)
        return
    if not (args.panels and args.splits_root and args.out_dir):
        parser.error("Panel fitting requires --splits-root, --panels and --out-dir")
    panels = [p.strip() for p in args.panels.split(",")]
    if not all(panels) or len(set(panels)) != len(panels):
        parser.error("Specify distinct, nonempty panel IDs")
    if args.threads < 1 or args.outage_seeds < 1 or args.skip_qr_above < 3500:
        parser.error("Threads and outage seeds must be positive and --skip-qr-above >= 3500")
    if args.max_budget_cap is not None and args.max_budget_cap < 0:
        parser.error("Budget cap must be nonnegative")
    roots = {p: _split_root(p, args.splits_root) for p in panels}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=args.threads):
        for panel in panels:
            _run(panel, roots[panel], args)


if __name__ == "__main__":
    main()
