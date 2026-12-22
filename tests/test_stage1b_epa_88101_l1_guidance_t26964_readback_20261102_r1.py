"""FIRST2 fixed guidance readback contracts; actual metadata and memory mocks."""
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
import readback_stage1b_epa_88101_l1_guidance_t26964_once_20261102_r1 as reader


def actual_records():
    prepared = reader.read_record(Path(str(reader.control.BASE) + ".prepared.json").relative_to(ROOT))
    receipt = reader.read_record(Path(str(reader.control.BASE) + ".submission_receipt.json").relative_to(ROOT))
    reviewed = reader.read_record(reader.SUBMISSION_REVIEW)
    config = reader.read_record(reader.control.CONFIG.relative_to(ROOT))
    item = reader.control.task(reader.NODE)
    row = dict(id=reader.TASK_ID, signature=reader.control.SIGNATURE, cmd=item["command"], cwd=reader.control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[reader.NODE], max_auto_retry=0, status="done", exit_code=0,
        node=reader.NODE, exit_status_path=reader.EXIT_PATH, exit_status_token=reader.EXIT_TOKEN, log_path=reader.LOG_PATH)
    return prepared, receipt, reviewed, row, config


class FirstFixedGuidanceReadbackContracts(unittest.TestCase):
    def test_first1_actual_receipt_source_scope_and_fixed_terminal_no_old_science(self):
        prepared, receipt, reviewed, row, config = actual_records()
        item = reader.bind_task(prepared, receipt, reviewed, row, config)
        self.assertEqual(item["allowed_nodes"], ["node002"])
        self.assertIsNone(reader.bind_task(prepared, receipt, reviewed, dict(row, status="running"), config))
        for delta in (dict(id="t26956"), dict(node="node003"), dict(exit_status_token="wrong"), dict(exit_code=1)):
            with self.assertRaises(RuntimeError):
                reader.bind_task(prepared, receipt, reviewed, dict(row, **delta), config)
        with self.assertRaises(RuntimeError):
            reader.bind_task(prepared, receipt, dict(reviewed, independent="HOLD"), row, config)
        expected = reader.expected_complete(config)
        self.assertEqual((expected["N"], expected["K_op"], expected["graph_task"], expected["boundary_task"]), (76, 63, "t26934", "t26116"))
        self.assertEqual(expected["source_definition"], config["source_definition"])
        self.assertEqual(expected["existing_math_source"], config["original_math"])
        self.assertFalse(expected["observations_or_held_or_future_arrays_read"])
        self.assertFalse(expected["scientific_acceptance"])
        self.assertIn("stream.read(32769)", reader.SOURCE)
        self.assertIn("stream.read(4097)", reader.SOURCE)
        self.assertIn("stream.read(4096)", reader.SOURCE)
        self.assertNotIn("np.load", reader.SOURCE)
        self.assertNotIn("guidance.json", reader.SOURCE)
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        ast.parse(Path(reader.__file__).read_bytes(), feature_version=(3, 10))
        with patch.dict(os.environ, {name: "temporary-test" for name in reader.control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader, "execute", side_effect=RuntimeError("synthetic hold")), patch.object(reader, "save"), redirect_stdout(io.StringIO()):
            self.assertEqual(reader.main(["--execute"]), 2)
            self.assertTrue(all(name not in os.environ for name in reader.control.access.PASSWORD_ENVIRONMENTS))

    def test_first2_single_result_raw_exit_memory_xb_first_copy_and_failure_stop(self):
        _, _, _, row, config = actual_records()
        item, expected = reader.control.task(reader.NODE), reader.expected_complete(config)
        summary = dict(expected, original_operator_identity="retained-original-operator-reference-not-recomputed",
            guidance_summary=dict(original_axis_join=True, original_analysis_center_loaded=True,
                fitted_parameter_names=["center", "scale"], graph_signal_guidance_loaded=True,
                sample_lmmse_guidance_loaded=True, low_frequency_basis_shape=[76, 63], operator_shape=[76, 76],
                physical_id_dtype="<U11", row_index_dtype="int64", ranked_id_join=True, operator_nnz=76),
            ranking_summary=dict(N=76, K_op=63, deployable_capacity=76, complete_permutation=True, full_column_rank_at_K_op=True),
            start_resources=dict(virtual_limit_bytes=4294967296))
        body = (json.dumps(summary, sort_keys=True) + "\n").encode()
        observed = dict(state="EPA_GUIDANCE_SMALL_COMPLETE_CAPTURED_ONLY", task_id=reader.TASK_ID, node=reader.NODE, uid=1004, gid=1008,
            original_exit="0\t1793589055\t" + reader.EXIT_TOKEN + "\n", original_exit_code=0,
            original_exit_token_matches=True, array_bodies_read=False, remote_path=item["output"] + "/complete.json",
            bytes=len(body), data_base64=base64.b64encode(body).decode("ascii"))
        self.assertEqual(reader.decode_complete(observed, item, expected)[0], body)
        for delta in (dict(original_exit="0\t1793589055\twrong\n"), dict(bytes=len(body) + 1), dict(array_bodies_read=True)):
            with self.assertRaises(RuntimeError):
                reader.decode_complete(dict(observed, **delta), item, expected)
        events, calls = [], []
        reply = [SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="")]
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, node, command, timeout):
                calls.append(node)
                return reply[0]
        class MemoryFile:
            data = None
            mode = None
            def open(self, mode):
                self.mode = mode
                if mode != "xb" or self.data is not None:
                    raise FileExistsError("exclusive in-memory original")
                destination = self
                class Writer(io.BytesIO):
                    def __exit__(self, *args):
                        destination.data = self.getvalue()
                        self.close()
                        return False
                return Writer()
            def read_bytes(self): return self.data
            def relative_to(self, root): return Path("logs/memory_only/complete.json")
        class MemoryDestination:
            def __init__(self): self.created, self.file = False, MemoryFile()
            def exists(self): return self.created
            def mkdir(self):
                if self.created: raise FileExistsError("exclusive in-memory destination")
                self.created = True
            def __truediv__(self, name):
                if name != "complete.json": raise AssertionError("only one fixed original")
                return self.file
        destination = MemoryDestination()
        with patch.object(reader, "DESTINATION", destination), patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.control.records, "exact_queue_records", return_value={reader.TASK_ID: row}), \
                patch.object(reader.control.access, "KeyObservationSession", return_value=Session()):
            report = reader.execute()
            self.assertEqual(destination.file.read_bytes(), body)
            self.assertEqual(destination.file.mode, "xb")
            self.assertTrue(report["first_copy_bytes_compared"])
            self.assertEqual((report["N"], report["K_op"], report["full_ranking_computations"]), (76, 63, 1))
            self.assertFalse(report["scientific_acceptance"])
        self.assertEqual(calls, ["node002"])
        self.assertEqual(events[1][0], "result")
        self.assertEqual(events[1][1]["stdout"], reply[0].stdout)
        events.clear()
        calls.clear()
        reply[0] = SimpleNamespace(returncode=2, stdout="retained partial", stderr="fixed failure")
        absent = MemoryDestination()
        with patch.object(reader, "DESTINATION", absent), patch.object(reader.Path, "exists", return_value=False), \
                patch.object(reader, "save", side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.control.records, "exact_queue_records", return_value={reader.TASK_ID: row}), \
                patch.object(reader.control.access, "KeyObservationSession", return_value=Session()), patch.object(reader, "decode_complete") as decode:
            with self.assertRaises(RuntimeError):
                reader.execute()
            decode.assert_not_called()
            self.assertEqual(events[-1][1]["stdout"], "retained partial")
            self.assertEqual(calls, ["node002"])
            self.assertFalse(absent.created)


if __name__ == "__main__":
    unittest.main()
