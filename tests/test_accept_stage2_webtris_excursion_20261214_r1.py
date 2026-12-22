"""Synthetic M25 weekly summaries only."""
import unittest

from scripts.revision import accept_stage2_webtris_excursion_20261214_r1 as accept


FIRST, SECOND = "train2w_hold2w", "train4w_hold2w"


def summary(view):
    t, n, k = accept.prefixes.FOLDS[view]
    batches = []
    for b, sources in accept.prefixes.budgets(view).items():
        total = (n-b)*672
        valid = total-10
        weeks = [dict(week=i, unretained_count=total, flagged_count=12, valid_count=valid,
                      flagged_valid=10, unflagged_valid=valid-10, sse=10., flagged_sse=9.,
                      unflagged_sse=1., p=10/valid, q=.9, max_unflagged_abs_error=1.)
                 for i in (1, 2)]
        batches.append(dict(budget=b, sources=[list(s) for s in sources], weeks=weeks))
    return dict(view=view, scheduler_task_id="t1" if view == FIRST else "t2", node="node001",
                fitted_rows=t, held_rows=1344, N=n, K_op=k, fixed_sites=75, candidates=n-75,
                scoring="observed_unretained_only", budgets=batches)


class AcceptExcursions(unittest.TestCase):
    def test_complete_separate_windows_and_alias(self):
        both = accept.joint({v: summary(v) for v in (FIRST, SECOND)})
        self.assertEqual(both["week_starts"], ["2024-01-15", "2024-01-22", "2024-01-29", "2024-02-05"])
        self.assertEqual((both["budget_count"], both["budget_weeks"], both["common_budget_weeks"]),
                         (31, 62, 32))
        rows = [r for r in both["folds"][FIRST]["rows"] if r["budget"] == 37]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["common_fraction"], .05)
        self.assertEqual(len(rows[0]["sources"]), 2)
        self.assertEqual((rows[0]["unscored_flags"], rows[0]["missing_count"]), (2, 10))

    def test_unavailable_is_not_adverse(self):
        s = summary(SECOND)
        for item in s["budgets"]:
            a, b = item["weeks"]
            a.update(valid_count=0, flagged_valid=0, unflagged_valid=0, sse=0.,
                     flagged_sse=0., unflagged_sse=0., p=None, q=None, max_unflagged_abs_error=None)
            b.update(sse=0., flagged_sse=0., unflagged_sse=0., q=None, max_unflagged_abs_error=0.)
        result = accept.validate(s, SECOND)
        self.assertEqual(result["counts"], dict(no_truth=16, zero_sse=16))
        self.assertEqual(result["rows"][0]["unscored_flags"], 12)
        self.assertIsNone(result["rows"][0]["max_unflagged_abs_error"])

    def test_keep_both_directions_and_one_group_cases(self):
        s = summary(FIRST)
        a, b, c, d = [x["weeks"][0] for x in s["budgets"][:4]]
        a.update(flagged_sse=0., unflagged_sse=10., q=0.)
        b.update(sse=float(b["valid_count"]), flagged_sse=10.,
                 unflagged_sse=float(b["unflagged_valid"]), q=b["p"])
        c.update(flagged_count=1, flagged_valid=0, unflagged_valid=c["valid_count"],
                 flagged_sse=0., unflagged_sse=10., p=0., q=0.)
        d.update(flagged_count=d["valid_count"], flagged_valid=d["valid_count"],
                 unflagged_valid=0, flagged_sse=10., unflagged_sse=0., p=1., q=1.,
                 max_unflagged_abs_error=None)
        self.assertEqual(accept.validate(s, FIRST)["counts"], dict(
            depleted=1, equal=1, no_scored_alerts=1, all_scored_alerts=1, enriched=26))

    def test_impossible_nested_counts_and_incomplete_grid(self):
        s = summary(FIRST)
        w = s["budgets"][1]["weeks"][0]
        w["valid_count"] -= 1
        w["unflagged_valid"] -= 1
        w["p"] = 10/w["valid_count"]
        with self.assertRaisesRegex(ValueError, "non-nested"):
            accept.validate(s, FIRST)
        s = summary(FIRST)
        s["budgets"][1]["sources"].pop()
        with self.assertRaisesRegex(ValueError, "sources"):
            accept.validate(s, FIRST)
        with self.assertRaisesRegex(ValueError, "both"):
            accept.joint({FIRST: summary(FIRST)})
