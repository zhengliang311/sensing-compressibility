"""Synthetic task and source contracts, no validation files, scheduler, or model fitting."""
import io
import json
from pathlib import PurePosixPath
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_tamu_load_position_pilot_worker_20261213_r1 as w
from scripts.revision import stage2_epa_88101_validation_daily_statistics_20261110_r2 as day
from tests.test_stage2_tamu_load_position_owners_20261213_r1 import inputs


DIAG = {w.BACK:1e-10, w.FORWARD:1e-4}


def fixture():
    args = inputs()
    modules = NS(placement=args.pop("worker"), service=args.pop("service"))
    for k in ("task", "node"):
        del args[k]
    meta = NS(**args)
    for item in (meta.complete, meta.record):
        item.update(scheduler_task_id="t46114",node="node001")
    b = NS(case=w.CASE,spec=modules.service.specification(w.CASE),
           complete_ranking=meta.axes["constrained_ranking_rows"], sentinel_rows=meta.axes["fixed_sentinel_row_positions"],
           physical_ids=meta.axes["node_ids"], fit=object(), training_mean_original=np.zeros(1125))
    ticks = np.arange(np.datetime64("2016-07-01","us"),np.datetime64("2016-10-01","us"),np.timedelta64(1,"h"))
    return modules,meta,NS(binding=b,timestamps=ticks.astype(np.int64),mask=np.broadcast_to(True,w.SHAPE))


class Directory(PurePosixPath):
    def mkdir(self):
        pass

    def open(self,mode):
        if mode != "xb":
            raise AssertionError(mode)
        return io.BytesIO()


def synthetic_daily():
    return dict(model_sse=np.full((92,2),10.), matched_reference_sse=np.full((92,2),12.),
                valid_count=np.tile(w.DAY_N,(92,1)))


class TestTamuPilot(unittest.TestCase):
    def test_published_daily_retains_day_order_not_only_total(self):
        class InMemoryFile:
            def open(self, mode):
                if mode == "xb":
                    stream = io.BytesIO()
                    stream.close = lambda: setattr(self, "body", stream.getvalue())
                    return stream
                return io.BytesIO(self.body)
        target = InMemoryFile()
        series = synthetic_daily()
        series["model_sse"][91,1] += 1
        stored = w.published_daily(target,series)
        self.assertEqual(stored["model_sse"][91,1],11.)
        self.assertIsNot(stored["valid_count"],series["valid_count"])
        wrong = dict(series,model_sse=series["model_sse"][::-1])
        with patch.object(np,"savez",side_effect=lambda stream,**kw: None), \
             patch.object(target,"open",side_effect=[io.BytesIO(),io.BytesIO(target.body)]), \
             self.assertRaisesRegex(ValueError,"published daily"):
            w.published_daily(target,wrong)

    def test_one_new_owner_no_training_change_and_original_tail(self):
        modules,meta,loaded = fixture()
        ledger, panels = w.bind(modules,meta,loaded)
        self.assertEqual(len(panels),2)
        self.assertEqual([r["owner_key"] for r in ledger[:3]], [ledger[0]["coordinate_key"]]*3)
        calls = []
        def predict(panel,k):
            b = panel.binding
            calls.append((b.spec["placement"],k))
            self.assertIs(b.fit,loaded.binding.fit)
            np.testing.assert_array_equal(b.complete_ranking[1012:], loaded.binding.complete_ranking[1012:])
            return np.broadcast_to(0.,w.SHAPE), b.physical_ids[b.complete_ranking[:k]], DIAG.copy()
        with patch.object(np,"save") as save:
            saved = w.predict_new(NS(predict_coordinate=predict),ledger,panels,Directory("synthetic"))
            save.assert_called_once()
        self.assertEqual(calls, [(w.owners.QR,23)])
        self.assertEqual(list(saved),[ledger[3]["coordinate_key"]])
        self.assertIn("output",loaded.binding.spec)
        loaded.timestamps //= 1000
        with self.assertRaisesRegex(ValueError,"time"):
            w.bind(modules,meta,loaded)

    def test_omission_zeroes_reversal_and_pooled_summary(self):
        ledger, _ = w.bind(*fixture())
        a,b = synthetic_daily(),synthetic_daily()
        b["model_sse"][:,0] -= 1
        b["model_sse"][91,0] += 100
        diff = w.compare(a,b)
        g = diff["all_network"]
        self.assertAlmostEqual(g["gain_mw2"],8/(92*27000))
        self.assertEqual(g["sign_flips"],[13])
        self.assertEqual(g["omit_gain_mw2"][-1],-1/27000)
        self.assertEqual(diff["fixed_sentinel"]["zero_ties"],list(range(14)))
        aliases = {}
        for i, row in enumerate(ledger):
            panel = b if i==3 else a
            row["points"] = w._points(panel)
            if i:
                row["contrasts"] = w.compare(a,panel)
            if row["status"]=="exact_set_alias":
                aliases[row["coordinate_key"]] = row["owner_key"]
                row["numerical_diagnostics"] = None
            else:
                row["numerical_diagnostics"] = DIAG
                if i:
                    row["status"] = "new_prediction"
        report = dict(w.expected("t99903","node002"),results=ledger,aliases=aliases,new_predictions=1)
        w.check_counts(report)
        self.assertLess(len(json.dumps(report,allow_nan=False).encode()),32768)
        report["results"][-1]["points"]["fixed_sentinel"]["n"] -= 1
        with self.assertRaisesRegex(ValueError,"totals"):
            w.check_counts(report)

    def test_two_view_count_and_loss_closure(self):
        # Real arithmetic on a full-width synthetic complete calendar. Retained
        # predictions differ from truth deliberately: both losses there are zero.
        _,_,panel = fixture()
        b = panel.binding
        truth,pred = np.broadcast_to(1.,w.SHAPE),np.broadcast_to(3.,w.SHAPE)
        views = {}
        for name,n,unretained in zip(w.VIEWS,w.DAY_N,[1102,113]):
            views[name] = dict(target_observation_count=92*n,prediction_coverage_given_observed_truth=1.,
                               sum_squared_error=2208*4*unretained,matched_reference_sum_squared_error=2208*unretained)
        score = dict(case=w.CASE,budget=23,unit="MW",views=views,
                     selected_physical_ids=b.physical_ids[b.complete_ranking[:23]].tolist(),
                     fixed_sentinel_physical_ids=b.physical_ids[b.sentinel_rows].tolist(),
                     sites=[dict(physical_id=i,observed_count=2208) for i in b.physical_ids.tolist()])
        arrays = w.daily_arrays(day,panel,pred,truth,score)
        np.testing.assert_array_equal(arrays["valid_count"],np.tile(w.DAY_N,(92,1)))
        np.testing.assert_array_equal(arrays["model_sse"],np.tile([1102*96,113*96],(92,1)))
        self.assertEqual(arrays["matched_reference_sse"][-1,1],113*24)
        score["views"]["all_network"]["matched_reference_sum_squared_error"] += 1
        with self.assertRaisesRegex(ValueError,"daily loss"):
            w.daily_arrays(day,panel,pred,truth,score)
