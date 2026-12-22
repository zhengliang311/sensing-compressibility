"""Synthetic compact tables only. The five-family analysis cannot select the primary model."""
import unittest

from tests.test_verify_sensing_v3_sensitivity_pair_20261213_r1 import fixture
from tests.test_sensing_v3_operational_join_20261213_r1 import records, compact, panel


def inputs():
    rows = []
    for i, (family, cases) in enumerate(panel.SENSITIVITY.items()):
        _, scores, plan, features = fixture(family)
        checker, predict, evaluate = [f"t{96000+i*3+j}" for j in range(3)]
        source = dict(family=family, predict=dict(task_id=predict), evaluate=dict(task_id=evaluate))
        cp = dict(task_id=checker, node="node002", original=f"synthetic/{family}/complete.json",
                  original_bytes=8000, original_exit_code=0, original_exit_token_matches=True,
                  first_copy_bytes_compared=True,state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE")
        flags = dict(verified_cases=list(cases),future_read=False,panel="with_synthetic")
        main = dict(flags, family=family, decision="PASS_ACCEPTED_SINGLE_SENSITIVITY_HOLDOUT_ONLY",
                    checker=cp.copy(),original_inputs=source)
        independent = dict(cp, **flags, independent="PASS",family=family,
                           prediction_task=predict,evaluation_task=evaluate)
        table = compact(scores, features)
        report = dict(flags,holdout_family=family,holdout_type="operational" if family in panel.REAL else "synthetic",
                      scheduler_task_id=checker, node=cp["node"], originals=source, table=table,
                      schema="sensing_v3_sensitivity_check_20261213_r1", panel_merge=False,
                      verified_against_stored_curves=True, common_coordinates=16*len(cases),
                      full_coordinates=sum(2*len(v["full"]) for v in table["cases"].values()),
                      checked_metric_sets=len(table["rows"]),state="V3_STORED_PAIR_CHECKED_PENDING_ACCEPTANCE")
        rows.append(dict(first_copy=cp,main=main,independent=independent,report=report))
    return plan, rows


class SensitivityJoin(unittest.TestCase):
    def test_two_strata_no_model_screen(self):
        plan, rows = inputs()
        result = panel.join(plan, reversed(rows), panel="with_synthetic")
        self.assertIsNone(result["primary_screen"])
        self.assertEqual([result[k] for k in ("common_coordinates","full_coordinates","checked_metric_sets")],
                         [96,154,192])
        self.assertEqual(len(result["summaries"]),64)
        refs = {x["holdout_type"]:x for x in result["summaries"] if
                (x["view"],x["grid"],x["shape"],x["model"])==("all_network","common","predictions","B")}
        self.assertEqual(refs["operational"]["by_family"],dict(EPA=1.5, EEA=1., WebTRIS=1.))
        self.assertAlmostEqual(refs["operational"]["mean_E"],3.5/3)
        self.assertEqual(refs["synthetic"]["by_family"],dict(TAMU=1., SimBench=1.))

    def test_missing_power_and_substituted_real_folds(self):
        plan, rows = inputs()
        for bad in (rows[:-1], rows[:3]+[rows[4],rows[4]]):
            with self.assertRaisesRegex(ValueError,"exactly"):
                panel.join(plan,bad,panel="with_synthetic")
        rows[1]["independent"]["panel"]="operational"
        with self.assertRaisesRegex(ValueError,"acceptances"):
            panel.join(plan,rows,panel="with_synthetic")
        with self.assertRaises(ValueError):
            panel.join(plan,rows[:3])

    def test_duplicate_tasks_or_misclassified_holdout(self):
        plan,rows=inputs()
        rows[-1]["report"]["holdout_type"]="operational"
        with self.assertRaisesRegex(ValueError,"type"):
            panel.join(plan,rows,panel="with_synthetic")
        rows[-1]["report"]["holdout_type"]="synthetic"
        same=rows[0]["independent"]["evaluation_task"]
        rows[-1]["independent"]["evaluation_task"]=same
        rows[-1]["report"]["originals"]["evaluate"]["task_id"]=same
        with self.assertRaisesRegex(ValueError,"overlapping"):
            panel.join(plan,rows,panel="with_synthetic")

    def test_only_default_panel_makes_screen(self):
        plan,rows=records()
        result=panel.join(plan,rows)
        self.assertEqual(result["panel"],"operational")
        self.assertIsNotNone(result["primary_screen"])
        self.assertEqual(result["full_coordinates"],100)
        with self.assertRaisesRegex(ValueError,"exactly"):
            panel.join(plan,rows,panel="with_synthetic")
