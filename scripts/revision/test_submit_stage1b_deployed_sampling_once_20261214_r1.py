"""Pure synthetic local driver checks. No transport, files, or scheduler operations."""
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import call, mock_open, patch

import submit_stage1b_deployed_sampling_once_20261214_r1 as entry


def original(case, *, status="done", retry=False, receipt_case=None):
    task, node = "t90001", "node002"
    item = entry.control.descriptor(case, node)
    receipt = entry.receipt_for(entry.control.descriptor(receipt_case or case, node), task)
    prefix = b"earlier unrelated bytes\n"
    intent = dict(item, state=entry.INTENT, watch_start=len(prefix))
    row = dict(item, status=status, id=task, ram_resource_family=item["signature"], est_vram_mb=0,
               protect_from_auto_eviction=True, skip_launch_staging=True, started_at=3, finished_at=8,
               exit_status_path="/tmp/scheduleurm_exit_"+task+"_fixture.status", exit_status_token="fixture",
               exit_code=0, log_path="/tmp/sched_"+task+".log")
    launched = dict(id=task, node=node)
    events = [dict(type="task_launched", payload=launched), dict(type="post_launch_snapshot", payload=dict(task=launched))]
    if retry:
        events.insert(0, dict(type="task_launch_retry", payload=dict(task_id=task)))
    with patch.object(entry, "read", side_effect=[receipt, intent]), patch.object(entry, "WATCH") as watch, \
            patch.object(entry.records, "exact_queue_records", return_value={task: row}):
        watch.open.return_value = BytesIO(prefix+b"".join(json.dumps(e).encode()+b"\n" for e in events))
        return entry.terminal(case)


class DeployedDriver(unittest.TestCase):
    def test_install_creates_parent_once_and_leaves_case_directories_free(self):
        wire = b'[{"name":"sample.py","bytes":1,"body_b64":"YQ=="}]'
        args = ["-", "snapshot", '["sample.py"]', "dest"]
        with patch("sys.argv", args), patch("sys.stdin", SimpleNamespace(buffer=BytesIO(wire))), \
                patch("socket.gethostname", return_value="zndx"), patch("os.getuid", create=True, return_value=1004), \
                patch("os.getgid", create=True, return_value=1008), patch.object(Path, "exists", return_value=False), \
                patch.object(Path, "open", mock_open()), patch.object(Path, "read_bytes", return_value=b"a"), \
                patch.object(Path, "mkdir", autospec=True) as mkdir, patch("builtins.print"):
            exec(entry.INSTALL, {})
        self.assertEqual(mkdir.call_args_list, [call(Path("snapshot")), call(Path("dest"))])

    def test_consumed_shared_and_case_intents_stop_before_any_admission(self):
        with patch.object(entry, "path") as path, patch.object(entry, "reviewed") as reviewed:
            path.return_value.exists.return_value = True
            with self.assertRaises(RuntimeError):
                entry.install("eea_l0")
            path.assert_called_with("source", "installation_intent")
            with self.assertRaises(RuntimeError):
                entry.submit("webtris_l0", "node002")
            path.assert_called_with("webtris_l0", "submission_intent")
            reviewed.assert_not_called()

    def test_two_original_nodes_and_different_service_tasks(self):
        for case, service in (("eea_l0", "t30944"), ("webtris_l0", "t30945")):
            intent, row = original(case)
            self.assertEqual(intent["node"], row["node"])
            self.assertEqual(intent["expected"]["service_task"], service)
            self.assertEqual(intent["expected"]["output"], row["output"])
            self.assertFalse(intent["expected"]["scientific_acceptance"])
        with self.assertRaises(ValueError):
            original("webtris_l0", receipt_case="eea_l0")

    def test_pending_or_previous_launch_is_not_a_first_copy(self):
        result, row = original("webtris_l0", status="running")
        self.assertIsNone(row)
        self.assertEqual(result["state"], entry.c.original.NOT_TERMINAL)
        with self.assertRaisesRegex(RuntimeError, "prior launch"):
            original("eea_l0", retry=True)

    def test_preserve_response_before_rejecting_nonzero_exit(self):
        reply = type("Reply", (), dict(returncode=2, stdout="failed", stderr="diagnostic"))()
        with patch.object(entry, "save") as save, self.assertRaises(RuntimeError):
            entry.retain("eea_l0", "readback_result", reply, "fixture")
        save.assert_called_once_with("eea_l0", "readback_result",
                                     dict(returncode=2, stdout="failed", stderr="diagnostic", selected_gateway="fixture"))
