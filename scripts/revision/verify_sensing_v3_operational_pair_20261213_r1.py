"""Independent in-memory checks for one operational forecast and its corresponding saved scores."""
from math import fsum, isclose, isfinite

FAMILIES = {"EPA": ("epa_88101_L1","epa_88101_L2"), "EEA": ("eea_germany_L0",),
            "WebTRIS": ("webtris_m25_L0",)}
COMMON = {"epa_88101_L1": [2,4,8,11,15,23,38,53], "epa_88101_L2": [6,16,31,47,62,94,156,218],
          "eea_germany_L0": [3,7,15,22,29,44,73,102], "webtris_m25_L0": [15,37,74,111,149,223,372,520]}
VIEWS = ("all_network","fixed_sentinel")
SHAPES = ("predictions","nonincreasing")
MODELS = {"common": ("global_median","domain_median","size","B","S"), "full": ("size","B","S")}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def near(actual, expected, name):
    require(type(actual) in (float,int) and isfinite(actual)
            and isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-14), name)


def curve(values, n):
    require(len(values)==n and all(type(v) in (float,int) and isfinite(v) and v>=0 for v in values),
            "incomplete or undefined curve")


def _projection(raw):
    # Min-max formula on consecutive block means, independent of the production pooling code.
    n = len(raw)
    return [min(max(fsum(raw[l:r])/(r-l) for r in range(i+1,n+1)) for l in range(i+1)) for i in range(n)]


def _check_metrics(m, b, actual, pred, scale):
    # N cancels when dividing by axis width. Each knot receives its two incident half-widths.
    residual = [a-p for a,p in zip(actual,pred)]
    width = b[-1]-b[0]
    w = [b[min(i+1,len(b)-1)]-b[max(i-1,0)] for i in range(len(b))]
    area = fsum(h*abs(r) for h,r in zip(w,residual))/(2*width)
    worst = max(0,max(residual))
    largest = max(map(abs,residual))
    for key, value in (("error_original_units",area),("E",area/scale),
                       ("max_underestimate_original_units",worst),("max_underestimate",worst/scale),
                       ("max_absolute_error_original_units",largest),("max_absolute_error",largest/scale)):
        near(m[key], value, key)
    require(m["worst_budgets"] == [k for k,r in zip(b,residual) if r==worst and r>0]
            and m["max_absolute_budgets"] == [k for k,r in zip(b,residual) if abs(r)==largest],
            "worst or absolute-error budgets")
    opposite = [b[i:i+2] for i in range(len(b)-1) if (actual[i]<actual[i+1] and pred[i]>pred[i+1])
                or (actual[i]>actual[i+1] and pred[i]<pred[i+1])]
    require(m["opposite_slope_intervals"] == opposite, "opposite slopes")


def _check_case(forecast, scores, x, plan, fallback):
    require(all(forecast[k]==v for k,v in x.items()) and forecast["domain_fallback"] is fallback,
            "case features or domain fallback")
    full, ix = plan["full_budgets"], plan["common_indices_0based"]
    require(full == [b for f in plan["files"] for b in f["expected_budgets"]]
            and all(type(b) is int and 0<b<=x["N"] for b in full) and full==sorted(set(full))
            and [full[i] for i in ix]==COMMON[x["case_id"]], "original budget grid")
    actual = scores["full"]["actual_rmse"]
    curve(actual,len(full))
    require(scores["common"]["actual_rmse"] == [actual[i] for i in ix], "changed common observations")
    scale = x["s_tr"]
    for grid, models in MODELS.items():
        a, d = forecast[grid], scores[grid]
        b = full if grid=="full" else COMMON[x["case_id"]]
        require(a["budgets"]==d["budgets"]==b and all(type(z) is int for z in a["budgets"]+d["budgets"])
                and a["fractions"]==[z/x["N"] for z in b] and a["below_K"]==[z<x["K"] for z in b],
                "budget fractions or bandwidth")
        for mode in SHAPES:
            metrics, paired = d[mode]["metrics"], d[mode]["paired"]
            require(set(a[mode])==set(metrics)==set(models) and set(paired)==set(models)-{"S"}, "model coverage")
            for model in models:
                values = a[mode][model]
                y, p = values["y"], values["rmse"]
                curve(y,len(b))
                curve(p,len(b))
                for z,r in zip(y,p):
                    near(r,z*scale,"prediction in original units")
                if mode=="nonincreasing":
                    require(all(u>=v for u,v in zip(y,y[1:])), "increasing projected curve")
                    for z,t in zip(y,_projection(a["predictions"][model]["y"])):
                        near(z,t,"projection")
                _check_metrics(metrics[model],b,d["actual_rmse"],p,scale)
            for ref,value in paired.items():
                require(value == metrics[ref]["E"]-metrics["S"]["E"], "reference minus S")
        if grid=="common" and fallback:
            require(a["predictions"]["global_median"]==a["predictions"]["domain_median"], "median fallback")
    for model in MODELS["full"]:
        common = forecast["common"]["predictions"][model]["y"]
        for i,j in enumerate(ix):
            near(common[i],forecast["full"]["predictions"][model]["y"][j], "common raw forecast")
    for shape in SHAPES:
        a,b = (scores[g][shape]["paired"] for g in ("common","full"))
        flips = [m for m in ("size","B") if a[m]<0<b[m] or b[m]<0<a[m]]
        require(scores["common_to_full_sign_flips"][shape]==flips, "grid sign reversals")


def verify_pair(forecast, scores, plan, features):
    """Accept parsed JSON and four accepted training feature dictionaries. No I/O or fitting."""
    family = forecast["holdout_family"]
    require(family in FAMILIES and forecast["panel"]==scores["panel"]=="operational"
            and scores["holdout_family"]==family and set(features)==set(COMMON)
            and set(forecast["views"])==set(scores["views"])==set(plan["views"])==set(VIEWS)
            and plan["method"]=="sample_lmmse","wrong operational pair")
    cases = {r["case_id"]:r for r in plan["cases"] if r["case_id"] in COMMON}
    held = FAMILIES[family]
    train_weights = {k:1/(2*len(group)) for f,group in FAMILIES.items() if f!=family for k in group}
    for f,group in FAMILIES.items():
        for k in group:
            x = features[k]
            require(x["network_type"]=="operational" and x["case_id"]==k
                    and x["holdout_family"]==cases[k]["holdout_family"]==f and x["unit"]==cases[k]["unit"],
                    "wrong training identity")
            require(type(x["s_tr"]) in (float,int) and isfinite(x["s_tr"]) and x["s_tr"]>0,
                    "training scale unavailable")
    tasks = {k:[r["scheduler_task_id"] for r in v["files"]] for k,v in cases.items()}
    require(forecast["training_tasks"]=={k:tasks[k] for k in train_weights}
            and scores["held_tasks"]=={k:tasks[k] for k in held}, "training or held response provenance")
    for view in VIEWS:
        a,d = forecast["views"][view], scores["views"][view]
        require(a["view"]==d["view"]==view and a["panel"]==d["panel"]=="operational"
                and a["holdout_family"]==d["holdout_family"]==family and a["training_case_weights"]==train_weights
                and set(a["cases"])==set(d["cases"])==set(held), "view, weight or family split")
        for k in held:
            fallback = all(features[t]["domain"]!=features[k]["domain"] for t in train_weights)
            _check_case(a["cases"][k],d["cases"][k],features[k],cases[k],fallback)
        for grid,models in MODELS.items():
            for shape in SHAPES:
                values = d["paired"][grid][shape]
                require(set(values)==set(models)-{"S"}, "family references")
                for ref,value in values.items():
                    expected = fsum(d["cases"][k][grid][shape]["paired"][ref] for k in held)/len(held)
                    require(value==expected, "family paired sign or weight")
    return dict(panel="operational",holdout_family=family,verified_cases=list(held),
                full_coordinates=2*sum(len(cases[k]["full_budgets"]) for k in held),
                common_coordinates=16*len(held), checked_metric_sets=32*len(held),
                verified_against_stored_curves=True, scientific_acceptance=False)
