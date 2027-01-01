"""Read only the archived diagnostic products used by the manuscript."""
from functools import lru_cache
import json
import math
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[2]
DIAG = ROOT / "workflow" / "03_diagnosis"
FIGURES = ROOT / "paper" / "figures"
TABLES = ROOT / "paper" / "tables"


@lru_cache(None)
def read(batch_num, relative_to_results):
    """Load a JSON ledger once. Callers treat the returned data as read-only."""
    batch, = DIAG.glob(f"batch_{batch_num:03d}_*")
    path = batch / "results" / relative_to_results
    # The monthly availability diagnostic is UTF-16. json detects the BOM.
    with path.open("rb") as stream:
        return json.load(stream)


def australian_losses():
    """Split the recorded JLL using event probabilities from the training archive."""
    freeze = read(13, "tier1a_freeze_diagnostics_compact.json")
    scores = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    if scores["forecast_sha256"] != freeze["forecast_sha256"]:
        raise ValueError("Australian forecasts differ from the evaluated set")
    output = {}
    for field, row in scores["level1"]["variables"].items():
        # Each field has a single observed event class across all targets.
        preds = [x["models"] for x in freeze["level1_predictions_compact"]
                 if x["variable"] == field]
        hit = row["positive_hits"] == len(preds)
        if row["scored"] != len(preds) or not (hit or row["censored"] == len(preds)):
            raise ValueError(f"Mixed or unsupported targets for {field}")
        output[field] = {}
        for model, (joint, brier) in row["losses"].items():
            key = "achievability" if hit else "no_hit_probability"
            event = fmean(-math.log(p[model][key]) for p in preds)
            if not hit:
                if not math.isclose(event, joint, abs_tol=1e-10):
                    raise ValueError(f"Inconsistent all-censored loss for {field}")
                event = joint
            output[field][model] = dict(joint_log_loss=joint, event_log_loss=event,
                                        conditional_budget_contribution=joint - event,
                                        brier=brier)
    return output
