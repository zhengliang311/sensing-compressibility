"""Synthetic owner scores and publication layouts; no arrays from a live run."""
import unittest

import numpy as np

from scripts.revision import stage2_tamu_load_bus_contribution_20261213_r1 as bus
from scripts.revision import stage2_tamu_load_position_summary_20261213_r1 as summary
from tests.test_stage2_tamu_load_position_remaining_20261213_r1 import setup, DIAG


def fixture():
    modules, meta, _, pilot = setup()
    w = summary.pairs
    plan = w.pilot.owners.bind_owners(modules.placement, modules.service, **vars(meta), task="t46114", node="node001")
    ids = meta.record["physical_node_ids"]
    fixed = [ids[i] for i in meta.record["fixed_sentinel_rows"]]
    rest = [w.expected(g, f"t{99701+i}", "node004") for i,g in enumerate(w.GROUPS)]
    reports, prefixes = {}, {}
    scores = {k:{} for k in bus.BUDGETS}
    for report in [pilot, *rest]:
        group = report["group"]
        budgets = [23] if report is pilot else report["budgets"]
        ledger = [r for r in plan["ledger"] if r["budget"] in budgets]
        prefixes[group] = ledger
        daily, diagnostics, aliases = {}, {}, {}
        for r in ledger:
            k, key = r["budget"], r["coordinate_key"]
            if key != r["owner_key"]:
                aliases[key] = r["owner_key"]
                continue
            loss = dict(zip(bus.ARMS, (2.,3.,4.,1.)))[r["order_name"]]
            unseen = np.tile([24*(1125-k), 24*113], (92,1))
            daily[key] = dict(model_sse=unseen*loss, matched_reference_sse=unseen*5.,
                              valid_count=np.tile([27000,2712], (92,1)))
            diagnostics[key] = DIAG.copy()
            selected = set(r["selected_physical_ids"])
            sites = [dict(physical_id=i, observed_count=2208, sum_squared_error=0. if i in selected else loss*2208,
                          matched_reference_sum_squared_error=0. if i in selected else 5.*2208) for i in ids]
            views = {v:dict(target_observation_count=2208*n, prediction_coverage_given_observed_truth=1.,
                            sum_squared_error=2208*m*loss, matched_reference_sum_squared_error=2208*m*5.)
                     for v,n,m in zip(bus.VIEWS, (1125,113), (1125-k,113))}
            scores[k][key] = dict(case=bus.CASE, unit="MW", budget=k, sites=sites, views=views,
                                  selected_physical_ids=r["selected_physical_ids"].copy(), fixed_sentinel_physical_ids=fixed)
        rows = w.panel.compact_rows(w.pilot, ledger, daily, diagnostics)
        if report is pilot:
            for r, entry in zip(rows, ledger):
                del r["last_row"], r["last_bus_id"]
                r.update(case=bus.CASE, selected_rows=entry["selected_rows"], selected_physical_ids=entry["selected_physical_ids"])
        report.update(results=rows, aliases=aliases, new_predictions=len(daily)-len(budgets),
                      elapsed_seconds=1., peak_rss_kib=81920)
        reports[group] = report
    return summary.summarize(pilot, rest), meta.record, reports, prefixes, scores


class BusContribution(unittest.TestCase):
    def test_full_grid_signed_groups_changes_and_true_aliases(self):
        joined, record, reports, prefixes, scores = fixture()
        out = bus.analyze(joined, record, reports, prefixes, scores.items())
        self.assertEqual((out["distinct_owners"], len(out["contrasts"]), out["group_denominator"]), (32,33,2484000))
        pilot, degree, coverage, qr = [out["contrasts"][i] for i in (0,3,4,5)]
        self.assertEqual(pilot["views"]["all_network"]["omit_zero_ties"], 1125)
        self.assertEqual(degree["budget"],56)
        self.assertEqual(degree["group_buses"], [23,33,33,923,113])
        np.testing.assert_allclose(degree["group_contribution_mw2"],np.array([0,99,-66,923,113])/1125)
        self.assertAlmostEqual(degree["direct_retention_mw2"],33/1125)
        self.assertAlmostEqual(degree["shared_unretained_mw2"],1036/1125)
        self.assertEqual(degree["views"],coverage["views"])
        self.assertEqual(degree["views"]["fixed_sentinel"]["omit_n"],112*2208)
        self.assertEqual(degree["views"]["fixed_sentinel"]["site_gain_mw2"],1.)
        self.assertEqual(degree["views"]["all_network"]["direction"],"primary")
        self.assertEqual(qr["views"]["all_network"]["direction"],"control")

    def test_incomplete_panel_wrong_prefix_and_owner_duplication(self):
        joined, record, reports, prefixes, scores = fixture()
        with self.assertRaisesRegex(ValueError,"complete"):
            bus.analyze(joined, record, {}, prefixes, ())
        group = "k0056_k0113"
        row = prefixes[group][2]
        row["selected_physical_ids"].reverse()
        with self.assertRaisesRegex(ValueError,"prefix"):
            bus.analyze(joined, record, reports, prefixes, ())
        row["selected_physical_ids"].reverse()
        scores[56][row["coordinate_key"]] = scores[56][row["owner_key"]]
        with self.assertRaisesRegex(ValueError,"direct owner"):
            bus.analyze(joined, record, reports, prefixes, scores.items())

    def test_wrong_site_count_unit_retained_loss_and_closure(self):
        joined, record, reports, prefixes, scores = fixture()
        primary = next(iter(scores[23].values()))
        retained = record["candidate_rows"][0]
        for target,key,value in ((primary,"unit","voltage_pu"), (primary["sites"][0],"observed_count",2207),
                                 (primary["sites"][0],"physical_id",-1),
                                 (primary["sites"][retained],"sum_squared_error",1.),
                                 (primary["views"]["fixed_sentinel"],"matched_reference_sum_squared_error",0.)):
            with self.subTest(key=key):
                old = target[key]
                target[key] = value
                with self.assertRaises(ValueError):
                    bus.analyze(joined, record, reports, prefixes, scores.items())
                target[key] = old

    def test_omitting_dominant_bus_keeps_small_remainder_and_flags_direction_conflict(self):
        huge = float(2**55)
        delta, scale = bus._paired_units([0., 1., 0.], [huge, 0., 0.])
        gain = huge/(3*2208)
        r = bus._view(delta, scale, gain, huge, gain)
        self.assertEqual((r["strict_reversals"], r["omit_min_mw2"]), (1,-1/(2*2208)))
        delta, scale = bus._paired_units([0., huge, 0.], [huge, 0., 1.])
        r = bus._view(delta, scale, 0., 2*huge, 1/(3*2208))
        self.assertEqual(r["direction"], "unresolved")
        self.assertIsNone(r["strict_reversals"])
