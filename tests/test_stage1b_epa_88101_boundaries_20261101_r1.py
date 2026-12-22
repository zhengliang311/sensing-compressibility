"""FIRST new memory contracts for eight fixed primary88101 boundaries."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import stage1b_epa_88101_boundaries_20261101_r1 as worker
import stage1b_epa_calendar_boundary_core_20261017 as original_core
import prepare_submit_stage1b_epa_88101_boundaries_once_20261101_r1 as dispatch


class NewPrimaryBoundaryTests(unittest.TestCase):
    def test_saved_parameters_raw_mask_and_held_initial_state_are_preserved(self):
        raw = np.array([[np.nan, -2.], [0., np.nan], [np.nan, 0.], [-4., np.nan],
                        [np.nan, np.nan], [100., 8.], [np.nan, np.nan], [999., 999.]])
        before = raw.copy(); center, scale = np.array([10., 20.]), np.array([2., 4.])
        arrays = worker.materialize_numeric(raw, center, scale, fit_stop=4, held_stop=8,
            forward_fill=original_core.forward_fill, np=np)
        np.testing.assert_equal(arrays["train_pm25.npy"], before[:4])
        np.testing.assert_equal(arrays["train_observed.npy"], np.isfinite(before[:4]))
        np.testing.assert_equal(arrays["held_training_observed.npy"], np.isfinite(before[4:]))
        np.testing.assert_equal(arrays["train_center_pm25.npy"], center)
        np.testing.assert_equal(arrays["train_scale_pm25.npy"], scale)
        np.testing.assert_equal(arrays["train_model_input_z.npy"], [[0., -5.5], [-5., -5.5], [-5., -5.], [-7., -5.]])
        np.testing.assert_equal(arrays["held_training_model_input_z.npy"][0], [-7., -5.])
        changed = raw.copy(); changed[-1] = [-1000000., 1000000.]
        later = worker.materialize_numeric(changed, center, scale, fit_stop=4, held_stop=8,
            forward_fill=original_core.forward_fill, np=np)
        np.testing.assert_equal(arrays["held_training_model_input_z.npy"][:3], later["held_training_model_input_z.npy"][:3])
        np.testing.assert_equal(raw, before)
        full = worker.materialize_numeric(raw[:4], center, scale, fit_stop=4, held_stop=None,
            forward_fill=original_core.forward_fill, np=np)
        self.assertFalse(any("held" in name or "analysis_center" in name for name in full))

    def test_own_physical_axis_and_unique_fitting_geometry_binding(self):
        case = "L1__full_training"; target = worker.CASES[case]; n = target["N"]
        columns = np.arange(n, dtype=np.int64)
        ids = np.array(["06-001-" + str(i + 1).zfill(4) for i in range(n)], dtype="U11")
        selected = [dict(site=site, source_column=i, coverage_gap_eligible=True,
            stream_key=[*site.split("-"), "88101", "1", "Micrograms/cubic meter (LC)"]) for i, site in enumerate(ids.tolist())]
        geometry = [dict(source_column=i, state="UNIQUE_FINITE_FITTING_PAIR",
            candidates=[dict(latitude=35. + i / 1000., longitude=-120., first_fitting_hour=0)]) for i in range(n)]
        record = dict(scale=target["scale"], view=target["view"], fitting_rows=target["fitting_rows"], held_stop_rows=None,
            selection=dict(selected=selected, tied_sites=[{}] * target["tied_sites"], no_eligible_sites=["fixture"] * target["no_eligible_sites"]),
            selected_stream_coordinate_candidates=geometry)
        coords = worker.bind_selection(case, record, columns, ids, np=np)
        self.assertEqual(coords.shape, (76, 2)); self.assertEqual(coords[0].tolist(), [35., -120.])
        wrong = copy.deepcopy(record); wrong["selected_stream_coordinate_candidates"][0]["candidates"][0]["first_fitting_hour"] = 35064
        with self.assertRaisesRegex(RuntimeError, "fitting geometry"):
            worker.bind_selection(case, wrong, columns, ids, np=np)
        with self.assertRaisesRegex(RuntimeError, "physical stream mapping"):
            worker.bind_selection(case, record, columns, ids[::-1], np=np)

    def test_exact_eight_task_source_contract_ast_and_Result_retention(self):
        config = dispatch.definition()
        self.assertEqual(worker.SCALE_IDS, {"L1": "epa_hourly_pm25_west_us_L1", "L2": "epa_hourly_pm25_us_L2"})
        self.assertEqual(config["N_in_case_order"], [76, 102, 95, 84, 312, 412, 371, 335])
        self.assertEqual(len(dispatch.source_inputs()), 43)
        for case in worker.CASES:
            item = dispatch.task(case, ["node003"])
            self.assertEqual((item["cpu_cores"], item["ram_mib"], item["max_auto_retry"], item["result_sync"]), (1, 4096, 0, False))
            self.assertIn("timeout 900s", item["command"])
            self.assertEqual(len(worker.input_paths(case)), 7)
            self.assertFalse(any(path.endswith((".zip", ".csv", ".pkl")) for path in worker.input_paths(case)))
        self.assertIn("outputs=json.loads(sys.argv[3])", dispatch.INSTALL)
        self.assertIn("any(pathlib.Path(p).exists() for p in outputs)", dispatch.INSTALL)
        for source in (Path(worker.__file__).read_bytes(), Path(dispatch.__file__).read_bytes(), dispatch.INSTALL, dispatch.INPUT_STAT, dispatch.NODE):
            ast.parse(source, feature_version=(3, 10))
        members = []
        for name in dispatch.NAMES:
            body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
            members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
        self.assertLessEqual(len(json.dumps(members).encode("ascii")), 65536)
        reply = SimpleNamespace(returncode=2, stdout="new incomplete Result retained", stderr="")
        with patch.object(dispatch, "save") as save, patch.object(dispatch.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later request/reconnect/replay"):
                dispatch.retain("one", reply, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], reply.stdout); loads.assert_not_called()


if __name__ == "__main__":
    unittest.main()
