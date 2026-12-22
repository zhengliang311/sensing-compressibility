"""First exact-receipt archive fallback cases, without old scientific tests."""
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as controller


class NewTAMUArchiveDelta(unittest.TestCase):
    def test_resolves_only_missing_sole_ids_from_archive(self):
        live = {"id": "t100", "status": "running"}
        archived = {"id": "t101", "status": "done", "exit_code": 0, "cmd": "exact original command"}
        wire = "\n".join(json.dumps(item) for item in ({"id": "t999", "status": "failed"}, archived))
        with mock.patch.object(controller, "queue_tasks", return_value=[live]), \
             mock.patch("pathlib.Path.open", mock.mock_open(read_data=wire)) as opened:
            found = controller.exact_queue_records(["t100", "t101"])
        self.assertEqual(found, {"t100": live, "t101": archived})
        self.assertEqual(opened.call_count, 1)

    def test_duplicate_exact_archived_id_is_not_silently_overwritten(self):
        wire = '\n'.join(json.dumps({"id": "t101", "status": status}) for status in ("done", "failed"))
        with mock.patch.object(controller, "queue_tasks", return_value=[]), \
             mock.patch("pathlib.Path.open", mock.mock_open(read_data=wire)):
            with self.assertRaisesRegex(RuntimeError, "duplicate exact TAMU row ID in the archive"):
                controller.exact_queue_records(["t101"])


if __name__ == "__main__":
    unittest.main()
