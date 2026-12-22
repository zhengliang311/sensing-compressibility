"""Only the new WebTRIS field/rank/score-delegation bindings; no old math cases."""
import importlib.util
from pathlib import Path
import types
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/run_stage1b_webtris_fixed_basis_held_operational_20261018.py"
SPEC = importlib.util.spec_from_file_location("new_webtris_held_worker", SOURCE)
WORKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WORKER)


class EmptyCompletePath:
    def __truediv__(self, item):
        return self

    def read_text(self, **kwargs):
        return "{}"


class WebTRISDelta(unittest.TestCase):
    def test_actual_webtris_field_calendar_and_accepted_ranks(self):
        self.assertEqual(WORKER.HELD_INPUT, "held_training_model_input_centered_log1p.npy")
        self.assertEqual(WORKER.CENTER_INPUT, "analysis_center_model_input.npy")
        self.assertEqual(WORKER.MASK_INPUT, "held_training_observed.npy")
        self.assertEqual(WORKER.TICKS_INPUT, "held_training_timestamps_us.npy")
        self.assertEqual(WORKER.HELD_ROWS, 1344)
        self.assertEqual([(v["nodes"], v["fixed_k"], v["graph_task"]) for v in WORKER.FOLDS.values()],
                         [(749, 73, "t8398"), (746, 109, "t8399")])
        self.assertEqual(WORKER.FOLDS["train2w_hold2w"]["held_start"], "2024-01-15T00:00")
        self.assertEqual(WORKER.FOLDS["train4w_hold2w"]["held_stop"], "2024-02-12T00:00")

    def test_wrapper_delegates_fixed_center_and_rank_without_refit(self):
        values = [object() for _ in range(4)]
        calls = []

        def score(*args, rank):
            calls.append((args, rank))
            return dict(captured_fraction_at_fixed_K=0.4, basis_refit=False, K_reselected=False)

        scoring = types.SimpleNamespace(__file__=str(SOURCE), score_fixed_subspace=score)
        report = WORKER.score_inputs(*values, 109, scoring)
        self.assertEqual(calls, [(tuple(values), 109)])
        self.assertEqual(report["schema"], WORKER.SCHEMA)
        self.assertEqual(report["model_input_unit"], WORKER.MODEL_UNIT)
        self.assertEqual(report["centering"], "subtract_existing_fitted_analysis_center_model_input_only")
        self.assertFalse(report["basis_refit"])
        self.assertFalse(report["K_reselected"])

    def test_unaccepted_rank_stops_before_payload_loading(self):
        for view, rank in (("train2w_hold2w", 74), ("train4w_hold2w", 110)):
            with self.subTest(view=view), self.assertRaisesRegex(RuntimeError, "fixed K"):
                WORKER.read_inputs(EmptyCompletePath(), EmptyCompletePath(), view, rank, None)


if __name__ == "__main__":
    unittest.main()
