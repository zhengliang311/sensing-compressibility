"""FIRST two node002-only contracts; no live requests or scientific computation."""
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


class FirstNode002OnlyContinuation(unittest.TestCase):
    def test_actual_authority_previous_pre_cli_hold_and_consumed_refusal(self):
        with patch.object(control, "require_graph_identity_absent") as absent:
            config, members = control.node002_binding()
        absent.assert_called_once_with()
        self.assertEqual(config["case"], "L1__full_training")
        self.assertEqual(members, [dict(name=control.NAMES[0], bytes=11519), dict(name=control.NAMES[1], bytes=6992)])
        path = control.LOCAL / "logs/stage1b_epa_88101_l1_graph_ready_pair_actual_main_disposition_20261101_r1.json"
        bad = json.loads(path.read_text(encoding="utf-8")); bad["submission_cli_invoked"] = True
        original_read = Path.read_text
        def read(current, *args, **kwargs):
            return json.dumps(bad) if current == path else original_read(current, *args, **kwargs)
        with patch.object(Path, "read_text", read), patch.object(control, "require_graph_identity_absent") as absent:
            with self.assertRaisesRegex(RuntimeError, "ready-pair pre-CLI hold"):
                control.node002_binding()
        absent.assert_not_called()
        with patch.object(Path, "exists", return_value=True), patch.object(control, "_original_uncreated_binding") as binding, \
                patch.object(control.access, "KeyObservationSession") as session:
            with self.assertRaisesRegex(RuntimeError, "node002-only continuation consumed"):
                control.continue_node002_once()
        binding.assert_not_called(); session.assert_not_called()
        ast.parse(Path(control.__file__).read_bytes(), feature_version=(3, 10))

    def test_single_node_request_single_original_cli_and_failure_stop(self):
        config = json.loads(control.CONFIG.read_text(encoding="utf-8"))
        members = [dict(name=control.NAMES[0], bytes=11519), dict(name=control.NAMES[1], bytes=6992)]
        inputs, item = control.source_inputs(config), control.task(["node002"])
        facts = dict(state="FIRST_EPA_GRAPH_INPUT_RUNTIME_VISIBLE_ONLY", node="node002", uid=1004, gid=1008,
            runtime=dict(python="3.10.14", numpy="2.1.3"), original_adapter=config["graph_adapter"],
            all_sources_readable=True, arrays_or_csv_bodies_read=False, scientific_execution=False,
            captured_at_epoch=1000, resource_ready_at_capture=True, mem_available_kib=9000000, affinity_cpu_count=4,
            inputs=[dict(role=role, **row, bytes=1, present=True, readable=True, ready=True) for role, row in inputs.items()])
        actual = dict(signature=control.SIGNATURE, cmd=item["command"], cwd=control.ROOT,
            cpu_cores=4, ram_mb=8192, allowed_nodes=["node002"], max_auto_retry=0)
        for node_exit, cli_exit in ((0, 0), (1, 0), (0, 1)):
            saved = []
            def save(label, value):
                if label.endswith("submission_receipt"):
                    self.assertIn("node002_only_submission_result", [name for name, _ in saved])
                saved.append((label, copy.deepcopy(value)))
            session = Mock(selected_gateway="GPU2")
            session.__enter__ = Mock(return_value=session); session.__exit__ = Mock(return_value=False)
            session.node.return_value = SimpleNamespace(returncode=node_exit, stdout=json.dumps(facts), stderr="node failure" if node_exit else "")
            cli_result = SimpleNamespace(returncode=cli_exit, stdout="submitted t99999\n" if not cli_exit else "", stderr="CLI failure" if cli_exit else "")
            with patch.object(control, "node002_binding", return_value=(config, members)), patch.object(control, "save", side_effect=save), \
                    patch.object(control.time, "time", return_value=1000), patch.object(control.access, "KeyObservationSession", return_value=session), \
                    patch.object(control.access.transport, "python_command", return_value="fixed-node002-metadata") as command, \
                    patch.object(control.subprocess, "run", return_value=cli_result) as cli, \
                    patch.object(control.records, "exact_queue_records", return_value={"t99999": actual}) as exact, \
                    patch.object(control, "continue_uncreated_once") as old_three, patch.object(control, "continue_ready_pair_once") as old_pair:
                if node_exit or cli_exit:
                    with self.assertRaises(RuntimeError):
                        control.continue_node002_once()
                    exact.assert_not_called()
                else:
                    receipt = control.continue_node002_once()
                    self.assertEqual((receipt["task_id"], receipt["allowed_nodes"], receipt["submission_phase"]), ("t99999", ["node002"], "continue-node002-once"))
                    self.assertFalse(receipt["scientific_acceptance"])
                session.node.assert_called_once_with("node002", "fixed-node002-metadata", timeout=45)
                command.assert_called_once(); self.assertEqual(command.call_args.args[0], control.NODE)
                self.assertEqual(saved[0][0], "node002_only_intent")
                self.assertTrue(all(name.startswith("node002_only_") for name, _ in saved))
                if node_exit:
                    cli.assert_not_called(); self.assertEqual(saved[-1][0], "node002_only_visibility_node002")
                else:
                    cli.assert_called_once(); self.assertEqual(cli.call_args.args[0], item["argv"])
                    self.assertEqual(cli.call_args.kwargs["env"]["SCHEDULEURM_STATE_DIR"], str(control.records.STATE))
                    self.assertTrue(all(name not in cli.call_args.kwargs["env"] for name in control.access.PASSWORD_ENVIRONMENTS))
                    self.assertIn("node002_only_submission_result", [name for name, _ in saved])
                session.login.assert_not_called(); session.hpc.exec_command.assert_not_called()
                old_three.assert_not_called(); old_pair.assert_not_called()


if __name__ == "__main__":
    unittest.main()
