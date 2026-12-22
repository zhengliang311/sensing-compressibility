"""Hand-built curves only, on the public frozen axes. No saved predictions, training results or labels."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"/"revision"))
import verify_sensing_v3_sensitivity_pair_20261213_r1 as v


def fixture(family):
    def config(name):
        return json.loads((ROOT/"configs"/("sensing_v3_"+name+"_20261213_r1.json")).read_bytes())
    plan = config("response_sources")
    fields = ("case_id","holdout_family","network_type","domain","unit","N","K","sentinel_policy")
    features = {r["case_id"]:dict({k:r[k] for k in fields},s_tr=2.,raw_missing_fraction=0.,
                                 covariance_effective_rank_ratio=.2) for r in config("training_inputs")["cases"]}
    held = [r["case_id"] for r in plan["cases"] if r["holdout_family"]==family]
    tasks = {r["case_id"]:[f["scheduler_task_id"] for f in r["files"]] for r in plan["cases"]}
    weights = {k:.125 if k.startswith("epa_") else .25 for k in tasks if k not in held}
    forecast = dict(panel="with_synthetic",holdout_family=family,views={},training_tasks={k:tasks[k] for k in weights})
    scores = dict(panel="with_synthetic",holdout_family=family,views={},held_tasks={k:tasks[k] for k in held})
    for view in plan["views"]:
        shared = dict(panel="with_synthetic",view=view,holdout_family=family)
        a = forecast["views"][view] = dict(shared,cases={},training_case_weights=weights.copy())
        d = scores["views"][view] = dict(shared,cases={},paired={"common":{},"full":{}})
        for i,k in enumerate(held):
            x = features[k]
            p = a["cases"][k] = dict(x,domain_fallback=family=="WebTRIS")
            out = d["cases"][k] = dict(common_to_full_sign_flips={s:[] for s in v.SHAPES})
            row = next(r for r in plan["cases"] if r["case_id"]==k)
            full = row["full_budgets"]
            for grid,models in v.MODELS.items():
                b = full[:] if grid=="full" else [full[j] for j in row["common_indices_0based"]]
                p[grid] = dict(budgets=b,fractions=[z/x["N"] for z in b],below_K=[z<x["K"] for z in b])
                out[grid] = dict(budgets=b[:],actual_rmse=[5.]*len(b))
                for shape in v.SHAPES:
                    p[grid][shape] = {}
                    q = out[grid][shape] = dict(metrics={},paired={})
                    avg = d["paired"][grid].setdefault(shape,{})
                    for m in models:
                        r = {"size":4,"B":7+2*i,"S":5,"domain_median":6 if family=="WebTRIS" else 7}.get(m,6)
                        p[grid][shape][m] = dict(y=[r/2]*len(b),rmse=[r]*len(b))
                        e = abs(5-r)
                        q["metrics"][m] = dict(E=e/2,error_original_units=e,max_underestimate=max(0,5-r)/2,
                            max_underestimate_original_units=max(0,5-r),max_absolute_error=e/2,
                            max_absolute_error_original_units=e,max_absolute_budgets=b[:],
                            worst_budgets=b[:] if r<5 else [],opposite_slope_intervals=[])
                        if m!="S":
                            q["paired"][m] = e/2
                            avg[m] = avg.get(m,0.)+e/(2*len(held))
    return forecast,scores,plan,features


class Verify(unittest.TestCase):
    def test_two_views_per_holdout_and_separate_strata(self):
        for family,n in (("EPA",44),("EEA",24),("WebTRIS",32),("TAMU",22),("SimBench",32)):
            with self.subTest(family=family):
                result = v.verify_pair(*fixture(family))
                self.assertEqual(result["holdout_type"],"synthetic" if family in ("TAMU","SimBench") else "operational")
                self.assertEqual(result["full_coordinates"],n)
                self.assertEqual(result["common_coordinates"],32 if family=="EPA" else 16)
                self.assertEqual(result["checked_metric_sets"],64 if family=="EPA" else 32)
                self.assertFalse(result["scientific_acceptance"])

    def test_provenance_grouping_and_domains(self):
        for error in ("training","tasks","scale","unit","fallback","source","capacity","panel","other_view"):
            a,d,plan,x = fixture("TAMU")
            k = "tamu_load_N1125"
            if error=="training": a["views"]["all_network"]["training_case_weights"]["epa_88101_L2"] = .25
            if error=="tasks": a["training_tasks"][k] = d["held_tasks"][k]
            if error=="scale": x["simbench_power_L0"]["s_tr"] = None
            if error=="unit": x["simbench_power_L0"]["unit"] = "MW"
            if error=="fallback": a["views"]["all_network"]["cases"][k]["domain_fallback"] = True
            if error=="source": plan["cases"][-2]["files"][0]["scheduler_task_id"] = "t30954"
            if error=="capacity": x["simbench_power_L0"]["K"] = 1747
            if error=="panel": d["panel"] = "operational"
            if error=="other_view": d["views"]["fixed_sentinel"]["view"] = "all_network"
            with self.subTest(error=error),self.assertRaises(ValueError):
                v.verify_pair(a,d,plan,x)

    def test_power_curve_and_pairs(self):
        for error in ("bandwidth","actual","projection","underestimate","flip","pair","units","grid"):
            a,d,plan,x = fixture("SimBench")
            p = a["views"]["fixed_sentinel"]["cases"]["simbench_power_L0"]
            q = d["views"]["fixed_sentinel"]["cases"]["simbench_power_L0"]
            if error=="bandwidth": p["full"]["below_K"][3] = True
            if error=="actual": q["full"]["actual_rmse"][0] = 4.
            if error=="projection":
                p["common"]["nonincreasing"]["size"].update(y=[3.]*8,rmse=[6.]*8)
            if error=="underestimate": q["full"]["predictions"]["metrics"]["size"]["worst_budgets"] = [39]
            if error=="flip": q["common_to_full_sign_flips"]["nonincreasing"] = ["B"]
            if error=="pair": q["common"]["predictions"]["paired"]["B"] = -1
            if error=="units": p["full"]["predictions"]["S"]["rmse"][7] *= 2
            if error=="grid": p["full"]["budgets"][1] = 42
            with self.subTest(error=error),self.assertRaises(ValueError):
                v.verify_pair(a,d,plan,x)

    def test_epa_two_cases_do_not_silently_use_one(self):
        a,d,plan,x = fixture("EPA")
        d["views"]["all_network"]["paired"]["common"]["predictions"]["B"] = 1.
        with self.assertRaisesRegex(ValueError,"family contrasts"):
            v.verify_pair(a,d,plan,x)
