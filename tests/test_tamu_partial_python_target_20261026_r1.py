"""FIRST new active-target and failed-capture contracts; no real filesystem/session."""
import importlib.util
from pathlib import Path
import stat
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/observe_tamu_partial_python_target_once_20261026_r1.py"
spec = importlib.util.spec_from_file_location("tamu_active_python_stat_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


class FirstActiveTargetContracts(unittest.TestCase):
    def test_only_exact_active_target_is_statted_and_actual_size_is_retained(self):
        calls = []
        def stat_path(path):
            calls.append(path)
            return SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_size=4194304)
        actual = entry.target_metadata(stat_path)
        self.assertEqual(calls, [entry.TARGET])
        self.assertEqual(actual, dict(path=entry.TARGET, exists=True, kind="regular_file", bytes=4194304))
        self.assertNotEqual(actual["bytes"], entry.EXPECTED_BYTES)
        source = entry.source()
        self.assertEqual(source.count("target_metadata(os.stat)"), 1)
        for forbidden in ("listdir(", "glob(", "read_bytes(", "open(", "mkdir(", "subprocess", "open_sftp"):
            self.assertNotIn(forbidden, source)

    def test_failed_single_request_is_saved_before_parsing_and_stops(self):
        calls, retained = [], []
        def login(command, **kwargs):
            calls.append((command, kwargs))
            return SimpleNamespace(returncode=1, stdout="not-json", stderr="bounded failure")
        session = SimpleNamespace(selected_gateway="GPU2", login=login)
        with patch.object(entry, "save", side_effect=lambda label, value: retained.append((label, value))):
            with self.assertRaisesRegex(RuntimeError, "no later request or replay"):
                entry.capture(session)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], dict(timeout=45))
        self.assertEqual(retained, [("result", dict(selected_gateway="GPU2", returncode=1,
            stdout="not-json", stderr="bounded failure"))])


if __name__ == "__main__":
    unittest.main()
