#!/usr/bin/env python3
"""Phase 2C release probes. Python 3.10+, standard library only.
Usage: python Phase2C_release_probes.py /path/to/sensing-compressibility
Reference tree b9718b40ec19798a9135fb2d233774117906bfdd.

Reads only published batch_005 JSON and receipt checksums. No raw observations,
pickles, network, training or writes. Run on a byte-preserving checkout (LF).
The recent-three, deletion and intermediate-threshold exercises are post hoc
development diagnostics. They neither refit models nor generate new evidence.
"""
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, median

BASE = "workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/results"
B = "option_b_regime_envelope"
A = "option_a_partial_pool"
REPLAY = "oof_historical_d1_replay"
STD = "equal_site_standardized_rmse"


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def receipts(d, counts):
    seal = read(d/"sealed_forecast_receipt.json")
    score = read(d/"stage_b_scores_receipt.json")
    checks = {**seal["sha256"], **score["sha256"],
              next(d.glob("manifest_phase2c_*.json")).name: seal["manifest_sha256"],
              "phase2a_config.json": seal["config_sha256"],
              "sealed_forecast_receipt.json": score["forecast_sha256"],
              "stage_b_scores_receipt.json": (d/"stage_b_scores_receipt.sha256").read_text().strip()}
    for name, digest in checks.items():
        require(Path(name).name == name and hashlib.sha256((d/name).read_bytes()).hexdigest() == digest,
                f"Receipt mismatch at {name}")
        counts["hashes"] += 1
    require(read(d/"restart/restart_check.json")["changed_scientific_fields"] == 0, "Recorded drift")


def first(q, y, eps):
    return next((b for b, v in zip(q, y, strict=True) if v <= eps), None)


def avg_width(rows, key):
    pairs = sorted({r["effective_b"]: r[key] for r in rows}.items())
    if len(pairs) == 1:
        return pairs[0][1]
    area = sum((x1-x0)*(y0+y1)/2 for (x0, y0), (x1, y1) in zip(pairs, pairs[1:]))
    return area/(pairs[-1][0]-pairs[0][0])


def placement(design, scores, counts):
    n = len(design["site_ids"])
    for rot in design["rotations"]:
        d = rot["directed_orders"]
        cap = rot["capacity"]
        end = rot["budgets"][-1]["effective_b"]
        orders = list(rot["orders"].values()) + list(rot["alpha_orders"].values())
        orders += [v for layout in d.values() for v in layout.values()]
        for v in orders:
            require(len(v) == len(set(v)) == end <= cap and 0 <= min(v) <= max(v) < n
                    and not set(rot["held"]).intersection(v), "Invalid retained prefix")
            counts["orders"] += 1
            counts["indices"] += len(v)
        if d:
            for kind in ("P2_phys", "P2_std"):
                counts["directed_comparisons"] += 1
                counts["identical_operators"] += len({tuple(o[kind]) for o in d.values()}) == 1
    rot = design["rotations"][0]
    print("  rotation 0 sentinels, cap used, supported candidates, 70% candidate count",
          len(rot["held"]), rot["budgets"][-1]["effective_b"], rot["capacity"],
          math.ceil(.7*rot["capacity"]))
    alpha = scores["alpha_sweep"]
    rows = {}
    for a in sorted({x["alpha"] for x in alpha}):
        curves = [[r for r in alpha if r["alpha"] == a and r["rotation"] == i] for i in range(3)]
        rows[a] = (mean(avg_width(z, "rmse") for z in curves), mean(avg_width(z, STD) for z in curves),
                   mean(r[STD] for z in curves for r in z))
    print("  alpha, physical AW, standardized AW, standardized equal-grid mean")
    for a, measures in rows.items():
        print("   ", a, *[round(x, 9) for x in measures])
    for metric in ("specific_discharge_rmse_mm_day", "flood_rmse", "reverse_export_rmse"):
        if metric in alpha[0]:
            print("  achieved-width", metric,
                  [round(mean(avg_width([r for r in alpha if r["alpha"] == a and r["rotation"] == i],
                                        metric) for i in range(3)), 5) for a in rows])
    print("  P2_phys minus top_var, physical AW by rotation",
          [round(sum(sign * avg_width([r for r in scores["rotations"] if r["placement"] == layout
                                       and r["rotation"] == i], "rmse")
                     for layout, sign in (("P2_phys", 1), ("top_var", -1))), 4) for i in range(3)])
    for j in (1, 2):
        wins = [a for a in rows if all(rows[a][k] < min(rows[0][k], rows[1][k]) for k in (0, j))]
        counts["joint_AW" if j == 1 else "joint_mixed"] += bool(wins)
    counts["interior_phys"] += min(t[0] for t in rows.values()) < min(rows[0][0], rows[1][0])
    if scores["directed_operators"]:
        print("  distinct operator order counts per rotation (phys, std)",
              [[len({tuple(values[l]) for values in row["directed_orders"].values()})
                for l in ("P2_phys", "P2_std")] for row in design["rotations"]])
        nonmono = 0
        for i in range(3):
            curve = [r["rmse"] for r in scores["rotations"] if r["placement"] == "P2_phys" and r["rotation"] == i]
            nonmono += any(b > a for a, b in zip(curve, curve[1:]))
        counts["nonmonotone_hydro"] += nonmono
        for name, val in scores["directed_operators"].items():
            out = [mean(r["rmse"] for r in val["rotations"] if r["rotation"] == i
                        and r["placement"] == "P2_phys") for i in range(3)]
            print(" ", name, "P2_phys by rotation", *[round(x, 4) for x in out])


def group(origins, current, drop=None):
    ids = [i for i, o in enumerate(origins) if o["cells"] and i != drop]
    acts = [origins[i]["activity"] for i in ids]
    split = median(acts)
    if len(ids) >= 4 and max(acts) > split:
        ids = [i for i in ids if (origins[i]["activity"] > split) == (current > split)]
    return ids


def envelope(f, pred, layout, ids):
    bound, blocks, point = [], [], []
    for j, base in enumerate(f["raw"][layout][pred]):
        ratios = {i: math.exp(f["origins"][i]["log_ratio"][layout][pred][j]) for i in ids}
        bound.append(base*max(ratios.values()))
        blocks.append(max(ratios, key=ratios.get))
        point.append(base*median(ratios.values()))
    return bound, blocks, point


def evaluate(q, truth, calls, upper):
    ff = fa = declared = achievable = 0
    successes = {}
    for c in calls:
        l, eps = c["placement"], c["epsilon"]
        k = first(q, upper[l], eps)
        needed = first(q, truth[l], eps)
        achievable += needed is not None
        if k is None:
            fa += needed is not None
        else:
            declared += 1
            if truth[l][q.index(k)] > eps:
                ff += 1
            else:
                successes[l, eps] = k-needed
    return (ff, declared, fa, achievable), successes

def q3(panel, f, scores, counts):
    q = f["budgets"]
    truth = {l: [r["rmse"] for r in scores["rotations"] if r["placement"] == l and r["rotation"] == 0]
             for l in f["raw"]}
    require(all(o["budgets"] == q for o in f["origins"]), "Align capacities before comparing residuals")
    print("  P2_phys / current Q3 training RMS", [round(z/f["rms_train"], 4) for z in truth["P2_phys"]])
    orig = group(f["origins"], f["activity"])
    recent = [i for i, o in enumerate(f["origins"]) if o["cells"]][-3:]
    blocks, served = Counter(), {}
    stats = {(row["method"], row["predictor"]): row for row in scores["q3"]["budget_sufficiency"]}
    for policy in f["policies"]:
        method, pred = policy["method"], policy["predictor"]
        calls = policy["decisions"]
        upper = policy["upper"]
        measures, success = evaluate(q, truth, calls, upper)
        served[method, pred] = success
        summary = stats[method, pred]
        require(measures == tuple(summary[k] for k in ("false_feasible", "declarations", "false_abstain",
                                                       "achievable")), "Sufficiency mismatch")
        for c in calls:
            require(c["effective_b"] == first(q, upper[c["placement"]], c["epsilon"]), "Budget mismatch")
            counts["decisions"] += 1
        if pred in ("graph_posterior", REPLAY) and method in (A, B, "pooled_legacy"):
            print(" ", method, pred, "FF, declared, FA, achievable, excess on successes",
                  measures, round(mean(success.values()), 3) if success else None)
        if method != B:
            continue
        counts["B_FF"] += measures[0]
        counts["B_decl"] += measures[1]
        counts["B_FA"] += measures[2]
        counts["B_achievable"] += measures[3]
        latest, med = {}, {}
        for l in truth:
            reg = f["calibration"][pred]["regime_envelope"][l]
            require(reg["origins"] == orig and reg["stratum"] == "baseline", "Selection mismatch")
            u, ix, _ = envelope(f, pred, l, orig)
            blocks.update(ix)
            latest[l], _, med[l] = envelope(f, pred, l, recent)
            # For each budget j, first-pass errors occur exactly on this half-open
            # threshold interval if nonempty. This is a sensitivity, not a risk rate.
            for j, left in enumerate(upper[l]):
                right = min(upper[l][:j] + [truth[l][j]])
                if left < right:
                    print("  post hoc FF interval [left,right) / training RMS", pred, l, q[j],
                          round(left/f["rms_train"], 7), round(right/f["rms_train"], 7))
            for a, b, v in zip(u, latest[l], upper[l], strict=True):
                require(math.isclose(a, v, rel_tol=1e-10), "Envelope mismatch")
                counts["upper_total"] += 1
                counts["upper_recent_equal"] += math.isclose(b, v, rel_tol=1e-10)
        for c in calls:
            counts["calls_B"] += 1
            counts["calls_recent_equal"] += first(q, latest[c["placement"]], c["epsilon"]) == c["effective_b"]
        for j, choice in enumerate(policy["chosen_layouts"]):
            counts["median_choices"] += 1
            counts["recent_choice_same"] += min(med, key=lambda l: med[l][j]) == choice
        if pred in ("graph_posterior", REPLAY):
            x = served[A, pred]
            pairs = x.keys() & success.keys()
            delta = mean(success[k]-x[k] for k in pairs) if pairs else None
            print(" ", pred, "B FF/declared, FA/achievable", measures, "boundary decl/queries",
                  summary["boundary_declarations"], summary["boundary_queries"],
                  "paired B-A sensors on shared successes", len(pairs), None if delta is None else round(delta, 2))
        if panel.startswith("usgs"):
            delete = []
            for i in range(len(f["origins"])):
                sub = group(f["origins"], f["activity"], drop=i)
                u = {l: envelope(f, pred, l, sub)[0] for l in truth}
                delete.append(evaluate(q, truth, calls, u)[0][:2])
            print(" ", pred, "delete-one residual block (zero based), FF/declared", delete)
            if pred == REPLAY:
                misses = sum(v > z for l in truth for v, z in zip(truth[l], upper[l]))
                eps = .165*f["rms_train"]
                k = first(q, upper["P2_phys"], eps)
                print("  replay upper misses", misses, "of", len(q)*len(truth))
                print("  exploratory 0.165 threshold, b, bound, true RMSE, first actual pass",
                      eps, k, upper["P2_phys"][q.index(k)], truth["P2_phys"][q.index(k)],
                      first(q, truth["P2_phys"], eps))
    print("  regime-selected origins, last three, maximizing origins", orig, recent, dict(blocks))


def main(root):
    base = root/BASE
    counts = Counter()
    ranks = []
    for name in ("usgs_det", "lamah_qc", "feederbw_4ch"):
        folder = base/name
        receipts(folder, counts)
        params = read(folder/"chosen_parameters.json")
        designs = read(folder/"placement_orders.json")
        scores = read(folder/"stage_b_scores.json")["panels"]
        stage_c = read(folder/"phase2c_results.json")
        for panel, forecast in read(folder/"forecast_arrays.json").items():
            print("\n", panel)
            counts["panels"] += 1
            require(all(stage_c[panel][k] == v for k, v in scores[panel].items()), "B/C score mismatch")
            print("  covariance for layout, decoder", params[panel]["placement_covariance"],
                  params[panel]["decoder_covariance"])
            if name == "feederbw_4ch":
                ranks.append((panel, stage_c[panel]["representation"]["d_eff"]))
            placement(designs[panel], scores[panel], counts)
            q3(panel, forecast, scores[panel], counts)
    ranks = dict(ranks)
    series = [ranks["feederbw_4ch_"+suffix] for suffix in ("p_mean","abs_p_mean","mean_abs_p","s_mean")]
    print("FeederBW effective ranks", series)
    print("Contributions as % of common net change",
          [100*(b-a)/(series[-1]-series[0]) for a,b in zip(series,series[1:])])
    for path in sorted((base/"benchmarks").glob("d4_canary_cpu_*.json")):
        d = read(path)
        print("\n", d["panel"], "sentinels", len(d["sentinels"]))
        records = d["per_seed"]
        for model in sorted({r["model"] for r in records}):
            rows = [r for r in records if r["model"] == model]
            counts["D4_fits"] += len(rows)
            print(" ", model, round(mean(r["rmse"] for r in rows), 4), "best epochs",
                  [r["best_epoch"] for r in rows], "epochs run", [r["epochs"] for r in rows])
        hard = next(r for r in records if "constrained" in r["model"])
        c = hard["constrained_target_fraction"]
        print("  constrained rows, mean accessible sites among constrained rows (all targets)",
              round(c*d["n"]), (hard["mean_allowed_fraction"] - (1-c))*d["budget"]/c)
    expected = {"hashes": 30, "panels": 7, "orders": 669, "indices": 230856,
                "decisions": 4200, "upper_total": 630, "calls_B": 1260, "D4_fits": 36}
    for key, expected_value in expected.items():
        require(counts[key] == expected_value, f"Unexpected total for {key} at reference revision")
    print("\nTotals across dependent queries (descriptive only)", dict(counts))
    print("Fits per rotation for 5, 6, 7 variants", [4*3*3*x for x in (5, 6, 7)])
    print("GiB for ten dense float64 matrices of order 10458", 10*8*10458**2/2**30)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "."))

