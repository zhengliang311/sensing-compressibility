"""Two new fixed diagnostic capture contracts; no source CSV or old test runs."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts/revision/readback_stage1b_eea_station_conflicts_once_20261021_r1.py"
spec = importlib.util.spec_from_file_location("new_two_eea_originals", PATH)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class NewTwoOriginalContracts(unittest.TestCase):
    def test_remote_reads_only_exit_and_small_complete_not_details_or_sources(self):
        key = next(iter(module.dispatch.worker.CASES))
        receipt = module.dispatch.description(key, ["node002"])
        task = dict(id=module.IDS[0], node="node002")
        complete = module.expected_complete(receipt, task)
        summary = {key: 0 for key in ("metadata_rows", "distinct_eoi_station_keys", "unique_sampling_points",
            "conflicting_station_keys", "numeric_coordinate_conflict_station_keys", "country_conflict_station_keys",
            "same_numeric_coordinates_different_text_station_keys", "sampling_points_with_multiple_eoi_keys")}
        summary.update(metadata_rows=4, distinct_eoi_station_keys=2, unique_sampling_points=4,
            no_automatic_rounding_tolerance=True, no_coordinate_selection_or_merge=True)
        complete["summary"] = summary
        opened = []
        def read_only(path, *args, **kwargs):
            name = path.as_posix(); opened.append(name)
            if name == "/exit":
                return io.BytesIO(b"0\t1\ttoken\n")
            if name == receipt["output"] + "/complete.json":
                return io.BytesIO(json.dumps(complete).encode())
            raise AssertionError("out-of-scope original opened: " + name)
        arguments = ["remote", "node002", task["id"], key, "/exit", "token", "/log", receipt["output"],
            json.dumps(module.expected_complete(receipt, task))]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", arguments), mock.patch("socket.gethostname", return_value="node002"), \
                mock.patch("os.getuid", return_value=1004, create=True), mock.patch("os.getgid", return_value=1008, create=True), \
                mock.patch.object(Path, "open", new=read_only), contextlib.redirect_stdout(output):
            exec(compile(module.SOURCE, "<two-eea-originals>", "exec"), {})
        observed = json.loads(output.getvalue())
        self.assertEqual(observed["state"], "EEA_DIAGNOSTIC_SMALL_ORIGINAL_CAPTURED_ONLY")
        self.assertFalse(observed["source_csv_header_values_or_details_read"])
        self.assertEqual(len(opened), 2)

    def test_fixed_two_ids_cached_gate_and_python310_ast(self):
        receipts = module.dispatch.load("receipts")
        self.assertEqual(tuple(row["task_id"] for row in receipts), ("t18101", "t18102"))
        records = {row["task_id"]: dict(id=row["task_id"], signature=row["signature"], cmd=row["command"],
            cwd=module.dispatch.ROOT, status="running", exit_code=None) for row in receipts}
        with mock.patch.object(module.dispatch.records, "exact_queue_records", return_value=records), \
                mock.patch.object(module.dispatch.access, "KeyObservationSession", side_effect=AssertionError("unexpected Session")):
            self.assertIsNone(module.candidates())
            self.assertEqual(module.run()["state"], "TWO_EEA_DIAGNOSTICS_NOT_TERMINAL_NO_SESSION")
        ast.parse(PATH.read_text(), feature_version=(3, 10)); ast.parse(module.SOURCE, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
