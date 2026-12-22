"""Artificial EEA ownership grid; no execution of the calibrator or data reads."""
from types import SimpleNamespace
import unittest

import numpy as np

from scripts.revision import stage2_eea_controls_remaining_worker_20261213_r1 as worker
from scripts.revision.stage2_eea_controls_parameter_join_20261213_r1 import controls


def fixture():
    cal,pilot = worker.cal,worker.pilot
    ctx = SimpleNamespace(complete_ranking=np.arange(146),node_ids=np.array([f"ID{i}" for i in range(146)]))
    rankings,costs,reports,owners = {},{},{},{}
    for i,(arm,total) in enumerate(zip(cal.CONTROL,cal.ARM_COSTS)):
        ranking = np.r_[np.roll(np.arange(131),i*19),np.arange(131,146)]
        rankings[arm] = ranking
        other = [k for k in cal.GRID if (arm,k)!=cal.FIRST]
        left = total//7 - (16163//7 if i==0 else 0)
        for k in cal.GRID:
            if (arm,k)==cal.FIRST:
                report = pilot.expected("t46070","node005")
                charge = worker.plan.PROFILE
                chosen = 0
            else:
                group = f"{arm}_k{k:04d}"
                report = worker.expected(group,"t99%03d"%len(reports),"node003")
                nf = left*k//sum(other)
                other.remove(k)
                left -= nf
                charge = dict(order_name=arm,budget=k,maximum_year_patterns=(nf+3)//4,
                              seven_lambda_factorization_coordinates=7*nf,
                              annual_counts=[n*(146-k)//146 for n in pilot.YEAR_COUNTS])
                chosen = (k+i)%7
            costs[arm,k] = charge
            annual = charge["annual_counts"]
            curve = []
            for j,v in enumerate(cal.LAMBDAS):
                loss = float((j-chosen)**2)
                parts = [x for n in annual for x in (n,n*loss)]
                curve.append([v,sum(annual),sum(annual)*loss,loss,*parts,0.])
            report.update(training_profile=charge,observed_training_cells=sum(pilot.YEAR_COUNTS),
                          selected_rows=ranking[:k].tolist(),selected_physical_ids=ctx.node_ids[ranking[:k]].tolist(),
                          fixed_sentinel_rows=list(range(131,146)),curve_rows=curve,selected_lambda=cal.LAMBDAS[chosen])
            reports[report["shard"]] = report
            owners[report["shard"]] = (report["scheduler_task_id"],report["node"])
    return worker,ctx,rankings,costs,dict(reversed(list(reports.items()))),owners


class ControlJoin(unittest.TestCase):
    def test_shuffled_fits_keep_their_own_parameter(self):
        rows = controls(*fixture())
        self.assertEqual([(r["order_name"],r["budget"]) for r in rows],
                         [(a,k) for a in worker.cal.CONTROL for k in worker.cal.GRID])
        self.assertEqual([rows[i]["selected_lambda"] for i in (6,18,30)],[1e-4,1.,10.])
        self.assertEqual(rows[6]["task_id"],"t46070")

    def test_same_size_wrong_prefix_or_profile(self):
        args = fixture()
        row = args[4]["physical_only_QR_k0073"]
        row["selected_physical_ids"].reverse()
        with self.assertRaisesRegex(ValueError,"placement prefix"):
            controls(*args)
        row["selected_physical_ids"].reverse()
        row["training_profile"] = dict(row["training_profile"],maximum_year_patterns=4000)
        with self.assertRaisesRegex(ValueError,"training profile"):
            controls(*args)

    def test_wrong_assignment_and_missing_group(self):
        args = fixture()
        a,b = "physical_degree_k0129","spatial_coverage_k0129"
        owners = args[-1]
        owners[a],owners[b] = owners[b],owners[a]
        with self.assertRaisesRegex(ValueError,"accepted owner differ"):
            controls(*args)
        args[4].pop(a)
        with self.assertRaisesRegex(ValueError,"36 controls"):
            controls(*args)
