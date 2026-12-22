"""Read only the compact decisions; mutate in-memory copies for negative cases."""
import unittest
from unittest.mock import patch

import stage1b_deployed_sampling_upstream_20261214_r1 as upstream


class Upstream(unittest.TestCase):
    def test_two_scoped_decisions(self):
        for case, study, service, count in (("eea_l0", "t28938", "t30944", 12),
                                            ("webtris_l0", "t28939", "t30945", 16)):
            with self.subTest(case=case):
                result = upstream.accepted(case)
                self.assertEqual((result["case"], result["study_task"], result["partition_task"],
                                  result["service_task"], len(result["budgets"])),
                                 (case, study, "t30932", service, count))
        with self.assertRaises(ValueError):
            upstream.accepted("tamu_load_l0")

    def test_holds_in_each_layer_block_the_case(self):
        read = upstream._read
        for path, fields in (
                (upstream.VISIBILITY, ("independent", "decision")),
                (upstream.WORKER, ("publication_new_temp_only", "exit")),
                (upstream.MASK + "independent_qualification_20261107_r1.json", ("independent",)),
                (upstream.PARTITION + "acceptance.json", ("main",)),
                (upstream.CURVE + "eea_l0_20261112_r1_independent_acceptance.json", ("independent",))):
            with self.subTest(path=path):
                decision = read(path)
                row = decision
                for key in fields[:-1]:
                    row = row[key]
                row[fields[-1]] = "HOLD"
                with patch.object(upstream, "_read", side_effect=lambda p: decision if p == path else read(p)):
                    with self.assertRaises(ValueError):
                        upstream.accepted("eea_l0")

    def test_accepted_other_task_or_truncated_adverse_grid_is_not_the_m25_curve(self):
        read = upstream._read
        path = upstream.CURVE + "webtris_l0_20261113_r1_independent_acceptance.json"
        for change in ("wrong_task", "truncated_grid"):
            with self.subTest(change=change):
                decision = read(path)
                if change == "wrong_task":
                    decision["task_id"] = "t30946"
                else:
                    del decision["actual_binding"]["expected_budgets"][-2:]
                with patch.object(upstream, "_read", side_effect=lambda p: decision if p == path else read(p)):
                    with self.assertRaises(ValueError):
                        upstream.accepted("webtris_l0")
