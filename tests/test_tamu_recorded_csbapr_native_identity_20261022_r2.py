"""First RAM cases for the narrowed native-only software scope."""
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import observe_tamu_recorded_csbapr_native_identity_once_20261022_r2 as scope


class NewNativeIdentity(unittest.TestCase):
    def factory(self):
        class Context:
            def __enter__(self): return types.SimpleNamespace(selected_gateway="GPU2")
            def __exit__(self, *_): pass
        return Context

    def test_native_only_success_retained_without_package_file_reads(self):
        report = dict(state="RECORDED_CSBAPR_NATIVE_IDENTITY_ONLY", candidate=scope.CANDIDATE,
            gateway_user="erzhu419", native_imports_complete=True, package_manifest_read=False,
            full_cache_read=False, scientific_execution=False, environment_modified=False)
        reply = types.SimpleNamespace(returncode=0, stdout=json.dumps(report), stderr="")
        saved = []
        with patch.object(scope, "save", side_effect=lambda label, value: saved.append((label, value))), patch.object(scope.access, "gateway_call", return_value=reply) as request:
            self.assertEqual(scope.observe(self.factory()), report)
        self.assertEqual(request.call_count, 1)
        self.assertEqual([label for label, _ in saved], ["intent", "result", "report"])
        self.assertNotIn("conda-meta", scope.SOURCE)
        self.assertNotIn("importlib.metadata", scope.SOURCE)
        self.assertNotIn("Requires-Dist", scope.SOURCE)

    def test_native_import_failure_retained_and_not_promoted_to_report(self):
        reply = types.SimpleNamespace(returncode=2, stdout='{"native_imports_complete":false}', stderr="")
        saved = []
        with patch.object(scope, "save", side_effect=lambda label, value: saved.append((label, value))), patch.object(scope.access, "gateway_call", return_value=reply) as request:
            with self.assertRaisesRegex(RuntimeError, "no later request"):
                scope.observe(self.factory())
        self.assertEqual(request.call_count, 1)
        self.assertEqual([label for label, _ in saved], ["intent", "result"])
        self.assertEqual(saved[-1][1]["returncode"], 2)


if __name__ == "__main__":
    unittest.main()
