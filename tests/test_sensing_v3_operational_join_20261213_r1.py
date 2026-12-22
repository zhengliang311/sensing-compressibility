"""Synthetic compact tables and decisions only; no site data, forecasts or saved checks."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import sensing_v3_operational_join_20261213_r1 as panel
from sensing_v3_operational_check_20261213_r1 import compact
from tests.test_verify_sensing_v3_operational_pair_20261213_r1 import fixture


def records():
    result = []
    for i, (family, cases) in enumerate(panel.REAL.items()):
        _, scores, plan, features = fixture(family)
        for row in plan["cases"]:
            row["files"] = [dict(scheduler_task_id=t) for t in panel.route.SOURCES[row["case_id"]].tasks]
        table = compact(scores, features)
        checker, predict, evaluate = [f"t{99000+i*3+j}" for j in range(3)]
        originals = dict(family=family, predict=dict(task_id=predict), evaluate=dict(task_id=evaluate))
        copied = dict(task_id=checker, node="node002", original=f"synthetic/{family}/complete.json",
                      original_bytes=9000, original_exit_code=0, original_exit_token_matches=True,
                      first_copy_bytes_compared=True, state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE")
        flags = dict(verified_cases=list(cases), future_read=False)
        main = dict(flags, decision="PASS_ACCEPTED_SINGLE_OPERATIONAL_HOLDOUT_ONLY", family=family,
                    checker=copied.copy(), original_inputs=originals)
        independent = dict(copied, **flags, independent="PASS", family=family, panel="operational",
                           prediction_task=predict, evaluation_task=evaluate)
        report = dict(flags, holdout_family=family, panel="operational", scheduler_task_id=checker,
                      node=copied["node"], originals=originals, table=table, verified_against_stored_curves=True,
                      common_coordinates=len(cases)*16, full_coordinates=sum(2*len(c["full"]) for c in table["cases"].values()),
                      checked_metric_sets=len(table["rows"]), state="V3_STORED_PAIR_CHECKED_PENDING_ACCEPTANCE")
        result.append(dict(first_copy=copied, main=main, independent=independent, report=report))
    return plan, result


def set_primary_gain(item, gains):
    table = item["report"]["table"]
    cols = table["columns"]
    refs = table["family_reference_minus_S"]["all_network"]["common"]["predictions"]
    refs["B"] = sum(gains.values())/len(gains)
    for row in table["rows"]:
        if row[1:5] == ["all_network","common","predictions","B"]:
            row[cols.index("E")] = gains[row[0]]
            row[cols.index("paired_minus_S")] = gains[row[0]]


class CompactJoin(unittest.TestCase):
    def test_nested_support_family_weights_and_existing_priority(self):
        plan, items = records()
        set_primary_gain(items[0], {"epa_88101_L1": 2., "epa_88101_L2": 6.})
        result = panel.join(plan, reversed(items))
        self.assertEqual((result["common_coordinates"], result["full_coordinates"],
                          result["checked_metric_sets"]), (64,100,128))
        self.assertTrue(result["common_subset_of_full"])
        self.assertEqual(len(result["summaries"]), 32)
        choice = result["primary_screen"]
        self.assertEqual(choice["equal_family_average"]["B"], 2.)
        self.assertEqual(choice["omit_one"]["EPA"]["B"], 1.)
        self.assertTrue(choice["prioritize_S"])

    def test_omit_one_zero_blocks_positive_average(self):
        plan, items = records()
        # Make B better than S by 1 in the unprojected primary view of EEA.
        table = items[1]["report"]["table"]
        for row in table["rows"]:
            if row[1:4] == ["all_network","common","predictions"]:
                if row[4] == "S":
                    row[5] = 2.
                elif row[4] == "B":
                    row[-1] -= 2.
                    table["family_reference_minus_S"]["all_network"]["common"]["predictions"][row[4]] = row[-1]
                else:
                    row[5] += 2.
        choice = panel.join(plan, items)["primary_screen"]
        self.assertTrue(all(x>0 for x in choice["equal_family_average"].values()))
        self.assertEqual(choice["omit_one"]["EPA"]["B"], 0.)
        self.assertFalse(choice["prioritize_S"])

    def test_absent_duplicate_or_unaccepted_family_never_scored(self):
        plan, items = records()
        for bad in (items[::2], [items[0],items[0],items[2]]):
            with self.assertRaisesRegex(ValueError, "exactly"):
                panel.join(plan,bad)
        items[1]["independent"]["independent"] = "HOLD"
        with self.assertRaisesRegex(ValueError, "acceptances"):
            panel.join(plan,items)
        items[1]["independent"].update(independent="PASS", prediction_task="other")
        with self.assertRaisesRegex(ValueError, "identity"):
            panel.join(plan,items)

    def test_no_substitutions_or_inconsistent_pairing(self):
        for case in ("grid","duplicate","view","weight","sign"):
            plan, items = records()
            table = items[0]["report"]["table"]
            if case == "grid":
                table["cases"]["epa_88101_L1"]["common"][-1] += 1
            elif case == "duplicate":
                table["rows"][0] = table["rows"][1]
            elif case == "view":
                table["rows"][0][1] = "other"
            elif case == "weight":
                table["family_reference_minus_S"]["fixed_sentinel"]["full"]["nonincreasing"]["B"] = .4
            else:
                table["rows"][0][-1] = -.5
            with self.subTest(case=case), self.assertRaises(ValueError):
                panel.join(plan,items)
