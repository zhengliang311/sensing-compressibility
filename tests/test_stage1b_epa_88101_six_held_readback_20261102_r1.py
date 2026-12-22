"""FIRST2 fixed six held-output binding and memory-only first-copy contracts."""
import ast
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import readback_stage1b_epa_88101_six_held_once_20261102_r1 as reader


def actual_records(case):
    task, node = reader.TASKS[case]
    item = reader.control.task(case, node)
    receipt = reader.read_record(Path(str(reader.control.BASE) + "." + case + "_submission_receipt.json").relative_to(ROOT))
    reviewed = reader.read_record(reader.SUBMISSION_REVIEW)
    row = dict(id=task, signature=item["signature"], cmd=item["command"], cwd=reader.control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0, status="done", exit_code=0, node=node,
        exit_status_path="/tmp/scheduleurm_exit_" + task + "_memory_only.status",
        exit_status_token="memory-only-launch-token", log_path="/tmp/sched_" + task + ".log")
    return item, receipt, reviewed, row


class FirstOwnHeldReadbackContracts(unittest.TestCase):
    def test_first1_real_six_receipts_fixed_scope_and_adverse_fraction_is_retained(self):
        self.assertEqual(list(reader.TASKS), list(reader.control.worker.CASES))
        self.assertEqual([value[0] for value in reader.TASKS.values()], ["t26968", "t26969", "t26970", "t26971", "t26972", "t26973"])
        for case in reader.TASKS:
            item, receipt, reviewed, row = actual_records(case)
            self.assertEqual(reader.bind_task(case, receipt, reviewed, row), item)
            self.assertIsNone(reader.bind_task(case, receipt, reviewed, dict(row, status="running")))
            for delta in (dict(id="t26964"), dict(node="node002"), dict(exit_status_token=""), dict(exit_code=1)):
                with self.assertRaises(RuntimeError):
                    reader.bind_task(case, receipt, reviewed, dict(row, **delta))
            expected = reader.expected_complete(case)
            target = reader.control.worker.specification(case)
            self.assertEqual((expected["physical_nodes"], expected["fixed_K"], expected["held_rows"]),
                (target["N"], target["K_op"], target["held_rows"]))
            self.assertEqual(expected["denominator"], "full_held_operational_input_energy_not_energy_in_supplied_modes")
            self.assertEqual(expected["mask_role"], "coverage_only_not_filled_values_as_truth")
            self.assertFalse(expected["scoring_truth_or_reconstruction_error_claimed"])
        self.assertIn("stream.read(32769)", reader.SOURCE)
        self.assertIn("stream.read(4097)", reader.SOURCE)
        self.assertIn("stream.read(4096)", reader.SOURCE)
        self.assertNotIn("np.load", reader.SOURCE)
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        ast.parse(Path(reader.__file__).read_bytes(), feature_version=(3, 10))
        with patch.dict(os.environ, {name: "temporary-test" for name in reader.control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader, "execute", side_effect=RuntimeError("synthetic hold")), patch.object(reader, "save"), redirect_stdout(io.StringIO()):
            self.assertEqual(reader.main(["--case", next(iter(reader.TASKS)), "--execute"]), 2)
            self.assertTrue(all(name not in os.environ for name in reader.control.access.PASSWORD_ENVIRONMENTS))

    def test_first2_unfinished_zero_session_then_raw_result_memory_xb_and_failure_stop(self):
        case = next(iter(reader.TASKS))
        item, _, _, row = actual_records(case)
        task, node = reader.TASKS[case]
        expected = reader.expected_complete(case)
        target = expected["target"]
        summary = dict(expected, held_operational_input_energy=100.0, captured_operational_input_energy=90.0,
            captured_fraction_at_fixed_K=0.9, tail_fraction_at_fixed_K=0.1, point_fraction_meets_energy_target=False,
            observed_coverage=dict(count=target["held_observed_count"], possible=target["N"] * target["held_rows"],
                fraction=0.9, minimum_station_fraction=0.5, maximum_station_fraction=1.0),
            start_resources=dict(virtual_limit_bytes=4294967296))
        body = (json.dumps(summary, sort_keys=True) + "\n").encode()
        observed = dict(state="EPA_HELD_SMALL_COMPLETE_CAPTURED_ONLY", task_id=task, node=node, uid=1004, gid=1008,
            original_exit="0\t1793590985\t" + row["exit_status_token"] + "\n", original_exit_code=0,
            original_exit_token_matches=True, array_bodies_read=False, remote_path=item["output"] + "/complete.json",
            bytes=len(body), data_base64=base64.b64encode(body).decode("ascii"))
        decoded, value = reader.decode_complete(case, observed, row, item, expected)
        self.assertEqual(decoded, body)
        self.assertEqual(value["captured_fraction_at_fixed_K"], 0.9)
        self.assertFalse(value["point_fraction_meets_energy_target"])
        with self.assertRaises(RuntimeError):
            reader.decode_complete(case, dict(observed, original_exit="0\t1793590985\twrong\n"), row, item, expected)
        events, calls = [], []
        replies = [SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="")]
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, actual_node, command, timeout):
                calls.append(actual_node)
                return replies[0]
        class MemoryFile:
            data = None
            mode = None
            def open(self, mode):
                self.mode = mode
                if mode != "xb" or self.data is not None: raise FileExistsError("exclusive memory original")
                destination = self
                class Writer(io.BytesIO):
                    def __exit__(self, *args):
                        destination.data = self.getvalue()
                        self.close()
                        return False
                return Writer()
            def read_bytes(self): return self.data
            def relative_to(self, root): return Path("logs/memory_only/complete.json")
        class MemoryCase:
            def __init__(self): self.created, self.file = False, MemoryFile()
            def exists(self): return self.created
            def mkdir(self):
                if self.created: raise FileExistsError("exclusive memory case")
                self.created = True
            def __truediv__(self, name):
                if name != "complete.json": raise AssertionError("one fixed complete only")
                return self.file
        class MemoryRoot:
            def __init__(self): self.case = MemoryCase()
            def mkdir(self, exist_ok=False):
                if exist_ok is not True: raise AssertionError("shared parent only")
            def __truediv__(self, name):
                if name != case: raise AssertionError("only selected case")
                return self.case
        destination = MemoryRoot()
        with patch.object(reader, "DESTINATION", destination), patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda case, label, value: events.append((label, value))), \
                patch.object(reader.control.records, "exact_queue_records", return_value={task: dict(row, status="running")}), \
                patch.object(reader.control.access, "KeyObservationSession") as connect:
            self.assertEqual(reader.execute(case)["state"], reader.WAIT)
            self.assertFalse(events)
            connect.assert_not_called()
        with patch.object(reader, "DESTINATION", destination), patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda case, label, value: events.append((label, value))), \
                patch.object(reader.control.records, "exact_queue_records", return_value={task: row}), \
                patch.object(reader.control.access, "KeyObservationSession", return_value=Session()):
            report = reader.execute(case)
            self.assertEqual(calls, [node])
            self.assertEqual(events[1][0], "result")
            self.assertEqual(events[1][1]["stdout"], replies[0].stdout)
            self.assertEqual(destination.case.file.read_bytes(), body)
            self.assertEqual(destination.case.file.mode, "xb")
            self.assertEqual(report["original_point_fraction"], 0.9)
            self.assertFalse(report["original_point_fraction_meets_energy_target"])
            self.assertFalse(report["scientific_acceptance"])
        events.clear()
        calls.clear()
        replies[0] = SimpleNamespace(returncode=2, stdout="retained incomplete", stderr="fixed failure")
        absent = MemoryRoot()
        with patch.object(reader, "DESTINATION", absent), patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda case, label, value: events.append((label, value))), \
                patch.object(reader.control.records, "exact_queue_records", return_value={task: row}), \
                patch.object(reader.control.access, "KeyObservationSession", return_value=Session()), patch.object(reader, "decode_complete") as decode:
            with self.assertRaises(RuntimeError):
                reader.execute(case)
            self.assertEqual(calls, [node])
            self.assertEqual(events[-1][1]["stdout"], "retained incomplete")
            self.assertFalse(absent.case.created)
            decode.assert_not_called()


if __name__ == "__main__":
    unittest.main()
