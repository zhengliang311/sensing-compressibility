"""Independent checks of a saved six-case sensitivity fold, not a new fit or a panel decision."""
from math import fsum, isfinite

import verify_sensing_v3_operational_pair_20261213_r1 as base
from sensing_v3_response_read_20261213_r1 import SOURCES


PANEL = "with_synthetic"
POWER = {"TAMU": ("tamu_load_N1125",), "SimBench": ("simbench_power_L0",)}
FAMILIES = {**base.FAMILIES, **POWER}
COMMON = {**base.COMMON, "tamu_load_N1125":[23,56,113,169,225,338,563,788],
          "simbench_power_L0":[39,97,194,291,388,583,971,1359]}
# Source case, domain, original bandwidth (not candidate capacity), full-only budgets.
AXES = {
    "epa_88101_L1": ("L1__full_training","air",63,[32,47,63]),
    "epa_88101_L2": ("L2__full_training","air",272,[136,204,272]),
    "eea_germany_L0": ("eea_l0","air",103,[52,77,103,129]),
    "webtris_m25_L0": ("webtris_l0","traffic",123,[62,92,123,154,185,246,369,492]),
    "tamu_load_N1125": ("tamu_load_l0","power",951,[476,713,951]),
    "simbench_power_L0": ("simbench_l0","power",81,[41,61,81,101,122,162,243,324]),
}
VIEWS, MODELS, SHAPES = base.VIEWS, base.MODELS, base.SHAPES
require = base.require


def _axes(plan, features):
    cases = {r["case_id"]:r for r in plan["cases"]}
    require(set(cases)==set(features)==set(AXES) and len(plan["cases"])==len(cases)
            and plan["method"]=="sample_lmmse" and plan["views"]==list(VIEWS), "six-case response panel")
    for family, group in FAMILIES.items():
        for k in group:
            row, x, src = cases[k], features[k], SOURCES[k]
            name, domain, bandwidth, extra = AXES[k]
            full = sorted(COMMON[k]+extra)
            parts = [full[:6],full[6:]] if family=="EPA" else [full]
            require(row["source_case"]==name and row["holdout_family"]==family
                    and row["unit"]==src.unit and row["full_budgets"]==full
                    and row["common_indices_0based"]==[full.index(b) for b in COMMON[k]]
                    and [f["expected_budgets"] for f in row["files"]]==parts
                    and tuple(f["scheduler_task_id"] for f in row["files"])==src.tasks
                    and not row["missing_source_budgets"], "original response axes or tasks")
            require((x["case_id"],x["holdout_family"],x["network_type"],x["domain"],x["unit"],
                     x["N"],x["K"],x["sentinel_policy"]) ==
                    (k,family,"synthetic" if family in POWER else "operational",domain,src.unit,
                     src.n,bandwidth,"training_tail" if family=="EPA" else "fixed_random"),
                    "original training identity")
            require(all(type(x[f]) in (float,int) and isfinite(x[f]) for f in
                        ("s_tr","raw_missing_fraction","covariance_effective_rank_ratio"))
                    and x["s_tr"]>0 and 0<=x["raw_missing_fraction"]<1
                    and 0<x["covariance_effective_rank_ratio"]<=1+1e-12, "unavailable training features")
    return cases


def _power_case(a, d, x, plan):
    # base._check_case has a fixed four-case lookup. The two power families
    # always supply one another's domain; reuse the original numerical checks.
    require(all(a[k]==v for k,v in x.items()) and a["domain_fallback"] is False, "power domain or features")
    ix = plan["common_indices_0based"]
    full = d["full"]["actual_rmse"]
    require(d["common"]["actual_rmse"]==[full[i] for i in ix], "changed common observations")
    for grid, models in MODELS.items():
        b = COMMON[x["case_id"]] if grid=="common" else plan["full_budgets"]
        p, s = a[grid], d[grid]
        require(p["budgets"]==s["budgets"]==b and all(type(i) is int for i in p["budgets"]+s["budgets"])
                and p["fractions"]==[i/x["N"] for i in b] and p["below_K"]==[i<x["K"] for i in b],
                "power fractions or bandwidth")
        base.curve(s["actual_rmse"],len(b))
        for shape in SHAPES:
            metrics, paired = s[shape]["metrics"],s[shape]["paired"]
            require(set(metrics)==set(p[shape])==set(models) and set(paired)==set(models)-{"S"}, "model panel")
            for m in models:
                y, rmse = p[shape][m]["y"],p[shape][m]["rmse"]
                base.curve(y,len(b))
                base.curve(rmse,len(b))
                for z,r in zip(y,rmse):
                    base.near(r,z*x["s_tr"],"original units")
                if shape=="nonincreasing":
                    require(all(u>=v for u,v in zip(y,y[1:])),"increasing projected curve")
                    for z,t in zip(y,base._projection(p["predictions"][m]["y"])):
                        base.near(z,t,"projection")
                base._check_metrics(metrics[m],b,s["actual_rmse"],rmse,x["s_tr"])
            require(all(v==metrics[m]["E"]-metrics["S"]["E"] for m,v in paired.items()), "reference minus S")
    for m in MODELS["full"]:
        for i,j in enumerate(ix):
            base.near(a["common"]["predictions"][m]["y"][i],a["full"]["predictions"][m]["y"][j],
                      "common raw forecast")
    for shape in SHAPES:
        c,f = (d[g][shape]["paired"] for g in ("common","full"))
        require(d["common_to_full_sign_flips"][shape]==[m for m in ("size","B") if c[m]<0<f[m] or f[m]<0<c[m]],
                "grid sign reversals")


def verify_pair(forecast, scores, plan, features):
    """Input: parsed pair, frozen response plan and six accepted training-only feature rows."""
    family = forecast["holdout_family"]
    require(family in FAMILIES and scores["holdout_family"]==family and forecast["panel"]==scores["panel"]==PANEL
            and set(forecast["views"])==set(scores["views"])==set(VIEWS), "wrong sensitivity fold")
    cases = _axes(plan,features)
    held = FAMILIES[family]
    weights = {k:1/(4*len(group)) for f,group in FAMILIES.items() if f!=family for k in group}
    require(forecast["training_tasks"]=={k:list(SOURCES[k].tasks) for k in weights}
            and scores["held_tasks"]=={k:list(SOURCES[k].tasks) for k in held}, "response provenance")
    for view in VIEWS:
        a,d = forecast["views"][view],scores["views"][view]
        require(a["view"]==d["view"]==view and a["panel"]==d["panel"]==PANEL
                and a["holdout_family"]==d["holdout_family"]==family and a["training_case_weights"]==weights
                and set(a["cases"])==set(d["cases"])==set(held), "view, weights or family split")
        for k in held:
            args = a["cases"][k],d["cases"][k],features[k],cases[k]
            if family in POWER:
                _power_case(*args)
            else:
                base._check_case(*args, fallback=family=="WebTRIS")
        for grid,models in MODELS.items():
            for shape in SHAPES:
                expected = {m:fsum(d["cases"][k][grid][shape]["paired"][m] for k in held)/len(held)
                            for m in models if m!="S"}
                require(d["paired"][grid][shape]==expected,"family contrasts or weights")
    return dict(panel=PANEL,holdout_family=family,holdout_type="synthetic" if family in POWER else "operational",
                verified_cases=list(held),full_coordinates=2*sum(len(cases[k]["full_budgets"]) for k in held),
                common_coordinates=16*len(held),checked_metric_sets=32*len(held),
                verified_against_stored_curves=True,scientific_acceptance=False)
