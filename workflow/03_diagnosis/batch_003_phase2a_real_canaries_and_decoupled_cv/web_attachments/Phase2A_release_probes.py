"""Offline review of sensing-compressibility at 7f393d9ced723721506155301c78021702508f23.

Run with the v2 Python dependencies and an LF checkout of the pinned revision.
    python Phase2A_release_probes.py /path/to/sensing-compressibility

Reads only the public batch_003 JSON and checksum files, imports the v2 code
and runs two small synthetic probes. No splits, checkpoints or remote jobs.
A successful exit confirms receipt and export checks. The two synthetic
diagnostics describe the pinned behavior and are intentionally not pass criteria.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

BATCH = "workflow/03_diagnosis/batch_003_phase2a_real_canaries_and_decoupled_cv/results"
sys.dont_write_bytecode = True


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def fields(obj):
    if isinstance(obj, dict):
        return sum(fields(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(fields(v) for v in obj)
    return 1


def check_receipts(folder, manifest):
    a = read(folder / "sealed_forecast_receipt.json")
    b = read(folder / "stage_b_scores_receipt.json")
    checks = {folder / name: h for name, h in a["sha256"].items()}
    checks[manifest] = a["manifest_sha256"]
    checks[folder / "phase2a_config.json"] = a["config_sha256"]
    checks[folder / "sealed_forecast_receipt.json"] = b["forecast_sha256"]
    checks[folder / "stage_b_scores.json"] = b["sha256"]["stage_b_scores.json"]
    checks[folder / "stage_b_scores_receipt.json"] = (
        folder / "stage_b_scores_receipt.sha256").read_text().strip()
    for path, expected in checks.items():
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, path)
    return len(checks)


def rotation_summary(rows):
    # Python 3.10 summed floats left to right. Preserve that behavior on 3.12+.
    groups = {}
    for row in rows:
        groups.setdefault((row["placement"], row["requested_b"]), []).append(row)
    out = []
    for (name, request), group in groups.items():
        valid = [v for v in group if v["cells"]]
        cells = sum(v["cells"] for v in valid)
        sse = 0.0
        for v in valid:
            sse += v["sse"]
        out.append(dict(placement=name, requested_b=request,
                        effective_b=[v["effective_b"] for v in group],
                        capacity_capped=any(v["capacity_capped"] for v in group),
                        rotations=len(group), scored_rotations=len(valid), cells=cells, sse=sse,
                        equal_weight_rmse=np.mean([v["rmse"] for v in valid]) if cells else None,
                        pooled_observed_cell_rmse=np.sqrt(sse / cells) if cells else None))
    return out


def inspect_panel(root, name, pf, counts):
    folder = root / "output/phase2a" / name
    manifest = root / "data/v2_splits_phase2a/manifest_phase2a.json"
    counts["receipt_checks"] += check_receipts(folder, manifest)
    scores = read(folder / "stage_b_scores.json")["panels"][name]
    expected = dict(parameters=read(folder / "chosen_parameters.json")[name],
                    representation=read(folder / "representation_metrics.json")[name],
                    **scores, rotation_summary=rotation_summary(scores["rotations"]))
    require(expected == read(folder / "phase2a_results.json")[name], name + " export mismatch")
    counts["export_fields"] += fields(expected)
    print(name, "reported replay", read(folder / "restart/restart_check.json"))
    design = read(folder / "placement_orders.json")[name]
    for rot in design["rotations"]:
        for arm, order in rot["orders"].items():
            require(len(set(order)) == len(order) and not set(order).intersection(rot["held"]), arm)
            counts["orders"] += 1
            for b in rot["budgets"]:
                require(b["effective_b"] == min(b["requested_b"], rot["capacity"]) <= len(order), arm)
                counts["prefixes"] += 1

    rows = scores["rotations"]
    for arm in ("MI", "P2_std", "P2_phys", "P5_block_a_opt"):
        areas = []
        for i in range(len(design["rotations"])):
            sizes = {v["effective_b"]: v["rmse"] for v in rows
                     if v["placement"] == arm and v["rotation"] == i}
            if sizes:
                x = sorted(sizes)
                area = sum((b-a)*(sizes[b]+sizes[a])/2 for a, b in zip(x, x[1:]))
                areas.append(area/(x[-1]-x[0]) if len(x) > 1 else sizes[x[0]])
        if areas:
            print(" ", arm, "achieved-width RMSE by rotation", np.round(areas, 4),
                  "mean", round(float(np.mean(areas)), 4))
    for arm in ("P2_phys", "P5_block_a_opt"):
        outages = [v for v in scores.get("hazards", []) if v["placement"] == arm]
        if outages:
            print(" ", arm, "normal, outage, increase (rotation 0)",
                  [round(float(np.mean([v[k] for v in outages])), 4)
                   for k in ("normal_rmse", "rmse", "degradation")])

    decisions = scores["q3"]["calibrated_decisions"]
    masked = {(v["placement"], v["ratio"]): v["effective_b"] for v in decisions
              if v["predictor"] == pf.MASKED}
    for v in decisions:
        if v["predictor"] != pf.MISMATCH:
            continue
        layout = v["placement"]
        curve = [(x["effective_b"], x["rmse"]) for x in rows
                 if x["placement"] == layout and x["rotation"] == 0]
        needed = min((b for b, loss in curve if loss <= v["epsilon"]), default=None)
        require(v["actual_min"] == needed, "minimum feasible budget")
        b = v["effective_b"]
        counts["identical_masked_calls"] += int(masked[layout, v["ratio"]] == b)
        if b is None:
            counts["correct_abstentions" if needed is None else "missed"] += 1
        elif dict(curve)[b] <= v["epsilon"]:
            counts["success"] += 1
            counts["success_already_feasible_at_minimum"] += int(needed == min(dict(curve)))
        else:
            counts["false_feasible"] += 1


def synthetic_probes(engine, pl, rep):
    def prefix(y):
        train = SimpleNamespace(y=y, mask=np.isfinite(y), nonnegative=False)
        return engine._prefix(train, len(y))

    # Two orthogonal, variable feeders and one constant, graph-linked target.
    x = np.array([[-.01, -.02, 0], [-.01, .02, 0], [.01, -.02, 0], [.01, .02, 0]] * 10)
    lap = rep._laplacian(np.array([[0., 0., 1.], [0., 0., 0.], [1., 0., 0.]]))
    config = dict(fusion="covariance", weight=.15, beta=.01)
    for units, factor in (("MW", 1), ("kW", 1000)):
        f = prefix(x * factor)
        f.placement = pl.fit_covariance(f.z, lap, config).std
        pick = engine._rank(f, np.arange(3), [1])["orders"]["P2_phys"][0]
        print(units, "scale", f.sd, "support", f.support, "first P2_phys pick", pick)

    y = np.full((2000, 1), np.nan)
    y[:99, 0] = 0.
    y[99, 0] = 1.
    f = prefix(y)
    print("5% observed, last value a spike, support", f.support,
          "observed second moment", float(np.mean(f.z[:100]**2)),
          "filled second moment", float(pl.ledoit_wolf(f.z)[0][0, 0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path, nargs="?", default=Path.cwd())
    repo = parser.parse_args().repository.resolve()
    sys.path.insert(0, str(repo))
    from sensingcompress.v2 import data_loading, phase2a, placement, prior_forecast, representation

    totals = Counter()
    for panel in data_loading.PHASE2A:
        inspect_panel(repo / BATCH, panel, prior_forecast, totals)
    print(dict(totals))
    synthetic_probes(phase2a, placement, representation)

