"""FIRST focused contracts for eight actual EPA boundary small originals."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
sys.path.insert(0, str(REVISION))
import readback_stage1b_epa_88101_boundaries_once_20261101_r1 as collector


def fixture():
    control = collector.control
    prepared = json.loads(Path(str(control.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(control.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    rows = {receipt["task_id"]: dict(id=receipt["task_id"], signature=receipt["signature"], cmd=receipt["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=receipt["allowed_nodes"], max_auto_retry=0, status="done", node="node003", exit_code=0,
        exit_status_path="/tmp/memory_" + receipt["task_id"] + ".status", exit_status_token="memory-token-" + receipt["task_id"],
        log_path="/tmp/memory_" + receipt["task_id"] + ".log") for receipt in receipts}
    return prepared, receipts, rows


class NewEightEPABoundaryTerminalTests(unittest.TestCase):
    def test_actual_receipt_mapping_summary_bound_and_original_identity(self):
        prepared, receipts, rows = fixture(); bound = collector.bind_tasks(prepared, receipts, rows)
        self.assertEqual([row["id"] for _case, _item, row in bound], ["t26108", "t26109", "t26110", "t26111", "t26112", "t26113", "t26114", "t26115"])
        self.assertEqual([collector.control.worker.CASES[case]["N"] for case, _item, _row in bound], [76, 102, 95, 84, 312, 412, 371, 335])
        for case, item, row in bound:
            wanted = collector.expected_complete(case, row)
            encoded = json.dumps(dict(wanted, summary=dict(case=case, retained_stations=collector.control.worker.CASES[case]["N"])), sort_keys=True).encode()
            body = encoded + b" " * (16384 - len(encoded))
            value = dict(task_id=row["id"], node=row["node"], uid=1004, gid=1008, original_exit="0\t10.0\t" + row["exit_status_token"] + "\n",
                original_exit_code=0, original_exit_token_matches=True, manifest_or_array_bodies_read=False,
                state="EPA_BOUNDARY_SMALL_COMPLETE_CAPTURED_ONLY", remote_path=item["output"] + "/complete.json", bytes=len(body),
                data_base64=base64.b64encode(body).decode("ascii"))
            self.assertEqual(collector.decode_complete(value, row, item, wanted), body)
            oversized = dict(value, bytes=16385, data_base64=base64.b64encode(body + b" ").decode("ascii"))
            with self.assertRaisesRegex(RuntimeError, "byte bound"):
                collector.decode_complete(oversized, row, item, wanted)
        wrong = copy.deepcopy(receipts); wrong[-1]["task_id"] = "t26108"
        with self.assertRaisesRegex(RuntimeError, "actual receipt"):
            collector.bind_tasks(prepared, wrong, rows)

    def test_not_all_terminal_creates_no_session_or_consumption(self):
        _prepared, _receipts, rows = fixture(); rows["t26115"].update(status="running", exit_code=None)
        with patch.object(collector.control.records, "exact_queue_records", return_value=rows), \
             patch.object(collector.control.access, "KeyObservationSession") as session, patch.object(collector, "save") as save:
            self.assertEqual(collector.execute(), dict(state="EPA_BOUNDARIES_NOT_ALL_CACHED_TERMINAL_NO_SESSION", remote_requests=0))
            session.assert_not_called(); save.assert_not_called()

    def test_failed_Result_is_retained_before_parse_and_new_AST(self):
        reply = SimpleNamespace(returncode=2, stdout="incomplete original response retained", stderr="")
        with patch.object(collector, "save") as save, patch.object(collector.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later request/reconnect/replay"):
                collector.retain("new_failure_result", reply, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], reply.stdout); loads.assert_not_called()
        _prepared, _receipts, rows = fixture(); row = rows["t26108"]; row.update(status="failed", exit_code=1)
        failure = dict(state="EPA_BOUNDARY_ORIGINAL_FAILURE_LOG_ONLY", task_id=row["id"], node=row["node"], uid=1004, gid=1008,
            original_exit="1\t10.0\t" + row["exit_status_token"] + "\n", original_exit_code=1,
            original_exit_token_matches=True, manifest_or_array_bodies_read=False, log_bytes=20, log_tail="original failure")
        failed_reply = SimpleNamespace(returncode=0, stdout=json.dumps(failure), stderr="")
        with patch.object(collector.control.records, "exact_queue_records", return_value=rows), \
             patch.object(collector.control.access, "KeyObservationSession") as session_factory, patch.object(collector, "save") as save:
            session = session_factory.return_value.__enter__.return_value
            session.selected_gateway = "GPU2"; session.node.return_value = failed_reply
            report = collector.execute()
            self.assertEqual(report["state"], "HOLD_EPA_BOUNDARY_ORIGINAL_FAILURE_NO_LATER_REQUEST")
            self.assertEqual(report["prior_originals"], [])
            self.assertEqual(session.node.call_count, 1)
            self.assertEqual([call.args[0] for call in save.call_args_list], ["intent", "t26108_result", "t26108_original_failure"])
            self.assertEqual(save.call_args_list[1].args[1]["stdout"], failed_reply.stdout)
        ast.parse(Path(collector.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(collector.SOURCE, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
