"""Phase 2B public-result cross-check for GitHub commit 24c151e0295fcf31bc5437d028b887401935b915.

Run python Phase2B_release_probes.py /path/to/sensing-compressibility
using an LF checkout of that revision, Python 3.10+ and NumPy.
Reads only the 51 published summary/receipt files. No network or raw panel access.
This checks internal consistency and derives descriptive contrasts. It cannot
authenticate upstream data, reconstruct predictions from the kept-on-HPC
checkpoints, or establish the independence of the reported experiments.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re

import numpy as np

ROOT = Path("workflow/03_diagnosis/batch_004_phase2b_pre2b_polish_and_real_power_hydrology/results")
LAYOUTS = ("P2_phys", "MI", "random")
GRAPH = "graph_posterior"
SCALE = "scale_baseline"
REPLAY = "oof_historical_d1_replay"
LW = "lw_posterior"
MISMATCH = "mismatched_graph_under_lw"
MASKED = "mask_averaged_mismatched_risk"
METHODS = (GRAPH, LW, MISMATCH, MASKED, REPLAY, SCALE)


def require(ok, what):
    if not ok:
        raise ValueError(what)


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def flatten(x):
    if isinstance(x, (list, dict)):
        for value in (x.values() if isinstance(x, dict) else x):
            yield from flatten(value)
    else:
        yield x


def receipts(folder, counts):
    a = read(folder / "sealed_forecast_receipt.json")
    b = read(folder / "stage_b_scores_receipt.json")
    links = {**a["sha256"], **b["sha256"],
             "manifest_phase2b.json": a["manifest_sha256"],
             "phase2a_config.json": a["config_sha256"],
             "sealed_forecast_receipt.json": b["forecast_sha256"],
             "stage_b_scores_receipt.json": (folder / "stage_b_scores_receipt.sha256").read_text().strip()}
    require(len(links) == 10, "unexpected number of receipt links")
    for name, expected in links.items():
        require(hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected, name)
        counts["receipt_links"] += 1
    manifest = read(folder / "manifest_phase2b.json")["sha256"]
    for panel, meta in read(folder / "meta_provenance_summary.json").items():
        require(meta["meta_npz_sha256"] == manifest[panel + "/meta.npz"], panel + " meta reference")
        counts["metadata_references"] += 1
    drift = read(folder / "restart/restart_check.json")["changed_scientific_fields"]
    require(drift == 0, "reported drift")
    counts["zero_drift_reports"] += 1
    return a["panels"]


def width(curve):
    x = np.array(sorted(curve))
    y = np.array([curve[v] for v in x])
    if len(x) < 2:
        return y[0]
    return np.sum((y[:-1] + y[1:]) * np.diff(x) / 2.) / (x[-1] - x[0])


def summarize(rows):
    groups, curves, integrated = defaultdict(list), defaultdict(dict), defaultdict(list)
    for row in rows:
        arm = row["placement"]
        groups[arm, row["requested_b"]].append(row)
        if row["cells"]:
            curves[arm, row["rotation"]][row["effective_b"]] = row["rmse"]
    for (arm, _), curve in curves.items():
        integrated[arm].append(width(curve))
    result = []
    for (arm, request), group in groups.items():
        observed = [r for r in group if r["cells"]]
        cells = sum(r["cells"] for r in observed)
        sse = 0.
        for r in observed:  # Explicitly match Python 3.10 left-to-right accumulation.
            sse += r["sse"]
        result.append(dict(placement=arm, requested_b=request, effective_b=[r["effective_b"] for r in group],
                           capacity_capped=any(r["capacity_capped"] for r in group), rotations=len(group),
                           scored_rotations=len(observed), cells=cells, sse=sse,
                           achieved_width_rmse=np.mean(integrated[arm]),
                           equal_weight_rmse=np.mean([r["rmse"] for r in observed]),
                           pooled_observed_cell_rmse=np.sqrt(sse / cells)))
    return result


def inspect_orders(design, scores, sample, counts):
    ids = design["site_ids"]
    seen = set()
    for i, r in enumerate(design["rotations"]):
        h = set(r["held"])
        require(h.isdisjoint(seen), "repeated sentinel")
        seen |= h
        require(len(h) == len(r["held"]), "duplicates within held set")
        if sample:
            hits = sorted(sample & {int(ids[j]) for j in h})
            first_arm = {int(ids[j]) for j in r["orders"]["P2_phys"]}
            print("  rotation", i, "P-sampled sentinels", hits,
                  "sampled P2_phys inputs at max budget", sorted(sample & first_arm))
        for arm, order in r["orders"].items():
            require(len(set(order)) == len(order) and h.isdisjoint(order), "sentinel/order overlap")
            require(all(0 <= j < len(ids) for j in order), "index outside panel")
            counts["orders"] += 1
            for size in r["budgets"]:
                require(min(r["capacity"], size["requested_b"]) == size["effective_b"] <= len(order), arm)
                counts["prefixes"] += 1
    for v in scores["rotations"]:
        require(math.isclose(math.sqrt(v["sse"]/v["cells"]), v["rmse"], rel_tol=1e-12), "RMSE")


def q4(scores):
    rows = scores["rotations"]
    arms = sorted({v["placement"] for v in rows})
    for metric, candidate in [("rmse", "P2_phys"), ("equal_site_standardized_rmse", "P2_std")]:
        raw = {a: [{v["effective_b"]: v[metric] for v in rows if v["rotation"] == i and
                    v["placement"] == a} for i in range(3)] for a in arms}
        x = sorted(raw["MI"][0])
        require(all(sorted(r) == x for a in arms for r in raw[a]), "unmatched achieved grids")
        means = {a: np.mean([[r[b] for b in x] for r in raw[a]], axis=0) for a in arms}
        best = np.min(list(means.values()), axis=0)
        best_by_draw = [sum(raw[candidate][i][b] == min(raw[a][i][b] for a in arms) for b in x)
                        for i in range(3)]
        areas = {a: np.array([width(r) for r in raw[a]]) for a in arms}
        print(" ", metric, candidate, "wins across mean budgets", int(sum(means[candidate] == best)),
              "wins by draw", best_by_draw)
        print("   width RMSE", {a: round(float(z.mean()), 6) for a, z in areas.items()})
        print("   candidate minus MI, by draw", np.round(areas[candidate]-areas["MI"], 6))
        if metric == "rmse":
            gains = means["MI"] - means["P2_phys"]
            area = .5 * np.diff(x) * (gains[:-1] + gains[1:])
            if min(gains) > 0:
                print("   share of integrated MI gap through third budget", round(float(area[:2].sum()/area.sum()), 5))
            print("   cross-budget wins vs largest MI, using smallest / second-smallest",
                  [sum(raw[candidate][i][b] < raw["MI"][i][x[-1]] for i in range(3)) for b in x[:2]])


def signed(diag):
    rows = diag["signed_flow_regimes"]
    for name in ("P2_phys", "MI"):
        subset = [v for v in rows if v["placement"] == name]
        neg = [v for v in subset if v["regime"] == "reverse_export_lt_0"]
        pos = [v for v in subset if v["regime"] == "net_import_ge_0"]
        tp = sum(round(v["cells"] * v["sign_match_accuracy"]) for v in neg)
        fp = sum(round(v["cells"] * (1 - v["sign_match_accuracy"])) for v in pos)
        print(" ", name, "export recall, precision, FPR, six-budget mean export RMSE",
              np.round([tp / sum(v["cells"] for v in neg), tp / (tp + fp),
                        fp / sum(v["cells"] for v in pos), np.mean([v["rmse"] for v in neg])], 6))
    for metric in ["rmse", "mae"]:
        winners = []
        for b in sorted({v["effective_b"] for v in rows}):
            r = [v for v in rows if v["effective_b"] == b and v["regime"] == "reverse_export_lt_0"]
            winners.append(min(r, key=lambda v: v[metric])["placement"])
        print("   export", metric, "winners", winners)


def q3(scores, f, counts, power):
    actual = {a: {r["effective_b"]: r["rmse"] for r in scores["rotations"]
                  if r["rotation"] == 0 and r["placement"] == a} for a in LAYOUTS}
    grid = sorted(actual["MI"])
    calls = scores["q3"]["calibrated_decisions"]
    plans = scores["q3"]["calibrated_layouts"]
    require(len(calls) == len(f["calibrated_decisions"]), "decision count")
    require(len(plans) == len(f["calibrated_layouts"]), "layout count")
    if power is not None:
        # Paired threshold decisions. Each query is an alternative, not cumulative spend.
        actions = {p: {(r["placement"], r["ratio"]): r["effective_b"]
                       for r in calls if r["predictor"] == p} for p in METHODS}
        for policy in (LW, MISMATCH):
            diffs = [b - actions[REPLAY][q] for q, b in actions[policy].items()
                     if b is not None and actions[REPLAY][q] is not None]
            missed = sum(b is not None and actions[REPLAY][q] is None for q, b in actions[policy].items())
            extra = sum(b is None and actions[REPLAY][q] is not None for q, b in actions[policy].items())
            print("   replay vs", policy, "common, smaller, larger, extra, missed",
                  len(diffs), sum(x > 0 for x in diffs), sum(x < 0 for x in diffs), extra, missed)
    for pred in METHODS:
        risk = {a: dict(zip(grid, np.array(f["raw"][a][pred]) * f["calibration"][pred],
                            strict=True)) for a in LAYOUTS}
        details = {a: Counter() for a in LAYOUTS}
        interior = []
        for d, sealed in zip(calls, f["calibrated_decisions"], strict=True):
            if d["predictor"] != pred:
                continue
            a, eps = d["placement"], d["epsilon"]
            require(all(d[k] == v for k, v in sealed.items()), "Stage A decision changed")
            require(math.isclose(eps, d["ratio"]*f["rms_train"]), "threshold")
            chosen = next((b for b in grid if risk[a][b] <= eps), None)
            needed = next((b for b in grid if actual[a][b] <= eps), None)
            outcome = None if chosen is None else actual[a][chosen]
            ok = chosen is not None and outcome <= eps
            ff = chosen is not None and not ok
            correct = chosen is None and needed is None
            require((chosen, needed, outcome, ok, ff, correct) ==
                    tuple(d[k] for k in ("effective_b", "actual_min", "realized", "success",
                                         "false_feasible", "correct_abstention")), "decision mismatch")
            counts["decisions"] += 1
            c = details[a]
            c["queries"] += 1
            c["declarations"] += int(chosen is not None)
            c["achievable"] += int(needed is not None)
            c["false_abstain"] += int(chosen is None and needed is not None)
            c["false_feasible"] += int(ff)
            c["underbudget"] += int(ff and needed is not None)
            c["minimum_sufficient"] += int(needed == grid[0])
            if ff and needed is not None and pred == GRAPH:
                later = [b for b in grid if b > chosen and actual[a][b] <= eps]
                c["one_step_rescue"] += int(bool(later) and grid.index(later[0]) == grid.index(chosen) + 1)
            if a == "P2_phys" and needed is not None and needed > grid[0]:
                interior.append((d["ratio"], needed, chosen))
            if power is not None:
                power[pred].update({"queries": 1, "declarations": int(chosen is not None),
                                     "false_feasible": int(ff), "achievable": int(needed is not None),
                                     "false_abstain": int(chosen is None and needed is not None),
                                     "correct_abstain": int(correct)})
        exact, ties = 0, 0
        for d, sealed in zip(plans, f["calibrated_layouts"], strict=True):
            if d["predictor"] != pred:
                continue
            require(all(d[k] == v for k, v in sealed.items()), "Stage A layout changed")
            b = d["effective_b"]
            chosen = min(LAYOUTS, key=lambda a: risk[a][b])
            oracle = min(LAYOUTS, key=lambda a: actual[a][b])
            regret = actual[chosen][b] - actual[oracle][b]
            require((chosen, oracle, regret) == (d["chosen"], d["oracle"], d["rmse_regret"]), "layout")
            ties += int(len({risk[a][b] for a in LAYOUTS}) == 1)
            exact += int(oracle == chosen)
            counts["layout_picks"] += 1
        if pred in (GRAPH, LW, MISMATCH, REPLAY, SCALE):
            print(" ", pred, "exact layouts / ties", exact, ties, "false feasibles in P2_phys, MI, random",
                  [c["false_feasible"] for c in details.values()])
        if pred == GRAPH:
            print("   graph details", {a: dict(v) for a, v in details.items()})
            print("   P2_phys interior (ratio, true minimum, selected)", interior)
            print("   actual/calibrated at minimum", np.round(
                [actual[a][grid[0]] / risk[a][grid[0]] for a in LAYOUTS], 4))


def main(repo):
    root = repo / ROOT
    counts = Counter()
    power = defaultdict(Counter)
    eff = {}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        panels = receipts(folder, counts)
        reported = read(folder / "phase2b_results.json")
        all_forecasts = read(folder / "forecast_arrays.json")
        all_scores = read(folder / "stage_b_scores.json")["panels"]
        params = read(folder / "chosen_parameters.json")
        spectrum = read(folder / "representation_metrics.json")
        designs = read(folder / "placement_orders.json")
        sample = set()
        if folder.name == "feederbw_L0":
            provenance = read(folder / "raw_provenance_audit.json")
            for shard in provenance["shards"]:
                for v in shard["samples"]:
                    if v["max_timestamp"] >= "2024-11-01T00:00:00" and v["p_negative_fraction"] is not None:
                        sample.add(int(re.search(r"feeder_(\d+)\.parquet", v["member"]).group(1)))
            print("P summaries extending beyond cutoff, feeder IDs", sorted(sample))
        for name in panels:
            scores = all_scores[name]
            reconstructed = dict(parameters=params[name], representation=spectrum[name],
                                 **scores, rotation_summary=summarize(scores["rotations"]))
            require(reconstructed == reported[name], name + " Stage C discrepancy")
            counts["scientific_fields"] += sum(1 for _ in flatten(reconstructed))
            eff[name] = spectrum[name]["d_eff"]
            eligible = [v for v in params[name]["cv"] if not v["ablation"]]
            best = min(eligible, key=lambda v: v["P2_phys_mse"])
            selected = next(v for v in eligible if v["placement_selected"])
            print("\n", name, "placement by P2_phys only vs joint (fusion, weight, physical MSE)",
                  [(z["fusion"], z["weight"], round(z["P2_phys_mse"], 5)) for z in (best, selected)])
            print(" ", name, "effective rank", eff[name], "retention R2/R1/PCA",
                  [scores["retention"][k] for k in ("R2_std_optw", "R1_std_eq", "train_pca")])
            inspect_orders(designs[name], scores, sample, counts)
            q4(scores)
            domain = scores["domain_diagnostics"]
            if "signed_flow_regimes" in domain:
                signed(domain)
            q3(scores, all_forecasts[name], counts, power if name.startswith("feeder") else None)
    print("\nPower rank change (%)", round(100*(eff["feederbw_L0_s"]/eff["feederbw_L0_p"]-1), 5))
    models = Counter()
    for pred in METHODS:
        print(pred, dict(power[pred]))
        if pred != SCALE:
            models.update(power[pred])
    print("Power model queries (correlated)", dict(models))
    print("Audit totals", dict(counts))
    require(counts == Counter(receipt_links=30, metadata_references=4, scientific_fields=27514,
                              orders=60, prefixes=360, zero_drift_reports=3, decisions=864, layout_picks=144),
            "unexpected audit totals")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path, nargs="?", default=Path.cwd())
    main(parser.parse_args().repository.resolve())

