"""FIRST two RAM contracts for only the newly confirmed t22203 observer."""
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import observe_stage1_seq20_first_runtime_once_20261029_r1 as entry


def fixture():
    c = entry.dispatch.context("seq20_right"); target = c["target"]
    manifest = {key: value for key, value in target.items() if key != "run_prefix"}
    manifest.update(target_key="seq20_right", run_id=entry.RUN, code_snapshot=c["snapshot"], expected_count=None,
        execution_protocol="scheduleurm_seq20_right_verifiedfirst_20261026_r1", startup_order=entry.dispatch.STARTUP_ORDER)
    receipt = dict(state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", target_key="seq20_right", task_id=entry.TASK,
        run_id=entry.RUN, prefix=target["prefix"], interval=target["interval"], signature=c["signature"], allowed_nodes=[entry.NODE],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False, expected_count=None,
        startup_order=entry.dispatch.STARTUP_ORDER, complete_account_source_scope="stage1_v10k_complete_account_source_20261026_r3",
        source_members=[dict(name=entry.dispatch.WORKER, bytes=26148), dict(name="configs/target.json", bytes=5667)],
        command=entry.dispatch.phase_command(c, entry.RUN), original_local_refusal_preserved=True,
        linked_from_original_installed_manifest=True)
    task = dict(id=entry.TASK, node=entry.NODE, signature=c["signature"], cmd=receipt["command"], cwd=entry.dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[entry.NODE], max_auto_retry=0, status="running",
        exit_status_path="RAM_EXIT", exit_status_token="RAM_TOKEN", log_path="RAM_LOG")
    return receipt, manifest, task


class FirstSeq20ObserverDelta(unittest.TestCase):
    def test_fixed_new_identity_and_queued_gate_do_not_consume_or_open_session(self):
        receipt, manifest, task = fixture()
        self.assertEqual((entry.TASK, entry.NODE, entry.RUN), ("t22203", "node002",
            "seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z"))
        self.assertEqual(entry.bound_candidate(receipt, dict(receipt), task), "STARTED_CANDIDATE")
        wanted = entry.pure.expected_metadata(entry.ITEM, manifest)
        self.assertEqual((wanted["sequence"], wanted["preceding_comparison_task"]), (20, "t19724"))
        with self.assertRaises(RuntimeError):
            entry.bound_candidate(receipt, dict(receipt, task_id="t21125"), task)
        with patch.object(entry.dispatch, "load", return_value=receipt), \
                patch.object(entry.CONTINUATION_RECEIPT.__class__, "read_text", return_value=json.dumps(receipt)), \
                patch.object(entry.dispatch.records, "exact_queue_records", return_value={entry.TASK: dict(task, status="queued", node=None)}), \
                patch.object(entry.dispatch.access, "KeyObservationSession", side_effect=AssertionError("queued cannot open Session")), \
                patch.object(entry, "save", side_effect=AssertionError("queued must not consume")), \
                patch.dict(os.environ, {name: "RAM" for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS}), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(entry.main(["--observe"]), 0)
            self.assertTrue(all(name not in os.environ for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS))

    def test_sole_failed_request_is_retained_before_parse_and_has_no_reconnect(self):
        receipt, manifest, task = fixture()
        saved, calls = {}, []
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, node, command, timeout):
                calls.append(node)
                return SimpleNamespace(returncode=2, stdout="retained invalid JSON", stderr="")
        def save(label, value):
            self.assertNotIn(label, saved); saved[label] = value
        with ExitStack() as stack:
            stack.enter_context(patch.object(entry.dispatch, "load", side_effect=lambda c, label: receipt if label == "receipt" else manifest))
            stack.enter_context(patch.object(entry.CONTINUATION_RECEIPT.__class__, "read_text", return_value=json.dumps(receipt)))
            stack.enter_context(patch.object(entry.dispatch.records, "exact_queue_records", return_value={entry.TASK: task}))
            session = stack.enter_context(patch.object(entry.dispatch.access, "KeyObservationSession", return_value=Session()))
            stack.enter_context(patch.object(entry.dispatch.access.transport, "python_command", return_value="RAM_COMMAND"))
            stack.enter_context(patch.object(entry, "save", side_effect=save))
            stack.enter_context(patch.dict(os.environ, {name: "RAM" for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS}))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(entry.main(["--observe"]), 2)
            self.assertTrue(all(name not in os.environ for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS))
        session.assert_called_once(); self.assertEqual(calls, [entry.NODE])
        self.assertEqual(list(saved), ["intent", "result", "disposition"])
        self.assertEqual(saved["result"]["stdout"], "retained invalid JSON")


if __name__ == "__main__":
    unittest.main()
