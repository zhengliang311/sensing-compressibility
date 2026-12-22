"""New local resolver wiring only; no old tests, remote calls or row science."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as dispatch


class NewOriginalSuccessResolver(unittest.TestCase):
    def test_qualified_original_node_token_is_used_without_mutating_failed_cache(self):
        receipts = dispatch.load("row_receipts")
        prepared = dispatch.load("prepared_rows")
        qualification = json.loads((dispatch.LOCAL / dispatch.FAILED_LAUNCH_QUALIFICATION).read_text())
        effective = {row["task_id"]: row for row in qualification["effective_rows"]}
        tasks = {}
        for receipt, description in zip(receipts, prepared["tasks"]):
            tasks[receipt["task_id"]] = dict(id=receipt["task_id"], status="done", exit_code=0,
                node="node003", signature=description["signature"], cmd=description["command"],
                cwd=dispatch.ROOT, exit_status_path="/original/current/exit", exit_status_token="current-token")
            if receipt["task_id"] in effective:
                tasks[receipt["task_id"]].update(status="failed", exit_code=1)
        before = copy.deepcopy(tasks)
        with patch.object(dispatch, "exact_queue_records", return_value=tasks):
            rows = dispatch.exact_terminal_rows()
        self.assertEqual(len(rows), 270)
        self.assertEqual(tasks, before)
        self.assertEqual([len([row for row in rows if row["view"] == view]) for view in dispatch.VIEWS], [90, 90, 90])
        for row in rows:
            if row["task_id"] in effective:
                for key in ("node", "exit_status_path", "exit_status_token"):
                    self.assertEqual(row[key], effective[row["task_id"]][key])

    def test_effective_identity_must_match_actual_retained_capture(self):
        qualification = json.loads((dispatch.LOCAL / dispatch.FAILED_LAUNCH_QUALIFICATION).read_text())
        observed = json.loads((dispatch.LOCAL / dispatch.FAILED_LAUNCH_RECONCILIATION).read_text())
        failed_ids = {row["task_id"] for row in qualification["effective_rows"]}
        qualification["effective_rows"][0]["exit_status_token"] = "unobserved-token"
        def read(path, *args, **kwargs):
            return json.dumps(qualification if path.name == Path(dispatch.FAILED_LAUNCH_QUALIFICATION).name else observed)
        with patch.object(Path, "read_text", read), self.assertRaisesRegex(RuntimeError, "retained capture"):
            dispatch.qualified_original_failed_rows(failed_ids)


if __name__ == "__main__":
    unittest.main()
