"""FIRST new in-memory cases of adopted fixed-stream selection; no raw files."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import stage1b_epa_88101_shared_training_source_20261031_r1 as worker
import stage1b_epa_training_source_semantics_20261022_r1 as original
import prepare_submit_stage1b_epa_88101_shared_training_source_once_20261031_r1 as dispatch


def key(site, poc="1", state="06"):
    return (state, "001", site, "88101", poc, "Micrograms/cubic meter (LC)")


class PrimaryStreamTests(unittest.TestCase):
    def test_fit_only_unique_winner_keeps_raw_negative_zero_and_center(self):
        values = np.full((9, 3), np.nan)
        values[:4, 0] = [-2., 0., 2., 4.]
        values[:3, 1] = [10., 11., 12.]
        values[:4, 2] = [1., 2., 3., 4.]
        values[4:, 0] = 999.
        values[4:, 1] = 10000.
        before = values.copy()
        selected, columns, center, scale = worker.select_view(values,
            [key("0001"), key("0001", "2"), key("0002", state="48")], fit_stop=4, state_codes=worker.WEST, np=np)
        self.assertEqual(columns.tolist(), [0])
        self.assertEqual(center.tolist(), [1.])
        self.assertAlmostEqual(scale[0], np.sqrt(5.))
        self.assertEqual(selected["selected"][0]["fitting_observed_hours"], 4)
        np.testing.assert_equal(values, before)

    def test_eligibility_precedes_coverage_and_ties_do_not_pick_POC_number(self):
        values = np.full((2000, 4), np.nan)
        # Higher availability has a real721-hour gap and must not defeat a valid lower stream.
        values[721:, 0] = 1.
        values[::2, 1] = 2.
        values[::2, 2] = 3.
        values[::2, 3] = 4.
        selected, columns, center, _ = worker.select_view(values,
            [key("0001", "1"), key("0001", "2"), key("0002", "1"), key("0002", "9")],
            fit_stop=2000, state_codes=None, np=np)
        self.assertEqual(columns.tolist(), [1])
        self.assertEqual(center.tolist(), [2.])
        self.assertEqual(selected["stream_coverage_gap"][0]["longest_fitting_missing_hours"], 721)
        self.assertFalse(selected["stream_coverage_gap"][0]["coverage_gap_eligible"])
        self.assertEqual(selected["tied_sites"][0]["source_columns"], [2, 3])
        self.assertEqual(worker.longest_gap(np.array([False, False, True, False]), np=np), 2)

    def test_fixed_recorded_primary_input_and_four_fit_contract(self):
        config = json.loads((LOCAL / "configs" / (worker.NAME + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(config["primary_inputs"], [dict(case="88101_" + str(year), **original.input_spec("88101_" + str(year))) for year in (2018, 2019, 2020, 2021)])
        self.assertEqual(config["fitting_views"], {name: dict(fitting_rows=first, held_stop_rows=last) for name, (first, last) in worker.FITS.items()})
        self.assertEqual(worker.CONFIG, worker.NAME + ".json")
        self.assertEqual(config["ties"], "NOT_SELECTED")
        self.assertFalse(config["geographic_boundary_claimed"])
        self.assertEqual(config["resource_proposal"]["ram_mib"], worker.MEMORY_BYTES // 1024**2)
        ast.parse(Path(worker.__file__).read_bytes(), feature_version=(3, 10))

    def test_fixed_single_source_task_and_Result_retained_before_incomplete_parse(self):
        config = dispatch.definition()
        task = dispatch.task(["node003"])
        self.assertEqual(len(dispatch.source_inputs(config)), 5)
        self.assertEqual(task["cpu_cores"], 1)
        self.assertEqual(task["ram_mib"], 8192)
        self.assertEqual(task["max_auto_retry"], 0)
        self.assertFalse(task["result_sync"])
        self.assertIn("timeout 7200s", task["command"])
        self.assertEqual(task["argv"][task["argv"].index("--ram-mb") + 1], "8192")
        self.assertEqual(config["dispatch"]["signature"], dispatch.SIGNATURE)
        self.assertEqual(config["dispatch"]["entry"], str(worker.SNAPSHOT.relative_to(worker.ROOT) / (worker.NAME + ".py")) + " --write")
        for source in (Path(dispatch.__file__).read_bytes(), dispatch.INSTALL, dispatch.INPUT_STAT, dispatch.NODE):
            ast.parse(source, feature_version=(3, 10))
        reply = SimpleNamespace(returncode=2, stdout="retained incomplete Result", stderr="")
        with patch.object(dispatch, "save") as save, patch.object(dispatch.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later action/reconnect/replay"):
                dispatch.retain("one_result", reply, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], reply.stdout)
            loads.assert_not_called()


if __name__ == "__main__":
    unittest.main()
