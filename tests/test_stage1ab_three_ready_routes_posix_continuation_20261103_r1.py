"""FIRST3 named-continuation contracts; memory mocks, no remote/CLI or old suites."""
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
SPEC = importlib.util.spec_from_file_location("named_posix_continuation", ROOT / "scripts/revision/continue_stage1ab_three_ready_routes_posix_once_20261103_r1.py")
CONTROL = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(CONTROL)


class FirstNamedContinuationContracts(unittest.TestCase):
    def test_first_two_canonical_placements_and_one_original_source_reuse(self):
        session = MagicMock(); session.__enter__.return_value = session; session.selected_gateway = "GPU2"
        stdin, stdout, stderr = MagicMock(), MagicMock(), MagicMock()
        stdout.read.return_value = stderr.read.return_value = b""; stdout.channel.recv_exit_status.return_value = 0
        session.hpc.exec_command.return_value = (stdin, stdout, stderr)
        saved = []
        def save(label, value): saved.append((label, value))
        def review(family):
            worker = CONTROL.prior.module(family); return worker, worker.binding_definition()
        def installed(label, reply, gateway):
            family = label.split(".")[0]; _, inventory = CONTROL.prior.members(family)
            return dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=inventory, first_copy_bytes_compared=True)
        _, seq_members = CONTROL.prior.members("seq20")
        old_seq20 = dict(returncode=0, stderr="", stdout=json.dumps(dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=seq_members, first_copy_bytes_compared=True)))
        with patch.object(CONTROL, "require_authority"), patch.object(CONTROL, "require_original_precli_failure", return_value={}), \
                patch.object(CONTROL, "require_reviews", side_effect=review), patch.object(CONTROL, "save", side_effect=save), \
                patch.object(CONTROL, "read", return_value=old_seq20), \
                patch.object(CONTROL.access, "KeyObservationSession", return_value=session) as sessions, \
                patch.object(CONTROL.access.transport, "python_command", return_value="wire") as command, \
                patch.object(CONTROL, "retain", side_effect=installed), \
                patch.object(CONTROL.prior, "prepare", side_effect=AssertionError("retired prepare called")):
            for family in ("controls", "guidance", "seq20"):
                report = CONTROL.prepare(family)
                self.assertEqual(report["family"], family)
                self.assertTrue(report["canonical_snapshot"].startswith("/home/"))
                self.assertNotIn("\\", report["canonical_snapshot"])
                self.assertTrue(report["actual_node_visibility_pending"])
            self.assertEqual(sessions.call_count, 2)
            self.assertEqual(command.call_count, 2)
            for call, family in zip(command.call_args_list, ("controls", "guidance")):
                worker = CONTROL.prior.module(family)
                self.assertEqual(call.args[1], worker.SNAPSHOT.as_posix())
                self.assertEqual(call.args[3], worker.OUTPUT.as_posix())
            self.assertEqual(report["source_action"], "REUSE_ORIGINAL_SEQ20_INSTALLATION_NO_REINSTALL")
            self.assertEqual([label for label, _ in saved if label.endswith("installation_intent")], ["controls.installation_intent", "guidance.installation_intent"])
        self.assertNotEqual(CONTROL.BASE, CONTROL.prior.BASE)

    def test_first_named_node_failure_retained_no_old_submit_or_new_cli(self):
        worker = CONTROL.prior.module("guidance"); _, inventory = CONTROL.prior.members("guidance")
        prepared = dict(state="NAMED_SUCCESSOR_SOURCE_READY_FOR_NEW_NODE_ADMISSION", family="guidance", members=inventory,
            canonical_snapshot=worker.SNAPSHOT.as_posix(), canonical_output=worker.OUTPUT.as_posix(), source_action="FIRST_CORRECT_ABSOLUTE_POSIX_PLACEMENT")
        session = MagicMock(); session.__enter__.return_value = session; session.selected_gateway = "GPU2"
        session.node.return_value = SimpleNamespace(returncode=1, stdout="", stderr="one actual failure")
        with patch.object(CONTROL, "require_authority"), patch.object(CONTROL, "require_original_precli_failure", return_value={}), \
                patch.object(CONTROL, "require_reviews", return_value=(worker, worker.binding_definition())), \
                patch.object(CONTROL, "require_unattempted"), patch.object(CONTROL, "read", return_value=prepared), \
                patch.object(CONTROL, "save") as save, patch.object(CONTROL.access, "KeyObservationSession", return_value=session), \
                patch.object(CONTROL.access.transport, "python_command", return_value="wire") as command, \
                patch.object(CONTROL.subprocess, "run") as cli, \
                patch.object(CONTROL.prior, "submit", side_effect=AssertionError("retired submit called")):
            with self.assertRaisesRegex(RuntimeError, "no later remote/CLI/replay"):
                CONTROL.submit("guidance", "guidance", "node002")
            self.assertEqual(command.call_args.args[2], worker.SNAPSHOT.as_posix())
            self.assertEqual(command.call_args.args[3], worker.OUTPUT.as_posix())
            self.assertEqual(command.call_args.args[4], worker.PYTHON.as_posix())
            self.assertEqual(save.call_args_list[0].args[0], "guidance.guidance.submission_intent")
            self.assertEqual(save.call_args_list[-1].args, ("guidance.guidance.visibility", dict(selected_gateway="GPU2", returncode=1, stdout="", stderr="one actual failure")))
            cli.assert_not_called()

    def test_first_original_failed_precli_binding_and_per_target_uniqueness(self):
        worker = CONTROL.prior.module("guidance"); item = CONTROL.prior.descriptor("guidance", "guidance", "node002")
        intent = dict(item, state="CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION",
            cwd=worker.ROOT.as_posix().replace("/", "\\"), output=worker.OUTPUT.as_posix().replace("/", "\\"),
            command=worker.PYTHON.as_posix().replace("/", "\\") + " original bad-path call")
        values = {
            CONTROL.old_path("guidance.guidance.submission_intent").relative_to(CONTROL.LOCAL): intent,
            CONTROL.old_path("guidance.guidance.visibility").relative_to(CONTROL.LOCAL): dict(returncode=1, stdout="", stderr="PermissionError: [Errno 13] Permission denied: " + worker.NAME + "/SOURCE_READY.json"),
            CONTROL.old_path("guidance.guidance.submit.disposition").relative_to(CONTROL.LOCAL): dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY")}
        with patch.object(CONTROL.Path, "exists", return_value=False), patch.object(CONTROL, "read", side_effect=lambda path: values[path]):
            evidence = CONTROL.require_original_precli_failure()
            self.assertTrue(evidence["all_original_cli_results_and_receipts_absent"])
            self.assertFalse(evidence["original_consumed_scope_replayed"])
        with patch.object(CONTROL.Path, "exists", return_value=True):
            with self.assertRaisesRegex(RuntimeError, "original successor CLI result/receipt exists"):
                CONTROL.require_original_precli_failure()
        with patch.object(CONTROL.Path, "exists", return_value=False), \
                patch.object(CONTROL.records, "queue_tasks", return_value=[dict(signature=item["signature"])]) as queue:
            with self.assertRaisesRegex(RuntimeError, "already exists"):
                CONTROL.require_unattempted(item)
            queue.assert_called_once()
        with patch.object(CONTROL.Path, "exists", return_value=False), \
                patch.object(CONTROL.records, "queue_tasks", return_value=[dict(signature="different-original-successor")]):
            CONTROL.require_unattempted(item)
        with patch.object(CONTROL.Path, "exists", return_value=True):
            with self.assertRaisesRegex(RuntimeError, "continuation already consumed"):
                CONTROL.require_unattempted(item)


if __name__ == "__main__":
    unittest.main()
