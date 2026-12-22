"""FIRST fixed-software terminal gate and bounded-original source contracts."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/readback_tamu_reader_software_t21103_once_20261026_r1.py"
spec = importlib.util.spec_from_file_location("tamu_first_software_readback_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


def fixture():
    prepared = entry.linked.load("prepared"); receipt = entry.linked.load("submission_receipt")
    task = dict(id="t21103", signature=receipt["signature"], cmd=receipt["command"], cwd=entry.old.TOOL,
        cpu_cores=1, ram_mb=4096, allowed_nodes=["node002"], max_auto_retry=0, status="queued", node=None,
        exit_code=None, exit_status_path=None, exit_status_token=None, log_path=None)
    return prepared, receipt, task


class FirstSoftwareOriginalContracts(unittest.TestCase):
    def test_own_nonterminal_identity_stops_before_session(self):
        prepared, receipt, task = fixture()
        self.assertIsNone(entry.bind_task(prepared, receipt, task))
        with patch.object(entry.old.records, "exact_queue_records", return_value={entry.TASK: task}), \
                patch.object(entry.access.shared, "KeyObservationSession", side_effect=AssertionError("queued must not open Session")):
            self.assertEqual(entry.execute()["remote_requests"], 0)
        changed = dict(task, ram_mb=8192)
        with self.assertRaisesRegex(RuntimeError, "identity/resources differ"):
            entry.bind_task(prepared, receipt, changed)

    def test_success_reads_only_two_bounded_receipts_failure_only_original_log(self):
        _, _, task = fixture()
        task.update(status="done", node="node002", exit_code=0, exit_status_path="/original/exit", exit_status_token="new-task-token", log_path="/original/log")
        expected = entry.expected_receipts(task)
        install = json.dumps(expected["installation_receipt.json"]).encode()
        native = json.dumps(expected["native_import_receipt.json"]).encode()
        bodies = {"/original/exit": b"0\t100\tnew-task-token\n", "/original/log": b"q" * 6000,
            entry.old.TOOL + "/installation_receipt.json": install, entry.old.TOOL + "/native_import_receipt.json": native}
        opened = []
        class MemoryPath:
            def __init__(self, path): self.path = str(path)
            def __truediv__(self, name): return MemoryPath(self.path + "/" + name)
            def __str__(self): return self.path
            def open(self, mode): opened.append(self.path); return io.BytesIO(bodies[self.path])
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008),
            socket=SimpleNamespace(gethostname=lambda: "node002"))
        def capture(code):
            output = io.StringIO()
            argv = ["capture", "node002", entry.TASK, "/original/exit", "new-task-token", "/original/log", entry.old.TOOL, str(code), json.dumps(expected)]
            with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
                exec(compile(entry.SOURCE, "new_tamu_software_original", "exec"), {})
            return json.loads(output.getvalue())
        observed = capture(0)
        self.assertEqual(entry.decode_files(observed, task, expected), [("installation_receipt.json", install), ("native_import_receipt.json", native)])
        self.assertEqual(opened, ["/original/exit", entry.old.TOOL + "/installation_receipt.json", entry.old.TOOL + "/native_import_receipt.json"])
        opened.clear(); bodies["/original/exit"] = b"1\t100\tnew-task-token\n"
        failed = capture(1)
        self.assertEqual(failed["state"], "TAMU_SOFTWARE_ORIGINAL_FAILURE_LOG_ONLY")
        self.assertEqual(len(failed["log_tail"]), 4096)
        self.assertEqual(opened, ["/original/exit", "/original/log"])
        self.assertFalse(failed["software_receipts_read"])


if __name__ == "__main__":
    unittest.main()
