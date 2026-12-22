"""Hand-built holdouts only: no call to the production predictor or scorer."""
import copy
import unittest
from scripts.revision import verify_sensing_v3_operational_pair_20261213_r1 as v


def fixture(family):
    features, plan = {}, dict(method="sample_lmmse", views=list(v.VIEWS), cases=[])
    for f,group in v.FAMILIES.items():
        for k in group:
            full = sorted(v.COMMON[k]+{"epa_88101_L1":[32,47,63], "epa_88101_L2":[136,204,272],
                          "eea_germany_L0":[52,77,103,129],"webtris_m25_L0":[62,92,123,154,185,246,369,492]}[k])
            features[k] = dict(case_id=k, holdout_family=f, network_type="operational", unit="test_unit",
                               N=1000, K=30, domain="traffic" if f=="WebTRIS" else "air", s_tr=2.)
            plan["cases"].append(dict(case_id=k,holdout_family=f,unit="test_unit", full_budgets=full,
                common_indices_0based=[full.index(b) for b in v.COMMON[k]],
                files=[dict(scheduler_task_id="mock/"+k,expected_budgets=full)]))
    held = v.FAMILIES[family]
    weights = {k:(0.25 if k.startswith("epa_") else 0.5) for k in features if k not in held}
    forecast = dict(holdout_family=family,panel="operational",views={},training_tasks={k:["mock/"+k] for k in weights})
    scores = dict(holdout_family=family,panel="operational",views={},held_tasks={k:["mock/"+k] for k in held})
    for view in v.VIEWS:
        common = dict(view=view,panel="operational",holdout_family=family)
        a = forecast["views"][view] = dict(common,cases={},training_case_weights=dict(weights))
        d = scores["views"][view] = dict(common,cases={},paired={"common":{},"full":{}})
        for case in held:
            x = a["cases"][case] = dict(features[case],domain_fallback=family=="WebTRIS")
            y = d["cases"][case] = dict(common_to_full_sign_flips={s:[] for s in v.SHAPES})
            for grid,models in v.MODELS.items():
                full = next(r["full_budgets"] for r in plan["cases"] if r["case_id"]==case)
                b = (full if grid=="full" else v.COMMON[case]).copy()
                x[grid] = dict(budgets=b, fractions=[z/1000 for z in b], below_K=[z<30 for z in b])
                y[grid] = dict(budgets=b.copy(), actual_rmse=[5]*len(b))
                for shape in v.SHAPES:
                    x[grid][shape] = {}
                    y[grid][shape] = dict(metrics={},paired={})
                    for model in models:
                        p = dict(size=4,B=7,S=5).get(model,6)
                        x[grid][shape][model] = dict(y=[p/2]*len(b),rmse=[p]*len(b))
                        distance = abs(5-p)
                        y[grid][shape]["metrics"][model] = dict(
                            E=distance/2,error_original_units=distance,max_underestimate=max(0,5-p)/2,
                            max_underestimate_original_units=max(0,5-p),max_absolute_error=distance/2,
                            max_absolute_error_original_units=distance,max_absolute_budgets=b.copy(),
                            worst_budgets=b.copy() if p<5 else [],opposite_slope_intervals=[])
                        if model!="S":
                            y[grid][shape]["paired"][model]=distance/2
                    d["paired"][grid][shape]=dict(y[grid][shape]["paired"])
    return forecast,scores,plan,features


class Verify(unittest.TestCase):
    def test_both_views_both_shapes(self):
        for family,n in (("EPA",44),("EEA",24),("WebTRIS",32)):
            result=v.verify_pair(*fixture(family))
            self.assertEqual(result["full_coordinates"],n)
            self.assertEqual(result["checked_metric_sets"],64 if family=="EPA" else 32)
            self.assertFalse(result["scientific_acceptance"])

    def test_irregular_axis_and_projection(self):
        # Distinct physical gaps 477 and 28. A large peak at 492 is not smoothed away.
        m=dict(E=1543/2020,error_original_units=1543/1010,max_underestimate=1.5,max_absolute_error=1.5,
               max_underestimate_original_units=3,max_absolute_error_original_units=3,
               worst_budgets=[492],max_absolute_budgets=[492],opposite_slope_intervals=[[15,492],[492,520]])
        v._check_metrics(m,[15,492,520],[10,11,8],[10,8,9],2)
        self.assertEqual(v._projection([1,4,2,3]),[2.5]*4)
        with self.assertRaises(ValueError):
            v._check_metrics(dict(m,worst_budgets=[520]),[15,492,520],[10,11,8],[10,8,9],2)

    def test_reject_mixed_or_undefined_inputs(self):
        base=fixture("WebTRIS")
        for mistake in ("weight","missing","paired","common","scale","undefined","worst","grid_flip","projection"):
            a,d,p,x=copy.deepcopy(base)
            forecasts=a["views"]["fixed_sentinel"]
            scored=d["views"]["fixed_sentinel"]["cases"]["webtris_m25_L0"]
            if mistake=="weight": forecasts["training_case_weights"]["epa_88101_L1"]=.5
            if mistake=="missing": forecasts["training_case_weights"].pop("epa_88101_L2")
            if mistake=="paired": scored["full"]["nonincreasing"]["paired"]["B"]=-1
            if mistake=="common": scored["common"]["actual_rmse"][-1]=4
            if mistake=="scale": x["webtris_m25_L0"]["s_tr"]=None
            if mistake=="undefined": scored["full"]["predictions"]["metrics"]["B"]["E"]=None
            if mistake=="worst": scored["common"]["predictions"]["metrics"]["B"]["worst_budgets"]=[520]
            if mistake=="grid_flip": scored["common_to_full_sign_flips"]["predictions"]=["size"]
            if mistake=="projection":
                shape=forecasts["cases"]["webtris_m25_L0"]["full"]["nonincreasing"]["S"]
                shape["y"][0],shape["rmse"][0]=3,6
            with self.subTest(mistake=mistake),self.assertRaises(ValueError):
                v.verify_pair(a,d,p,x)
