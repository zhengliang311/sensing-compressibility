"""FIRST ready-pair-only contracts; saved metadata and mocked actions, no science."""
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


class FirstReadyPairContinuation(unittest.TestCase):
    def test_actual_pair_authority_pre_cli_hold_and_current_installed_binding(self):
        with patch.object(control, "require_graph_identity_absent") as absent:
            config, members = control.ready_pair_binding()
        absent.assert_called_once_with()
        self.assertEqual(config["case"], "L1__full_training")
        self.assertEqual(members, [dict(name=control.NAMES[0], bytes=11519), dict(name=control.NAMES[1], bytes=6992)])
        main_path = control.LOCAL / "logs/stage1b_epa_88101_l1_graph_continue_actual_main_disposition_20261101_r1.json"
        bad = json.loads(main_path.read_text(encoding="utf-8")); bad["submission"]["cli_invoked"] = True
        original_read = Path.read_text
        def read(path, *args, **kwargs):
            return json.dumps(bad) if path == main_path else original_read(path, *args, **kwargs)
        with patch.object(Path, "read_text", read), patch.object(control, "require_graph_identity_absent") as absent:
            with self.assertRaisesRegex(RuntimeError, "previous pre-CLI hold"):
                control.ready_pair_binding()
        absent.assert_not_called()
        ast.parse(Path(control.__file__).read_bytes(), feature_version=(3, 10))

    def test_pair_consumed_or_existing_task_blocks_without_reviving_old_phases(self):
        with patch.object(Path, "exists", return_value=True), patch.object(control, "_original_uncreated_binding") as binding, \
                patch.object(control.access, "KeyObservationSession") as session, patch.object(control.subprocess, "run") as cli:
            with self.assertRaisesRegex(RuntimeError, "ready-pair continuation consumed"):
                control.continue_ready_pair_once()
        binding.assert_not_called(); session.assert_not_called(); cli.assert_not_called()
        with patch.object(control.records, "queue_tasks", return_value=[dict(signature=control.SIGNATURE)]):
            with self.assertRaisesRegex(RuntimeError, "task already exists"):
                control.require_graph_identity_absent()
        with patch.object(control, "continue_ready_pair_once", side_effect=RuntimeError("fresh pair unavailable")), \
                patch.object(control, "prepare") as prepare, patch.object(control, "submit") as submit, \
                patch.object(control, "continue_uncreated_once") as old_scope, patch.object(control, "save") as save, \
                patch.dict(control.os.environ, {name: "temporary-test-value" for name in control.access.PASSWORD_ENVIRONMENTS}), patch("builtins.print"):
            self.assertEqual(control.main(["continue-ready-pair-once"]), 2)
            self.assertEqual(save.call_args.args[0], "continue-ready-pair-once_disposition")
            self.assertTrue(all(name not in control.os.environ for name in control.access.PASSWORD_ENVIRONMENTS))
        prepare.assert_not_called(); submit.assert_not_called(); old_scope.assert_not_called()

    def test_only_pair_metadata_no_install_single_cli_and_first_failure_stops(self):
        config = json.loads(control.CONFIG.read_text(encoding="utf-8"))
        members = [dict(name=control.NAMES[0], bytes=11519), dict(name=control.NAMES[1], bytes=6992)]
        inputs, pair = control.source_inputs(config), ("node002", "node003")
        def exercise(fail_node=None, cli_exit=0):
            saved = []
            def save(label, value):
                if label == "ready_pair_submission_receipt":
                    self.assertIn("ready_pair_submission_result", [name for name, _ in saved])
                saved.append((label, copy.deepcopy(value)))
            def reply(node, command, timeout):
                self.assertIn(node, pair); self.assertEqual(timeout, 45)
                if node == fail_node:
                    return SimpleNamespace(returncode=1, stderr="new bounded node failure", stdout="raw node failure")
                return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(dict(
                    state="FIRST_EPA_GRAPH_INPUT_RUNTIME_VISIBLE_ONLY", node=node, uid=1004, gid=1008,
                    runtime=dict(python="3.10.14", numpy="2.1.3"), original_adapter=config["graph_adapter"],
                    all_sources_readable=True, arrays_or_csv_bodies_read=False, scientific_execution=False,
                    captured_at_epoch=1000, resource_ready_at_capture=True, mem_available_kib=9000000, affinity_cpu_count=4,
                    inputs=[dict(role=role, **row, bytes=1, present=True, readable=True, ready=True) for role, row in inputs.items()])))
            session = Mock(selected_gateway="GPU2"); session.node.side_effect = reply
            session.__enter__ = Mock(return_value=session); session.__exit__ = Mock(return_value=False)
            item = control.task(pair)
            actual = dict(signature=control.SIGNATURE, cmd=item["command"], cwd=control.ROOT,
                cpu_cores=4, ram_mb=8192, allowed_nodes=list(pair), max_auto_retry=0)
            cli_result = SimpleNamespace(returncode=cli_exit, stdout="submitted t99999\n" if not cli_exit else "", stderr="" if not cli_exit else "local lock refusal")
            with patch.object(control, "ready_pair_binding", return_value=(config, members)), patch.object(control, "save", side_effect=save), \
                    patch.object(control.time, "time", return_value=1000), patch.object(control.access, "KeyObservationSession", return_value=session), \
                    patch.object(control.access.transport, "python_command", return_value="fixed-pair-metadata") as command, \
                    patch.object(control.subprocess, "run", return_value=cli_result) as cli, \
                    patch.object(control.records, "exact_queue_records", return_value={"t99999": actual}) as exact, \
                    patch.object(control, "continue_uncreated_once") as old_scope:
                if fail_node or cli_exit:
                    with self.assertRaises(RuntimeError):
                        control.continue_ready_pair_once()
                    exact.assert_not_called()
                    self.assertNotIn("ready_pair_submission_receipt", [name for name, _ in saved])
                else:
                    result = control.continue_ready_pair_once()
                    self.assertEqual(result["allowed_nodes"], list(pair)); self.assertEqual(result["submission_phase"], "continue-ready-pair-once")
                    self.assertEqual((result["cpu_cores"], result["ram_mib"], result["max_auto_retry"], result["result_sync"]), (4, 8192, 0, False))
                if fail_node:
                    cli.assert_not_called()
                    self.assertEqual(session.node.call_count, pair.index(fail_node) + 1)
                    self.assertEqual(saved[-1][0], "ready_pair_visibility_" + fail_node)
                    self.assertEqual(saved[-1][1]["stdout"], "raw node failure")
                else:
                    cli.assert_called_once(); self.assertEqual(cli.call_args.args[0], item["argv"])
                    self.assertEqual(cli.call_args.kwargs["env"]["SCHEDULEURM_STATE_DIR"], str(control.records.STATE))
                    self.assertTrue(all(name not in cli.call_args.kwargs["env"] for name in control.access.PASSWORD_ENVIRONMENTS))
                    self.assertEqual(session.node.call_count, 2)
                    self.assertIn("ready_pair_submission_result", [name for name, _ in saved])
                self.assertTrue(all(call.args[0] == control.NODE for call in command.call_args_list))
                self.assertEqual(saved[0][0], "ready_pair_intent")
                self.assertTrue(all(name.startswith("ready_pair_") for name, _ in saved))
                session.login.assert_not_called(); session.hpc.exec_command.assert_not_called(); old_scope.assert_not_called()
        exercise(); exercise(fail_node="node002"); exercise(cli_exit=1)


if __name__ == "__main__":
    unittest.main()
