"""FIRST exact-binary argv contract; no PATH/destination/old test is repeated."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/observe_tamu_recorded_micromamba_binary_once_20261025_r1.py"
spec = importlib.util.spec_from_file_location("recorded_micromamba_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


class FirstNewExactBinaryContract(unittest.TestCase):
    def test_only_recorded_binary_version_is_invoked(self):
        calls = []
        def run(argv, **kwargs):
            calls.append((argv, kwargs))
            return SimpleNamespace(returncode=0, stdout=b"2.9.0\n", stderr=b"")
        result = entry.version_probe(run)
        self.assertEqual(calls, [([entry.BINARY, "--version"], dict(capture_output=True, check=False, timeout=20))])
        self.assertEqual(result, dict(returncode=0, stdout="2.9.0\n", stderr=""))
        self.assertTrue(entry.BINARY.endswith("/scomp-selector-offline-20261001-r1/bin/micromamba"))


if __name__ == "__main__":
    unittest.main()
