"""First new two-parameter collector contracts, using only RAM fixtures."""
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
import readback_stage1b_epa_cross_archive_overlap_once_20261025_r1 as entry


def fixtures():
    nodes = ["node002", "node003"]
    items = [entry.dispatch.description(parameter, nodes) for parameter, _ in entry.FIXED]
    prepared = dict(state="TWO_EPA_OVERLAP_DIAGNOSTICS_PREPARED_NOT_SUBMITTED", tasks=items)
    receipts = [dict(item, state="NEW_EPA_OVERLAP_DIAGNOSTIC_SUBMITTED_ONLY", scientific_acceptance=False, task_id=task)
        for item, (_, task) in zip(items, entry.FIXED)]
    queued = {task: dict(id=task, signature=item["signature"], cmd=item["command"], cwd=entry.dispatch.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0, status="done", exit_code=0,
        node="node003", exit_status_path="/tmp/exit_" + task, exit_status_token="token_" + task, log_path="/tmp/log_" + task)
        for item, (_, task) in zip(items, entry.FIXED)}
    return prepared, receipts, queued


def summary(parameter, task, output):
    expected = entry.expected_record(parameter, task, output)
    per_file = []
    for year in entry.dispatch.worker.YEARS:
        calendar = entry.dispatch.worker.CALENDARS[f"{parameter}_{year}"]
        counts = dict(source_rows=sum(calendar.values()), invalid_gmt_rows=0,
            training_gmt_rows=sum(n for actual, n in calendar.items() if actual in entry.dispatch.worker.YEARS),
            outside_training_gmt_rows=sum(n for actual, n in calendar.items() if actual not in entry.dispatch.worker.YEARS),
            non_hour_training_gmt_rows=4052 if (parameter, year) == ("88101", 2021) else 0,
            parameter_mismatch_rows=0, missing_site_code_rows=0)
        per_file.append(dict(case=f"{parameter}_{year}", source_row_counts=counts,
            parsed_gmt_calendar_year_row_counts={str(k): v for k, v in calendar.items()}))
    return dict(expected, runtime=dict(python="3.10.14", numpy="2.1.3", pandas="observed-reader-version",
        executable=entry.dispatch.worker.original.PYTHON.as_posix()), per_file=per_file,
        retained_candidate_keys=3, unmatched_foreign_candidate_keys=1, cross_archive_keys=2,
        cross_archive_rows=5, cross_archive_additional_rows=3,
        cross_archive_key_categories=dict(identical_measurement_literal=1, finite_decimal_conflict=1),
        archive_pair_key_counts={"2018:2019": 2}, cross_archive_negative_finite_rows=1,
        cross_archive_zero_finite_rows=2, elapsed_seconds=1.5), expected


class NewEPACollectorDelta(unittest.TestCase):
    def test_exact_native_task_commands_and_both_terminal_gate(self):
        prepared, receipts, queued = fixtures()
        self.assertEqual(len(entry.bind_candidates(prepared, receipts, queued)), 2)
        waiting = deepcopy(queued); waiting["t19718"]["status"] = "running"
        self.assertIsNone(entry.bind_candidates(prepared, receipts, waiting))
        broken = deepcopy(queued); broken["t19719"]["cpu_cores"] = 2
        with self.assertRaises(RuntimeError): entry.bind_candidates(prepared, receipts, broken)
        broken = deepcopy(receipts); broken.reverse()
        with self.assertRaises(RuntimeError): entry.bind_candidates(prepared, broken, queued)
        broken = deepcopy(queued); broken["t19719"]["exit_status_token"] = ""
        with self.assertRaises(RuntimeError): entry.bind_candidates(prepared, receipts, broken)

    def test_actual_report_shape_preserves_conflicts_without_parameter_pooling(self):
        _, receipts, queued = fixtures()
        results = []
        for (parameter, task_id), receipt in zip(entry.FIXED, receipts):
            value, expected = summary(parameter, queued[task_id], receipt["output"])
            result = entry.qualify_record(value, expected); results.append(result)
            self.assertEqual(result["cross_archive_key_categories"]["finite_decimal_conflict"], 1)
            self.assertFalse(result["training_source_accepted"])
            self.assertEqual(result["accepted_foreign_training_rows"], 14899 if parameter == "88101" else 5802)
            for key, bad in (("cross_archive_additional_rows", 4), ("unmatched_foreign_candidate_keys", 0), ("launch_token", "wrong")):
                broken = deepcopy(value); broken[key] = bad
                with self.assertRaises(ValueError): entry.qualify_record(broken, expected)
            broken = deepcopy(value); broken["per_file"][0]["source_row_counts"]["invalid_gmt_rows"] = 1
            with self.assertRaises(ValueError): entry.qualify_record(broken, expected)
        self.assertEqual([row["parameter"] for row in results], ["88101", "88502"])
        self.assertNotEqual(results[0]["detail_server_only"], results[1]["detail_server_only"])

    def test_embedded_small_original_and_failure_scope_python310_ast(self):
        _, receipts, queued = fixtures()
        task = queued["t19718"]; output_path = receipts[0]["output"]
        value, expected = summary("88101", task, output_path)
        body = json.dumps(value, sort_keys=True).encode(); exit_path = task["exit_status_path"]
        complete_path = output_path + "/complete.json"; log_path = task["log_path"]
        bodies = {exit_path: b"0\t100\ttoken_t19718\n", complete_path: body, log_path: b"z" * 9000}
        opened = []
        class MemoryPath:
            def __init__(self, name): self.name = str(name)
            def __truediv__(self, name): return MemoryPath(self.name + "/" + str(name))
            def __str__(self): return self.name
            def open(self, mode): opened.append(self.name); return io.BytesIO(bodies[self.name])
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008),
            socket=SimpleNamespace(gethostname=lambda: "node003"))
        def capture(code):
            argv = ["capture", "node003", "t19718", "88101", exit_path, task["exit_status_token"], log_path,
                output_path, json.dumps(expected), str(code)]
            stream = io.StringIO()
            with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(stream):
                exec(compile(entry.SOURCE, "new_epa_overlap_readback", "exec"), {})
            return json.loads(stream.getvalue())
        observed = capture(0)
        self.assertEqual(entry.decode_original(observed, "88101", task, output_path), body)
        self.assertEqual(opened, [exit_path, complete_path])
        self.assertFalse(observed["arrays_zip_or_details_read"])
        opened.clear(); bodies[exit_path] = b"1\t100\ttoken_t19718\n"
        observed = capture(1)
        self.assertEqual(observed["state"], "EPA_OVERLAP_ORIGINAL_FAILURE_LOG_ONLY")
        self.assertEqual(len(observed["log_tail"]), 4096)
        self.assertEqual(opened, [exit_path, log_path])
        bodies[exit_path] = b"1\t100\twrong-token\n"; opened.clear()
        with self.assertRaises(RuntimeError): capture(1)
        self.assertEqual(opened, [exit_path])
        for source in (entry.SOURCE, Path(entry.__file__).read_bytes(), Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
