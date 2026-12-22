"""Power worker and small-report contract, synthetic complete grids only."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import stage1b_power_deployed_sampling_worker_20261214_r1 as worker
from test_stage1b_power_deployed_sampling_20261214_r1 import fixture


def synthetic(case):
    data = fixture(case)
    np = data.pop("np")
    report = worker.compute(data, np=np)
    expected = worker.expected(case, "t123", "node002")
    report.update(expected, memory_available_kib=5*1024**2, elapsed_before_publication=1.,
                  cpu_before_publication=.8, peak_rss_before_publication_kib=100000)
    return report, expected


class PowerWorker(unittest.TestCase):
    def test_static_and_new_prefixes_with_one_small_publication(self):
        for case, count, common in ((worker.inputs.TEXAS, 0, 1012), (worker.inputs.GERMANY, 2, 0)):
            report, expected = synthetic(case)
            self.assertEqual(report["new_svd_count"], count)
            self.assertEqual(report["original_prefix_before_first_sentinel"], common)
            with TemporaryDirectory(dir=Path.cwd()) as temp:
                folder = Path(temp) / case
                worker.publish(folder, report)
                self.assertEqual([f.name for f in folder.iterdir()], ["complete.json"])
                body = (folder / "complete.json").read_bytes()
                self.assertLessEqual(len(body), 32768)
                worker.check_summary(json.loads(body), expected)
                with self.assertRaises(FileExistsError):
                    worker.publish(folder, report)

    def test_bound_requires_earlier_exact_witness_and_no_exact_claim(self):
        report, expected = synthetic(worker.inputs.GERMANY)
        for patch in (dict(witness_budget=81), dict(witness_budget=101),
                      dict(rcond_lower_bound=1.), dict(exact_metrics=report["by_budget"][4]["exact_metrics"])):
            changed = copy.deepcopy(report)
            changed["by_budget"][5].update(patch)  # first nested bound, at b=101
            with self.subTest(patch=list(patch)), self.assertRaises(ValueError):
                worker.check_summary(changed, expected)

    def test_reject_shifted_axis_verdict_grid_and_task(self):
        report, expected = synthetic(worker.inputs.TEXAS)
        for patch in (dict(original_prefix_before_first_sentinel=950), dict(service_task="t30954"),
                      dict(by_budget=report["by_budget"][1:]), dict(new_svd_count=1)):
            with self.subTest(patch=list(patch)), self.assertRaises(ValueError):
                worker.check_summary(dict(report, **patch), expected)
        report["by_budget"][-1]["exact_metrics"]["strict_numerical_gate_passed"] = False
        with self.assertRaises(ValueError):
            worker.check_summary(report, expected)
