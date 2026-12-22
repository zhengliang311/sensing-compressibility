"""Synthetic TAMU budget pairs. No node files, schedule, real pilot or fitted data."""
import json
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_tamu_load_position_remaining_worker_20261213_r1 as w
from tests.test_stage2_tamu_load_position_pilot_worker_20261213_r1 import fixture, synthetic_daily, DIAG, Directory


def setup():
    modules,meta,loaded = fixture()
    ledger = w.pilot.owners.bind_owners(modules.placement, modules.service, **vars(meta),
                                       task="t46114", node="node001")["ledger"][:4]
    fake = synthetic_daily()
    aliases = {}
    for i,r in enumerate(ledger):
        r["points"] = w.pilot._points(fake)
        if i:
            r["contrasts"] = w.pilot.compare(fake,fake)
        if r["status"]=="exact_set_alias":
            aliases[r["coordinate_key"]] = r["owner_key"]
            r["numerical_diagnostics"] = None
        else:
            r["numerical_diagnostics"] = dict(DIAG)
            if i:
                r["status"] = "new_prediction"
    pilot = dict(w.pilot.expected("t46115","node005"), results=ledger, aliases=aliases, new_predictions=1)
    return modules,meta,loaded,pilot


class TamuPairs(unittest.TestCase):
    def test_coverage_and_only_group_inputs(self):
        modules,_,_ = fixture()
        self.assertEqual([k for pair in w.GROUPS.values() for k in pair], w.pilot.owners.BUDGETS[1:])
        for group,budgets in w.GROUPS.items():
            files = w.source_inputs(modules.service,modules.placement,group)
            paths = {f["path"] for f in files.values()}
            self.assertEqual(len(paths),48)
            self.assertEqual(len(files),48)
            self.assertNotIn("existing_observed_size",files["pilot_complete"])
            self.assertFalse(any("/k0023/" in p for p in paths))
            self.assertEqual({p.split("/")[-2] for p in paths if p.endswith("/prediction_original.npy")},
                             {f"k{k:04d}" for k in budgets})
        with self.assertRaises(ValueError):
            w.expected("k0056_k0113","t46115","node005")

    def test_fixed_panel_identity_and_no_pilot_or_alias_prediction(self):
        args = setup()
        ledger,panels = w.panel.bind(w.pilot,*args,"k0056_k0113")
        calls = []
        def predict(panel, k):
            b = panel.binding
            calls.append((k,b.spec["placement"]))
            self.assertIs(b.fit,args[2].binding.fit)
            np.testing.assert_array_equal(b.complete_ranking[1012:],args[2].binding.complete_ranking[1012:])
            return np.broadcast_to(0.,w.pilot.SHAPE), b.physical_ids[b.complete_ranking[:k]], DIAG.copy()
        with patch.object(np,"save") as save:
            saved = w.predict_new(NS(predict_coordinate=predict),ledger,panels,Directory("synthetic"))
            self.assertEqual(save.call_count,len(saved))
        self.assertEqual(calls, [(k,name) for k in (56,113) for name in (w.pilot.owners.DEGREE,w.pilot.owners.QR)])
        args[3]["results"][0]["selected_physical_ids"].reverse()
        with self.assertRaisesRegex(ValueError,"pilot and training"):
            w.panel.bind(w.pilot,*args,"k0056_k0113")

    def test_aliases_stay_in_budget_and_no_full_prefixes_in_report(self):
        group = "k0788_k0951"
        ledger,_ = w.panel.bind(w.pilot,*setup(),group)
        daily, diag, aliases = {}, {}, {}
        for i,r in enumerate(ledger):
            key = r["coordinate_key"]
            if r["owner_key"]!=key:
                aliases[key] = r["owner_key"]
                continue
            seq = synthetic_daily()
            seq["model_sse"][-1] += i/7.
            daily[key], diag[key] = seq, DIAG.copy()
        rows = w.panel.compact_rows(w.pilot,ledger,daily,diag)
        report = dict(w.expected(group,"t99903","node003"), results=rows, aliases=aliases,
                      new_predictions=len(daily)-2)
        w.check_counts(report)
        self.assertEqual(len(rows),8)
        self.assertEqual(rows[2]["contrasts"],rows[1]["contrasts"])
        self.assertNotIn("selected_rows",rows[-1])
        self.assertLess(len(json.dumps(report,allow_nan=False).encode()),32768)
        rows[6]["owner_key"] = rows[1]["owner_key"]
        with self.assertRaisesRegex(ValueError,"alias crosses"):
            w.check_counts(report)

    def test_nonpilot_score_and_exact_daily_counts(self):
        k = 951
        _,panels = w.panel.bind(w.pilot,*setup(),"k0788_k0951")
        loaded = panels[w.pilot.owners.QR]
        b = loaded.binding
        calls = []
        def compute(truth,pred,mask,center,selected,nodes):
            calls.append(len(selected))
            return np.zeros(92), np.zeros(92), np.full(92,24*len(nodes))
        daily = NS(daily_statistics=compute, close_totals=lambda series,point: None)
        score = dict(case=w.CASE,budget=k,unit="MW",selected_physical_ids=b.physical_ids[b.complete_ranking[:k]].tolist(),
                     fixed_sentinel_physical_ids=b.physical_ids[b.sentinel_rows].tolist(),
                     sites=[dict(physical_id=i,observed_count=2208) for i in b.physical_ids.tolist()],
                     views={v:dict(prediction_coverage_given_observed_truth=1.) for v in w.pilot.VIEWS})
        a = w.panel.daily_arrays(w.pilot,daily,loaded,k,None,None,score)
        self.assertEqual(calls,[951,951])
        np.testing.assert_array_equal(a["valid_count"],np.tile([27000,2712],(92,1)))
        score["budget"] = 23
        with self.assertRaisesRegex(ValueError,"owner"):
            w.panel.daily_arrays(w.pilot,daily,loaded,k,None,None,score)
