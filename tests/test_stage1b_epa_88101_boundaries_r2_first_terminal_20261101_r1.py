"""FIRST two memory contracts for the new r2 first natural original readback."""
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
import readback_stage1b_epa_88101_boundaries_r2_first_once_20261101_r1 as collector


def fixture():
    control = collector.control
    config = json.loads(control.CONFIG.read_text(encoding="utf-8")); nodes = list(control.NODES)
    items = [control.task(case, nodes) for case in control.worker.CASES]
    prepared = dict(state="EIGHT_BOUNDARIES_PREPARED_NOT_SUBMITTED", source_binding=config, tasks=items)
    receipt = dict(items[0], state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id=collector.TASK_ID, scientific_acceptance=False)
    row = dict(id=collector.TASK_ID, signature=items[0]["signature"], cmd=items[0]["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0, status="done", node="node003", exit_code=0,
        exit_status_path="/tmp/memory_r2_first.status", exit_status_token="memory-r2-first-token", log_path="/tmp/memory_r2_first.log")
    return prepared, [receipt], receipt, row, config


class NewR2FirstOriginalTests(unittest.TestCase):
    def test_sole_first_binding_small_original_bound_and_new_AST(self):
        prepared, receipts, single, row, config = fixture()
        item, observed = collector.bind_first(prepared, receipts, single, row, config)
        self.assertEqual((item["case"], observed["id"]), ("L1__full_training", "t26116"))
        wrong = copy.deepcopy(receipts); wrong[0]["case"] = "L2__full_training"
        with self.assertRaisesRegex(RuntimeError, "sole actual"):
            collector.bind_first(prepared, wrong, single, row, config)
        with self.assertRaisesRegex(RuntimeError, "cached task/command"):
            collector.bind_first(prepared, receipts, single, dict(row, cmd=row["cmd"] + " --other"), config)
        wanted = collector.expected_complete(row)
        encoded = json.dumps(dict(wanted, summary=dict(retained_stations=76, train_rows=35064)), sort_keys=True).encode()
        body = encoded + b" " * (16384 - len(encoded))
        value = dict(task_id=collector.TASK_ID, node=row["node"], uid=1004, gid=1008,
            original_exit="0\t10.0\t" + row["exit_status_token"] + "\n", original_exit_code=0,
            original_exit_token_matches=True, manifest_or_array_bodies_read=False,
            state="EPA_R2_FIRST_SMALL_COMPLETE_CAPTURED_ONLY", remote_path=item["output"] + "/complete.json",
            bytes=len(body), data_base64=base64.b64encode(body).decode("ascii"))
        self.assertEqual(collector.decode_complete(value, row, item, wanted), body)
        with self.assertRaisesRegex(RuntimeError, "byte bound"):
            collector.decode_complete(dict(value, bytes=16385, data_base64=base64.b64encode(body + b" ").decode()), row, item, wanted)
        with self.assertRaisesRegex(RuntimeError, "exit/token"):
            collector.decode_complete(dict(value, original_exit="0\t10.0\tother\n"), row, item, wanted)
        ast.parse(Path(collector.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(collector.SOURCE, feature_version=(3, 10))

    def test_nonterminal_no_consumption_and_single_failure_Result_saved_first(self):
        prepared, receipts, single, row, config = fixture()
        row.update(status="running", exit_code=None)
        self.assertIsNone(collector.bind_first(prepared, receipts, single, row, config))
        def saved_text(path, **_kwargs):
            name = str(path)
            if name.endswith(".prepared.json"):
                return json.dumps(prepared)
            if name.endswith(".first_receipts.json"):
                return json.dumps(receipts)
            if name.endswith(".submission_L1__full_training_receipt.json"):
                return json.dumps(single)
            if path == collector.control.CONFIG:
                return json.dumps(config)
            raise AssertionError(name)
        with patch.object(Path, "read_text", saved_text), patch.object(collector.control.records, "exact_queue_records", return_value={collector.TASK_ID: row}), \
             patch.object(collector.control.access, "KeyObservationSession") as session, patch.object(collector, "save") as save:
            self.assertEqual(collector.execute()["state"], "EPA_R2_FIRST_NOT_CACHED_TERMINAL_NO_SESSION")
            session.assert_not_called(); save.assert_not_called()
        failed = SimpleNamespace(returncode=2, stdout="retained incomplete original", stderr="")
        with patch.object(collector, "save") as save, patch.object(collector.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later request/reconnect/replay"):
                collector.retain(failed, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], failed.stdout); loads.assert_not_called()
        row.update(status="failed", exit_code=1)
        failure = dict(state="EPA_R2_FIRST_ORIGINAL_FAILURE_LOG_ONLY", task_id=collector.TASK_ID, node=row["node"], uid=1004, gid=1008,
            original_exit="1\t10.0\t" + row["exit_status_token"] + "\n", original_exit_code=1,
            original_exit_token_matches=True, manifest_or_array_bodies_read=False, log_bytes=30, log_tail="original failure")
        with patch.object(Path, "read_text", saved_text), patch.object(collector.control.records, "exact_queue_records", return_value={collector.TASK_ID: row}), \
             patch.object(collector.control.access, "KeyObservationSession") as factory, patch.object(collector, "save") as save:
            session = factory.return_value.__enter__.return_value
            session.selected_gateway = "GPU2"; session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(failure), stderr="")
            report = collector.execute()
            self.assertEqual(report["state"], "HOLD_R2_FIRST_ORIGINAL_FAILURE_NO_LATER_REQUEST")
            self.assertEqual(report["originals"], []); self.assertFalse(report["scientific_acceptance"])
            self.assertEqual(session.node.call_count, 1)
            self.assertEqual([call.args[0] for call in save.call_args_list], ["intent", "result", "original_failure"])


if __name__ == "__main__":
    unittest.main()
