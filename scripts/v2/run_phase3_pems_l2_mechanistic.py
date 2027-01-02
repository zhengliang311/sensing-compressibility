"""Run frozen Stage 1 + Stage 2a/2b + Q3 mechanistic evaluation on Phase 3 PeMS L2 extension."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.run_phase2c_l0_controls import _training, _validation
from sensingcompress.v2 import phase2c_controls as controls, receipts
from sensingcompress.v2.scaling_protocol import LEGACY_BUDGET_CONVENTION, canonical_budget_grid

PANEL = "pems_04050607_mainline_L2"
HISTORICAL_5L2_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"


def _d_eff(z: np.ndarray) -> float:
    n = z.shape[1]
    gram = (z.T @ z) / max(1, len(z))
    eig = np.linalg.eigvalsh(gram)
    eig = eig[eig > 1e-12]
    if not len(eig):
        return 0.0
    p = eig / eig.sum()
    return float(np.exp(-(p * np.log(p)).sum()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    with threadpool_limits(limits=args.threads):
        train = _training(PANEL, args.splits_root)
        # Strict train-only fit before opening val.npz
        trial = controls.fit_prescale_mechanisms(
            train,
            None,
            panel=PANEL,
            scaling_grid=canonical_budget_grid,
            sparse_graph_layers=True,
        )
        vc = controls.variance_concentration(trial.fit.sd, trial.fit.support)
        sup_sd = trial.fit.sd[trial.fit.support]
        scale_cv = float(np.std(sup_sd) / np.mean(sup_sd)) if len(sup_sd) and np.mean(sup_sd) > 0 else 0.0
        d_eff_val = _d_eff(trial.fit.z[:, trial.fit.support])
        fit_seconds = perf_counter() - start
        val = _validation(PANEL, args.splits_root)
        scores = controls.score_prescale_mechanisms(trial, val)

    q3 = scores["q3"]
    q3["budget_convention"] = LEGACY_BUDGET_CONVENTION
    if "budget_sufficiency" in q3:
        q3["recency_equivalence"] = {
            row["predictor"]: row.pop("recency_equivalence")
            for row in q3["budget_sufficiency"]
            if "recency_equivalence" in row
        }

    result = dict(
        panel=PANEL,
        phase3_role="post_stage3b_l2_extension",
        alters_frozen_stage3b_5l2_score=False,
        historical_5l2_freeze_sha256=HISTORICAL_5L2_FREEZE_SHA256,
        budget_convention=LEGACY_BUDGET_CONVENTION,
        unit=train.unit,
        train_rows=len(train.y),
        validation_rows=len(val.y),
        n_supported=int(trial.fit.support.sum()),
        d_eff=round(d_eff_val, 4),
        c_sigma=round(float(vc["c_sigma"]), 5),
        scale_cv=round(scale_cv, 5),
        fit_seconds=fit_seconds,
        wall_seconds=perf_counter() - start,
        peak_rss_mb=receipts.peak_rss_mb(),
        **scores,
    )
    out_path = args.out_dir / f"mechanistic_{PANEL}.json"
    tmp = out_path.with_suffix(".json.tmp")
    receipts.write(tmp, result)
    digest = receipts.digest(tmp)
    tmp.replace(out_path)
    out_path.with_suffix(".sha256").write_text(digest + "\n", encoding="ascii")
    print(
        f"Scored {PANEL}: N_sup={result['n_supported']} d_eff={result['d_eff']} "
        f"K_optw={result['matched_rewiring']['K_optw']} "
        f"rew_p={result['matched_rewiring']['empirical_p_value']:.4f} "
        f"in {result['wall_seconds']:.1f}s (peak RSS {result['peak_rss_mb']:.1f} MiB)",
        flush=True,
    )


if __name__ == "__main__":
    main()
