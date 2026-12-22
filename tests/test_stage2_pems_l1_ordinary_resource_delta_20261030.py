"""New preparation-only allocation/node-binding cases; no old science or I/O."""

import unittest

from scripts.revision import stage2_pems_l1_scheduleurm_interfaces_20261017 as dispatch


class OrdinaryResourceDelta(unittest.TestCase):
    def setUp(self):
        self.order = dict(attempt_id="stage2_pems_l1_ordinary_validation_20261017_r1",
            remote_root=dispatch.validation.ROOT,
            snapshot_relative="code_snapshots/stage2_pems_l1_ordinary_validation_20261017_r1",
            candidate_shard_count=12, actual_execution_authorized=False,
            selector_approved_source_root=None)

    def test_unmeasured_reduced_rss_is_not_a_production_allocation(self):
        with self.assertRaises(dispatch.validation.UserValidationError):
            dispatch.dispatch_descriptions(self.order,
                resource_proposal=dict(cpu_cores=12, ram_mib=1024, allowed_nodes=["node003"]))

    def test_unknown_node_visibility_does_not_default_to_all_six_nodes(self):
        with self.assertRaises(dispatch.validation.UserValidationError):
            dispatch.dispatch_descriptions(self.order,
                resource_proposal=dict(cpu_cores=12, ram_mib=176 * 1024))

    def test_paired_can_be_prepared_without_selection_source_on_observed_nodes(self):
        report = dispatch.dispatch_descriptions(self.order,
            resource_proposal=dict(cpu_cores=12, ram_mib=176 * 1024, allowed_nodes=["node003"]))
        self.assertEqual(len(report["shards"]), 60)
        self.assertFalse(report["paired_execution_requires_selector_source_root"])
        self.assertTrue(report["selection_held_until_approved_source_root_and_five_final_packages"])
        self.assertFalse(report["source_installation_or_current_resource_admission_confirmed"])
        for row in report["shards"] + [report["unique_merge"]]:
            argv = row["cli_argv"]
            self.assertEqual([argv[index + 1] for index, value in enumerate(argv)
                if value == "--allowed-node"], ["node003"])
            self.assertEqual(argv[argv.index("--ram-mb") + 1], "180224")
            self.assertFalse(row["actual_submission_performed"])


if __name__ == "__main__":
    unittest.main()
