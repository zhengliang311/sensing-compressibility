"""Only EEA binding/scope deltas; no EPA math or old scientific tests rerun."""
import ast
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, mock_open, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import run_stage1b_eea_fixed_basis_held_operational_20261018 as worker
import prepare_submit_stage1b_eea_fixed_basis_held_once_20261018 as control


class NewEEAFixedHeldDeltas(unittest.TestCase):
    def test_shared_math_is_called_at_eea_rank_and_result_schema_unit_are_explicit(self):
        scoring = types.SimpleNamespace(__file__="synthetic_existing_scoring.py", SCHEMA="unchanged_EPA_math_schema",
            score_fixed_subspace=Mock(side_effect=lambda *args, **kwargs: {"schema": "unchanged_EPA_math_schema"}))
        held, basis, center, mask = object(), object(), object(), object()
        for view, expected in zip(worker.FOLDS, (99, 100, 99)):
            result = worker.score_inputs(held, basis, center, mask, view, scoring)
            scoring.score_fixed_subspace.assert_called_with(held, basis, center, mask, rank=expected)
            self.assertEqual(result["schema"], "stage1b_eea_fixed_basis_held_operational_20261018_r1")
            self.assertEqual((result["scale_id"], result["source_unit"]), ("eea_hourly_pm25_germany_L0", "ug/m3"))
            self.assertTrue(result["protocol"]["frozen_before_first_EEA_held_score"])
            self.assertFalse(result["protocol"]["entirely_untouched_external_confirmation_claimed"])
        self.assertEqual(scoring.SCHEMA, "unchanged_EPA_math_schema")

    def test_epa_graph_schema_or_lc_unit_is_rejected_before_eea_array_access(self):
        view = "train2018_hold2019"
        complete = dict(schema="stage1b_eea_air_training_graph_20261017_r1",
            state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", scale_id=worker.SCALE_ID, view=view,
            scheduler_task_id="t7274", source_view="synthetic_eea_source", source_unit="ug/m3",
            summary=dict(physical_node_count=149, K_op=99, resolved=True))
        for key, wrong in (("schema", "stage1b_epa_air_training_graph_20261017_r1"),
                           ("source_unit", "Micrograms/cubic meter (LC)")):
            value = dict(complete, **{key: wrong})
            np = types.SimpleNamespace(load=Mock())
            with patch.object(Path, "open", mock_open(read_data=json.dumps(value))):
                with self.assertRaisesRegex(RuntimeError, "EEA graph view/K/unit/physical axis"):
                    worker.read_inputs(Path("synthetic_eea_source"), Path("synthetic_eea_graph"), view, np)
            np.load.assert_not_called()

    def test_one_new_worker_three_fixed_eea_folds_and_existing_numpy_math_only(self):
        self.assertEqual(tuple(worker.FOLDS), control.VIEWS)
        self.assertEqual([item[:2] for item in worker.FOLDS.values()], [(149, 99), (147, 100), (144, 99)])
        self.assertEqual(tuple(worker.GRAPH_TASKS.values()), ("t7274", "t7275", "t7276"))
        wire, inventory = control.build_source_batch()
        self.assertEqual([item["path"] for item in inventory], ["run_stage1b_eea_fixed_basis_held_operational_20261018.py"])
        self.assertEqual(len(json.loads(wire)), 1)
        self.assertTrue(control.SHARED_SCORING.endswith("stage1b_epa_fixed_basis_held_operational_20261017_r1"))
        imports = [alias.name for item in ast.walk(ast.parse(control.NODE_SOURCE, feature_version=(3, 10)))
                   if isinstance(item, ast.Import) for alias in item.names]
        self.assertEqual(set(imports), {"json", "os", "pathlib", "socket", "sys"})
        ast.parse(control.INSTALL_SOURCE, feature_version=(3, 10))
        for view in control.VIEWS:
            task = control.prepare_task(view, list(control.NODES))
            self.assertEqual((task["cpu_cores"], task["ram_mib"], task["max_auto_retry"]), (1, 4096, 0))
            self.assertIn(control.SNAPSHOT + ":" + control.SHARED_SCORING, task["command"])
            self.assertNotIn("--require-node", task["argv"])
            self.assertNotIn("--result-dir", task["argv"])
            self.assertNotIn("--local-result-dir", task["argv"])


if __name__ == "__main__":
    unittest.main()
