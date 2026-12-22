"""FIRST two contracts for fixed remaining-seven r2 originals, excluding the first."""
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
import readback_stage1b_epa_88101_boundaries_r2_remaining_once_20261101_r1 as collector


def fixture():
    nodes = list(collector.control.NODES); items = [collector.control.task(case, nodes) for case in collector.CASES]
    receipts = [dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id="t" + str(90001 + index), scientific_acceptance=False)
        for index, item in enumerate(items)]
    first = dict(case="L1__full_training", task_id=collector.FIRST_TASK)
    mapping = collector.receipt_mapping(dict(tasks=items), receipts, [first] + receipts)
    rows = {task: dict(id=task, signature=item["signature"], cmd=item["command"], cwd=collector.control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0, status="done", node="node003", exit_code=0,
        exit_status_path="/tmp/memory_" + task + ".status", exit_status_token="memory-" + task, log_path="/tmp/memory_" + task + ".log")
        for _case, item, task in mapping}
    return items, receipts, first, mapping, rows


class NewR2RemainingOriginalTests(unittest.TestCase):
    def test_seven_actual_receipts_exclude_first_identity_bounds_and_AST(self):
        items, receipts, first, mapping, rows = fixture()
        self.assertEqual([case for case, _item, _task in mapping], list(collector.CASES))
        self.assertNotIn(collector.FIRST_TASK, [task for _case, _item, task in mapping])
        wrong = copy.deepcopy(receipts); wrong[0]["task_id"] = collector.FIRST_TASK
        with self.assertRaisesRegex(RuntimeError, "actual receipt"):
            collector.receipt_mapping(dict(tasks=items), wrong, [first] + wrong)
        with self.assertRaisesRegex(RuntimeError, "only the seven"):
            collector.bind_terminal(mapping, dict(rows, t26116=dict(id="t26116")))
        bound = collector.bind_terminal(mapping, rows)
        for case, item, row in bound:
            wanted = collector.expected_complete(case, row)
            encoded = json.dumps(dict(wanted, summary=dict(case=case)), sort_keys=True).encode()
            body = encoded + b" " * (16384 - len(encoded))
            value = dict(task_id=row["id"], node=row["node"], uid=1004, gid=1008,
                original_exit="0\t10.0\t" + row["exit_status_token"] + "\n", original_exit_code=0,
                original_exit_token_matches=True, manifest_or_array_bodies_read=False,
                state="EPA_R2_REMAINING_SMALL_COMPLETE_CAPTURED_ONLY", remote_path=item["output"] + "/complete.json",
                bytes=len(body), data_base64=base64.b64encode(body).decode("ascii"))
            self.assertEqual(collector.decode_complete(value, row, item, wanted), body)
            with self.assertRaisesRegex(RuntimeError, "byte bound"):
                collector.decode_complete(dict(value, bytes=16385, data_base64=base64.b64encode(body + b" ").decode()), row, item, wanted)
        rows[mapping[-1][2]].update(status="running", exit_code=None)
        with patch.object(collector, "receipt_mapping", return_value=mapping), patch.object(Path, "read_text", return_value="{}"), \
             patch.object(collector.control.records, "exact_queue_records", return_value=rows) as query, \
             patch.object(collector.control.access, "KeyObservationSession") as session, patch.object(collector, "save") as save:
            self.assertEqual(collector.execute()["remote_requests"], 0)
            self.assertEqual(query.call_args.args[0], [task for _case, _item, task in mapping])
            session.assert_not_called(); save.assert_not_called()
        ast.parse(Path(collector.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(collector.SOURCE, feature_version=(3, 10))

    def test_Result_retained_before_parse_and_known_failure_stops_next_peer(self):
        reply = SimpleNamespace(returncode=2, stdout="retained incomplete response", stderr="")
        with patch.object(collector, "save") as save, patch.object(collector.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later request/reconnect/replay"):
                collector.retain("t90001", reply, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], reply.stdout); loads.assert_not_called()
        _items, _receipts, _first, mapping, rows = fixture()
        first_case, first_item, first_id = mapping[0]; rows[first_id].update(status="failed", exit_code=1)
        bound = collector.bind_terminal(mapping, rows); row = rows[first_id]
        value = dict(state="EPA_R2_REMAINING_ORIGINAL_FAILURE_LOG_ONLY", task_id=first_id, node=row["node"], uid=1004, gid=1008,
            original_exit="1\t10.0\t" + row["exit_status_token"] + "\n", original_exit_code=1,
            original_exit_token_matches=True, manifest_or_array_bodies_read=False, log_bytes=20, log_tail="original failure")
        with patch.object(collector.control.access, "KeyObservationSession") as factory, patch.object(collector, "save") as save:
            session = factory.return_value.__enter__.return_value
            session.selected_gateway = "GPU2"; session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(value), stderr="")
            report = collector.collect(bound)
            self.assertEqual(report["state"], "HOLD_R2_REMAINING_ORIGINAL_FAILURE_NO_LATER_REQUEST")
            self.assertEqual((report["case"], report["originals"]), (first_case, []))
            self.assertEqual(session.node.call_count, 1)
            self.assertEqual([call.args[0] for call in save.call_args_list], ["intent", first_id + "_result", first_id + "_original_failure"])


if __name__ == "__main__":
    unittest.main()
