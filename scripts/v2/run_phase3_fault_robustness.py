"""Fit and score Q5 from development split directories, one panel at a time."""
import argparse
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np
from threadpoolctl import threadpool_limits

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.benchmark_phase2c_d4_and_l2 import _training
from scripts.v2.run_phase2c_prescale_diagnostics import _budget_fractions, _rotations, _split_root
from sensingcompress.v2 import phase3_fault_robustness as q5, receipts


def _write(path, result):
    receipt = path.with_suffix(".sha256")
    tmp = path.with_suffix(".json.tmp")
    digest = receipt.with_suffix(".sha256.tmp")
    receipts.write(tmp, result)
    digest.write_text(receipts.digest(tmp) + "\n", encoding="ascii")
    tmp.replace(path)
    digest.replace(receipt)


def _run(panel, root, args):
    output = args.out_dir / f"q5_{panel}.json"
    params = dict(fusion=args.fusion, weight=args.weight, beta=args.beta)
    config = dict(rotations=list(args.rotations), fractions=list(map(float, args.fractions)),
                  params=params, sparse_layers=args.sparse_layers, max_budget_cap=args.max_budget_cap,
                  skip_qr_above=args.skip_qr_above)
    request = dict(**config, outage_seeds=args.outage_seeds, splits_root=str(root.resolve()))
    receipt = output.with_suffix(".sha256")
    if args.skip_existing and output.is_file() and receipt.is_file():
        if receipts.digest(output) == receipts.read(receipt).strip():
            existing = receipts.load(output)
            if existing["panel"] != panel or existing["config"] != request:
                raise ValueError(f"{output} contains a different Q5 request")
            print(f"Skipped {panel}", flush=True)
            return

    started = perf_counter()
    folder = root / panel
    state = q5.fit_panel(_training(folder), panel, **config)
    fit_seconds = perf_counter() - started
    with np.load(folder / "val.npz", allow_pickle=False) as data:
        val = SimpleNamespace(y=data["Y_val_raw"], mask=data["mask_val"])
    result = q5.score_panel(state, val, outage_seeds=args.outage_seeds)
    elapsed = perf_counter() - started
    result["config"] = request
    result["resources"].update(threads=args.threads, fit_seconds=fit_seconds, wall_seconds=elapsed)
    _write(output, result)
    print(f"Scored {panel} in {elapsed:.3f}s, peak RSS {receipts.peak_rss_mb():.1f} MiB", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-root", type=Path, action="append", required=True)
    parser.add_argument("--panels", required=True, help="Comma-separated development panel IDs")
    parser.add_argument("--rotations", type=_rotations, default="0")
    parser.add_argument("--fractions", type=_budget_fractions, default=q5.FRACTIONS,
                        help="Fractions of total sites, rounded up and capped at eligible capacity")
    parser.add_argument("--outage-seeds", type=int, default=10)
    parser.add_argument("--sparse-layers", action="store_true")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-budget-cap", type=int)
    parser.add_argument("--skip-qr-above", type=int, default=3500,
                        help="Upper size for legacy raw QR. Energy-weighted QR always runs.")
    parser.add_argument("--fusion", choices=("precision_raw", "precision_corr", "precision",
                                            "covariance", "lw"), default=q5.DEFAULT_PARAMS["fusion"])
    parser.add_argument("--weight", type=float, default=q5.DEFAULT_PARAMS["weight"])
    parser.add_argument("--beta", type=float, default=q5.DEFAULT_PARAMS["beta"])
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args(argv)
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
