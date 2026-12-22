"""First RAM contracts for the sole new midpoint small-original consumer."""
import ast
import base64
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
import readback_stage1_v10k_seq18_midpoint_t19682_once_20261023_r1 as reader


def fixture():
    config = json.loads(reader.dispatch.CONFIG.read_text(encoding="utf-8"))
    expected = reader.expected_complete(config, "node003")
    maximum, boundary, right = config["accepted_lower"]["eigenvalue_max"], .96875, .96881
    midpoint = dict(boundary=boundary, boundary_exclusion=1e-8, accepted_lower_max=maximum,
        historical_left_neighbor=maximum + 1e-11, historical_right_neighbor=right,
        accepted_left_gap=boundary - maximum, historical_left_gap=boundary - maximum - 1e-11,
        historical_right_gap=right - boundary, actual_shared_gap=right - maximum,
        near_start_count=0, near_midpoint_count=0, geometry_passed=True)
    partition = dict(interval=[.95, .975], parent_count=464, below_0_9625_count=219,
        lower_subset_count=119, upper_subset_count=126, failed_parent_interval_observed_count=245,
        failed_task_t13492_count243_is_expected_count=False, count_difference_from243=2,
        historical_parent_residual_max=2e-7)
    match = dict(accepted_count=119, diagnostic_count=119, counts_match=True, count_difference=0,
        spectral_match_max_abs=1e-10, modal_match_max_abs=1e-7, comparison_passed=True)
    comparison = dict(comparison_passed=True,
        disposition="NEW_LOWER_PARENT_SCALAR_AND_MIDPOINT_PASS_PENDING_INDEPENDENT_ACCEPTANCE",
        lower_to_historical_parent_subset=match, diagnostic_parent_partition=partition, midpoint=midpoint,
        accepted_lower_count=119, new_per_mode_comparisons=1, diagnostic_upper_count_is_completeness_witness=False,
        upper_expected_count=None, upper_boundary_numerically_eligible=True, upper_ready_or_submitted=False,
        historical_parent_or_failed_t13492_accepted=False, full_stage1_or_energy_promoted=False)
    record = dict(expected, start_resources=dict(cpu=1, affinity_cpu_count=192,
        mem_available_kib=200000000, virtual_limit_bytes=1073741824), comparison=comparison, comparison_passed=True)
    return config, expected, record


class NewSmallConsumerContracts(unittest.TestCase):
    def test_fixed_task_terminal_gate_and_bounded_original(self):
        item = reader.dispatch.task(["node003"])
        prepared = dict(state="MIDPOINT_SCALAR_PREPARED_NOT_SUBMITTED", tasks=[item])
        receipt = dict(item, task_id="t19682", state="MIDPOINT_SCALAR_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        task = dict(id="t19682", signature=item["signature"], cmd=item["command"], cwd=reader.dispatch.ROOT,
            cpu_cores=1, ram_mb=1024, max_auto_retry=0, status="running", node="node003")
        self.assertIsNone(reader.bind_candidate(prepared, receipt, task))
        task.update(status="done", exit_code=0, exit_status_path="/tmp/exact-exit", exit_status_token="fixed-token", log_path="/tmp/exact-log")
        self.assertEqual(reader.bind_candidate(prepared, receipt, task), (item, task))
        bad = dict(task, cmd="another command")
        with self.assertRaises(RuntimeError):
            reader.bind_candidate(prepared, receipt, bad)
        _, _, record = fixture(); body = json.dumps(record).encode()
        capture = dict(state="MIDPOINT_SMALL_ORIGINAL_CAPTURED_PENDING_SCALAR_QUALIFICATION", task_id="t19682",
            node="node003", original_exit_code=0, original_exit_token_matches=True, remote_path=reader.REMOTE_COMPLETE,
            complete_read=True, bytes=len(body), data_base64=base64.b64encode(body).decode())
        self.assertEqual(reader.decode_original(capture, "node003"), body)
        with self.assertRaises(ValueError):
            reader.decode_original(dict(capture, remote_path=reader.REMOTE_COMPLETE + ".npz"), "node003")

    def test_scalar_agreement_adverse_and_no_forced_right_count(self):
        config, expected, record = fixture()
        passed = reader.qualify_scalar(record, expected, config)
        self.assertTrue(passed["comparison_passed"])
        self.assertEqual(passed["actual_diagnostic_partition"]["upper_subset_count"], 126)
        self.assertIsNone(passed["upper_expected_count"])
        self.assertFalse(passed["upper_dispatch_authorized"])
        adverse = deepcopy(record)
        adverse["comparison"]["lower_to_historical_parent_subset"].update(modal_match_max_abs=2e-6, comparison_passed=False)
        adverse["comparison"].update(comparison_passed=False, disposition="SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD", upper_boundary_numerically_eligible=False)
        adverse["comparison_passed"] = False
        held = reader.qualify_scalar(adverse, expected, config)
        self.assertEqual(held["state"], "MIDPOINT_SCALAR_ADVERSE_RESULT_HOLD")
        inconsistent = deepcopy(record); inconsistent["comparison"]["midpoint"]["actual_shared_gap"] += 1e-4
        with self.assertRaises(ValueError):
            reader.qualify_scalar(inconsistent, expected, config)
        mismatch = deepcopy(adverse)
        mismatch["comparison"]["lower_to_historical_parent_subset"].update(diagnostic_count=118, counts_match=False,
            count_difference=1, spectral_match_max_abs=None, modal_match_max_abs=None)
        mismatch["comparison"]["diagnostic_parent_partition"].update(parent_count=463, lower_subset_count=118,
            failed_parent_interval_observed_count=244, count_difference_from243=1)
        self.assertFalse(reader.qualify_scalar(mismatch, expected, config)["comparison_passed"])

    def test_failure_source_reads_only_original_exit_and_four_kib_tail(self):
        opened = []
        bodies = {"/tmp/exit": b"1\t100\tfixed-token\n", "/tmp/log": b"x" * 9000}
        class MemoryPath:
            def __init__(self, value):
                self.value = str(value)
            def open(self, mode):
                opened.append(self.value)
                if self.value not in bodies:
                    raise AssertionError("failed worker complete or arrays must not be opened")
                return io.BytesIO(bodies[self.value])
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath),
            os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008),
            socket=SimpleNamespace(gethostname=lambda: "node003"))
        output = io.StringIO()
        argv = ["capture", "node003", "t19682", "/tmp/exit", "fixed-token", "/tmp/log", reader.REMOTE_COMPLETE, "{}", "1"]
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
            exec(compile(reader.SOURCE, "new_midpoint_readback_source", "exec"), {})
        observed = json.loads(output.getvalue())
        self.assertEqual(opened, ["/tmp/exit", "/tmp/log"])
        self.assertEqual(len(observed["log_tail"]), 4096)
        self.assertFalse(observed["complete_read"])
        self.assertEqual(observed["original_exit_code"], 1)
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        ast.parse(Path(reader.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(Path(__file__).read_bytes(), feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
