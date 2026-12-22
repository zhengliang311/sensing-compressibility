"""Synthetic power sampling controls. No launch, transport or data access."""
import base64
import json
import unittest
from unittest import mock

import stage1b_power_deployed_sampling_controller_20261214_r1 as control


class PowerController(unittest.TestCase):
    def test_six_reviews_and_tests_bound_before_acceptance(self):
        records = {}
        for part in ("", "_inputs", "_worker", "_upstream", "_visibility", "_controller"):
            stem = "stage1b_power_deployed_sampling" + part + "_20261214_r1"
            records["logs/"+stem+"_independent_review.json"] = dict(
                independent="PASS", module="scripts/revision/"+stem+".py")
            records["logs/"+stem+"_tests.json"] = dict(main="PASS", python_exit=0, test_module="test_"+stem)
        with mock.patch.object(control.common, "read", side_effect=records.__getitem__) as read, \
                mock.patch.object(control.upstream, "accepted", return_value="case-decision") as accepted:
            self.assertEqual(control.reviewed("simbench_l0"), "case-decision")
            self.assertEqual({call.args[0] for call in read.call_args_list}, set(records))
            records[control.REVIEW+"_tests.json"]["test_module"] = "test_unrelated"
            with self.assertRaises(ValueError):
                control.reviewed("simbench_l0")
            accepted.assert_called_once_with("simbench_l0")

    def test_shared_package_distinct_single_node_contracts(self):
        wire, members = control.pack()
        self.assertEqual(len(members), 4)
        files = json.loads(wire)
        self.assertEqual([f["name"] for f in files], [m["name"] for m in members])
        self.assertEqual([len(base64.b64decode(f["body_b64"])) for f in files], [m["bytes"] for m in members])
        families = set()
        for case in ("simbench_l0", "tamu_load_l0"):
            item = control.descriptor(case, "node002")
            args = control.arguments(item)
            self.assertEqual((item["allowed_nodes"], item["cpu_cores"]), (["node002"], 1))
            self.assertTrue(item["cmd"].endswith("--case "+case+" --write"))
            self.assertEqual(args[args.index("--ram-mb")+1], "4096")
            self.assertIn("--no-auto-requeue", args)
            self.assertEqual(args[args.index("--ram-resource-family")+1], item["signature"])
            families.add(item["signature"])
            with self.assertRaises(ValueError):
                control.arguments(dict(item, ram_mb=512))
        self.assertEqual(len(families), 2)
        with self.assertRaises(ValueError):
            control.descriptor("eea_l0", "node002")

    def test_fresh_grid_and_original_partition_match_both_cases(self):
        a = control.admission
        installed = control.common.prior.retained.prepared(a.members())
        for case in control.CASES:
            item = control.descriptor(case, "node005")
            q = a.request(item["node"], case, installed)
            sizes = {k: 2048 for k in q["inputs"]}
            sizes.update(q["source_bytes"])
            sizes.update({k: v+128 for k, v in a.payload_sizes(case).items()})
            facts = dict(q, state=a.STATE, uid=1004, gid=1008, output_absent=True,
                         data_bodies_read=False, scientific_execution=False, capacity_reserved=False,
                         input_bytes=sizes, mem_available_kib=5_000_000, affinity_cpu_count=8,
                         load1m=1., available_bytes=256*1024**2, captured_epoch=100.)
            decision = {k: q[k] for k in ("case", "study_task", "partition_task", "service_task", "budgets")}
            decision["fit_task"] = control.w.core.CASES[case]["fit_task"]
            self.assertFalse(control.fresh(item, decision, installed, facts, 3.)["capacity_reserved"])
            for change, seconds in (({}, 121.), (dict(partition_task="t99999"), 3.),
                                    (dict(budgets=decision["budgets"][:-1]), 3.)):
                with self.assertRaises(ValueError):
                    control.fresh(item, dict(decision, **change), installed, facts, seconds)

    def test_only_original_successful_summary_preserves_numerical_hold(self):
        case = "tamu_load_l0"
        wanted = control.expected(case, "t92010", "node004")
        steps, k = wanted["rows"], wanted["K"]
        rows = []
        for b in control.w.core.CASES[case]["expected_budgets"]:
            p = None if b < k else control.admission.sampling.point_from_singular_values(
                b, k, 1e-12, 1., "deployed_power_prefix_SVD")
            rows.append(dict(budget=b, valid_retained=b*steps, below_K=steps if b < k else 0,
                             passed=0, numerical_hold=0 if b < k else steps, exact_metrics=p,
                             origin="dimension" if b < k else "new"))
        report = dict(wanted, by_budget=rows, new_svd_count=1, original_prefix_before_first_sentinel=0,
                      basis_frobenius_norm=k**.5, memory_available_kib=5_000_000,
                      peak_rss_before_publication_kib=50000, elapsed_before_publication=3., cpu_before_publication=2.)
        body = json.dumps(report).encode()
        value = dict(task_id="t92010", node="node004", original_exit_code=0, original_exit_token_matches=True,
                     state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", remote_path=wanted["output"]+"/complete.json",
                     bytes=len(body), data_base64=base64.b64encode(body).decode())
        self.assertEqual(control.verified_body(value, wanted, 0), body)
        for delta in (dict(original_exit_code=1), dict(original_exit_token_matches=False),
                      dict(task_id="t30946"), dict(bytes=len(body)+1), dict(node="node003")):
            with self.assertRaises(ValueError):
                control.verified_body(dict(value, **delta), wanted, 0)
        with self.assertRaises(ValueError):
            control.expected(case, "t11470", "node004")
