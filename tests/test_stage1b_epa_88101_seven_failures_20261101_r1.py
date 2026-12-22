"""FIRST3 in-memory contracts for the seven new failure-only requests."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import reconcile_stage1b_epa_88101_seven_failures_once_20261101_r1 as reader


def fixture():
    nodes = ["node003"]
    items = [reader.control.task(case, nodes) for case, _task in reader.ALL_TASKS]
    prepared = dict(state="EIGHT_BOUNDARIES_PREPARED_NOT_SUBMITTED", source_binding={"fixture": True}, tasks=items)
    receipts = [dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id=task, scientific_acceptance=False)
        for (_case, task), item in zip(reader.ALL_TASKS, items)]
    rows = {task: dict(id=task, signature=item["signature"], cmd=item["command"], cwd=reader.control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0, status="failed", exit_code=1,
        node="node003", exit_status_path="/tmp/exit_" + task, exit_status_token="token_" + task, log_path="/tmp/log_" + task)
        for (_case, task), item in zip(reader.TASKS, items[1:])}
    return prepared, receipts, rows


def report(row, *, expected_cause=True):
    source = str(reader.control.worker.SNAPSHOT / (reader.control.NAME + ".py"))
    log = ('Traceback (most recent call last):\n  File "' + source + '", line 107, in read_inputs\n'
        '    values = np.load(SOURCE / "primary_stream_values.npy", mmap_mode="r", allow_pickle=False)\n'
        '  File "numpy/_core/memmap.py", line 291, in __new__\n    self.filename = filename.resolve()\n'
        "AttributeError: 'PurePosixPath' object has no attribute 'resolve'\n") if expected_cause else "RuntimeError: different failure\n"
    return dict(state="EPA_BOUNDARY_KNOWN_FAILURE_EXIT_LOG_ONLY", task_id=row["id"], node=row["node"], uid=1004, gid=1008,
        original_exit="1\t1793497929\t" + row["exit_status_token"] + "\n", original_exit_code=1,
        original_exit_token_matches=True, log_path=row["log_path"], log_bytes=len(log.encode()), log_tail=log,
        complete_small_log=True, manifest_or_array_bodies_read=False, scientific_execution=False)


class SevenFailureTests(unittest.TestCase):
    def test_original_eight_receipts_bind_only_seven_known_failed_peers(self):
        prepared, receipts, rows = fixture()
        with patch.object(reader.control, "definition", return_value={"fixture": True}):
            bound = reader.bind_peers(prepared, receipts, rows)
            self.assertEqual([row["id"] for _case, _item, row in bound], [task for _case, task in reader.TASKS])
            self.assertNotIn("t26108", rows)
            receipts[2]["task_id"] = "t26108"
            with self.assertRaisesRegex(RuntimeError, "receipt differs"):
                reader.bind_peers(prepared, receipts, rows)
        ast.parse(Path(reader.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        self.assertNotIn("complete.json", reader.SOURCE)
        self.assertNotIn("np.load", reader.SOURCE)

    def test_original_exit1_and_complete_same_cause_is_a_successful_reconciliation(self):
        _prepared, _receipts, rows = fixture()
        row = rows["t26109"]
        value = report(row)
        accepted = reader.classify_failure(value, row, reader.TASKS[0][0])
        self.assertEqual(accepted["classification"], reader.CLASSIFICATION)
        self.assertEqual(accepted["original_exit_code"], 1)
        self.assertTrue(accepted["complete_small_log"])
        value["complete_small_log"] = False
        with self.assertRaisesRegex(RuntimeError, "small and complete"):
            reader.classify_failure(value, row, reader.TASKS[0][0])
        with self.assertRaisesRegex(RuntimeError, "unexpected original cause"):
            reader.classify_failure(report(row, expected_cause=False), row, reader.TASKS[0][0])

    def test_Result_is_retained_before_parse_and_second_unexpected_cause_stops_third(self):
        bad = SimpleNamespace(returncode=2, stdout="retained unparsed failure", stderr="")
        with patch.object(reader, "save") as save, patch.object(reader.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later request"):
                reader.retain("raw", bad, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], bad.stdout)
            loads.assert_not_called()
        prepared, receipts, rows = fixture()
        with patch.object(reader.control, "definition", return_value={"fixture": True}):
            bound = reader.bind_peers(prepared, receipts, rows)
        class Session:
            selected_gateway = "GPU2"
            def __init__(self): self.calls = 0
            def node(self, _node, _command, timeout):
                self.calls += 1
                row = bound[self.calls - 1][2]
                return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(report(row, expected_cause=self.calls == 1)))
        session, results = Session(), []
        with patch.object(reader, "save"):
            with self.assertRaisesRegex(RuntimeError, "unexpected original cause"):
                reader.reconcile_bound(session, bound, results)
        self.assertEqual(session.calls, 2)
        self.assertEqual([row["task_id"] for row in results], ["t26109"])


if __name__ == "__main__":
    unittest.main()
