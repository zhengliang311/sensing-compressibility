"""First new ordinary phase/receipt tests; mock all remote and queue actions."""

from copy import deepcopy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as coordinator
from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as validation

LOCAL = Path(__file__).resolve().parents[1]


def fixture():
    order = json.loads((LOCAL / "configs/stage2_pems_l1_ordinary_validation_20261017_r1.json").read_text())
    plan = json.loads((LOCAL / validation.PLAN_RELATIVE).read_text())
    pins = []
    missing = validation.expected_prediction_directory("train_only_graph_support", 1) + "/inventory.json"
    for bundle in plan["decoder_bundles"]:
        for run in bundle["runs"]:
            directory = run["prediction_directory"]
            if directory + "/inventory.json" != missing:
                pins.append(dict(source_path=directory + "/inventory.json", byte_count=10, sha256="a" * 64))
            for k in plan["formal_budget_ks"]:
                stem = f"{bundle['decoder_id']}_k{k:05d}_seed{run['model_seed']}"
                for suffix in (".metadata.json", ".payload.npz"):
                    pins.append(dict(source_path=directory + "/" + stem + suffix, byte_count=10, sha256="a" * 64))
    pins += [dict(source_path=path, byte_count=10, sha256="a" * 64) for path in plan["inputs"].values()]
    return order, plan, dict(files=pins)


class OrdinaryCoordinatorContracts(unittest.TestCase):
    def test_submitted_id_with_unreadable_local_state_remains_uncertain_and_consumed(self):
        order, _plan, _accepted = fixture()
        item = coordinator.scheduler.dispatch_descriptions(order, resource_proposal=dict(
            cpu_cores=12, ram_mib=176 * 1024, allowed_nodes=["node003"]))["shards"][0]
        records = SimpleNamespace(STATE=Path("mock-state"), exact_queue_records=Mock(side_effect=PermissionError("shared state")))

        def in_memory_open(path, mode, **_kwargs):
            if mode == "rb":
                return io.BytesIO(b"submitted t900\n" if "stdout" in str(path) else b"")
            return io.StringIO()

        with patch.object(coordinator, "require_unattempted"), patch.object(coordinator, "save"), \
                patch.object(Path, "open", new=in_memory_open), \
                patch.object(coordinator.subprocess, "Popen", return_value=SimpleNamespace(wait=lambda timeout: 0)) as popen:
            with self.assertRaises(coordinator.OrdinaryDispatchUncertain) as raised:
                coordinator.submit_one(item, label="mock-first", records=records)
        self.assertEqual(popen.call_count, 1)
        self.assertTrue(raised.exception.submission_attempted)
        self.assertTrue(raised.exception.automatic_retry_forbidden)

    def test_actual_runtime_binding_reuses_exact_existing_paired_environment(self):
        snapshot = validation.ROOT + "/code_snapshots/ordinary_synthetic"
        value = dict(capture_complete=True, node="node003", uid=1004, gid=1008,
            python=validation.PAIRED_PYTHON, python_version="3.10.14", numpy_version="2.1.3",
            snapshot=snapshot, members=[], ordinary_module_imported=False,
            snapshot_exists=False, output_exists=False, input_directories_readable=True,
            scientific_inputs_read=False, scientific_payloads_read=False,
            available_memory_bytes=180 * 1024**3, load_1m=0.1, logical_cpus=192)
        coordinator.validate_node_observation(value, node="node003", snapshot=snapshot, members=[])
        value["numpy_version"] = "2.4.4"
        with self.assertRaises(validation.UserValidationError):
            coordinator.validate_node_observation(value, node="node003", snapshot=snapshot, members=[])

    def test_recorded_per_artifact_closure_accepts_only_known_historical_inventory_gap(self):
        order, plan, accepted = fixture()
        with patch.object(Path, "read_text", return_value=json.dumps(accepted)):
            result = validation.input_reference_closure(order, plan, repository_root=LOCAL)
        self.assertEqual(result["required_artifact_file_records"], 544)
        self.assertEqual(result["required_prediction_coordinates"], 272)
        self.assertTrue(result["current_inventory_and_per_artifact_verification_retained"])
        damaged = deepcopy(accepted)
        damaged["files"] = damaged["files"][1:]
        with patch.object(Path, "read_text", return_value=json.dumps(damaged)):
            with self.assertRaises(validation.UserValidationError):
                validation.input_reference_closure(order, plan, repository_root=LOCAL)

    def test_missing_required_payload_pin_stops_without_a_remote_discovery(self):
        order, plan, accepted = fixture()
        accepted["files"] = [row for row in accepted["files"] if not row["source_path"].endswith("train_only_sample_lmmse_k00019_seed0.payload.npz")]
        with patch.object(Path, "read_text", return_value=json.dumps(accepted)):
            with self.assertRaises(validation.UserValidationError):
                validation.input_reference_closure(order, plan, repository_root=LOCAL)

    def test_human_authority_without_actual_receipt_does_not_read_science(self):
        order, plan, _ = fixture()
        args = SimpleNamespace(ordinary_user_work_order=Path("unused"), run=True, scheduler_task_id="t123", ordinary_phase="shard")
        with patch.object(validation, "load_work_order", return_value=(order, plan)), \
                patch.object(validation, "assert_scheduleurm_context", return_value="node003"), \
                patch.object(Path, "is_file", return_value=False), \
                patch.object(validation, "_load_inputs") as scientific_inputs:
            with self.assertRaises(validation.UserValidationError):
                validation.run_from_arguments(args, repository_root=LOCAL)
            scientific_inputs.assert_not_called()

    def test_missing_actual_preparation_stops_before_session_or_cli_interfaces(self):
        order, plan, _ = fixture()
        with patch.object(coordinator, "load", side_effect=FileNotFoundError("prepared receipt absent")), \
                patch.object(coordinator, "interfaces") as interfaces:
            with self.assertRaises(FileNotFoundError):
                coordinator.submit_shards(order, plan)
            interfaces.assert_not_called()

    def test_first_original_coordinate_only_is_submitted(self):
        order, plan, _ = fixture()
        rows = coordinator.scheduler.dispatch_descriptions(order, resource_proposal=dict(
            cpu_cores=12, ram_mib=176 * 1024, allowed_nodes=["node003"]))["shards"]
        first = dict(rows[0], scheduler_task_id="t101")
        with patch.object(coordinator, "descriptions", return_value=dict(shards=rows)), \
                patch.object(coordinator, "interfaces", return_value=(None, object())), \
                patch.object(coordinator, "require_unattempted"), patch.object(coordinator, "save"), \
                patch.object(coordinator, "submit_one", return_value=first) as submit:
            result = coordinator.submit_shards(order, plan)
        self.assertEqual(submit.call_count, 1)
        self.assertEqual(submit.call_args.args[0], rows[0])
        self.assertEqual(result["remaining_shards_not_submitted"], 59)

    def test_first_failed_original_exit_cannot_release_remaining_shards(self):
        first = dict(scheduler_task_id="t101", decoder_id="train_only_sample_lmmse", start=0, stop=54)
        observed = dict(capture_complete=True, arrays_read=False,
            original_exit=dict(task_id="t101", node="node003", uid=1004, gid=1008,
                original_exit_code=1, original_exit_identity_matches=True))
        with self.assertRaises(validation.UserValidationError):
            coordinator.validate_first_observation(first, observed)

    def test_continuation_keeps_original_first_and_submits_only_remaining_59(self):
        order, plan, _ = fixture()
        rows = coordinator.scheduler.dispatch_descriptions(order, resource_proposal=dict(
            cpu_cores=12, ram_mib=176 * 1024, allowed_nodes=["node003"]))["shards"]
        first = dict(rows[0], scheduler_task_id="t101")
        task_ids = iter(f"t{index}" for index in range(200, 259))
        with patch.object(coordinator, "descriptions", return_value=dict(shards=rows)), \
                patch.object(coordinator, "load", side_effect=[first, {}]), \
                patch.object(coordinator, "validate_first_observation"), \
                patch.object(coordinator, "interfaces", return_value=(None, object())), \
                patch.object(coordinator, "require_unattempted"), patch.object(coordinator, "save") as save, \
                patch.object(coordinator, "submit_one", side_effect=lambda row, **kw: dict(row, scheduler_task_id=next(task_ids))) as submit:
            result = coordinator.continue_shards(order, plan)
        self.assertEqual(submit.call_count, 59)
        self.assertNotIn(rows[0], [call.args[0] for call in submit.call_args_list])
        published = next(call.args[1] for call in save.call_args_list if call.args[0] == "shard_receipts")
        self.assertEqual(published[0], first)
        self.assertEqual(len(published), 60)
        self.assertFalse(result["first_shard_resubmitted"])


if __name__ == "__main__":
    unittest.main()
