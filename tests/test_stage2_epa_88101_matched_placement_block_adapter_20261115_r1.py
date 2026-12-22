import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge


class TestPlacementBlockAdapters(unittest.TestCase):
    def test_worker_ledger_must_agree_with_original_column_declaration(self):
        views = merge.VIEWS
        ledger = [dict(coordinate_key="owned", status="computed", daily_columns=dict(zip(views, [0, 1]))),
                  dict(coordinate_key="same", status="exact_set_alias", daily_columns=None)]
        columns = [dict(coordinate_key="owned", view=view) for view in views]
        point = [dict(row, model_sse=365.0, matched_reference_sse=730.0, valid_count=1095) for row in columns]
        model = np.ones((365, 2))
        arrays = dict(day_start_us=merge.DAYS, model_sse=model, matched_reference_sse=2 * model,
                      valid_count=np.full((365, 2), 3, dtype=np.int64))
        self.assertEqual(len(merge.new_score_block(ledger, columns, point, arrays)), 2)
        with self.assertRaisesRegex(ValueError, "column order"):
            merge.new_score_block(ledger, columns[::-1], point, arrays)
        with self.assertRaisesRegex(ValueError, "duplicate pooled"):
            merge.new_score_block(ledger, columns, [*point, point[0]], arrays)

    def test_extract_only_original_sample_lmmse_view_columns(self):
        coords = [(case, budget, view) for case, budgets in merge.CASES.items()
                  for budget in budgets for view in merge.VIEWS]
        ledger = [(case, "sample_lmmse", budget, view, "available", j, "t30919")
                  for j, (case, budget, view) in enumerate(coords)]
        model = np.tile(np.arange(45, dtype=np.float64), (365, 1))
        arrays = dict(day_start_us=merge.DAYS, model_sse=model, matched_reference_sse=2 * model,
                      valid_count=np.ones(model.shape, dtype=np.int64))
        unrelated = ("L1__full_training", "tikhonov", 2, merge.VIEWS[0], "available", 44, "t30919")
        output = merge.accepted_primary_columns([*ledger, unrelated], arrays)
        self.assertEqual(len(output), 44)
        case, budget, view = coords[-1]
        np.testing.assert_array_equal(output[(merge.coordinate_key(case, merge.PRIMARY, budget), view)][0], 43.0)
        with self.assertRaisesRegex(ValueError, "do not close"):
            merge.accepted_primary_columns(ledger[:-1], arrays)


if __name__ == "__main__":
    unittest.main()
