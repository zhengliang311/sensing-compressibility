"""Only the new four-ID capture branches; RAM fixtures, no remote or old tests."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts/revision/readback_stage1b_expanded_air_source_axis_once_20261021_r1.py"
spec = importlib.util.spec_from_file_location("new_air_readback", PATH)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class NewReadbackContracts(unittest.TestCase):
    def remote(self, code, complete=None):
        receipt = module.dispatch.description(module.dispatch.KEYS[0], ["node002"])
        task = dict(id=module.IDS[0], node="node002")
        expected = module.expected_complete(receipt, task)
        opened = []
        def source_open(path, *args, **kwargs):
            name = path.as_posix(); opened.append(name)
            if name == "/exit":
                return io.BytesIO((str(code) + "\t1\ttoken\n").encode())
            if name == "/log":
                return io.BytesIO(b"x" * 5000)
            if name == receipt["output"] + "/complete.json" and complete is not None:
                return io.BytesIO(json.dumps(complete).encode())
            raise AssertionError("unexpected original opened: " + name)
        arguments = ["remote", "node002", module.IDS[0], receipt["key"], "/exit", "token", "/log", receipt["output"], json.dumps(expected)]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", arguments), mock.patch("socket.gethostname", return_value="node002"), \
                mock.patch("os.getuid", return_value=1004, create=True), mock.patch("os.getgid", return_value=1008, create=True), \
                mock.patch.object(Path, "open", new=source_open), contextlib.redirect_stdout(output):
            exec(compile(module.SOURCE, "<new-air-readback>", "exec"), {})
        return json.loads(output.getvalue()), opened

    def test_failed_original_reads_only_bounded_log_and_not_complete(self):
        observed, opened = self.remote(1)
        self.assertEqual(observed["state"], "FAILED_SOURCE_AXIS_ORIGINAL_EXIT_LOG_ONLY")
        self.assertEqual(len(observed["original_log_tail"]), 4096)
        self.assertFalse(observed["complete_json_read"])
        self.assertEqual(opened, ["/exit", "/log"])

    def test_epa_success_keeps_pickle_axes_unobserved_and_copies_only_complete(self):
        receipt = module.dispatch.description(module.dispatch.KEYS[0], ["node002"])
        complete = module.expected_complete(receipt, dict(id=module.IDS[0], node="node002"))
        complete["facts"] = dict(physical_candidate_stations=100, metadata_rows=100,
            source_unit="Micrograms/cubic meter (LC)", declared_frequency="hour",
            original_pickle_body_opened=False, original_values_shape="UNOBSERVED",
            pickle_axis_matches_metadata="UNOBSERVED_PENDING_TRAIN_PREFIX_BINDING",
            observational_values_decoded=False, validation_future_objects_mechanically_deserialized=False)
        observed, opened = self.remote(0, complete)
        self.assertEqual(observed["state"], "SOURCE_AXIS_SMALL_ORIGINAL_CAPTURED_ONLY")
        self.assertEqual(complete["state"], "INPUT_METADATA_ONLY_PENDING_TRAIN_PREFIX_BINDING")
        self.assertEqual(len(opened), 2)
        self.assertTrue(opened[-1].endswith("/complete.json"))

    def test_nonterminal_cache_never_opens_session_and_python310_ast(self):
        prepared = module.dispatch.load("prepared"); receipts = module.dispatch.load("receipts")
        records = {receipt["task_id"]: dict(id=receipt["task_id"], signature=receipt["signature"],
            cmd=receipt["command"], cwd=module.dispatch.ROOT, status="queued", exit_code=None)
            for receipt in receipts}
        with mock.patch.object(module.dispatch.records, "exact_queue_records", return_value=records), \
                mock.patch.object(module.dispatch.access, "KeyObservationSession", side_effect=AssertionError("Session opened")):
            self.assertIsNone(module.candidates())
            self.assertEqual(module.run()["state"], "FOUR_SOURCE_AXIS_TASKS_NOT_ALL_TERMINAL_NO_SESSION")
        self.assertEqual(len(prepared["tasks"]), 4)
        ast.parse(PATH.read_text(), feature_version=(3, 10))
        ast.parse(module.SOURCE, feature_version=(3, 10))

    def test_matched_original_job_failure_does_not_stop_other_fixed_captures(self):
        receipts = module.dispatch.load("receipts")
        selected, replies = [], []
        for receipt in receipts:
            task = dict(id=receipt["task_id"], node="node002", exit_status_path="/exit", exit_status_token="token",
                log_path="/log", exit_code=1)
            selected.append((receipt, task))
            value = dict(state="FAILED_SOURCE_AXIS_ORIGINAL_EXIT_LOG_ONLY", task_id=task["id"], node="node002",
                key=receipt["key"], uid=1004, gid=1008, exit_status_path="/exit", log_path="/log",
                original_exit_identity_matches=True, original_exit="1\t1\ttoken\n", original_exit_code=1,
                arrays_or_csv_read=False, source_or_header_revalidation=False, complete_json_read=False,
                original_log_tail="known original metadata failure")
            replies.append(SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(value)))
        session = mock.Mock(); session.selected_gateway = "GPU2"; session.node.side_effect = replies
        factory = mock.MagicMock(); factory.return_value.__enter__.return_value = session
        with mock.patch.object(module, "candidates", return_value=selected), mock.patch.object(module, "save"), \
                mock.patch.object(Path, "exists", return_value=False), \
                mock.patch.object(module.dispatch.access, "KeyObservationSession", factory):
            report = module.run()
        self.assertEqual(session.node.call_count, 4)
        self.assertEqual(len(report["failures"]), 4)
        self.assertEqual(report["originals"], [])
        self.assertFalse(report["training_acceptance"])


if __name__ == "__main__":
    unittest.main()
