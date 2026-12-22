"""New deterministic EPA reversal interpretation; synthetic contrasts only."""
from unittest import TestCase
from scripts.revision import stage2_epa_placement_fault_four_cells_20261213_r1 as cells
from scripts.revision import stage2_epa_position_reversal_20261214_r1 as reversal


def panel():
    rows = []
    for case, grid in cells.GRID.items():
        for arm in cells.ARMS[:3 if case.startswith("L1") else 2]:
            for k in grid:
                for view, count in zip(cells.VIEWS, cells.TOTALS[case]):
                    for family in ("random", "leverage"):
                        origins = {}
                        for percent in cells.RATES:
                            failed = (k*percent+99)//100
                            full = k == grid[-1]
                            p0 = 0 if full else 2 if view == cells.VIEWS[0] else -2
                            pf = -p0 if family == "random" else p0/2
                            for endpoint, point in zip(reversal.ENDPOINTS, (pf, pf-p0)):
                                i = len(rows)
                                first = origins.setdefault((endpoint, failed), i)
                                width = .25 if family == "random" else .75
                                rows.append(dict(case=case, budget=k, arm=arm, view=view, count=count,
                                    family=family, percent=percent, failed_count=failed, structural=full,
                                    endpoint=endpoint, coordinate=i, point=point, normal_position_gain=p0,
                                    mse=dict(primary_normal=10, control_normal=10+p0,
                                             primary_fault=16, control_fault=16+pf),
                                    alias_of=None if full or first == i else first,
                                    lower=None if full else point-width, upper=None if full else point+width,
                                    undefined_reason="structural_zero" if full else None))
    return dict(two_sided_confidence=.95, critical_order=9500, nominal_contrasts=1600,
                structural_zeros=160, condition_aliases=176, rows=rows)


class Ordering(TestCase):
    def test_estimated_and_supported_orders_keep_both_views_and_rounding(self):
        source = panel()
        groups = reversal.summarize(source)
        self.assertEqual(len(groups), 100)
        self.assertEqual(sum(len(g["conditions"]) for g in groups), 712)
        self.assertEqual(sum(len(c["percents"]) for g in groups for c in g["conditions"]), 800)
        self.assertEqual(groups[0]["normal_interval"], (1.5, 2.5))
        self.assertEqual(groups[1]["normal_interval"], (-2.5, -1.5))
        self.assertEqual(groups[0]["conditions"][0]["percents"], [5, 10, 20, 30])
        ahead, behind = (g["conditions"] for g in groups[:2])
        self.assertEqual([c["supported_order"] for c in ahead], ["lost_advantage", "stayed_ahead"])
        self.assertEqual([c["supported_order"] for c in behind], ["gained_advantage", "stayed_behind"])
        self.assertEqual((behind[1]["position_sign"], behind[1]["degradation_sign"]), (-1, 1))

    def test_touching_zero_and_missing_bounds_are_not_evidence_of_a_reversal(self):
        source = panel()
        # First group has two direct conditions; retain p's original signed point.
        for row in source["rows"][:16]:
            if row["family"] == "random" and row["endpoint"] == "position_gain":
                row["upper"] = 0
            if row["family"] == "leverage" and row["endpoint"] == "degradation_difference":
                row.update(lower=None, upper=None, undefined_reason="zero_bootstrap_sd")
        first = reversal.summarize(source)[0]
        random, directed = first["conditions"]
        self.assertEqual(first["paired_bounds"], 1)
        self.assertEqual((random["point_order"], random["supported_order"]), ("lost_advantage", "unresolved"))
        self.assertIsNone(directed["degradation_sign"])
        self.assertEqual(directed["supported_order"], "stayed_ahead")
        for row in source["rows"][:16]:
            if row["endpoint"] == "degradation_difference":
                row.update(lower=None, upper=None, undefined_reason="zero_bootstrap_sd")
        first = reversal.summarize(source)[0]
        self.assertIsNone(first["normal_interval"])
        self.assertEqual(first["conditions"][1]["supported_order"], "unresolved")

    def test_different_normal_support_or_wrong_alias_is_not_pooled(self):
        data = panel()
        data["rows"][8]["count"] -= 1
        with self.assertRaisesRegex(ValueError, "normal observations"):
            reversal.summarize(data)
        data["rows"][8]["count"] += 1
        data["rows"][2]["alias_of"] = 8
        with self.assertRaisesRegex(ValueError, "alias"):
            reversal.summarize(data)

    def test_empty_intersection_stops_instead_of_picking_a_condition(self):
        data = panel()
        for row in data["rows"][8:16:2]:
            row.update(point=7, lower=6, upper=8)
        with self.assertRaisesRegex(ValueError, "empty normal intersection"):
            reversal.summarize(data)
