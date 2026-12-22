"""FIRST two memory contracts for sole EPA t24652 original small readback."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
sys.path.insert(0, str(REVISION))
import readback_stage1b_epa_88101_shared_training_source_once_20261101_r1 as collector


def fixture():
    control = collector.control
    prepared = json.loads(Path(str(control.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(control.BASE) + ".submission_receipt.json").read_text(encoding="utf-8"))
    row = dict(id=collector.TASK, signature=receipt["signature"], cmd=receipt["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=8192, allowed_nodes=receipt["allowed_nodes"], max_auto_retry=0, status="done", node=collector.NODE,
        exit_code=0, exit_status_path=collector.EXIT, exit_status_token=collector.TOKEN, log_path=collector.LOG)
    return prepared, receipt, row


class NewEPAPrimaryTerminalTests(unittest.TestCase):
    def test_fixed_actual_and_original_summary_bound_without_dropping_adverse_counts(self):
        prepared, receipt, row = fixture(); item, row = collector.bind_task(prepared, receipt, row)
        wanted = collector.expected_complete(row)
        self.assertEqual((row["id"], row["node"], item["ram_mib"]), ("t24652", "node003", 8192))
        summary = dict(wanted, distinct_streams=3, views=[dict(scale="L1", view="full_training", selected_sites=0,
            tied_sites=1, no_eligible_sites=2, selected_geometry_unresolved=0)])
        encoded = json.dumps(summary, sort_keys=True).encode()
        body = encoded + b" " * (32768 - len(encoded))
        value = dict(task_id=collector.TASK, node=collector.NODE, uid=1004, gid=1008,
            original_exit="0\t1793437984.1049361\t" + collector.TOKEN + "\n", original_exit_code=0,
            original_exit_token_matches=True, array_or_csv_bodies_read=False, state="EPA_PRIMARY_SMALL_COMPLETE_CAPTURED_ONLY",
            remote_path=item["output"] + "/complete.json", bytes=len(body), data_base64=base64.b64encode(body).decode("ascii"))
        decoded = collector.decode_complete(value, row, item, wanted)
        self.assertEqual(decoded, body)
        self.assertEqual(json.loads(decoded)["views"], summary["views"])
        oversized = dict(value, bytes=32769, data_base64=base64.b64encode(body + b" ").decode("ascii"))
        with self.assertRaisesRegex(RuntimeError, "byte bound"):
            collector.decode_complete(oversized, row, item, wanted)
        wrong = copy.deepcopy(value); wrong["original_exit"] = "0\t1793437984.1049361\twrong-token\n"
        with self.assertRaisesRegex(RuntimeError, "exit/token/scope"):
            collector.decode_complete(wrong, row, item, wanted)
        for source in (Path(collector.__file__).read_bytes(), collector.SOURCE):
            ast.parse(source, feature_version=(3, 10))

    def test_nonterminal_does_not_open_session_or_consume(self):
        _prepared, _receipt, row = fixture(); row.update(status="running", exit_code=None)
        with patch.object(collector.control.records, "exact_queue_records", return_value={collector.TASK: row}), \
             patch.object(collector.control.access, "KeyObservationSession") as session, \
             patch.object(collector, "save") as save:
            report = collector.execute()
            self.assertEqual(report, dict(state="EPA_PRIMARY_NOT_CACHED_TERMINAL_NO_SESSION", remote_requests=0))
            session.assert_not_called(); save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
