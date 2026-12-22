import importlib.util
from pathlib import Path
import time
import unittest
from types import SimpleNamespace
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/continue_submit_stage1_v10k_seq19_measured_nodes_once_20261021_r6.py"
spec = importlib.util.spec_from_file_location("seq19_new_measured_entry", SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class NewMeasuredNodeEntry(unittest.TestCase):
    def test_original_installed_identity_and_fresh_resources_bound(self):
        run = "seq19_10000000_10062500_r2_scheduleurm_20261020T155917Z"
        prepared = dict(state="SEQ19_PREPARED_NOT_SUBMITTED", signature=m.original.SIGNATURE,
            prefix=m.original.PREFIX, interval=[1., 1.00625], run_id=run,
            command=m.original.phase_command(run), allowed_nodes=["node004", "node006"],
            account_reconciled=True, source_installation_replayed=False, prepared_at_epoch=time.time())
        argv = m.submission_argv(prepared)
        self.assertEqual(argv[argv.index("--cpu") + 1], "12")
        self.assertEqual(argv[argv.index("--ram-mb") + 1], "65536")
        self.assertEqual(argv[argv.index("--max-auto-retry") + 1], "0")
        for delta in (dict(allowed_nodes=["node001"]), dict(prepared_at_epoch=0), dict(source_installation_replayed=True)):
            with self.assertRaises(RuntimeError):
                m.submission_argv(dict(prepared, **delta))

    def test_new_failed_request_retained_before_parsing(self):
        reply = SimpleNamespace(returncode=1, stdout="partial original bytes", stderr="actual error")
        session = SimpleNamespace(selected_gateway="GPU2", node=mock.Mock(return_value=reply))
        with mock.patch.object(m, "save") as saved:
            with self.assertRaises(RuntimeError):
                m.request(session, "new_admission", "print(1)", node="node004")
        saved.assert_called_once_with("new_admission", dict(selected_gateway="GPU2", returncode=1,
            stdout="partial original bytes", stderr="actual error"))
        session.node.assert_called_once()


if __name__ == "__main__":
    unittest.main()
