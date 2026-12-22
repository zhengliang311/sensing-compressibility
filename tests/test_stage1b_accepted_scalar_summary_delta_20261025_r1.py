"""Only new metadata layout/axis separation; no original numerical tests."""
import ast
import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts/revision/materialize_stage1b_accepted_scalar_summary_once_20261025_r1.py"
spec = importlib.util.spec_from_file_location("new_scalar_layout", PATH)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def fixture():
    panels = {}
    for panel, n in (("old_eight_fold_followup_separate", 8), ("new_three_fold_followup_separate", 3)):
        panels[panel] = [dict(panel=panel, case=panel + str(i), family="pems_l0", view="inner",
            N=320, K=33, main_fraction=.95, time_null_fraction=.26, delta=.69, observed_coverage=.49) for i in range(n)]
    values = {key: dict(state=value) for key, value in m.STATES.items()}
    values["time_merge"] = dict(panels=panels)
    values["time_acceptance"]["limits"] = ["conditional only"]
    values["single"].update(coordinates=54, old_eight_fold_panel=dict(adverse=6), new_three_fold_panel=dict(adverse=0), limitations="originalK only")
    values["dropout"].update(prescribed_coordinate_count=54, positive_delta=33, negative_delta=21, zero_delta=0,
        old_eight_fold_panel=dict(positive=24, negative=16), new_three_fold_panel=dict(positive=9, negative=5),
        delta_definition="main minus dropout", limitations="not causal")
    values["ranking"]["results"] = [dict(case="pems_l0", N=303, K=23, minimum_seed_singular_value=.22)]
    return dict(sources=dict(m.FILES), values=values)


class NewLayout(unittest.TestCase):
    def test_original_scalars_and_full_training_axis_stay_separate(self):
        wire = fixture(); before = copy.deepcopy(wire); report = m.materialize(wire)
        self.assertEqual(wire, before)
        self.assertEqual([len(rows) for rows in report["separate_held_fold_panels"].values()], [8, 3])
        self.assertEqual(report["separate_held_fold_panels"]["new_three_fold_followup_separate"][0]["N"], 320)
        self.assertEqual(report["full_training_ranking_seed_diagnostics_separate_from_held_folds"][0]["N"], 303)
        self.assertEqual(report["fixed_weight_dropout"]["negative_delta"], 21)
        self.assertFalse(report["differences_ratios_averages_or_pvalues_computed"])
        self.assertFalse(report["new_scientific_inference"])

    def test_changed_panel_or_reference_stops_and_source_is_python310(self):
        wire = fixture(); wire["values"]["time_merge"]["panels"]["new_three_fold_followup_separate"][0]["panel"] = "old_eight_fold_followup_separate"
        with self.assertRaises(ValueError):m.materialize(wire)
        wire = fixture(); wire["sources"]["ranking"] = "another-ranking.json"
        with self.assertRaises(ValueError):m.materialize(wire)
        ast.parse(PATH.read_text(encoding="utf-8"), feature_version=(3, 10))
        ast.parse(m.source(), feature_version=(3, 10))


if __name__ == "__main__":unittest.main()
