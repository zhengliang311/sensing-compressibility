"""First small mock cases for the exact five-task original-summary readback."""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import readback_stage1b_full_training_complete_ranking_once_20261020 as reader


def fixtures():
    config = json.loads(reader.dispatch.CONFIG.read_text(encoding="utf-8"))
    nodes = list(reader.dispatch.NODES)
    tasks = [reader.dispatch.task(case, nodes) for case in reader.dispatch.CASES]
    receipts = [dict(item, state="RANKING_TASK_SUBMITTED_NOT_ACCEPTED", task_id=reader.TASKS[item["case"]],
                     scientific_acceptance=False) for item in tasks]
    queue = {receipt["task_id"]: dict(id=receipt["task_id"], signature=item["signature"],
        cwd=reader.dispatch.ROOT, cmd=item["command"], status="done", node=nodes[0],
        exit_status_path="/original/" + receipt["task_id"] + ".exit", exit_status_token="token_" + receipt["task_id"],
        log_path="/original/" + receipt["task_id"] + ".log") for receipt, item in zip(receipts, tasks)}
    prepared = dict(state="FIVE_RANKING_TASKS_PREPARED_NOT_SUBMITTED", tasks=tasks, source_bindings=config)
    return config, receipts, prepared, queue


def execute_source(*, output, exit_path, log_path, expected, code=0):
    token = "new_mock_token"
    exit_path.write_text(str(code) + "\t2026-10-20T00:00:00Z\t" + token + "\n", encoding="utf-8")
    args = ["remote_scope", "node001", "t11466", str(exit_path), token, str(log_path), str(output),
            "pems_l0", json.dumps(expected)]
    capture = io.StringIO()
    with patch.object(sys, "argv", args), patch.object(socket, "gethostname", return_value="node001"), \
            patch.object(os, "getuid", return_value=1004, create=True), patch.object(os, "getgid", return_value=1008, create=True), \
            contextlib.redirect_stdout(capture):
        exec(compile(reader.SOURCE, "new_ranking_readback_scope", "exec"), {})
    return json.loads(capture.getvalue())


class NewRankingReadbackTests(unittest.TestCase):
    def test_actual_receipts_prepared_commands_and_all_terminal_before_session(self):
        config, receipts, prepared, queue = fixtures()
        def local_read(path, **kwargs):
            return json.dumps(receipts if str(path).endswith(".receipts.json") else prepared)
        with patch.object(Path, "read_text", local_read), \
                patch.object(reader.dispatch.shared.records, "exact_queue_records", return_value=queue):
            selected, captured = reader.candidates()
            self.assertEqual([task["id"] for _, task in selected], list(reader.TASKS.values()))
            self.assertEqual(captured, config)
            queue["t11470"]["status"] = "running"
            self.assertIsNone(reader.candidates())
            queue["t11470"]["cmd"] += " wrong_command"
            with self.assertRaisesRegex(RuntimeError, "queue task/command"):
                reader.candidates()
        with patch.object(reader, "candidates", return_value=None), patch.object(reader, "DESTINATION", Path("unused_mock_destination")), \
                patch.object(reader.dispatch.shared, "KeyObservationSession", side_effect=AssertionError("Session before all terminal")), \
                patch.object(reader, "save", side_effect=AssertionError("consumed before all terminal")):
            self.assertEqual(reader.run()["state"], "FIVE_RANKING_TASKS_NOT_ALL_TERMINAL_NO_SESSION")

    def test_remote_scope_success_keeps_only_the_bounded_small_original(self):
        config, _, _, queue = fixtures()
        expected = reader.expected_complete("pems_l0", queue["t11466"], config)
        value = dict(expected["top"], summary=expected["summary"], artifacts=expected["artifacts"])
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            output = base / "output"
            output.mkdir()
            body = json.dumps(value).encode()
            (output / "complete.json").write_bytes(body)
            report = execute_source(output=output, exit_path=base / "exit", log_path=base / "missing_log", expected=expected)
        self.assertEqual(base64.b64decode(report["data_base64"]), body)
        self.assertEqual(report["bytes"], len(body))
        self.assertFalse(report["arrays_read"])

    def test_remote_scope_rejects_wrong_summary_type_and_oversize(self):
        config, _, _, queue = fixtures()
        expected = reader.expected_complete("pems_l0", queue["t11466"], config)
        value = dict(expected["top"], summary=dict(expected["summary"], N=True), artifacts=expected["artifacts"])
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            output = base / "output"
            output.mkdir()
            path = output / "complete.json"
            path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "N/K/type/method"):
                execute_source(output=output, exit_path=base / "exit", log_path=base / "log", expected=expected)
            path.write_bytes(b" " * (reader.MAX_FILE_BYTES + 1))
            with self.assertRaisesRegex(RuntimeError, "oversized"):
                execute_source(output=output, exit_path=base / "exit", log_path=base / "log", expected=expected)

    def test_failed_original_exit_reads_only_four_kib_log_not_missing_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            tail = b"F" * 4096
            (base / "log").write_bytes(b"discard" * 1000 + tail)
            report = execute_source(output=base / "missing_output", exit_path=base / "exit", log_path=base / "log", expected={}, code=124)
        self.assertEqual(report["original_exit_code"], 124)
        self.assertEqual(report["log_tail"], tail.decode())
        self.assertNotIn("data_base64", report)

    def test_raw_result_is_saved_before_failure_parse_and_no_second_request(self):
        config, receipts, _, queue = fixtures()
        selected = [(receipt, queue[receipt["task_id"]]) for receipt in receipts]
        captured = []
        class Session:
            selected_gateway = "GPU2"
            calls = 0
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, *args, **kwargs):
                self.calls += 1
                return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(dict(task_id="t11466", node="node001",
                    case="pems_l0", uid=1004, gid=1008, arrays_read=False, original_exit_identity_matches=True,
                    original_exit_code=1, state="FAILED_RANKING_ORIGINAL_EXIT_ONLY", log_tail="failed")))
        session = Session()
        with patch.object(reader, "candidates", return_value=(selected, config)), \
                patch.object(reader, "DESTINATION", Path("unused_mock_destination")), \
                patch.object(reader, "save", side_effect=lambda label, value: captured.append((label, value))), \
                patch.object(reader.dispatch.shared, "KeyObservationSession", return_value=session):
            with self.assertRaisesRegex(RuntimeError, "nonzero"):
                reader.run()
        self.assertEqual(session.calls, 1)
        self.assertEqual([label for label, _ in captured], ["intent", "pems_l0_result", "pems_l0_failure"])
        self.assertIn("stdout", captured[1][1])

    def test_main_returns_failure_code_and_clears_all_four_temporary_variables(self):
        names = reader.dispatch.shared.PASSWORD_ENVIRONMENTS
        captured = []
        with patch.dict(os.environ, {name: "synthetic_unit_value" for name in names}), \
                patch.object(reader, "run", side_effect=RuntimeError("one mock failure")), \
                patch.object(reader, "save", side_effect=lambda label, value: captured.append(label)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(reader.main(["--execute"]), 2)
            self.assertTrue(all(name not in os.environ for name in names))
        self.assertEqual(captured, ["failure_disposition"])


if __name__ == "__main__":
    unittest.main()
