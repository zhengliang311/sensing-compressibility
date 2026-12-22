"""Two focused new contracts: actual command extraction and row reuse decision."""
import ast
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import reconcile_stage1b_tamu_failed_launches_once_20261019 as rec


class NewReconciliationDelta(unittest.TestCase):
    def test_command_identity_is_recorded_not_inferred_from_retry_count(self):
        self.assertIsNone(rec.extract_command_identity("banner exchange timed out; attempt 2", "t9949"))
        command = ("sudo -n /usr/bin/ssh node006 export SCHEDULEURM_LAUNCH_TOKEN=179:2:3; "
                   "exec 9>/tmp/scheduleurm_exit_t9949_abcdef.status.launch.lock; "
                   "cat /tmp/scheduleurm_exit_t9949_abcdef.status.launch")
        self.assertEqual(rec.extract_command_identity(command, "t9949"), dict(node="node006",
            exit_status_token="179:2:3", exit_status_path="/tmp/scheduleurm_exit_t9949_abcdef.status"))
        ast.parse(rec.SOURCE, feature_version=(3, 10))

    def test_reuse_requires_exit_zero_and_exact_complete_coordinate(self):
        row = dict(task_id="t9949", node="node006", view="train_janfeb_hold_marapr", layer="mi", start=225,
            original_exit_code=0, original_exit_token_matches=True,
            payload_metadata=dict(is_file=True, bytes=100, path="/recorded/target_rows.npz"))
        row["complete"] = dict(schema=rec.dispatch.SCHEMA, state="FINAL_ALL_PAIR_TARGET_ROWS_PUBLISHED_ONLY",
            view=row["view"], layer="mi", target_start=225, target_stop=250, target_count=25,
            physical_node_count=1125, scheduler_task_id="t9949", node="node006", uid=1004, gid=1008,
            source_unit="MW", fitting_rows=1440, all_fitting_rows_used=True,
            all_feature_columns_in_original_order=True, no_pilot_or_discarded_calibration=True,
            global_symmetry_or_topk_applied=False, held_block_read=False, validation_or_future_read=False,
            weight_shape=[25, 1125], payload="/recorded/target_rows.npz")
        self.assertTrue(rec.reusable_publication(row))
        row["complete"]["node"] = "node004"
        self.assertFalse(rec.reusable_publication(row))
        row["complete"]["node"] = "node006"
        row["original_exit_code"] = 1
        self.assertFalse(rec.reusable_publication(row))


if __name__ == "__main__":
    unittest.main()
