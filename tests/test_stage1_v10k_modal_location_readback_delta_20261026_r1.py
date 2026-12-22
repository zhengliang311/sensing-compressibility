"""FIRST per-case terminal gating and new diagnostic original contracts only."""
import ast
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import readback_stage1_v10k_modal_location_t21101_02_once_20261026_r1 as entry


def fixtures():
    prepared = json.loads(Path(str(entry.dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(entry.linked.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    receipt = receipts[0]
    task = dict(id="t21101", signature=receipt["signature"], cmd=receipt["command"], cwd=entry.dispatch.ROOT,
        cpu_cores=1, ram_mb=1024, allowed_nodes=receipt["allowed_nodes"], max_auto_retry=0, status="queued", node=None,
        exit_code=None, exit_status_path=None, exit_status_token=None, log_path=None)
    return prepared, receipts, receipt, task


class NewPerCaseOriginalDelta(unittest.TestCase):
    def test_only_own_terminal_gate_before_session_and_real_receipt_binding(self):
        prepared, receipts, receipt, task = fixtures()
        self.assertIsNone(entry.bind_candidate(10, prepared, receipts, receipt, task))
        with patch.object(entry.dispatch.records, "exact_queue_records", return_value={"t21101": task}), \
                patch.object(entry.dispatch.access, "KeyObservationSession", side_effect=AssertionError("queued original must not open Session")):
            self.assertEqual(entry.execute(10)["remote_requests"], 0)
        terminal = dict(task, status="done", node="node006", exit_code=0, exit_status_path="/original/exit", exit_status_token="future-real-token", log_path="/original/log")
        self.assertIsNotNone(entry.bind_candidate(10, prepared, receipts, receipt, terminal))
        expected = entry.expected_record(10, terminal, prepared["binding"])
        self.assertEqual(expected["node"], "node006")
        self.assertEqual(expected["launch_token"], "future-real-token")
        self.assertFalse(expected["right_released"])
        with self.assertRaises(RuntimeError):
            entry.bind_candidate(10, prepared, receipts, receipts[1], terminal)

    def test_exact_new_complete_copy_payload_or_failure_only_no_arrays(self):
        prepared, _, receipt, task = fixtures()
        task.update(status="done", node="node003", exit_code=0, exit_status_path="/exit", exit_status_token="token-t21101", log_path="/log")
        expected = entry.expected_record(10, task, prepared["binding"])
        diagnostic = dict(compared_modes=202, modal_atol_unchanged=1e-6, original_comparison_hold_unchanged=True,
            exceed_count=1, exceed_indices0=[10], exceed_signed_modal_differences=[-1.45e-6])
        for key in ("residual_arrays_read", "eigenvectors_available_or_read", "near_degeneracy_or_subspace_consistency_established",
                "local_or_broad_bias_cause_inferred", "grouping_or_modal_rule_changed", "accepted_left_acceptance_changed", "right_dispatch_authorized"):
            diagnostic[key] = False
        record = dict(expected, diagnostic=diagnostic, resources=dict(cpu=1, virtual_limit_bytes=1073741824, affinity_cpu_count=2, mem_available_kib=2097152))
        summary = entry.retained_summary(record, expected)
        self.assertEqual(summary["diagnostic"], diagnostic)
        self.assertFalse(summary["right_released"])
        complete = receipt["output"] + "/complete.json"; body = json.dumps(record).encode()
        bodies, opened = {"/exit": b"0\t100\ttoken-t21101\n", complete: body, "/log": b"z" * 9000}, []
        class MemoryPath:
            def __init__(self, value): self.value = str(value)
            def open(self, _):
                opened.append(self.value)
                return io.BytesIO(bodies[self.value])
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008), socket=SimpleNamespace(gethostname=lambda: "node003"))
        def capture(code):
            output = io.StringIO(); argv = ["capture", "node003", "t21101", "10", "/exit", "token-t21101", "/log", complete, json.dumps(expected), str(code)]
            with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
                exec(compile(entry.SOURCE, "new_modal_location_original", "exec"), {})
            return json.loads(output.getvalue())
        observed = capture(0)
        self.assertEqual(entry.decode_original(observed, 10, task, receipt["output"]), body)
        self.assertEqual(opened, ["/exit", complete])
        opened.clear(); bodies["/exit"] = b"1\t100\ttoken-t21101\n"
        failure = capture(1)
        self.assertEqual(failure["state"], "MODAL_LOCATION_ORIGINAL_FAILURE_LOG_ONLY")
        self.assertEqual(len(failure["log_tail"]), 4096)
        self.assertEqual(opened, ["/exit", "/log"])
        for source in (entry.SOURCE, Path(entry.__file__).read_bytes(), Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__": unittest.main()
