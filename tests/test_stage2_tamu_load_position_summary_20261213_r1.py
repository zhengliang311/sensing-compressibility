"""Only synthetic compact reports; no numerical solution or original file access."""
import unittest

from scripts.revision import stage2_tamu_load_position_summary_20261213_r1 as summary
from tests.test_stage2_tamu_load_position_remaining_20261213_r1 import setup, synthetic_daily, DIAG


def summaries():
    w = summary.pairs
    modules, meta, _, pilot = setup()
    pilot.update(elapsed_seconds=2.,peak_rss_kib=65536)
    plan = w.pilot.owners.bind_owners(modules.placement, modules.service, **vars(meta),task="t46114",node="node001")
    rest = []
    for idx, (group, budgets) in enumerate(w.GROUPS.items()):
        ledger = [r for r in plan["ledger"] if r["budget"] in budgets]
        daily, diagnostics, aliases = {}, {}, {}
        for r in ledger:
            key = r["coordinate_key"]
            if r["owner_key"]!=key:
                aliases[key] = r["owner_key"]
                continue
            array = synthetic_daily()
            if r["order_name"]==w.pilot.owners.DEGREE:
                array["model_sse"][:,0] -= 1.
                array["model_sse"][-1,0] += 100.
            if r["order_name"]==w.pilot.owners.QR:
                array["model_sse"][:,1] -= 2.
            daily[key],diagnostics[key] = array,DIAG.copy()
        report = w.expected(group,f"t{99831+idx}","node004")
        report.update(results=w.panel.compact_rows(w.pilot,ledger,daily,diagnostics),
                      aliases=aliases,new_predictions=len(daily)-2,elapsed_seconds=3.,peak_rss_kib=65536)
        rest.append(report)
    return pilot,rest


class Summary(unittest.TestCase):
    def test_groups_out_of_order_and_asymmetric_last_segment(self):
        pilot,rest = summaries()
        joined = summary.summarize(pilot,reversed(rest))
        self.assertEqual((joined["paired_point_count"],len(joined["points"])),(66,66))
        self.assertEqual((joined["primary_reuses"],joined["new_predictions"],
                          joined["alias_count"],joined["distinct_owners"]),(11,21,12,32))
        self.assertEqual(joined["by_control"]["physical_degree"]["all_network"],
                         dict(primary_wins=10,control_wins=0,ties=1,points_with_sign_flip=10))
        self.assertEqual(joined["by_control"]["physical_only_QR"]["fixed_sentinel"]["control_wins"],10)
        row = joined["points"][8]
        self.assertEqual((row["budget"],row["control"],row["owner"]),(56,"electrical_coverage","physical_degree"))
        self.assertEqual(row["sign_flips"],[13])
        self.assertAlmostEqual(row["gain_mw2"],8/(27000*92))
        self.assertLess(row["primary_rmse_mw"],row["control_rmse_mw"])

    def test_missing_duplicate_and_changed_count(self):
        pilot,rest = summaries()
        for incomplete in (rest[:-1],rest[:-1]+[rest[0]]):
            with self.assertRaises(ValueError):
                summary.summarize(pilot,incomplete)
        rest[-1]["daily_count"]=[27000,2700]
        with self.assertRaisesRegex(ValueError,"daily count"):
            summary.summarize(pilot,rest)

    def test_pooled_match_cannot_hide_bad_omission_or_alias(self):
        pilot,rest = summaries()
        gains = rest[0]["results"][2]["contrasts"]["all_network"]["omit_gain_mw2"]
        gains[0] *= 1.1
        with self.assertRaisesRegex(ValueError,"reconstruct"):
            summary.summarize(pilot,rest)
        gains[1] *= 0.9
        with self.assertRaisesRegex(ValueError,"alias contrasts"):
            summary.summarize(pilot,rest)

    def test_mixed_id_and_cross_budget_owner_stop_join(self):
        pilot,rest = summaries()
        row = rest[0]["results"][1]
        true_id = row["last_bus_id"]
        row["last_bus_id"] = -1
        with self.assertRaisesRegex(ValueError,"BUS_I"):
            summary.summarize(pilot,rest)
        row["last_bus_id"] = true_id
        rest[0]["results"][6]["owner_key"] = row["coordinate_key"]
        with self.assertRaisesRegex(ValueError,"crosses"):
            summary.summarize(pilot,rest)
