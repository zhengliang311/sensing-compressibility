"""First parent-readback scope cases; every Session and queue read is mocked."""
import ast
import base64
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import readback_stage1_v10k_parent_reconciliation_once_20261020 as reader


def originals():
    tasks = [reader.dispatch.task(sequence, ("node002",)) for sequence in (2, 4)]
    receipts = [dict(task, state="NEW_PARENT_COMPARISON_SUBMITTED_ONLY", task_id=reader.TASKS[task["sequence"]]) for task in tasks]
    queue = {receipt["task_id"]: dict(id=receipt["task_id"], cmd=receipt["command"], signature=receipt["signature"],
        cwd=reader.dispatch.ROOT, status="done", node="node002", exit_status_path="/tmp/exit", exit_status_token="token",
        log_path="/tmp/original.log") for receipt in receipts}
    return receipts, dict(state="TWO_FIXED_PARENT_COMPARISONS_PREPARED_NOT_SUBMITTED", tasks=tasks), queue


class NewParentReadback(unittest.TestCase):
    def test_not_both_terminal_has_no_intent_or_session(self):
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        receipts, prepared, queue = originals()
        queue["t11429"]["status"] = "running"
        def load(label): return receipts if label == "receipts" else prepared
        with patch.object(reader.dispatch, "load", side_effect=load), \
             patch.object(reader.dispatch.records, "exact_queue_records", return_value=queue), \
             patch.object(reader, "save") as save, patch.object(reader.dispatch, "KeyObservationSession") as session:
            report = reader.run()
        self.assertEqual(report["state"], "PARENTS_NOT_BOTH_TERMINAL_NO_INTENT_NO_SESSION")
        save.assert_not_called()
        session.assert_not_called()

    def test_first_nonzero_original_exit_is_retained_and_stops_peer(self):
        receipts, _, queue = originals()
        selected = [(row, queue[row["task_id"]]) for row in receipts]
        saved, requests = [], []
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, node, command, timeout):
                requests.append(node)
                report = dict(task_id="t11429", node=node, sequence=2, uid=1004, gid=1008,
                    arrays_read=False, scientific_execution=False, original_exit_identity_matches=True,
                    original_exit_code=1, state="FAILED_NEW_PARENT_ORIGINAL_EXIT_ONLY", log_tail="actual failed log")
                return SimpleNamespace(returncode=0, stdout=json.dumps(report), stderr="")
        with patch.object(reader, "candidates", return_value=selected), \
             patch.object(reader, "save", side_effect=lambda label, value: saved.append((label, value))), \
             patch.object(reader.dispatch, "KeyObservationSession", return_value=Session()):
            with self.assertRaisesRegex(RuntimeError, "stop later request"):
                reader.run()
        self.assertEqual(requests, ["node002"])
        self.assertEqual([label for label, _ in saved], ["intent", "sequence2_result", "sequence2_failure"])
        self.assertEqual(saved[-1][1]["log_tail"], "actual failed log")

    def test_two_first_copies_equal_retained_small_json_without_hashing(self):
        receipts, _, queue = originals()
        selected = [(row, queue[row["task_id"]]) for row in receipts]
        saved, requests, bodies, copied = [], [], {}, {}
        class Session:
            selected_gateway = "GPU1"
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def node(self, node, command, timeout):
                receipt = receipts[len(requests)]
                requests.append(node)
                sequence = receipt["sequence"]
                body = json.dumps(dict(sequence=sequence, small=True)).encode()
                bodies[sequence] = body
                report = dict(task_id=receipt["task_id"], node=node, sequence=sequence, uid=1004, gid=1008,
                    arrays_read=False, scientific_execution=False, original_exit_identity_matches=True, original_exit_code=0,
                    state="NEW_PARENT_SMALL_ORIGINAL_CAPTURED_ONLY", remote_path=receipt["output"]+"/complete.json",
                    bytes=len(body), data_base64=base64.b64encode(body).decode())
                return SimpleNamespace(returncode=0, stdout=json.dumps(report), stderr="")
        destination = ROOT / "logs/synthetic_not_created_parent_originals"
        class NewFile:
            def __init__(self, path): self.path = path
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def write(self, body): copied[self.path] = body
        def open_new(path, mode):
            self.assertEqual(mode, "xb")
            return NewFile(path)
        with patch.object(reader, "DESTINATION", destination), patch.object(reader.Path, "exists", return_value=False), \
             patch.object(reader.Path, "mkdir"), patch.object(reader.Path, "open", autospec=True, side_effect=open_new), \
             patch.object(reader.Path, "read_bytes", autospec=True, side_effect=lambda path: copied[path]), \
             patch.object(reader, "candidates", return_value=selected), \
             patch.object(reader, "save", side_effect=lambda label, value: saved.append((label, value))), \
             patch.object(reader.dispatch, "KeyObservationSession", return_value=Session()):
            report = reader.run()
        for sequence, body in bodies.items():
            self.assertEqual(copied[destination / ("sequence"+str(sequence)) / "complete.json"], body)
        self.assertEqual(report["bytes"], sum(map(len, bodies.values())))
        self.assertEqual(len(requests), 2)
        self.assertEqual([label for label, _ in saved], ["intent", "sequence2_result", "sequence4_result", "disposition"])
        self.assertFalse(report["new_hashes"])


if __name__ == "__main__":
    unittest.main()
