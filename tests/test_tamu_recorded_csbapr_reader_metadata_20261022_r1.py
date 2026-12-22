"""First contracts for only the new fixed candidate metadata request."""
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import observe_tamu_recorded_csbapr_reader_metadata_once_20261022_r1 as scope


class FixedCandidateMetadata(unittest.TestCase):
    def factory(self, gateway):
        class Context:
            def __enter__(self): return types.SimpleNamespace(selected_gateway=gateway)
            def __exit__(self, *_): pass
        return Context

    def test_fixed_candidate_does_not_probe_backup_gateway(self):
        with patch.object(scope, "save"), patch.object(scope.access, "gateway_call") as request:
            with self.assertRaisesRegex(RuntimeError, "no request"):
                scope.observe(self.factory("GPU1"))
        request.assert_not_called()

    def test_incomplete_identity_retained_before_stop(self):
        saved = []
        reply = types.SimpleNamespace(returncode=1, stdout="partial native import fact", stderr="candidate error")
        with patch.object(scope, "save", side_effect=lambda label, value: saved.append((label, value))), patch.object(scope.access, "gateway_call", return_value=reply) as request:
            with self.assertRaisesRegex(RuntimeError, "no later request"):
                scope.observe(self.factory("GPU2"))
        self.assertEqual(request.call_count, 1)
        self.assertEqual(saved[-1][0], "result")
        self.assertEqual(saved[-1][1]["stdout"], "partial native import fact")


if __name__ == "__main__":
    unittest.main()
