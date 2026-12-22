"""Synthetic local contracts; no queue, installation, transport or scientific data."""
import base64
import json
import unittest

import stage1b_deployed_sampling_controller_20261214_r1 as control
from test_stage1b_deployed_sampling_visibility_20261214_r1 import fixture


def report_for(case):
    wanted = control.expected(case, "t90001", "node002")
    steps, k = wanted["rows"], wanted["K"]
    rows = []
    for b in control.admission.service.CASES[case]["budgets"]:
        reused, new = (2 if b >= k else 0), int(b > k)
        count = reused + new
        rows.append(dict(budget=b, below_K=steps-count, passed=0, numerical_hold=count,
                         new=new, reused=reused, min_sigma_among_count_sufficient=0. if count else None,
                         valid_retained=steps*min(b,k-1)+count))
    return wanted, dict(wanted, by_budget=rows, unique_patterns=2, new_svd_count=1,
                        memory_available_kib=5_000_000, peak_rss_before_publication_kib=40000,
                        elapsed_before_publication=3., cpu_before_publication=2.)


class SamplingController(unittest.TestCase):
    def test_four_sources_two_distinct_bounded_requests(self):
        wire, members = control.pack()
        self.assertEqual(len(members), 4)
        self.assertEqual([len(base64.b64decode(m["body_b64"])) for m in json.loads(wire)],
                         [m["bytes"] for m in members])
        signatures = set()
        for case in ("eea_l0", "webtris_l0"):
            item = control.descriptor(case, "node002")
            args = control.arguments(item)
            signatures.add(item["signature"])
            self.assertIn("--no-auto-requeue", args)
            self.assertEqual(args[args.index("--ram-resource-family")+1], item["signature"])
            self.assertEqual(args[args.index("--ram-mb")+1], "4096")
            self.assertTrue(item["cmd"].endswith("--case " + case + " --write"))
        self.assertEqual(len(signatures), 2)
        with self.assertRaises(ValueError):
            control.descriptor("tamu_load_l0", "node002")

    def test_stale_mismatched_or_shortened_admission(self):
        q, facts = fixture("webtris_l0")
        decision = dict(case=q["case"], study_task=q["study_task"], partition_task="t30932",
                        service_task=q["service_task"], budgets=q["budgets"])
        item = control.descriptor(q["case"], q["node"])
        fresh = control.fresh(item, decision, q["installed"], facts, 5)
        self.assertFalse(fresh["capacity_reserved"])
        self.assertEqual(fresh["upstream"]["budgets"][-2:], [492, 520])
        for binding, elapsed in ((decision, 121), (dict(decision, service_task="t30944"), 5),
                                 (dict(decision, budgets=decision["budgets"][:-2]), 5)):
            with self.assertRaises(ValueError):
                control.fresh(item, binding, q["installed"], facts, elapsed)

    def test_negative_outcomes_preserved_only_with_matching_original_exit(self):
        for case in ("eea_l0", "webtris_l0"):
            wanted, report = report_for(case)
            body = json.dumps(report).encode()
            value = dict(task_id=wanted["scheduler_task_id"], node=wanted["node"],
                         original_exit_code=0, original_exit_token_matches=True,
                         state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",
                         remote_path=wanted["output"]+"/complete.json", bytes=len(body),
                         data_base64=base64.b64encode(body).decode())
            self.assertEqual(control.verified_body(value, wanted, 0), body)
            for delta in (dict(node="node003"), dict(original_exit_token_matches=False),
                          dict(original_exit_code=1), dict(bytes=len(body)+1)):
                with self.assertRaises(ValueError):
                    control.verified_body(dict(value, **delta), wanted, 0)

    def test_reject_dropped_budget_wrong_counts_or_distinct_pattern_totals(self):
        wanted, report = report_for("webtris_l0")
        rows = report["by_budget"]
        for delta in (dict(by_budget=rows[:-1]), dict(new_svd_count=0), dict(service_task="t30944"),
                      dict(by_budget=rows[:-1]+[dict(rows[-1], numerical_hold=0)]),
                      dict(by_budget=rows[:-1]+[dict(rows[-1], min_sigma_among_count_sufficient=None)])):
            with self.assertRaises(ValueError):
                control.check_summary(dict(report, **delta), wanted)
