"""Synthetic IDs and scalar scores only; no files, numerical runs or live data."""
import io
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts.revision import stage2_simbench_l0_degree_worker_20261213_r1 as w
from tests.test_stage2_simbench_l0_degree_binding_20261213_r1 import example,primary


class Directory(PurePosixPath):
    def mkdir(self):
        pass

    def open(self,mode):
        if mode!="xb":
            raise ValueError(mode)
        return io.BytesIO()


class TestDegreeWorker(unittest.TestCase):
    def setUp(self):
        self.control,self.ledger = w.degree.bind_degree(*example())
        self.points = w.degree.bind_primary(primary())
        self.calls = []
        self.shared = SimpleNamespace(predict_coordinate=self.predict,score_coordinate=self.score,
                                      summary_views=lambda views:views,_write_json=Mock())
        self.service = SimpleNamespace(scoring_truth=lambda ctx:self.calls.append("truth") or "artificial")
        self.limits = {w.BACK:1e-10,w.FORWARD:1e-4}

    def predict(self,ctx,k):
        self.calls.append(("predict",k))
        b = ctx.binding
        return np.broadcast_to(float(k),(3514,1942)),b.physical_ids[b.complete_ranking[:k]],self.limits

    def score(self,ctx,k,prediction,truth):
        self.assertEqual((prediction,truth),(k,"artificial"))
        self.calls.append(("score",k))
        b = ctx.binding
        return dict(case=w.CASE,budget=k,unit="voltage_pu",views=self.points[k],
            selected_physical_ids=b.physical_ids[b.complete_ranking[:k]].tolist(),
            fixed_sentinel_physical_ids=b.physical_ids[b.sentinel_rows].tolist(),
            sites=[dict(physical_id=i,observed_count=3514) for i in b.physical_ids.tolist()])

    def curve(self):
        def load(path,*,mmap_mode,allow_pickle):
            self.assertEqual((mmap_mode,allow_pickle),("r",False))
            return int(path.parent.name[1:])
        with patch.object(np,"save") as save,patch.object(np,"load",side_effect=load):
            result = w._curve(self.service,self.shared,self.control,self.ledger,self.points,Directory("synthetic"))
            self.assertEqual(save.call_count,result["new_predictions"])
        return result

    def test_full_curve_reuses_alias_and_opens_truth_last(self):
        report = {**w.expected("t99998","node001"),**self.curve()}
        budgets = w.degree.BUDGETS[1:]
        self.assertEqual(self.calls,[("predict",k) for k in budgets]+["truth"]+[("score",k) for k in budgets])
        self.assertEqual(report["aliases"],[39])
        self.assertIs(report["results"][0]["views"],self.points[39])
        self.assertEqual(self.shared._write_json.call_count,15)
        w.check_counts(report)
        self.assertLess(len(json.dumps(report,allow_nan=False)),32768)
        report["results"][-1]["views"]["fixed_sentinel"]["target_observation_count"] -= 1
        with self.assertRaisesRegex(ValueError,"fixed_sentinel"):
            w.check_counts(report)

    def test_late_failed_prediction_does_not_open_truth(self):
        self.ledger[-1]["selected_physical_ids"].reverse()
        with self.assertRaisesRegex(ValueError,"k=1359"):
            self.curve()
        self.assertNotIn("truth",self.calls)
        self.shared._write_json.assert_not_called()

    def test_solve_gate_and_alias_counter(self):
        self.limits[w.FORWARD] = 1.1e-4
        with self.assertRaisesRegex(ValueError,"diagnostics"):
            self.curve()
        self.assertEqual(self.calls,[("predict",41)])
        self.limits[w.FORWARD] = 1e-8
        report = self.curve()
        report["aliases"].append(41)
        with self.assertRaisesRegex(ValueError,"ownership"):
            w.check_counts(report)
