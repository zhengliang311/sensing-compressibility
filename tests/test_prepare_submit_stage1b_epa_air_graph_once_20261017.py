"""New local/mock controller contracts; no Session, scheduler or real outputs."""
import ast
import base64
import io
import json
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_epa_air_graph_once_20261017 as control


class NewControllerTests(unittest.TestCase):
    def test_exact_closure_is_flat_only_for_two_new_entries_and_uses_large_stdin_batch(self):
        wire, inventory = control.build_source_batch()
        self.assertEqual(len(inventory), 9)
        self.assertGreater(len(wire), 128 * 1024)
        targets = {item["source"]: item["path"] for item in inventory}
        for source in control.NEW:
            self.assertEqual(targets[source], Path(source).name)
        for source, target in targets.items():
            if source not in control.NEW:
                self.assertEqual(target, source)
        for record in json.loads(wire):
            source = next(item["source"] for item in inventory if item["path"] == record["path"])
            self.assertEqual(base64.b64decode(record["payload_b64"]), (control.LOCAL / source).read_bytes())
        ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
        ast.parse(control.NODE_SOURCE, feature_version=(3, 10))

    def test_stdin_install_writes_batch_once_and_retains_result_before_parse(self):
        events = []
        channel = Mock()
        channel.shutdown_write.side_effect = lambda: events.append("shutdown_write")
        channel.recv_exit_status.return_value = 0
        stdin = Mock(channel=channel)
        stdin.write.side_effect = lambda data: events.append(("stdin", data))
        stdin.flush.side_effect = lambda: events.append("flush")
        stdin.close.side_effect = lambda: events.append("close")
        stdout = Mock(channel=channel)
        stdout.read.return_value = b'{"state":"mock_installed"}'
        stderr = Mock()
        stderr.read.return_value = b""
        session = types.SimpleNamespace(selected_gateway="MOCK", hpc=Mock())
        session.hpc.exec_command.return_value = (stdin, stdout, stderr)
        original_load = json.loads
        def parse(value):
            self.assertIn("saved_raw", events)
            return original_load(value)
        with patch.object(control, "save", side_effect=lambda *args: events.append("saved_raw")), \
                patch.object(control.json, "loads", side_effect=parse):
            result = control.install(session, b"large_mock_stdin")
        self.assertEqual(result["state"], "mock_installed")
        self.assertEqual(session.hpc.exec_command.call_count, 1)
        command = session.hpc.exec_command.call_args.args[0]
        self.assertLess(len(command.encode()), 128 * 1024)
        self.assertEqual(events[:4], [("stdin", b"large_mock_stdin"), "flush", "shutdown_write", "close"])
        stdout.read.assert_called_once_with(65537)
        stderr.read.assert_called_once_with(65537)

    def test_cpu_cli_keeps_pool_zero_retry_no_sync_and_truthful_cpu_declaration(self):
        arguments = control.submission_argv("full_training", "mock command", ["node002", "node006"])
        self.assertEqual(arguments[arguments.index("--cpu") + 1], "4")
        self.assertEqual(arguments[arguments.index("--ram-mb") + 1], "8192")
        self.assertEqual(arguments[arguments.index("--max-auto-retry") + 1], "0")
        self.assertIn("--protect-from-auto-eviction", arguments)
        self.assertIn("--allow-cpu-training", arguments)
        self.assertNotIn("--result-dir", arguments)
        self.assertNotIn("--local-result-dir", arguments)
        self.assertNotIn("--require-node", arguments)
        self.assertEqual([arguments[i + 1] for i, value in enumerate(arguments) if value == "--allowed-node"],
                         ["node002", "node006"])

    def mocked_run(self, phase, *, node_failure=False, timeout=False):
        saved = []
        inventory = [{"source": control.NEW[0], "path": "mock.py", "bytes": 1}]
        installed = {"state": "NEW_EPA_AIR_GRAPH_SOURCE_INSTALLED_ONLY", "copied_byte_comparison": True,
                     "installed": [{"path": "mock.py", "bytes": 1}]}
        session = Mock()
        session.__enter__ = Mock(return_value=session)
        session.__exit__ = Mock(return_value=False)
        observation = Mock(side_effect=RuntimeError("new node incomplete")) if node_failure else Mock(
            return_value={"state": "READY_NEW_EPA_AIR_GRAPH_PREREQUISITES_ONLY"})
        prepared = {"ready_node_pool": ["node002", "node006"],
                    "tasks": [control.prepare_task(view, ["node002", "node006"]) for view in control.VIEWS]}
        cli = Mock(side_effect=subprocess.TimeoutExpired("mock", 60, output=b"uncertain", stderr=b"")) if timeout else Mock(
            side_effect=[types.SimpleNamespace(returncode=0, stdout=f"submitted t{7000+i}", stderr="")
                         for i in range(4)])
        with patch.object(control, "build_source_batch", return_value=(b"mock", inventory)) as source, \
                patch.object(control, "QUEUE") as queue, \
                patch.object(control, "KeyObservationSession", return_value=session) as session_class, \
                patch.object(control, "install", return_value=installed) as installation, \
                patch.object(control, "observe_node", observation), \
                patch.object(control, "read_prepared", return_value=prepared) as prepared_reader, \
                patch.object(control, "save", side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(control.subprocess, "run", cli), \
                patch.object(sys, "stdout", io.StringIO()), \
                patch.dict(control.os.environ, {name: "temporary_mock" for name in control.PASSWORD_ENVIRONMENTS}):
            queue.read_text.return_value = '{"tasks":[]}'
            code = control.main([phase])
            self.assertTrue(all(name not in control.os.environ for name in control.PASSWORD_ENVIRONMENTS))
            if phase == "--submit-prepared":
                source.assert_not_called()
                session_class.assert_not_called()
                installation.assert_not_called()
                observation.assert_not_called()
                prepared_reader.assert_called_once_with()
            else:
                prepared_reader.assert_not_called()
        return code, saved, observation, cli

    def test_first_node_failure_stops_later_requests_and_all_submissions(self):
        code, saved, prepared, cli = self.mocked_run("--prepare-remote", node_failure=True)
        self.assertEqual(code, 2)
        self.assertEqual(prepared.call_count, 1)
        cli.assert_not_called()
        self.assertEqual(saved[-1][1]["state"], "HOLD_NO_FURTHER_REMOTE_OR_CLI_ACTION_NO_REPLAY")

    def test_first_cli_timeout_retains_uncertainty_and_stops_later_views(self):
        code, saved, prepared, cli = self.mocked_run("--submit-prepared", timeout=True)
        self.assertEqual(code, 2)
        prepared.assert_not_called()
        self.assertEqual(cli.call_count, 1)
        labels = [label for label, value in saved]
        intent = "submission_full_training_intent"
        result = "submission_full_training_result"
        self.assertLess(labels.index(intent), labels.index(result))
        retained = next(value for label, value in saved if label == result)
        self.assertTrue(retained["uncertain"])
        self.assertEqual(retained["stdout"], "uncertain")
        self.assertFalse(any(label.startswith("submission_train2018") for label in labels))

    def test_successful_remote_preparation_only_records_commands_and_returns(self):
        code, saved, observed, cli = self.mocked_run("--prepare-remote")
        self.assertEqual(code, 0)
        self.assertEqual(observed.call_count, 6)
        cli.assert_not_called()
        record = next(value for label, value in saved if label == "prepared")
        self.assertEqual(record["state"], "EPA_GRAPH_PREPARED_NOT_SUBMITTED")
        self.assertEqual([task["view"] for task in record["tasks"]], list(control.VIEWS))
        self.assertFalse(record["capacity_reserved"])
        self.assertEqual(saved[-1][0], "preparation_disposition")
        self.assertFalse(any(label.startswith("submission_") for label, value in saved))

    def test_prepared_submission_only_uses_fixed_local_state_and_four_single_cli_calls(self):
        code, saved, observed, cli = self.mocked_run("--submit-prepared")
        self.assertEqual(code, 0)
        self.assertEqual(cli.call_count, 4)
        self.assertEqual(saved[-1][0], "submission_disposition")
        self.assertEqual(len(saved[-1][1]["submitted"]), 4)
        labels = [label for label, value in saved]
        self.assertLess(labels.index("submission_phase_intent"), labels.index("submission_full_training_intent"))
        for call, view in zip(cli.call_args_list, control.VIEWS):
            environment = call.kwargs["env"]
            self.assertEqual(environment["SCHEDULEURM_STATE_DIR"], str(control.STATE))
            self.assertEqual(environment["SCHEDULEURM_NODES_FILE"], str(control.STATE / "nodes.json"))
            self.assertEqual(call.args[0], control.prepare_task(view, ["node002", "node006"])["argv"])

    def test_prepared_record_rejects_command_drift_without_source_or_remote_work(self):
        ready = ["node002"]
        record = {"state": "EPA_GRAPH_PREPARED_NOT_SUBMITTED", "snapshot": control.SNAPSHOT,
                  "ready_node_pool": ready, "capacity_reserved": False,
                  "fresh_placement_and_worker_checks_required": True,
                  "tasks": [control.prepare_task(view, ready) for view in control.VIEWS]}
        record["tasks"][0]["argv"].extend(["--max-auto-retry", "1"])
        with patch.object(control.Path, "read_text", return_value=json.dumps(record)), \
                patch.object(control, "KeyObservationSession") as session, \
                patch.object(control, "build_source_batch") as source:
            with self.assertRaisesRegex(RuntimeError, "prepared fixed EPA commands"):
                control.read_prepared()
            session.assert_not_called()
            source.assert_not_called()


if __name__ == "__main__":
    unittest.main()
