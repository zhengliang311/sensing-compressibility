"""New reconciliation branching and retained-result contracts, entirely in RAM."""
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import reconcile_stage1_l5_tamu_pandas232_reader_once_20261021_r1 as scope


class LinkedReconciliationContracts(unittest.TestCase):
    def test_failed_gateway_retained_before_hpc_and_no_replay(self):
        retained = []
        session = types.SimpleNamespace(selected_gateway="GPU2", login=lambda *_: self.fail("HPC request after gateway failure"))
        class Context:
            def __enter__(self): return session
            def __exit__(self, *_): pass
        reply = types.SimpleNamespace(returncode=1, stdout="partial original wheel evidence", stderr="read failed")
        with patch.object(scope, "save", side_effect=lambda name, value: retained.append((name, value))), patch.object(scope.original, "gateway_call", return_value=reply) as request:
            with self.assertRaisesRegex(RuntimeError, "no later request"):
                scope.reconcile(Context)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(retained[-1][0], "gateway")
        self.assertEqual(retained[-1][1]["stdout"], reply.stdout)

    def test_different_gateway_stops_before_any_remote_request(self):
        session = types.SimpleNamespace(selected_gateway="311linux")
        class Context:
            def __enter__(self): return session
            def __exit__(self, *_): pass
        with patch.object(scope, "save"), patch.object(scope.original, "gateway_call") as request:
            with self.assertRaisesRegex(RuntimeError, "no remote request"):
                scope.reconcile(Context)
        request.assert_not_called()

    def test_actual_absence_is_required_and_not_installation_acceptance(self):
        gateway = dict(state="ORIGINAL_GPU2_WHEEL_RECONCILED_ONLY", download_record_present=False,
            binding=dict(filename=scope.original.WHEEL, bytes=123, url="https://files.pythonhosted.org/packages/example.whl"))
        hpc = dict(state="ORIGINAL_HPC_READER_CLAIM_RECONCILED_ONLY", tool=scope.original.TOOL,
            target=scope.original.TARGET, archive_present=False, tool_entries=["archives", "intent.json"], archive_entries=[],
            occupied={name: False for name in ("site", "actual_wheel_metadata.json", "install.stdout.log", "install.stderr.log", "installation.json", "READY.json")})
        value = scope.qualify(gateway, hpc)
        self.assertTrue(value["linked_installation_review_required"])
        self.assertFalse(value["installation"])
        hpc["occupied"]["site"] = True
        with self.assertRaisesRegex(RuntimeError, "may have been attempted"):
            scope.qualify(gateway, hpc)
        hpc["occupied"]["site"] = False
        gateway["download_record_present"] = True
        with self.assertRaisesRegex(RuntimeError, "download state differs"):
            scope.qualify_gateway(gateway)


if __name__ == "__main__":
    unittest.main()
