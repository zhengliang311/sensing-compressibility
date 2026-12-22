"""First new TAMU row-coordinate/queue-before-predecessor dispatch contracts."""
from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as controller


class NewTAMUDispatchDelta(unittest.TestCase):
    def test_270_final_row_descriptors_are_disjoint_and_remote_paths_POSIX(self):
        tasks = [controller.task_description(view, controller.NODES, layer=layer, start=start)
            for view in controller.VIEWS for layer in controller.LAYERS for start in range(0, 1125, 25)]
        self.assertEqual(len(tasks), 270)
        self.assertEqual(len({task["signature"] for task in tasks}), 270)
        for view in controller.VIEWS:
            for layer in controller.LAYERS:
                coordinates = [row for item in tasks if item["view"] == view and item["layer"] == layer
                    for row in range(item["start"], item["start"] + 25)]
                self.assertEqual(coordinates, list(range(1125)))
        for item in tasks:
            self.assertNotIn("\\", item["command"])
            self.assertIn("OPENBLAS_NUM_THREADS=1", item["command"])
            self.assertEqual((item["cpu"], item["ram_mib"], item["max_auto_retry"], item["result_sync"]), (1, 4096, 0, False))
            self.assertNotIn("--result-dir", item["argv"])

    def test_unfinished_row_phase_never_consumes_merge_intent_or_session(self):
        with mock.patch.object(controller, "exact_terminal_rows", return_value=None), \
             mock.patch.object(controller, "save") as save, \
             mock.patch.object(controller.access, "KeyObservationSession") as session:
            result = controller.prepare_merges()
        self.assertEqual(result["state"], "LOCAL_TAMU_ROWS_NOT_ALL_DONE_ZERO_NO_INTENT_OR_SESSION")
        save.assert_not_called()
        session.assert_not_called()


if __name__ == "__main__":
    unittest.main()
