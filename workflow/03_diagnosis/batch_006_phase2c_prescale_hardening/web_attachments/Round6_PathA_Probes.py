#!/usr/bin/env python3
"""Round 6 read-only release checks for c10395203c1eb4b34c068628214788b0803f738f.

Run: python -B Round6_PathA_Probes.py /path/to/sensing-compressibility
Use a byte-preserving checkout of the reviewed commit. Requires NumPy and SciPy.
Inputs are the checked-in summary receipts from batches 005 and 006 and synthetic
arrays. No raw panel, local training split, pickle or external service is used.
Synthetic counterexamples are diagnostic. BLAS-dependent ties can move the cutoff.
"""
import hashlib
import json
import math
import os
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
sys.dont_write_bytecode = True
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
sys.path.insert(0, str(ROOT))
import numpy as np
import scipy
from scipy import sparse
from sensingcompress.v2 import exposure_ledger as el
from sensingcompress.v2 import scaling_protocol as sc
from sensingcompress.v2 import representation as rep

BASE = ROOT/"workflow"/"03_diagnosis"
R = BASE/"batch_006_phase2c_prescale_hardening"/"results"
OLD = BASE/"batch_005_phase2c_controls_and_scaleout_qualification"/"results"/"benchmarks"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def reported_case(fn):
    try:
        fn()
    except ValueError as e:
        return f"blocked ({e})"
    return "accepted"


def hazard():
    print("\nSYNTHETIC — same true, observed first-pass count b=20 for every network")
    for anchors in ((0, 5, 10, 20, 40), (0, 1, 2, 5, 10, 20, 40)):
        for fracs in ((.05, .1, .2, .3, .5, .7), ()):
            rows = []
            for n in (60, 100, 120, 172, 250, 320, 555, 786, 9000):
                gr = sc.canonical_budget_grid(n, fractions=fracs, abs_anchors=anchors,
                                              n_supported=round(n/.9))
                rows.append(dict(gr, hit_index=gr["effective_budgets"].index(20)))
            target = rows.pop()
            i = target.pop("hit_index")
            hazard = sc.DiscreteFirstHitHazardModel().fit(rows)
            p = hazard.predict_distribution([target])[0]
            c = sc.fit_null_comparators(rows)["null_const_count"].predict_distribution([target])[0]
            print("anchors", anchors, "mixed" if fracs else "fixed",
                  "training event positions", [r["hit_index"]+1 for r in rows],
                  "forecast P(first positive), P(20), null P(20)",
                  *(round(z, 6) for z in (p[0], p[i], c[i])))
    print("C=50, canonical positives", sc.canonical_budget_grid(50)["effective_budgets"])
    x = sc.extract_first_hit_outcome([0, 5, 10], [1., .2, .3], .25, 1.)
    print("first positive success with zero anchor", x)
    rows = [dict(sc.canonical_budget_grid(n), hit_index=3) for n in (1000, 2000, 3000, 4000)]
    g = sc.DiscreteFirstHitHazardModel().fit(rows)
    print("Step intercepts after last observed hit (no rows at risk)", g.alpha_[4:].tolist())


def split_guards():
    print("\nSYNTHETIC — split and window handling")
    row = dict(level="L0", parent_group="river", n_supported=100, is_l2_derived_thinning=False,
               physical_station_ids=["ID-1"], window_start="2018-01-01", window_end="2018-12-31",
               variable="q", effective_budgets=[5, 10, 20], hit_index=1)
    later = dict(row, level="L2", physical_station_ids=["ID-2"], n_supported=500,
                 window_start="2022-01-01", window_end="2022-12-31")
    print("same parent, separate stations and dates", reported_case(
        lambda: sc.evaluate_scaling_protocol([row, later], split="l0l1_to_l2")))
    print("enabling nested flag alone, identical site-year summaries", reported_case(
        lambda: el.check_transfer_split_leakage([row], [dict(row, level="L2")],
                                               allow_nested_within_parent=True)))
    for key in ("UNREGISTERED", "lamah_ce_2016_2017_locked"):
        print("strict_confirmation guard for", key, reported_case(
            lambda: el.check_transfer_split_leakage([row], [dict(later, window_id=key,
                parent_group="other")], strict_confirmation=True)))
    print("same TAMU ladder, MW and pu, boolean split set", reported_case(
        lambda: el.validate_panel_harmonization([dict(dataset="TAMU", unit=u, ladder_id="one",
              harmonized_quantity_split=True) for u in ("MW", "pu")])))


def spectral():
    print("\nSYNTHETIC — degenerate eigenvalue at K95")
    m = 400
    cycle = sparse.diags([1.]*4, [1-m, -1, 1, m-1], shape=(m,m), format="csr")
    graph = sparse.kron(sparse.eye(4), cycle)
    lap = rep.sparse_laplacian(graph)
    dense = rep._laplacian(graph.toarray())
    check(np.array_equal(dense, lap.toarray()), "Different graph Laplacians")
    train = np.outer([-1., 1.], np.repeat([1., -1., -1., 1.], m))
    val = np.outer([-1., 1.], np.ones(4*m))
    ud = rep._basis(dense)
    kd = rep._k95(rep._energy(train.T@train, ud))
    us, _, diagnostics = rep.sparse_basis_and_bandwidth(lap, train)
    ks = diagnostics["k_resolved"]
    def retention(u, k):
        return float(rep._projected_energy(val, u[:, :k]).sum())
    print("partial diagnostics", diagnostics)
    print("dense and partial K95", kd, ks, "validation retention", retention(ud,kd), retention(us,ks))
    print("full nullspace retention", retention(ud,4), retention(us,4))
    # Deterministic two-dimensional example, independent of the solver realization.
    # In the 4D kernel choose the normalized training direction u and an orthogonal v.
    u = train[1] / np.linalg.norm(train[1])
    v = val[1] / np.linalg.norm(val[1])
    check(np.linalg.norm(lap@u)+np.linalg.norm(lap@v) < 1e-10, "Kernel check")
    for basis in (np.stack([u, v], 1), np.stack([v, u], 1)):
        k = rep._k95(rep._projected_energy(train, basis))
        print("valid ordering of tied modes, first hit and validation retention", k, retention(basis,k))


def evidence():
    manifest = read(R/"results_sha256_manifest.json")
    def count_values(z):
        if isinstance(z, dict):
            return sum(map(count_values, z.values()))
        if isinstance(z, list):
            return sum(map(count_values, z))
        if type(z) in (int, float):
            check(math.isfinite(z), "Nonfinite value")
            return 1
        return 0
    count = size = 0
    for rel, row in manifest["files"].items():
        path = R/rel
        check(path.resolve().is_relative_to(R.resolve()) and path.suffix == ".json", "Unexpected path")
        raw = path.read_bytes()
        check(len(raw) == row["bytes"] and hashlib.sha256(raw).hexdigest() == row["sha256"], rel)
        count += count_values(json.loads(raw))
        size += len(raw)
    check(size == manifest["total_bytes"] and len(manifest["files"]) == 15, "Inventory mismatch")
    print("Inventory: matched files, bytes, finite numbers", len(manifest["files"]), size, count)
    h = read(R/"hpc_alias_exposure_audit.json")
    print("Metadata status", dict(Counter(x["status"] for x in h["panels"])))
    p = {x["panel_id"]:x for x in h["panels"]}
    overlaps = h["epa_prospective"]["station_intersections"]
    old = h["epa_prospective"]["panel_id"]
    a, b = "F3_epa_L1", "F3_epa_L2"
    check(overlaps[a+"__vs__"+b] == p[a]["n_station_ids"], "Non-nested EPA panels")
    outside = [p[k]["n_station_ids"] - overlaps[old+"__vs__"+k] for k in (a, b)]
    print("Legacy EPA IDs outside Round 2 (L1,L2), L2 outside both", outside, outside[1]-outside[0])
    for f in ("F2", "F6"):
        print("Transitive alias groups", h["alias_crosswalk_summary"][f]["panel_component_counts"])
    large = read(R/"production_l2"/"production_l2_benchmark.json")["rows"][0]
    print("Single pass", {k:large[k] for k in ("n","train_rows","status","wall_seconds",
           "peak_rss_mb","schur_steps","restart_exact_match","spectral","validation")})
    par = read(R/"sparse_parity"/"sparse_parity_benchmark.json")["rows"]
    counts = Counter()
    for item in par:
        for arm in ("placements", "equal_weight_placements"):
            for placement in item[arm].values():
                check(placement["order_exact_match"], "Order mismatch")
                for rec in placement["q3"].values():
                    check(rec["dense"] == rec["sparse"] and len(rec["dense"]) == rec["queries"],
                          "Q3 mismatch")
                    counts[arm] += len(rec["dense"])
        print("n, partial solver eligible at k=512?", item["n"], rep._prefer_partial(item["n"],512))
    print("Parity query matches", dict(counts))


def d4():
    print("\nD4 — means, paired contrasts, signed mass and legacy device parity")
    fits = paired = won = 0
    for kind in ("lamah", "feederbw"):
        data = read(R/"d4"/f"d4_{kind}.json")
        for panel, results in data["panels"].items():
            rows = results["per_seed"]
            for r in rows:
                check(math.isclose(r["rmse"], math.sqrt(r["sse"]/r["n_cells"]), rel_tol=1e-10),
                      "D4 SSE mismatch")
                check(r["epochs"] < data["max_epochs"], "Reached cap")
            fits += len(rows)
            sig = {r["seed"]:r for r in rows if r["model"]=="D4_signed_readout"}
            ref = {r["seed"]:r for r in rows if r["model"]=="D4_full"}
            check(sig.keys() == ref.keys(), "Unpaired seeds")
            gaps = [sig[i]["rmse"]-ref[i]["rmse"] for i in sig]
            paired += len(gaps)
            won += sum(x<0 for x in gaps)
            print(panel, "full, signed, seed deltas, negative mass, max row sum error",
                  *(round(mean(r["rmse"] for r in arm.values()),6) for arm in (ref,sig)),
                  [round(x,5) for x in gaps], mean(r["mean_negative_weight_mass"] for r in sig.values()),
                  max(r["max_abs_row_sum_error"] for r in sig.values()))
        key = "feederbw_p" if kind == "feederbw" else kind
        gpu = read(R/"d4_cuda_canary"/f"d4_cuda_{key}.json")
        cpu = read(OLD/f"d4_canary_cpu_{key}.json")
        check(gpu["sentinels"]==cpu["sentinels"] and gpu["retained"]==cpu["retained"], "Legacy split")
        def means(x):
            return {name:mean(r["rmse"] for r in x["per_seed"] if r["model"]==name)
                    for name in {r["model"] for r in x["per_seed"]}}
        g, c = means(gpu), means(cpu)
        check(g.keys()==c.keys() and len(g)==6, "Legacy variants")
        print(kind, "legacy max abs mean difference, same sentinel indices as new CPU",
              max(abs(g[k]-c[k]) for k in g), cpu["sentinels"]==data["sentinels"])
    print("Uncapped, pairs, signed wins", fits, paired, won)


def factorial(m):
    rows = m["crossed_directed_factorial"]["cells"]
    cells = [r for r in rows if r["placement"]=="P2_phys" and r["requested_b"]==math.ceil(.20*m["n_supported"])]
    def loss(p, d):
        return mean(r["rmse"] for r in cells if r["placement_op"]==p and r["decoder_op"]==d)
    s, f = "symmetric","forward_directed"
    ss, sf, fs, ff = loss(s,s),loss(s,f),loss(f,s),loss(f,f)
    total = ss - ff
    print("factorial: decoder first, decoder last, two-order average; interaction, graph-free, forward",
          *(round(x,6) for x in ((ss-sf)/total, (fs-ff)/total,
          (ss-sf+fs-ff)/(2*total), ss-fs-sf+ff, loss("graph_free","graph_free"), ff)))


def controls():
    print("\nMECHANISMS — 5 development panels, not independent replication units")
    totals = Counter()
    for file in sorted((R/"mechanistic").glob("mechanistic_*.json")):
        m = read(file)
        print(m["panel"])
        old = {(r["rotation"], r["placement"]):r for r in m["legacy_curves"]}
        floors = Counter()
        for x in m["canonical_curves"]:
            if x["placement"] != "P2_phys":
                continue
            legacy = old[x["rotation"], x["placement"]]
            for t in (.25,.35,.50):
                for tag, budgets, errors in [("new",x["budgets"],x["errors"]),
                            ("old",legacy["effective_budgets"],legacy["errors"])]:
                    z = sc.extract_first_hit_outcome(budgets, errors, t, x["baseline_scale"])
                    floors[tag+"_first_positive"] += z["positive_hit_index"] == 0
                    floors[tag+"_no_hit"] += z["no_hit"]
                    floors[tag+"_zero"] += bool(z["climatology_passed"])
                    floors[tag+"_flag"] += z["floor_hit"]
        totals.update(floors)
        print("  b=first positive, no hit",floors["new_first_positive"],floors["new_no_hit"])
        if "crossed_directed_factorial" in m:
            factorial(m)
        perm = m["variance_weight_permutation_control"]["comparisons"]
        print("  wins over permutation mean per alpha", {a:sum(r["real_rmse"] < mean(r["permuted_rmse"])
              for r in perm if r["alpha"]==a) for a in (.25,.5,.75,1.)})
        q = m["q3"]
        for role in ("primary_predictor","challenger"):
            pred = q[role]
            b = next(z for z in q["budget_sufficiency"] if z["method"]=="option_b_regime_envelope"
                     and z["predictor"]==pred)
            equal = q["recency_equivalence"][pred]["latest_three_max"]
            for metric in ("upper_bound","decision","median_layout"):
                n = equal[metric+"_total"]
                check(equal[metric+"_exact_match_count"] == n, "Non-equivalent recency")
                totals[metric] += n
            drops = b["delete_one_block_sensitivity"]["blocks"]
            totals["drops"] += len(drops)
            for metric in ("false_feasible","declarations","false_abstain","achievable"):
                totals[role+"_"+metric] += b[metric]
            print(" ",role, "boundary decl/queries", b["boundary_declarations"], b["boundary_queries"],
                  "max deleted FF",max(r["ff"] for r in drops),
                  "paired B-A",round(b["paired_excess_vs_option_a"]["mean_paired_excess"],4))
    print("Dependent totals",dict(totals))


if __name__=="__main__":
    print("Python, NumPy, SciPy", sys.version.split()[0], np.__version__, scipy.__version__)
    evidence()
    d4()
    controls()
    hazard()
    split_guards()
    spectral()

