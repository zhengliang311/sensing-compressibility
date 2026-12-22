"""Only new actual-receipt and18/30metadata-coverage branches; RAM fixtures."""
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
PATH = ROOT / "scripts/revision/readback_stage1b_eea_conflict_subset_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("new_actual_subset_readback", PATH)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class NewSubsetReadbackContracts(unittest.TestCase):
    def fixtures(self, terminal=True):
        descriptions = [module.dispatch.description(key, ["node005"]) for key in module.dispatch.worker.CASES]
        # Synthetic test IDs only: production candidates bind their real receipts.
        receipts = [dict(row, task_id=task_id, state="NEW_EEA_CONFLICT_SUBSET_SUBMITTED_ONLY", scientific_acceptance=False)
                    for row, task_id in zip(descriptions, ("t91001", "t91003"))]
        prepared = dict(state="TWO_EEA_CONFLICT_SUBSETS_PREPARED_NOT_SUBMITTED", allowed_nodes=["node005"], tasks=descriptions)
        tasks = {row["task_id"]: dict(id=row["task_id"], signature=row["signature"], cmd=row["command"], cwd=module.dispatch.ROOT,
            status="done" if terminal else "running", exit_code=0 if terminal else None, node="node005",
            exit_status_path="/exit", exit_status_token="token", log_path="/log") for row in receipts}
        return receipts, prepared, tasks

    def test_actual_receipt_ids_not_guessed_and_nonterminal_never_opens_session(self):
        receipts, prepared, tasks = self.fixtures()
        with mock.patch.object(module.dispatch, "load", side_effect=lambda label: receipts if label == "receipts" else prepared), \
                mock.patch.object(module.dispatch.records, "exact_queue_records", return_value=tasks) as cached:
            selected = module.candidates()
        self.assertEqual([task["id"] for _, task in selected], ["t91001", "t91003"])
        cached.assert_called_once_with(["t91001", "t91003"])
        receipts, prepared, tasks = self.fixtures(False)
        with mock.patch.object(module.dispatch, "load", side_effect=lambda label: receipts if label == "receipts" else prepared), \
                mock.patch.object(module.dispatch.records, "exact_queue_records", return_value=tasks), \
                mock.patch.object(Path, "exists", return_value=False), \
                mock.patch.object(module.dispatch.access, "KeyObservationSession", side_effect=AssertionError("unexpected Session")):
            self.assertEqual(module.run()["state"], "TWO_EEA_SUBSETS_NOT_TERMINAL_NO_SESSION")

    def test_remote_complete_covers18keys_three_sources_without_reading_subset(self):
        receipts, _, tasks = self.fixtures(); receipt = receipts[0]; task = tasks[receipt["task_id"]]
        expected = module.expected_complete(receipt, task)
        complete = dict(expected, retained_rows_by_manifest=dict(rawdata_links=18, series_manifest=18, download_manifest=18),
            all_retained_source_rows=54, station_evidence=[dict(eoi="synthetic" + str(index), retained_source_rows=3,
                distinct_metadata_evidence_rows=1, coordinate_variants_all=1, coordinate_variants_not_excluded=1,
                period_evidence=dict(TRAINING_OVERLAP_NOT_EXCLUDED_HISTORY_UNVERIFIED=1)) for index in range(18)])
        opened = []
        def source_open(path, *args, **kwargs):
            name = path.as_posix(); opened.append(name)
            if name == "/exit":
                return io.BytesIO(b"0\t1\ttoken\n")
            if name == receipt["output"] + "/complete.json":
                return io.BytesIO(json.dumps(complete).encode())
            raise AssertionError("out-of-scope file opened: " + name)
        arguments = ["remote", task["node"], task["id"], receipt["key"], "/exit", "token", "/log", receipt["output"], json.dumps(expected)]
        def capture():
            output = io.StringIO()
            with mock.patch.object(sys, "argv", arguments), mock.patch("socket.gethostname", return_value="node005"), \
                    mock.patch("os.getuid", return_value=1004, create=True), mock.patch("os.getgid", return_value=1008, create=True), \
                    mock.patch.object(Path, "open", new=source_open), contextlib.redirect_stdout(output):
                exec(compile(module.SOURCE, "<new-subset-readback>", "exec"), {})
            return json.loads(output.getvalue())
        self.assertEqual(capture()["state"], "EEA_SUBSET_SMALL_ORIGINAL_CAPTURED_ONLY")
        self.assertEqual(len(opened), 2)
        complete["all_retained_source_rows"] = 53
        with self.assertRaisesRegex(RuntimeError, "row total"):
            capture()
        ast.parse(PATH.read_text(), feature_version=(3, 10)); ast.parse(module.SOURCE, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
