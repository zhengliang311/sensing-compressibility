"""FIRST three continuation contracts; saved metadata and mocked requests only."""
import ast
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_epa_88101_l1_full_training_graph_once_20261101_r1 as control


class FirstUncreatedGraphContinuation(unittest.TestCase):
    def test_actual_precreation_prepared_installed_binding_and_changed_failure_hold(self):
        with patch.object(control, "require_graph_identity_absent") as absent:
            config, members = control.continuation_binding()
        absent.assert_called_once_with()
        self.assertEqual(config["case"], "L1__full_training")
        self.assertEqual(members, [dict(name=control.NAMES[0], bytes=11519), dict(name=control.NAMES[1], bytes=6992)])
        result_path = Path(str(control.BASE) + ".submission_result.json")
        bad = json.loads(result_path.read_text(encoding="utf-8")); bad["stdout"] = "submitted t99999"
        original_read = Path.read_text
        def read(path, *args, **kwargs):
            return json.dumps(bad) if path == result_path else original_read(path, *args, **kwargs)
        with patch.object(Path, "read_text", read), patch.object(control, "require_graph_identity_absent") as absent:
            with self.assertRaisesRegex(RuntimeError, "precreation refusal"):
                control.continuation_binding()
        absent.assert_not_called()
        ast.parse(Path(control.__file__).read_bytes(), feature_version=(3, 10))

    def test_existing_queue_archive_or_consumed_continuation_stops_before_session(self):
        with patch.object(control.records, "queue_tasks", return_value=[dict(signature=control.SIGNATURE)]):
            with self.assertRaisesRegex(RuntimeError, "already exists"):
                control.require_graph_identity_absent()
        from io import StringIO
        with patch.object(control.records, "queue_tasks", return_value=[]), patch.object(Path, "exists", return_value=True), \
                patch.object(Path, "open", return_value=StringIO(json.dumps(dict(cmd=control.NAMES[0])) + "\n")):
            with self.assertRaisesRegex(RuntimeError, "archived task"):
                control.require_graph_identity_absent()
        with patch.object(Path, "exists", return_value=True), patch.object(control, "definition") as definition, \
                patch.object(control.access, "KeyObservationSession") as session, patch.object(control.subprocess, "run") as cli:
            with self.assertRaisesRegex(RuntimeError, "continuation consumed"):
                control.continue_uncreated_once()
        definition.assert_not_called(); session.assert_not_called(); cli.assert_not_called()

    def test_three_metadata_requests_single_original_cli_raw_failure_stop_no_install(self):
        config = json.loads(control.CONFIG.read_text(encoding="utf-8"))
        members = [dict(name=control.NAMES[0], bytes=11519), dict(name=control.NAMES[1], bytes=6992)]
        inputs = control.source_inputs(config)
        def reply(node, command, timeout):
            self.assertEqual(timeout, 45)
            return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(dict(
                state="FIRST_EPA_GRAPH_INPUT_RUNTIME_VISIBLE_ONLY", node=node, uid=1004, gid=1008,
                runtime=dict(python="3.10.14", numpy="2.1.3"), original_adapter=config["graph_adapter"],
                all_sources_readable=True, arrays_or_csv_bodies_read=False, scientific_execution=False,
                captured_at_epoch=1000, resource_ready_at_capture=True, mem_available_kib=9000000, affinity_cpu_count=4,
                inputs=[dict(role=role, **row, bytes=1, present=True, readable=True, ready=True) for role, row in inputs.items()])))
        def exercise(cli_result):
            saved = []
            def save(label, value):
                if label == "continuation_submission_receipt":
                    self.assertIn("continuation_submission_result", [name for name, _ in saved])
                saved.append((label, copy.deepcopy(value)))
            session = Mock(selected_gateway="GPU2"); session.node.side_effect = reply
            session.__enter__ = Mock(return_value=session); session.__exit__ = Mock(return_value=False)
            item = control.task(control.NODES)
            actual = dict(signature=control.SIGNATURE, cmd=item["command"], cwd=control.ROOT, cpu_cores=4,
                ram_mb=8192, allowed_nodes=list(control.NODES), max_auto_retry=0)
            with patch.object(control, "continuation_binding", return_value=(config, members)), \
                    patch.object(control, "save", side_effect=save), patch.object(control.time, "time", return_value=1000), \
                    patch.object(control.access, "KeyObservationSession", return_value=session), \
                    patch.object(control.access.transport, "python_command", return_value="fixed-node-metadata" ) as command, \
                    patch.object(control.subprocess, "run", return_value=cli_result) as cli, \
                    patch.object(control.records, "exact_queue_records", return_value={"t99999": actual}) as exact:
                if cli_result.returncode:
                    with self.assertRaisesRegex(RuntimeError, "outcome unconfirmed"):
                        control.continue_uncreated_once()
                    exact.assert_not_called()
                    self.assertNotIn("continuation_submission_receipt", [label for label, _ in saved])
                else:
                    result = control.continue_uncreated_once()
                    self.assertEqual((result["task_id"], result["submission_phase"]), ("t99999", "continue-uncreated-once"))
                    self.assertFalse(result["scientific_acceptance"])
                cli.assert_called_once(); self.assertEqual(cli.call_args.args[0], item["argv"])
                self.assertEqual(cli.call_args.kwargs["env"]["SCHEDULEURM_STATE_DIR"], str(control.records.STATE))
                self.assertTrue(all(name not in cli.call_args.kwargs["env"] for name in control.access.PASSWORD_ENVIRONMENTS))
                self.assertEqual(session.node.call_count, 3); self.assertEqual(command.call_count, 3)
                self.assertTrue(all(call.args[0] == control.NODE for call in command.call_args_list))
                self.assertEqual(saved[0][0], "continuation_intent")
                self.assertTrue(all(not value.get("source_reinstallation", False) for _, value in saved))
                session.login.assert_not_called(); session.hpc.exec_command.assert_not_called()
                self.assertIn("continuation_submission_result", [label for label, _ in saved])
        exercise(SimpleNamespace(returncode=0, stdout="submitted t99999\n", stderr=""))
        exercise(SimpleNamespace(returncode=1, stdout="", stderr="same local lock refusal"))
        with patch.object(control, "continue_uncreated_once", side_effect=RuntimeError("saved CLI failure")), \
                patch.object(control, "prepare") as old_prepare, patch.object(control, "submit") as old_submit, \
                patch.object(control, "save") as save, patch.dict(control.os.environ, {name: "temporary-test-value" for name in control.access.PASSWORD_ENVIRONMENTS}), \
                patch("builtins.print"):
            self.assertEqual(control.main(["continue-uncreated-once"]), 2)
            self.assertTrue(all(name not in control.os.environ for name in control.access.PASSWORD_ENVIRONMENTS))
            self.assertEqual(save.call_args.args[0], "continue-uncreated-once_disposition")
        old_prepare.assert_not_called(); old_submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
