"""No network, no real queue or command execution."""
import json
import shlex
from unittest import TestCase
from unittest.mock import patch, Mock

from scripts.revision import submit_stage2_epa_scenario_once_20261213_r1 as c


class Controller(TestCase):
    def test_original_argv_and_source_package(self):
        wire, members = c.pack()
        self.assertLess(len(wire), 65536)
        self.assertEqual([f["name"] for f in json.loads(wire)], list(c.admission.NAMES))
        installed = c.prior.retained.prepared(members)
        for case in c.w.JOINS:
            item = c.descriptor(case, "node002")
            q = c.admission.request("node002", case, installed)
            args = c.arguments(item)
            self.assertEqual(args[args.index("--ram-resource-family")+1], item["signature"])
            self.assertEqual(args.count("--ram-resource-family"), 1)
            self.assertEqual(q["output"], item["output"])
            self.assertEqual(shlex.split(item["cmd"])[-5:],
                             ["-B", str(c.w.SNAPSHOT/(c.w.NAME+".py")), "--case", case, "--write"])
            self.assertEqual((item["cpu_cores"], item["ram_mb"], item["no_auto_requeue"]), (1,4096,True))

    def test_ambiguous_launch_even_with_later_ack(self):
        task, node = "t99998", "node001"
        identity = dict(id=task, node=node)
        events = [dict(type="task_launched", payload=identity),
                  dict(type="post_launch_snapshot", payload=dict(task=identity))]
        c.unique_launch(events, task, node)
        retry = dict(type="task_launch_retry", payload=dict(task_id=task))
        for history in (events[:1], events*2, [retry]+events):
            with self.assertRaises(RuntimeError):
                c.unique_launch(history, task, node)

    def test_no_second_admission_for_existing_intent(self):
        with patch.object(c,"path",return_value=Mock(exists=lambda: True)), patch.object(c.access,"KeyObservationSession") as client:
            with self.assertRaises(RuntimeError):
                c.submit(c.w.dist.L1,"node001")
            client.assert_not_called()

    def test_group_coverage_and_extrema(self):
        d = c.w.dist
        want = c.w.expected(d.L1, "t99998", "node001")
        rows = [dict(case=d.L1, original_budget=k, method=m, nominal_percent=p, view=v,
                     failed_count=(k*p+99)//100, unique_owners=1, rmse_original=1.,
                     rmse_by_replicate=[1.]*99, worst_replicates=list(range(99)))
                for k in d.BUDGETS[d.L1] for m in d.METHODS for p in d.RATES for v in d.VIEWS]
        report = dict(want, detail_bytes=123456, elapsed_seconds=.1, peak_rss_kib=45678)
        report.update(c.w.records.compact(d.L1, rows, distribution=d))
        c.check_summary(report,want)
        report["rows"][0][6] = 2.
        with self.assertRaises(ValueError):
            c.check_summary(report,want)
        report["rows"][0] = report["rows"][1]
        with self.assertRaises(ValueError):
            c.check_summary(report,want)
