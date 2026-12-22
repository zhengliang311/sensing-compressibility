"""First local mocks for the new WebTRIS-only original-readback scope."""
import base64
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import readback_stage1_l5_webtris_l2_complete_case_once_20261020_r3 as reader


def fixture():
    config, targets, receipts, originals = reader.fixed_targets()
    selected = [(receipt, dict(id=receipt["task_id"], node="node001", status="done",
        signature=original["signature"], cwd=reader.dispatch.ROOT, cmd=original["command"],
        exit_status_path="/mock/exit/" + receipt["task_id"], exit_status_token="mock_" + receipt["task_id"],
        log_path="/mock/log/" + receipt["task_id"])) for receipt, original in zip(receipts, originals)]
    return config, targets, selected


class WebTRISReadbackTests(unittest.TestCase):
    def test_actual_ten_coordinates_and_sixteen_kib_original_source_reused(self):
        config, targets, receipts, originals = reader.fixed_targets()
        self.assertEqual(tuple(row["task_id"] for row in receipts), reader.IDS)
        self.assertEqual(len(targets), 10)
        self.assertEqual(len({(row["subset"], row["omega"]) for row in targets}), 10)
        self.assertEqual([row["subset"] for row in targets], ["L5"] + ["L1+L2+L3+L4+L5"] * 3
                         + ["L2+L5"] * 3 + ["L1+L2+L5"] * 3)
        self.assertTrue(all(row["target"] == target for row, target in zip(originals, targets)))
        self.assertEqual(config["cases"][reader.CASE]["N"], 6521)
        self.assertEqual(config["epsilons"], [.05, .1, .2, .5])
        self.assertIs(reader.SOURCE, reader.original_scope.SOURCE)

    def test_only_ten_web_queue_identities_no_tamu_dependency(self):
        config, targets, selected = fixture()
        with patch.object(reader.dispatch.shared.records, "exact_queue_records",
                          return_value={task["id"]: task for _, task in selected}) as records:
            result = reader.candidates()
        self.assertEqual(len(result[1]), 10)
        records.assert_called_once_with(list(reader.IDS))

    def test_one_session_ten_first_copies_and_raw_results_before_parsing(self):
        config, targets, selected = fixture()
        labels, bodies, requests, entries = [], {}, [], []
        body = b'{"mock_original":true}\n'
        class Session:
            selected_gateway = "GPU2"
            def __init__(self, keys): entries.append("created")
            def __enter__(self): return self
            def __exit__(self, *args): entries.append("closed")
            def node(self, node, command, timeout):
                receipt, task = selected[len(requests)]
                requests.append(task["id"])
                return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(dict(
                    task_id=task["id"], node=node, key=receipt["target"]["key"], uid=1004, gid=1008,
                    original_exit_identity_matches=True, original_exit_code=0,
                    original_exit="0\t2026-10-20T00:00:00Z\t" + task["exit_status_token"] + "\n",
                    arrays_read=False, state="L5_SMALL_ORIGINAL_CAPTURED_ONLY",
                    remote_path=receipt["target"]["output"] + "/complete.json", bytes=len(body),
                    data_base64=base64.b64encode(body).decode())))
        class NewFile:
            def __init__(self, path): self.path = path
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def write(self, value):
                self.assert_saved_before_copy()
                bodies[str(self.path)] = value
            def assert_saved_before_copy(self):
                if not labels[-1].endswith("_result"):
                    raise AssertionError("raw Result was not retained before new byte copy")
        def exclusive_open(path, mode):
            self.assertEqual(mode, "xb")
            self.assertNotIn(str(path), bodies)
            return NewFile(path)
        with patch.object(reader, "candidates", return_value=(config, selected)), \
                patch.object(reader, "save", side_effect=lambda label, value: labels.append(label)), \
                patch.object(reader.dispatch.shared, "KeyObservationSession", Session), \
                patch.object(reader.dispatch.shared.transport, "python_command", return_value="mock command"), \
                patch.object(Path, "exists", return_value=False), patch.object(Path, "mkdir"), \
                patch.object(Path, "open", exclusive_open), \
                patch.object(Path, "read_bytes", autospec=True, side_effect=lambda path: bodies[str(path)]):
            report = reader.run()
        self.assertEqual(requests, list(reader.IDS))
        self.assertEqual(entries, ["created", "closed"])
        self.assertEqual(len(bodies), 10)
        self.assertTrue(report["originals"][0]["first_copy_bytes_compared"])
        self.assertFalse(report["global_count_promotion"])
        self.assertFalse(report["all33_scope_replayed"])

    def test_first_selected_failure_retained_and_stops_before_second_request(self):
        config, targets, selected = fixture()
        saved, requests = {}, []
        class Session:
            selected_gateway = "GPU1"
            def __init__(self, keys): pass
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, *args, **kwargs):
                requests.append(args)
                return SimpleNamespace(returncode=7, stderr="uncertain", stdout="not JSON")
        with patch.object(reader, "candidates", return_value=(config, selected)), \
                patch.object(reader, "save", side_effect=lambda label, value: saved.setdefault(label, value)), \
                patch.object(reader.dispatch.shared, "KeyObservationSession", Session), \
                patch.object(reader.dispatch.shared.transport, "python_command", return_value="mock command"), \
                patch.object(Path, "exists", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "selected request incomplete"):
                reader.run()
        self.assertEqual(len(requests), 1)
        retained = saved[targets[0]["key"] + "_result"]
        self.assertEqual((retained["returncode"], retained["stdout"], retained["stderr"]), (7, "not JSON", "uncertain"))

    def test_done_cache_does_not_override_nonzero_original_exit(self):
        config, targets, selected = fixture()
        saved, requests = {}, []
        receipt, task = selected[0]
        payload = dict(task_id=task["id"], node=task["node"], key=receipt["target"]["key"], uid=1004, gid=1008,
            original_exit_identity_matches=True, original_exit_code=1, arrays_read=False,
            original_exit="1\t2026-10-20T00:00:00Z\t" + task["exit_status_token"] + "\n",
            state="FAILED_L5_ORIGINAL_EXIT_ONLY", log_tail="adverse original", log_bytes=16)
        class Session:
            selected_gateway = "GPU2"
            def __init__(self, keys): pass
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, *args, **kwargs):
                requests.append(args)
                return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(payload))
        with patch.object(reader, "candidates", return_value=(config, selected)), \
                patch.object(reader, "save", side_effect=lambda label, value: saved.setdefault(label, value)), \
                patch.object(reader.dispatch.shared, "KeyObservationSession", Session), \
                patch.object(reader.dispatch.shared.transport, "python_command", return_value="mock command"), \
                patch.object(Path, "exists", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "original exit nonzero"):
                reader.run()
        self.assertEqual(len(requests), 1)
        self.assertEqual(saved[targets[0]["key"] + "_failure"]["log_tail"], "adverse original")


if __name__ == "__main__":
    unittest.main()
