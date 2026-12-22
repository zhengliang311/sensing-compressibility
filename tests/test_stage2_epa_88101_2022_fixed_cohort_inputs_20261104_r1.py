"""FIRST3 fixed-cohort input contracts; synthetic frames only, no real source."""
import ast
import base64
import importlib.util
import json
from pathlib import Path
import re
import sys
import unittest
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1 as worker


def normalize(value):
    return re.sub(r"[^0-9a-zA-Z]+", "_", value.strip().lower()).strip("_")


KEY = ("06", "001", "0001", "88101", "1", "Micrograms/cubic meter (LC)")


def frame(rows):
    return pd.DataFrame([dict(zip(worker.KEY_FIELDS, key), date_gmt=date, time_gmt=time,
        sample_measurement=value) for key, date, time, value in rows])


class FirstFixed2022Contracts(unittest.TestCase):
    def test_first_new_binding_posix_two_archive_shared_pass_and_wire(self):
        config_path = ROOT / "configs" / (worker.NAME + ".json")
        self.assertEqual(json.loads(config_path.read_text(encoding="utf-8")), worker.binding_definition())
        config = worker.binding_definition()
        self.assertEqual([(row["year"], row["bytes"]) for row in config["archives"]], [(2021, 62926845), (2022, 69310648)])
        self.assertEqual([(row["N"], row["K_op"]) for row in config["cases"].values()], [(76, 63), (312, 272)])
        self.assertEqual(config["execution"], dict(cpu_cores=1, ram_mib=8192, timeout_seconds=7200,
            blas_threads=1, allowed_nodes=list(worker.NODES), max_auto_retry=0, result_sync=False))
        inputs = worker.source_inputs()
        self.assertEqual(len(inputs), 18)
        self.assertTrue(all(row["path"].startswith("/home/") and "\\" not in row["path"] for row in inputs.values()))
        self.assertFalse(any("2023.zip" in row["path"] or "2024.zip" in row["path"] for row in inputs.values()))
        self.assertEqual(inputs["L2_train_model_input_z"]["max_bytes"], 35064 * 312 * 8 + 512)
        bodies = [(ROOT / "scripts/revision" / (worker.NAME + ".py")).read_bytes(), config_path.read_bytes()]
        wire = json.dumps({str(i): base64.b64encode(body).decode("ascii") for i, body in enumerate(bodies)})
        self.assertLess(len(wire.encode()), 65536)
        ast.parse(bodies[0], feature_version=(3, 10))

    def test_first_target_time_and_saved_key_precede_numeric_and_duplicate_stops(self):
        other = KEY[:4] + ("2", KEY[5])
        f2021 = frame([(KEY, "2021-12-31", "23:00", "never-numeric-training"),
            (KEY, "2022-01-01", "00:00", "-2.5"), (KEY, "2022-01-01", "00:30", "never-numeric-nonhour")])
        f2022 = frame([(KEY, "2022-01-01", "02:00", "0"),
            (other, "2022-01-01", "03:00", "never-numeric-other-POC"),
            (KEY, "2023-01-01", "00:00", "never-numeric-future")])
        values, index, counts = worker.assemble_frames([(2021, f2021), (2022, f2022)], [KEY], normalize, np=np, pd=pd)
        self.assertEqual(values.shape, (8760, 1))
        self.assertEqual(values[0, index[KEY]], -2.5)
        self.assertEqual(values[2, index[KEY]], 0)
        self.assertTrue(np.isnan(values[1, index[KEY]]))
        self.assertEqual(counts["2021"]["target_nonhour_rows"], 1)
        duplicate = frame([(KEY, "2022-01-01", "00:00", "-2.5")])
        with self.assertRaisesRegex(worker.InputFailure, "duplicate"):
            worker.assemble_frames([(2021, f2021), (2022, duplicate)], [KEY], normalize, np=np, pd=pd)
        error = worker.InputFailure("duplicate", stream_key=list(KEY))
        written = []
        class Directory:
            def mkdir(self): pass
            def __truediv__(self, suffix): return suffix
        with mock.patch.object(worker, "Path", return_value=Directory()), mock.patch.object(worker, "read_training", side_effect=error), \
                mock.patch.object(worker, "write_json", side_effect=lambda path, value: written.append((path, value))):
            with self.assertRaises(worker.InputFailure):
                worker.run(np=np, pd=pd, normalize=normalize, forward_fill=None, task="t999", node="node002", resources={})
        self.assertEqual([path for path, _ in written], ["diagnostic.json"])
        self.assertFalse(written[0][1]["complete_published"])

    def test_first_fixed_training_axis_carry_and_causal_raw_mask(self):
        case = "L1__full_training"
        n = worker.CASES[case]["N"]
        ids = np.asarray(["06-001-%04d" % (i + 1) for i in range(n)], dtype="U11")
        keys = [("06", "001", "%04d" % (i + 1), "88101", "1", KEY[5]) for i in range(n)]
        selection = dict(scale="L1", view="full_training", fitting_rows=35064, held_stop_rows=None,
            selection=dict(selected=[dict(site=str(ids[i]), source_column=i, stream_key=list(keys[i]),
                coverage_gap_eligible=True) for i in range(n)]))
        manifest = dict(schema="stage1b_epa_88101_boundaries_20261101_r2", scale_id=worker.CASES[case]["scale_id"],
            source_task_id="t24652", summary=dict(case=case, retained_stations=n, train_rows=35064,
                train_last_timestamp_us=int(np.datetime64("2021-12-31T23", "us").astype(np.int64))))
        center, scale, last = np.full(n, 10.), np.full(n, 2.), np.full(n, 3.)
        saved = worker.bind_fixed_selection(case, selection, manifest, ids, np.arange(n, dtype=np.int64), center, scale, last, np=np)
        self.assertTrue(np.array_equal(saved["carry"], np.full(n, 16.)))
        spec = importlib.util.spec_from_file_location("_first_original_forward_fill", ROOT / "scripts/revision/stage1b_epa_calendar_boundary_core_20261017.py")
        math = importlib.util.module_from_spec(spec); sys.modules[spec.name] = math; spec.loader.exec_module(math)
        raw = np.full((8760, n), np.nan)
        raw[2, 0] = -2.; raw[4, 0] = 0.
        arrays = worker.materialize_case(raw, saved, math.forward_fill, np=np)
        self.assertEqual(arrays["validation_model_coordinate_z.npy"][0, 0], 3.)
        self.assertEqual(arrays["validation_model_coordinate_z.npy"][2, 0], -6.)
        self.assertEqual(arrays["validation_model_coordinate_z.npy"][3, 0], -6.)
        self.assertEqual(arrays["validation_model_coordinate_z.npy"][4, 0], -5.)
        self.assertEqual(int(arrays["validation_observed.npy"].sum()), 2)
        self.assertEqual(arrays["validation_observed.npy"].shape[1], n)
        self.assertTrue(np.isnan(arrays["validation_pm25.npy"][0, 0]))
        self.assertIs(arrays["node_ids.npy"], ids)
        wrong = dict(manifest, scale_id=worker.CASES["L2__full_training"]["scale_id"])
        with self.assertRaises(worker.InputFailure):
            worker.bind_fixed_selection(case, selection, wrong, ids, np.arange(n, dtype=np.int64), center, scale, last, np=np)


if __name__ == "__main__":
    unittest.main()
