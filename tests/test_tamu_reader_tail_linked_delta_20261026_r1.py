"""FIRST linked-tail control-flow tests; memory only, no Session or archives."""
import importlib.util
from pathlib import Path
import shlex
import stat
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/continue_tamu_py311_reader_tail_and_install_once_20261026_r1.py"
spec = importlib.util.spec_from_file_location("tamu_reader_linked_tail_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


class MemoryFile:
    def __init__(self, store, path, fail=False): self.store, self.path, self.pos, self.fail = store, path, 0, fail
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def seek(self, value): self.pos = value
    def read(self, count):
        self.store.events.append(("read", self.path, self.pos, count))
        value = bytes(self.store.files[self.path][self.pos:self.pos + count]); self.pos += len(value); return value
    def write(self, value):
        self.store.events.append(("write", self.path, self.pos, len(value)))
        if self.fail: raise RuntimeError("synthetic selected write failed")
        self.store.files[self.path][self.pos:self.pos + len(value)] = value; self.pos += len(value)
    def flush(self): pass


class MemorySFTP:
    def __init__(self, files, fail=None): self.files, self.fail, self.events = {k: bytearray(v) for k, v in files.items()}, fail, []
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def get_channel(self): return SimpleNamespace(settimeout=lambda seconds: None)
    def stat(self, path):
        self.events.append(("stat", path))
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=len(self.files[path]))
    def open(self, path, mode):
        self.events.append(("open", path, mode))
        if mode == "wx":
            if path in self.files: raise FileExistsError(path)
            self.files[path] = bytearray()
        return MemoryFile(self, path, self.fail == path)


def fixture(fail=False):
    origin = MemorySFTP({"source-python": b"0123456789abc", "source-next": b"XYZ"})
    target = MemorySFTP({"target-python": b"01234"}, fail="target-python" if fail else None)
    session = SimpleNamespace(gateway=SimpleNamespace(open_sftp=lambda: origin), hpc=SimpleNamespace(open_sftp=lambda: target))
    rows = [dict(name="python", server_path="source-python", archive="target-python", bytes=13),
        dict(name="next", server_path="source-next", archive="target-next", bytes=3)]
    return session, origin, target, rows


class FirstLinkedTailContracts(unittest.TestCase):
    def test_active_uses_observed_offset_without_prefix_read_or_overwrite_then_new_exclusive(self):
        session, origin, target, rows = fixture(); retained = []
        with patch.object(entry, "RESUME_BYTES", 5), patch.object(entry, "save", side_effect=lambda label, value: retained.append((label, value))):
            report = entry.relay(session, rows)
        self.assertEqual(target.files["target-python"], b"0123456789abc")
        self.assertEqual(target.files["target-next"], b"XYZ")
        self.assertIn(("open", "target-python", "r+b"), target.events)
        self.assertIn(("write", "target-python", 5, 8), target.events)
        self.assertIn(("open", "target-next", "wx"), target.events)
        self.assertEqual([event for event in origin.events if event[0] == "read"],
            [("read", "source-python", 5, 8), ("read", "source-next", 0, 3)])
        self.assertFalse(any(event[0] == "read" for event in target.events))
        self.assertEqual(report["newly_written_bytes"], 11)
        self.assertEqual(len(retained), 1)

    def test_selected_write_failure_retains_partial_and_never_requests_next_archive(self):
        session, origin, target, rows = fixture(fail=True); retained = []
        with patch.object(entry, "RESUME_BYTES", 5), patch.object(entry, "save", side_effect=lambda label, value: retained.append((label, value))):
            with self.assertRaisesRegex(RuntimeError, "synthetic selected write failed"):
                entry.relay(session, rows)
        self.assertEqual(target.files["target-python"], b"01234")
        self.assertFalse(any("source-next" in event or "target-next" in event for event in origin.events + target.events))
        self.assertEqual(retained[0][0], "relay_result")
        self.assertEqual(retained[0][1]["active"]["offset"], 5)
        self.assertEqual(retained[0][1]["active_newly_written_bytes"], 0)
        self.assertIs(retained[0][1]["later_request_or_cleanup"], False)

    def test_one_original_worker_signature_resources_then_native_import_in_same_software_task(self):
        original = entry.old.description("node003"); linked = entry.description("node003")
        self.assertEqual(linked["signature"], original["signature"])
        self.assertEqual((linked["cpu"], linked["ram_mib"], linked["allowed_nodes"], linked["result_sync"]), (1, 4096, ["node003"], False))
        command = shlex.split(linked["command"])
        self.assertEqual(command[:4], ["timeout", "1800s", "sh", "-c"])
        self.assertTrue(command[4].startswith(original["command"] + " && "))
        self.assertEqual(command[4].count(entry.old.SOURCE), 1)
        self.assertIn(entry.worker.PREFIX.as_posix() + "/bin/python", command[4])
        self.assertEqual(linked["argv"][linked["argv"].index("--max-auto-retry") + 1], "0")
        self.assertIn("native_import_receipt.json", entry.NATIVE)
        self.assertNotIn("pickle", entry.NATIVE)


if __name__ == "__main__":
    unittest.main()
