"""New EEA controller delta contracts; no real Session, queue mutation or science."""
import ast
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_eea_air_graph_once_20261017 as control


class NewEEAControllerTests(unittest.TestCase):
    def test_new_two_sources_only_and_metadata_visibility_does_not_repeat_dependency_imports(self):
        wire, inventory = control.build_source_batch()
        self.assertEqual([item["path"] for item in inventory], list(control.NEW))
        self.assertLess(len(wire), 65536)
        self.assertEqual(len(json.loads(wire)), 2)
        node_tree = ast.parse(control.NODE_SOURCE, feature_version=(3, 10))
        imports = [alias.name for item in ast.walk(node_tree) if isinstance(item, ast.Import) for alias in item.names]
        self.assertEqual(set(imports), {"json", "os", "pathlib", "socket", "sys"})
        self.assertNotIn("np.load", control.NODE_SOURCE)
        self.assertNotIn("numpy", control.NODE_SOURCE)
        ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
        for view in control.VIEWS:
            task = control.prepare_task(view, list(control.NODES))
            self.assertEqual((task["cpu_cores"], task["ram_mib"], task["max_auto_retry"]), (4, 8192, 0))
            self.assertIn(control.SNAPSHOT + ":" + control.SHARED, task["command"])
            self.assertNotIn("--result-dir", task["argv"])
            self.assertNotIn("--local-result-dir", task["argv"])
            self.assertNotIn("--require-node", task["argv"])
            self.assertEqual([task["argv"][i + 1] for i, value in enumerate(task["argv"]) if value == "--allowed-node"], list(control.NODES))

    def mocked_phase(self, phase, *, failed_node=False):
        saved = []
        inventory = [{"path": name, "bytes": 1} for name in control.NEW]
        session = Mock()
        session.__enter__ = Mock(return_value=session)
        session.__exit__ = Mock(return_value=False)
        observe = Mock(side_effect=RuntimeError("new visibility failed")) if failed_node else Mock(
            return_value={"state": "EEA_NEW_SOURCE_AND_FITTING_INPUT_VISIBLE_ONLY"})
        prepared = {"tasks": [control.prepare_task(view, list(control.NODES)) for view in control.VIEWS]}
        with patch.object(control, "build_source_batch", return_value=(b"new-source", inventory)) as build, \
                patch.object(control, "require_new_task_absence"), \
                patch.object(control, "KeyObservationSession", return_value=session) as session_class, \
                patch.object(control, "install", return_value=dict(state="NEW_EEA_GRAPH_TWO_SOURCES_INSTALLED_ONLY",
                    copied_byte_comparison=True, installed=inventory)) as install, \
                patch.object(control, "observe_node", observe), \
                patch.object(control, "read_prepared", return_value=prepared), \
                patch.object(control, "save", side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(control.subprocess, "run", side_effect=subprocess.TimeoutExpired("EEA mock", 60, output=b"pending", stderr=b"")) as cli, \
                patch.object(sys, "stdout", io.StringIO()), \
                patch.dict(control.os.environ, {name: "synthetic" for name in control.PASSWORD_ENVIRONMENTS}):
            code = control.main([phase])
            self.assertTrue(all(name not in control.os.environ for name in control.PASSWORD_ENVIRONMENTS))
            if phase == "--submit-prepared":
                build.assert_not_called()
                session_class.assert_not_called()
                install.assert_not_called()
                observe.assert_not_called()
            else:
                cli.assert_not_called()
        return code, saved, observe, cli

    def test_preparation_only_installs_new_eea_files_and_records_four_tasks_without_cli(self):
        code, saved, observed, cli = self.mocked_phase("--prepare-remote")
        self.assertEqual(code, 0)
        self.assertEqual(observed.call_count, 6)
        record = next(value for label, value in saved if label == "prepared")
        self.assertEqual(record["shared_existing_math"], control.SHARED)
        self.assertEqual([task["view"] for task in record["tasks"]], list(control.VIEWS))
        self.assertFalse(record["capacity_reserved"])

    def test_first_incomplete_metadata_request_stops_later_nodes_and_all_submission(self):
        code, saved, observed, cli = self.mocked_phase("--prepare-remote", failed_node=True)
        self.assertEqual(code, 2)
        self.assertEqual(observed.call_count, 1)
        self.assertFalse(any(label == "prepared" for label, value in saved))

    def test_submit_only_first_timeout_retained_before_stop_and_state_is_explicit(self):
        code, saved, observed, cli = self.mocked_phase("--submit-prepared")
        self.assertEqual(code, 2)
        self.assertEqual(cli.call_count, 1)
        labels = [label for label, value in saved]
        self.assertLess(labels.index("submission_full_training_intent"), labels.index("submission_full_training_result"))
        result = next(value for label, value in saved if label == "submission_full_training_result")
        self.assertTrue(result["uncertain"])
        self.assertEqual(result["stdout"], "pending")
        self.assertFalse(any(label.startswith("submission_train2018") for label in labels))
        environment = cli.call_args.kwargs["env"]
        self.assertEqual(environment["SCHEDULEURM_STATE_DIR"], str(control.STATE))
        self.assertEqual(environment["SCHEDULEURM_NODES_FILE"], str(control.STATE / "nodes.json"))


if __name__ == "__main__":
    unittest.main()
