"""FIRST2 new fixed initial-scope binding/Result contracts; memory mocks only."""
import ast
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import observe_stage1_v10k_seq20_upper2_t26965_first_runtime_once_20261102_r1 as reader


def actual_records():
    c = reader.dispatch.context()
    receipt = reader.dispatch.load(c, "receipt")
    manifest = reader.dispatch.load(c, "manifest")
    reviewed = json.loads((reader.LOCAL / reader.SUBMISSION_REVIEW).read_text(encoding="utf-8"))
    row = dict(id=reader.TASK, signature=c["signature"], cmd=receipt["command"], cwd=reader.dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[reader.NODE], max_auto_retry=0, status="running", node=reader.NODE,
        exit_status_path=reader.EXIT_PATH, exit_status_token=reader.EXIT_TOKEN, log_path=reader.LOG_PATH)
    return receipt, manifest, reviewed, row


def capture():
    return dict(state="NEW_TARGET_SAVED_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE", task_id=reader.TASK,
        node=reader.NODE, run_id=reader.RUN, sequence=20, child_index=2, prefix=reader.dispatch.worker.TARGET["prefix"],
        interval=[1.0109375, 1.0125], uid=1004, gid=1008, phase="first_runtime", capture_complete=True,
        source_audit=False, arrays_read=False, new_hashes=False, saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False, scientific_execution=False, scientific_acceptance=False,
        worker_exit=None, original_scheduler_exit=None, receipt={}, latest_heartbeat={})


class FirstFixedUpper2ObservationContracts(unittest.TestCase):
    def test_first1_actual_sole_receipt_new_upper_manifest_and_pure_scope(self):
        receipt, manifest, reviewed, row = actual_records()
        self.assertEqual(reader.candidate(receipt, row, reviewed), "STARTED_CANDIDATE")
        self.assertEqual(reader.candidate(receipt, dict(row, status="queued"), reviewed), "NOT_STARTED_NO_SESSION")
        for delta in (dict(id="t26107"), dict(node="node003"), dict(exit_status_token="wrong"), dict(cpu_cores=24)):
            with self.assertRaises(RuntimeError):
                reader.candidate(receipt, dict(row, **delta), reviewed)
        with self.assertRaises(RuntimeError):
            reader.candidate(receipt, row, dict(reviewed, independent="HOLD"))
        wanted = reader.expected_metadata(manifest)
        self.assertEqual((wanted["scheduler_task_id"], wanted["child_index"], wanted["interval"]),
            ("t26965", 2, [1.0109375, 1.0125]))
        self.assertEqual(wanted["preceding_comparison_task"], "t26956")
        self.assertEqual(wanted["scientific_binding"], reader.dispatch.worker.BINDING)
        self.assertEqual(wanted["virtual_address_limit_bytes"], 68719476736)
        self.assertEqual(reader.SOURCE, reader.pure.SOURCE)
        self.assertIn("bounded(run/name,65536)", reader.SOURCE)
        self.assertIn("stream.read(2048)", reader.SOURCE)
        self.assertIn("bounded(pathlib.Path(exit_path),4096)", reader.SOURCE)
        self.assertNotIn("/proc", reader.SOURCE)
        self.assertNotIn("np.load", reader.SOURCE)
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        ast.parse(Path(reader.__file__).read_bytes(), feature_version=(3, 10))
        with self.assertRaises(RuntimeError):
            reader.qualify(dict(capture(), child_index=1))
        terminal = reader.qualify(dict(capture(), original_scheduler_exit=dict(exit_code=0)))
        self.assertEqual(terminal["state"], "TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE")
        self.assertFalse(terminal["scientific_acceptance"])

    def test_first2_one_mocked_saved_runtime_result_before_parse_and_failure_stop(self):
        _, _, _, row = actual_records()
        replies = [SimpleNamespace(returncode=0, stdout=json.dumps(capture()), stderr="")]
        events, calls = [], []
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, node, command, timeout):
                calls.append((node, timeout))
                return replies[0]
        with patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.dispatch.records, "exact_queue_records", return_value={reader.TASK: dict(row, status="queued")}), \
                patch.object(reader.dispatch.access, "KeyObservationSession") as connect:
            report = reader.observe()
            self.assertEqual(report["remote_requests"], 0)
            self.assertFalse(events)
            connect.assert_not_called()
        summary = dict(state="PASS_SAVED_FIRST_RUNTIME_METADATA_ONLY", scientific_acceptance=False)
        with patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.dispatch.records, "exact_queue_records", return_value={reader.TASK: row}), \
                patch.object(reader.dispatch.access, "KeyObservationSession", return_value=Session()), \
                patch.object(reader.pure.saved, "saved_runtime_summary", return_value=summary) as pure_summary:
            report = reader.observe()
            self.assertEqual(calls, [("node002", 45)])
            self.assertEqual(events[1][0], "result")
            self.assertEqual(events[1][1]["stdout"], replies[0].stdout)
            pure_summary.assert_called_once()
            self.assertEqual(report["capture"]["saved_runtime_qualification"], summary)
            self.assertFalse(report["scientific_acceptance"])
        events.clear()
        calls.clear()
        replies[0] = SimpleNamespace(returncode=2, stdout="retained incomplete", stderr="fixed failure")
        with patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.dispatch.records, "exact_queue_records", return_value={reader.TASK: row}), \
                patch.object(reader.dispatch.access, "KeyObservationSession", return_value=Session()), patch.object(reader, "qualify") as qualify:
            with self.assertRaises(RuntimeError):
                reader.observe()
            self.assertEqual(calls, [("node002", 45)])
            self.assertEqual(events[-1][1]["stdout"], "retained incomplete")
            qualify.assert_not_called()
        with patch.dict(os.environ, {name: "temporary-test" for name in reader.dispatch.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader, "observe", side_effect=RuntimeError("synthetic hold")), patch.object(reader, "save"), redirect_stdout(io.StringIO()):
            self.assertEqual(reader.main(["--observe"]), 2)
            self.assertTrue(all(name not in os.environ for name in reader.dispatch.access.PASSWORD_ENVIRONMENTS))


if __name__ == "__main__":
    unittest.main()
