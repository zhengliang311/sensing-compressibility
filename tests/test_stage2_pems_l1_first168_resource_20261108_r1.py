"""FIRST cases for the human-authorized first-only168GiB delta; no remote work."""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as coordinator
from scripts.revision import stage2_pems_l1_scheduleurm_interfaces_20261017 as dispatch
from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as validation


class First168ResourceDelta(unittest.TestCase):
    def test_only_original_first_coordinate_has168gib_argv(self):
        order = dict(attempt_id=coordinator.NAME, remote_root=validation.ROOT,
            snapshot_relative="code_snapshots/" + coordinator.NAME,
            candidate_shard_count=12, actual_execution_authorized=True)
        report = dispatch.dispatch_descriptions(order, resource_proposal=dict(
            cpu_cores=12, ram_mib=172032, allowed_nodes=["node003"]))
        self.assertEqual(len(report["shards"]), 1)
        first = report["shards"][0]
        self.assertEqual((first["decoder_id"], first["start"], first["stop"]),
                         ("train_only_sample_lmmse", 0, 54))
        argv = first["cli_argv"]
        self.assertEqual(argv[argv.index("--ram-mb") + 1], "172032")
        self.assertEqual(argv[argv.index("--cpu") + 1], "12")
        self.assertEqual(argv.count("--no-auto-requeue"), 1)
        self.assertEqual(argv[argv.index("--ram-resource-family") + 1], dispatch.FIRST_RAM_FAMILY)
        self.assertIsNone(report["unique_merge"])
        self.assertEqual(report["remaining_original_shards_held"], 59)
        self.assertFalse(report["remaining_resource_release_authorized"])
        with self.assertRaises(validation.UserValidationError):
            dispatch.dispatch_descriptions(order, resource_proposal=dict(
                cpu_cores=12, ram_mib=180224, allowed_nodes=["node003"]))

    def test_exact_human_resource_authority_required_before_preparation(self):
        authority = coordinator.require_first_resource_authority()
        self.assertEqual(authority["allocation"], validation.FIRST_RESOURCE_ALLOCATION)
        damaged = deepcopy(authority)
        damaged["allocation"]["remaining_59_released"] = True
        with patch.object(Path, "read_text", return_value=json.dumps(damaged)), \
                patch.object(coordinator, "interfaces") as interfaces:
            with self.assertRaises(validation.UserValidationError):
                coordinator.actual_preparation({}, {}, nodes=["node003"])
            interfaces.assert_not_called()
        with patch.object(Path, "read_text", side_effect=FileNotFoundError("authority absent")), \
                patch.object(coordinator, "interfaces") as interfaces:
            with self.assertRaises(FileNotFoundError):
                coordinator.actual_preparation({}, {}, nodes=["node003"])
            interfaces.assert_not_called()

    def test_full_import_vmsize_and_fresh168gib_admission_are_separate(self):
        snapshot = validation.ROOT + "/code_snapshots/" + coordinator.NAME
        members = [dict(relative_path="synthetic-module.py", byte_count=1)]
        value = dict(capture_complete=True, node="node003", uid=1004, gid=1008,
            python=validation.PAIRED_PYTHON, python_version="3.10.14", numpy_version="2.1.3",
            snapshot=snapshot, members=members, ordinary_module_imported=True,
            post_import_vmsize_bytes=600 * 1024**2,
            snapshot_exists=True, output_exists=False, input_directories_readable=True,
            scientific_inputs_read=False, scientific_payloads_read=False,
            available_memory_bytes=168 * 1024**3, load_1m=12.0, logical_cpus=192)
        coordinator.validate_node_observation(value, node="node003", snapshot=snapshot, members=members)
        for key, invalid in (("post_import_vmsize_bytes", 160 * 1024**3),
                             ("available_memory_bytes", 168 * 1024**3 - 1),
                             ("load_1m", 12.01)):
            changed = dict(value, **{key: invalid})
            with self.subTest(key=key), self.assertRaises(validation.UserValidationError):
                coordinator.validate_node_observation(changed, node="node003", snapshot=snapshot, members=members)

    def test_later_actions_remain_held_without_any_session_or_cli(self):
        with patch.object(coordinator, "interfaces") as interfaces, \
                patch.object(coordinator, "continue_shards") as continuation, \
                patch.object(coordinator, "collect_shards") as collection, \
                patch.object(coordinator, "submit_merge") as merge:
            for action in ("continue", "collect", "merge"):
                with self.subTest(action=action), self.assertRaises(validation.UserValidationError):
                    coordinator.run_action(dict(attempt_id=coordinator.NAME), {},
                        action=action, nodes=[], submit=action != "collect")
            interfaces.assert_not_called()
            continuation.assert_not_called()
            collection.assert_not_called()
            merge.assert_not_called()

    def test_first_python_peak_must_still_fit_original160gib_as(self):
        first = dict(scheduler_task_id="t123", decoder_id="train_only_sample_lmmse", start=0, stop=54)
        observed = dict(capture_complete=True, arrays_read=False,
            original_exit=dict(task_id="t123", node="node003", uid=1004, gid=1008,
                original_exit_code=0, original_exit_identity_matches=True),
            resource_observation=dict(first, node="node003", elapsed_seconds=1.0,
                maximum_rss_bytes=160 * 1024**3, read_bytes=0, write_bytes=1, read_characters=1))
        coordinator.validate_first_observation(first, observed)
        observed["resource_observation"]["maximum_rss_bytes"] += 1
        with self.assertRaises(validation.UserValidationError):
            coordinator.validate_first_observation(first, observed)


if __name__ == "__main__":
    unittest.main()
