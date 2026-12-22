"""FIRST RAM contracts for the new five-original collector only."""
import ast
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import readback_stage1_v10k_five_parent_scalar_t19720_24_once_20261025_r1 as entry


def fixtures():
    prepared = json.loads(Path(str(entry.dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(entry.dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    tasks = {r["task_id"]: dict(id=r["task_id"], signature=r["signature"], cmd=r["command"], cwd=entry.dispatch.ROOT,
        cpu_cores=1, ram_mb=1024, allowed_nodes=r["allowed_nodes"], max_auto_retry=0, status="done", exit_code=0,
        node="node003", exit_status_path="/exit/" + r["task_id"], exit_status_token="token-" + r["task_id"], log_path="/log/" + r["task_id"]) for r in receipts}
    return prepared, receipts, tasks


def synthetic_record(expected, passed):
    comparison = dict(comparison_passed=passed,
        disposition="SCALAR_PREDECESSOR_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD",
        accepted_left_count=expected["accepted_left"]["n_eigenpairs"], new_per_mode_comparisons=1,
        right_expected_count=None, right_boundary_numerically_eligible=passed,
        diagnostic_upper_count_is_completeness_witness=False, right_ready_or_submitted=False,
        historical_parent_accepted=False, full_stage1_or_energy_promoted=False,
        diagnostic_parent_partition=dict(upper_subset_count=123), midpoint=dict(boundary=expected["split"]))
    return dict(expected, comparison_passed=passed, comparison=comparison,
        start_resources=dict(cpu=1, virtual_limit_bytes=1073741824, affinity_cpu_count=4, mem_available_kib=2097152))


class NewFiveOriginalCollector(unittest.TestCase):
    def test_actual_five_binding_and_all_terminal_gate_before_session(self):
        prepared, receipts, tasks = fixtures()
        selected = entry.bind_candidates(prepared, receipts, tasks)
        self.assertEqual([r["task_id"] for r, _ in selected], ["t19720", "t19721", "t19722", "t19723", "t19724"])
        tasks["t19724"]["status"] = "queued"
        self.assertIsNone(entry.bind_candidates(prepared, receipts, tasks))
        with patch.object(entry.dispatch.records, "exact_queue_records", return_value=tasks), \
                patch.object(entry.dispatch.access, "KeyObservationSession", side_effect=AssertionError("not all terminal must not open Session")):
            report = entry.execute()
        self.assertEqual(report["remote_requests"], 0)
        bad = deepcopy(receipts); bad[0]["task_id"] = "t19682"
        with self.assertRaises(RuntimeError):
            entry.bind_candidates(prepared, bad, tasks)

    def test_one_original_request_adverse_complete_or_bounded_failure_only(self):
        prepared, receipts, tasks = fixtures(); task = tasks["t19720"]
        expected = entry.expected_record(10, task, prepared["binding"])
        body = json.dumps(synthetic_record(expected, False)).encode()
        opened = []
        bodies = {"/exit": b"0\t100\ttoken-t19720\n", "/complete.json": body, "/log": b"z" * 9000}
        class MemoryPath:
            def __init__(self, value): self.value = str(value)
            def open(self, _):
                opened.append(self.value)
                return io.BytesIO(bodies[self.value])
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), socket=SimpleNamespace(gethostname=lambda: "node003"),
            os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008))
        def capture(code):
            output = io.StringIO()
            argv = ["capture", "node003", "t19720", "10", "/exit", "token-t19720", "/log", "/complete.json", json.dumps(expected), str(code)]
            with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
                exec(compile(entry.SOURCE, "new_five_original_capture", "exec"), {})
            return json.loads(output.getvalue())
        observed = capture(0)
        self.assertEqual(entry.decode_original(observed, 10, task, ""), body)
        self.assertEqual(opened, ["/exit", "/complete.json"])
        opened.clear(); bodies["/exit"] = b"1\t100\ttoken-t19720\n"
        failure = capture(1)
        self.assertEqual(failure["state"], "PAIR_ORIGINAL_FAILURE_LOG_ONLY")
        self.assertEqual(len(failure["log_tail"]), 4096)
        self.assertEqual(opened, ["/exit", "/log"])
        bodies["/exit"] = b"1\t100\twrong-token\n"
        with self.assertRaises(RuntimeError):
            capture(1)
        for source in (entry.SOURCE, Path(entry.__file__).read_bytes(), Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))

    def test_mechanical_merge_retains_false_without_scientific_promotion(self):
        prepared, _, tasks = fixtures(); expected = entry.expected_record(12, tasks["t19721"], prepared["binding"])
        record = synthetic_record(expected, False)
        report = entry.mechanical_summary(record, expected)
        self.assertEqual(report["state"], "REPORTED_SCALAR_ADVERSE_HOLD")
        self.assertFalse(report["comparison_passed"])
        self.assertFalse(report["right_dispatch_authorized"])
        self.assertFalse(report["independent_mathematical_acceptance"])
        self.assertIsNone(report["right_expected_count"])
        self.assertEqual(report["comparison"]["diagnostic_parent_partition"]["upper_subset_count"], 123)
        record["comparison"]["right_expected_count"] = 123
        with self.assertRaises(ValueError):
            entry.mechanical_summary(record, expected)


if __name__ == "__main__": unittest.main()
