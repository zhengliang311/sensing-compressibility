"""First RAM contracts for exact-receipt terminal collection and scalar joining."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path, PurePosixPath
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_merge_stage1b_observed_slot_time_null_once_20261022_r1 as collector


class TimeNullCollectorDelta(unittest.TestCase):
    def bindings(self):
        tasks = [collector.dispatch.task(case, ["node003"]) for case in collector.dispatch.worker.CASES]
        receipts, queued = [], {}
        for index, task in enumerate(tasks):
            task_id = "t" + str(99000 + index)
            receipts.append(dict(task, task_id=task_id, state="TIME_NULL_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False))
            queued[task_id] = dict(id=task_id, signature=task["signature"], cmd=task["command"], cwd=collector.dispatch.ROOT,
                node="node003", status="done", exit_code=0, exit_status_path="/memory/" + task_id + ".exit",
                exit_status_token="memory:" + task_id, log_path="/memory/" + task_id + ".log")
        prepared = dict(state="TIME_NULL_ELIGIBLE_COORDINATES_PREPARED_NOT_SUBMITTED", held_cases=[],
            complete_coordinate_order=list(collector.dispatch.worker.CASES), tasks=tasks)
        return prepared, receipts, queued

    def test_all_cached_terminal_and_exact_receipt_identity_before_session(self):
        prepared, receipts, queued = self.bindings()
        self.assertEqual(len(collector.bind_candidates(prepared, receipts, queued)), 11)
        queued[receipts[-1]["task_id"]]["status"] = "running"
        queued[receipts[-1]["task_id"]]["exit_code"] = None
        self.assertIsNone(collector.bind_candidates(prepared, receipts, queued))
        queued[receipts[-1]["task_id"]].update(status="done", exit_code=0, node="node004")
        with self.assertRaises(RuntimeError):
            collector.bind_candidates(prepared, receipts, queued)

    def test_exact_eleven_scalar_join_preserves_panels_and_rejects_bad_arithmetic(self):
        base, _, _ = collector.dispatch.definitions()
        _, receipts, queued = self.bindings()
        expected, records = {}, []
        for receipt in receipts:
            case = receipt["case"]
            wanted = collector.expected_complete(case, queued[receipt["task_id"]], base, dict(main=.8, denominator=100.))
            n, rows = wanted["physical_nodes"], wanted["held_rows"]
            record = dict(wanted, computed_full_held_energy=100., expected_time_null_energy=70., expected_time_null_fraction=.7,
                delta_original_minus_time_null=.1, fixed_mask_mean_projection_energy=30., independent_observed_population_energy=40.,
                observed_count=n * rows, observed_count_per_node_min=rows, observed_count_per_node_max=rows,
                observed_coverage=1., zero_observed_columns=0, one_observed_columns=0, effective_temporal_variation_columns=1,
                status="identified_conditional_time_permutation_expectation")
            expected[case] = wanted; records.append(record)
        report = collector.converge(records, expected)
        self.assertEqual([len(rows) for rows in report["panels"].values()], [8, 3])
        self.assertFalse(report["averages_p_values_or_confidence_intervals_computed"])
        records[0]["expected_time_null_energy"] = 71.
        with self.assertRaises(ValueError):
            collector.converge(records, expected)
        records[0]["expected_time_null_energy"] = 70.
        records[0]["effective_temporal_variation_columns"] = 0
        records[0]["status"] = "not_identified_no_effective_temporal_variation"
        with self.assertRaises(ValueError):
            collector.converge(records, expected)
        with self.assertRaises(ValueError):
            collector.converge(records[:-1], expected)

    def test_failed_original_reads_only_exit_and_four_kib_log_not_partial_complete(self):
        opened = []
        payloads = {"/memory/exit": b"1\t100.0\tmemory-token\n", "/memory/log": b"failure-diagnostic\n" * 600}
        class MemoryInputPath:
            def __init__(self, value):
                self.value = PurePosixPath(str(value))
            def __str__(self):
                return str(self.value)
            def __truediv__(self, value):
                return MemoryInputPath(self.value / value)
            def open(self, mode):
                opened.append(str(self))
                if mode != "rb" or str(self) not in payloads:
                    raise AssertionError("failed original must never open partial complete/details/arrays")
                return io.BytesIO(payloads[str(self)])
        argv = ["memory-source", "node003", "t99000", "epa_train2018_hold2019", "/memory/exit", "memory-token", "/memory/log", "/memory/output", "{}"]
        captured = io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(patch("pathlib.Path", MemoryInputPath))
            stack.enter_context(patch("socket.gethostname", return_value="node003"))
            stack.enter_context(patch("os.getuid", return_value=1004, create=True))
            stack.enter_context(patch("os.getgid", return_value=1008, create=True))
            stack.enter_context(patch.object(sys, "argv", argv))
            with redirect_stdout(captured):
                exec(compile(collector.SOURCE, "<time-null-failed-original-RAM>", "exec"), {})
        report = json.loads(captured.getvalue())
        self.assertEqual(opened, ["/memory/exit", "/memory/log"])
        self.assertFalse(report["complete_json_read"])
        self.assertFalse(report["arrays_or_details_read"])
        self.assertEqual(len(report["original_log_tail"].encode()), 4096)
        self.assertNotIn("data_base64", report)


if __name__ == "__main__":
    unittest.main()
