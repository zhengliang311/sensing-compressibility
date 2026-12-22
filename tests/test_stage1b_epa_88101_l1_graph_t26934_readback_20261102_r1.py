"""FIRST two fixed graph-original bindings; synthetic payload and mocked I/O."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1b_epa_88101_l1_graph_t26934_once_20261102_r1 as collect


def actual_metadata():
    control = collect.control
    read = lambda name: json.loads((control.LOCAL / "logs" / name).read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(control.BASE) + ".node002_only_submission_receipt.json").read_text(encoding="utf-8"))
    main = read("stage1b_epa_88101_l1_graph_node002_actual_main_disposition_20261101_r1.json")
    independent = read("stage1b_epa_88101_l1_graph_node002_actual_independent_qualification_20261101_r1.json")
    item = control.task([collect.NODE])
    row = dict(id=collect.TASK_ID, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=4, ram_mb=8192, allowed_nodes=[collect.NODE], max_auto_retry=0, status="done", node=collect.NODE,
        exit_code=0, exit_status_path=collect.EXIT_PATH, exit_status_token=collect.EXIT_TOKEN, log_path="/tmp/sched_t26934.log")
    return receipt, main, independent, item, row


class FirstFixedGraphOriginal(unittest.TestCase):
    def test_actual_receipt_metadata_original_identity_bound_and_no_terminal_no_consumption(self):
        receipt, main, independent, item, row = actual_metadata()
        self.assertEqual(collect.bind_task(receipt, main, independent, row), (item, row))
        with self.assertRaisesRegex(RuntimeError, "cached task"):
            collect.bind_task(receipt, main, independent, dict(row, id="t26116"))
        body = json.dumps(dict(collect.expected_complete(), summary={"synthetic_test_only": True})).encode()
        value = dict(state="EPA_L1_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY", task_id=collect.TASK_ID, node=collect.NODE, uid=1004, gid=1008,
            original_exit="0\t1793524809\t" + collect.EXIT_TOKEN + "\n", original_exit_code=0, original_exit_token_matches=True,
            manifest_or_array_bodies_read=False, remote_path=item["output"] + "/complete.json", bytes=len(body), data_base64=base64.b64encode(body).decode())
        self.assertEqual(collect.decode_complete(value, item), body)
        with self.assertRaisesRegex(RuntimeError, "exit/token"):
            collect.decode_complete(dict(value, original_exit="0\t1793524809\twrong-token\n"), item)
        oversized = b" " * (collect.SUMMARY_BOUND + 1)
        with self.assertRaisesRegex(RuntimeError, "byte bound"):
            collect.decode_complete(dict(value, bytes=len(oversized), data_base64=base64.b64encode(oversized).decode()), item)
        self.assertIsNone(collect.bind_task(receipt, main, independent, dict(row, status="running")))
        with patch.object(Path, "exists", return_value=False), patch.object(collect.control.records, "exact_queue_records", return_value={collect.TASK_ID: dict(row, status="running")}), \
                patch.object(collect, "save") as save, patch.object(collect.control.access, "KeyObservationSession") as session:
            result = collect.execute()
        self.assertEqual(result["remote_requests"], 0); save.assert_not_called(); session.assert_not_called()
        ast.parse(Path(collect.__file__).read_bytes(), feature_version=(3, 10)); ast.parse(collect.SOURCE, feature_version=(3, 10))
        self.assertIn("body=stream.read(65537)", collect.SOURCE); self.assertIn("0<len(body)<=65536", collect.SOURCE)
        self.assertIn("len(encoded.encode())>102400", collect.SOURCE)
        self.assertNotIn("np.load", collect.SOURCE); self.assertNotIn("hashlib", collect.SOURCE)

    def test_one_request_raw_before_parse_first_binary_copy_and_failure_stop_cleanup(self):
        _, _, _, item, row = actual_metadata()
        body = json.dumps(collect.expected_complete(), sort_keys=True).encode()
        value = dict(state="EPA_L1_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY", task_id=collect.TASK_ID, node=collect.NODE, uid=1004, gid=1008,
            original_exit="0\t1793524809\t" + collect.EXIT_TOKEN + "\n", original_exit_code=0, original_exit_token_matches=True,
            manifest_or_array_bodies_read=False, remote_path=item["output"] + "/complete.json", bytes=len(body), data_base64=base64.b64encode(body).decode())
        for remote_exit in (0, 1):
            saved = []
            session = MagicMock(selected_gateway="GPU2"); session.__enter__.return_value = session
            session.node.return_value = SimpleNamespace(returncode=remote_exit, stdout=json.dumps(value), stderr="new selected failure" if remote_exit else "")
            destination = MagicMock(); destination.exists.return_value = False
            path = destination.__truediv__.return_value; path.read_bytes.return_value = body
            path.relative_to.return_value = Path("logs/synthetic_only/complete.json")
            def save(label, report):
                saved.append((label, copy.deepcopy(report)))
            with patch.object(collect, "DESTINATION", destination), patch.object(Path, "exists", return_value=False), \
                    patch.object(collect.control.records, "exact_queue_records", return_value={collect.TASK_ID: row}), \
                    patch.object(collect.control.access, "KeyObservationSession", return_value=session), \
                    patch.object(collect.control.access.transport, "python_command", return_value="fixed-small-original") as command, \
                    patch.object(collect, "save", side_effect=save):
                if remote_exit:
                    with self.assertRaisesRegex(RuntimeError, "selected request incomplete"):
                        collect.execute()
                    destination.mkdir.assert_not_called(); path.open.assert_not_called()
                else:
                    original_decode = collect.decode_complete
                    def decode(observed, task):
                        self.assertEqual(saved[-1][0], "result")
                        return original_decode(observed, task)
                    with patch.object(collect, "decode_complete", side_effect=decode):
                        result = collect.execute()
                    self.assertEqual(result["original_bytes"], len(body)); self.assertTrue(result["first_copy_bytes_compared"])
                    self.assertFalse(result["scientific_acceptance"])
                    path.open.assert_called_once_with("xb")
                    path.open.return_value.__enter__.return_value.write.assert_called_once_with(body)
                    path.read_bytes.assert_called_once_with()
                session.node.assert_called_once_with(collect.NODE, "fixed-small-original", timeout=35)
                command.assert_called_once(); self.assertEqual(command.call_args.args[0], collect.SOURCE)
                self.assertEqual(saved[0][0], "intent"); self.assertEqual(saved[1][0], "result")
                self.assertEqual(saved[1][1]["returncode"], remote_exit)
                session.login.assert_not_called(); session.hpc.exec_command.assert_not_called()
        with patch.object(collect, "execute", side_effect=RuntimeError("new selected failure")), patch.object(collect, "save") as save, \
                patch.dict(collect.os.environ, {name: "temporary-test-value" for name in collect.control.access.PASSWORD_ENVIRONMENTS}), patch("builtins.print"):
            self.assertEqual(collect.main(["--execute"]), 2)
            self.assertTrue(all(name not in collect.os.environ for name in collect.control.access.PASSWORD_ENVIRONMENTS))
            self.assertEqual(save.call_args.args[0], "disposition")


if __name__ == "__main__":
    unittest.main()
