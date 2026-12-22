"""Only new linked control-flow contracts; no wheel/runtime/science repetition."""
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import continue_stage1_l5_tamu_pandas232_reader_once_20261021_r2 as scope


class LinkedInstallationContracts(unittest.TestCase):
    def session(self, login):
        session = types.SimpleNamespace(selected_gateway="GPU2", login=login,
            node=lambda *_args, **_kwargs: self.fail("native request after incomplete first installation"))
        class Context:
            def __enter__(self): return session
            def __exit__(self, *_): pass
        return Context

    def test_uncertain_first_relay_stops_before_install_and_no_download(self):
        observed = dict(gateway=dict(path="/fixed/existing/wheel", binding=dict(bytes=12349533)))
        factory = self.session(lambda *_args, **_kwargs: self.fail("install after uncertain relay"))
        with patch.object(scope, "reconciled_original", return_value=observed), patch.object(scope.original, "original_numerical_paths", return_value={}), patch.object(scope, "save"), patch.object(scope, "preflight"), patch.object(scope, "relay", side_effect=RuntimeError("uncertain first relay")), patch.object(scope.original, "gateway_call") as gateway:
            with self.assertRaisesRegex(RuntimeError, "uncertain first relay"):
                scope.continue_linked(factory)
        gateway.assert_not_called()

    def test_first_install_failure_retained_then_stops_before_native(self):
        observed = dict(gateway=dict(path="/fixed/existing/wheel", binding=dict(bytes=12349533)))
        reply = types.SimpleNamespace(returncode=1, stdout="partial original installation", stderr="pip failed")
        calls, saved = [], []
        factory = self.session(lambda *args, **kwargs: (calls.append((args, kwargs)) or reply))
        with patch.object(scope, "reconciled_original", return_value=observed), patch.object(scope.original, "original_numerical_paths", return_value={}), patch.object(scope, "save", side_effect=lambda name, value: saved.append((name, value))), patch.object(scope, "preflight"), patch.object(scope, "relay") as relay:
            with self.assertRaisesRegex(RuntimeError, "no later request"):
                scope.continue_linked(factory)
        self.assertEqual(len(calls), 1)
        self.assertEqual(relay.call_count, 1)
        self.assertEqual(saved[-1][0], "installation")
        self.assertEqual(saved[-1][1]["stdout"], "partial original installation")


class NewPreflightContracts(unittest.TestCase):
    def observed(self):
        return dict(gateway=dict(state="ORIGINAL_GPU2_WHEEL_RECONCILED_ONLY", download_record_present=False,
            path="/fixed/existing/wheel", binding=dict(filename=scope.original.WHEEL, bytes=12349533,
                url="https://files.pythonhosted.org/packages/example.whl")))

    def hpc(self):
        return dict(state="ORIGINAL_HPC_READER_CLAIM_RECONCILED_ONLY", tool=scope.original.TOOL,
            target=scope.original.TARGET, archive_present=False, tool_entries=["archives", "intent.json"], archive_entries=[],
            occupied={name: False for name in ("site", "actual_wheel_metadata.json", "install.stdout.log", "install.stderr.log", "installation.json", "READY.json")})

    def test_new_preflight_success_qualifies_exact_still_unattempted_target(self):
        import json
        calls, saved = [], []
        reply = types.SimpleNamespace(returncode=0, stdout=json.dumps(self.hpc()), stderr="")
        session = types.SimpleNamespace(selected_gateway="GPU2", login=lambda *args: (calls.append(args) or reply))
        with patch.object(scope, "save", side_effect=lambda name, value: saved.append((name, value))):
            value = scope.preflight(session, self.observed())
        self.assertEqual(value["tool_entries"], ["archives", "intent.json"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(saved[-1][0], "preflight")

    def test_new_occupied_preflight_stops_before_first_relay(self):
        import json
        value = self.hpc()
        value["occupied"]["site"] = True
        reply = types.SimpleNamespace(returncode=0, stdout=json.dumps(value), stderr="")
        session = types.SimpleNamespace(selected_gateway="GPU2", login=lambda *args: reply)
        class Context:
            def __enter__(self): return session
            def __exit__(self, *_): pass
        with patch.object(scope, "reconciled_original", return_value=self.observed()), patch.object(scope.original, "original_numerical_paths", return_value={}), patch.object(scope, "save"), patch.object(scope, "relay") as relay:
            with self.assertRaisesRegex(RuntimeError, "may have been attempted"):
                scope.continue_linked(Context)
        relay.assert_not_called()


if __name__ == "__main__":
    unittest.main()
