"""FIRST RAM-only contracts for the new one-result software collector."""
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_tamu_existing_reader_native_once_20261028_r1 as readback


class FirstNewSoftwareResultContracts(unittest.TestCase):
    def task_records(self):
        item = readback.control.description(); task_id = "t90000"
        prepared = dict(state="NEW_EXISTING_READER_SOFTWARE_CHECK_PREPARED_NOT_SUBMITTED", task=item)
        receipt = dict(item, state="NEW_EXISTING_READER_SOFTWARE_CHECK_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False)
        task = dict(id=task_id, signature=readback.control.SIGNATURE, cmd=item["command"], cwd=readback.control.SNAPSHOT,
            cpu_cores=1, ram_mb=4096, allowed_nodes=["node002"], max_auto_retry=0, status="queued")
        return prepared, receipt, task

    def test_queued_new_task_opens_no_session_and_consumes_no_result(self):
        prepared, receipt, task = self.task_records()
        with patch.object(readback.control, "definition", return_value={}), \
                patch.object(readback.control, "load", side_effect=lambda label: prepared if label == "prepared" else receipt), \
                patch.object(readback.control.records, "exact_queue_records", return_value={task["id"]: task}), \
                patch.object(readback.control.access.shared, "KeyObservationSession", side_effect=AssertionError("no Session for queued task")), \
                patch.object(readback, "save", side_effect=AssertionError("no consumed result for queued task")):
            self.assertEqual(readback.execute()["state"], "NEW_READER_CHECK_NOT_CACHED_TERMINAL_NO_SESSION")

    def test_one_complete_result_matches_packages_runtime_and_keeps_science_false(self):
        _prepared, _receipt, task = self.task_records()
        task.update(node="node002", exit_status_token="test-token", exit_code=0, status="done")
        config = readback.control.definition(); wanted = readback.expected_complete(task, config)
        prefix = readback.control.worker.PREFIX.as_posix()
        value = dict(wanted, native=dict(versions=readback.control.worker.VERSIONS, native_imports_performed=True,
            scientific_cache_read=False, scientific_execution=False, executable=prefix + "/bin/python3.11",
            module_paths={name: prefix + "/lib/python3.11/site-packages/" + name + "/__init__.py" for name in ("numpy", "pandas", "scipy")}))
        def encoded(item):
            raw = json.dumps(item).encode()
            return dict(state="NEW_READER_CHECK_SMALL_COMPLETE_CAPTURED_ONLY", task_id=task["id"], node="node002",
                original_exit_code=0, original_exit_token_matches=True, remote_path=readback.control.OUTPUT + "/complete.json",
                bytes=len(raw), data_base64=base64.b64encode(raw).decode())
        raw, result = readback.decode_complete(encoded(value), task, wanted)
        self.assertEqual(len(result["installed_packages"]), 39)
        self.assertFalse(result["scientific_execution"])
        self.assertLess(len(raw), 16384)
        with self.assertRaisesRegex(RuntimeError, "embedded identity/scope"):
            readback.decode_complete(encoded(dict(value, scientific_execution=True)), task, wanted)
        self.assertNotIn("conda-meta", readback.SOURCE)
        self.assertNotIn("installation_receipt.json", readback.SOURCE)


if __name__ == "__main__": unittest.main()
