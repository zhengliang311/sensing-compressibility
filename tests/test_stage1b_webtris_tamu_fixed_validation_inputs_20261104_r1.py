"""FIRST3 new fixed-window consumers; synthetic records, no server data."""
import ast
import base64
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1 as worker
import stage1b_epa_calendar_boundary_core_20261017 as fill
import stage1b_tamu_load_training_boundary_adapter_20261018 as tamu


class FirstFixedValidationConsumers(unittest.TestCase):
    def test_first_new_binding_posix_roles_and_pair_wire(self):
        path = ROOT / "configs" / (worker.NAME + ".json")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), worker.binding_definition())
        self.assertEqual(tuple(worker.CASES), ("webtris_l0", "tamu_load_l0"))
        self.assertEqual([(worker.CASES[c]["rows"], worker.CASES[c]["N"]) for c in worker.CASES], [(2016, 743), (2208, 1125)])
        self.assertEqual(worker.binding_definition()["execution"], dict(cpu_cores=1, ram_mib=4096,
            timeout_seconds=3600, blas_threads=1, allowed_nodes=list(worker.NODES), max_auto_retry=0, result_sync=False))
        for case in worker.CASES:
            inputs = worker.source_inputs(case)
            self.assertTrue(all(item["path"].startswith("/home/") and "\\" not in item["path"] for item in inputs.values()))
            self.assertEqual(worker.specification(case)["output"], (worker.OUTPUT / case).as_posix())
            self.assertNotIn("bus.csv", " ".join(item["path"] for item in inputs.values()))
        body = (ROOT / "scripts/revision" / (worker.NAME + ".py")).read_bytes()
        pair = json.dumps({"worker": base64.b64encode(body).decode(), "config": base64.b64encode(path.read_bytes()).decode()})
        self.assertLess(len(pair.encode()), 65536)
        ast.parse(body, feature_version=(3, 10))

    def test_first_webtris_target_before_value_duplicate_sum_and_saved_log_carry(self):
        def row(date, interval, value):
            return {"site_id": "10258", "Report Date": date, "Time Interval": interval, "Total Volume": value}
        records = [row("2024-02-11", "0", "never-numeric-training"),
            row("2024-02-12", "0", "2"), row("2024-02-12", "0", "3"), row("2024-02-12", "0", "not-recorded"),
            row("2024-02-12", "2", "0"), row("2024-02-12", "96", "never-numeric-invalid-interval"),
            row("2024-03-04", "0", "never-numeric-future")]
        values, facts = worker.parse_webtris_rows(records, "10258", {}, np=np, pd=pd)
        self.assertEqual(values[0], 5.)
        self.assertTrue(np.isnan(values[1]))
        self.assertEqual(values[2], 0.)
        self.assertEqual(facts["duplicate_finite_target_records_summed"], 1)
        self.assertEqual(facts["nonvalidation_date_rows_ignored"], 2)
        raw = np.full((2016, 743), np.nan); raw[:, 0] = values
        saved = dict(ids=np.asarray([str(i) for i in range(743)], dtype="U"), center=np.ones(743), carry=np.full(743, 2.))
        arrays = worker.materialize("webtris_l0", raw, saved, fill.forward_fill, np=np)
        model = arrays["validation_model_input_centered_log1p.npy"]
        self.assertAlmostEqual(model[0, 0], np.log1p(5.) - 1.)
        self.assertEqual(model[1, 0], model[0, 0])
        self.assertEqual(model[2, 0], -1.)
        self.assertEqual(model[0, 1], 1.)
        self.assertEqual(int(arrays["validation_observed.npy"].sum()), 2)
        self.assertTrue(np.isnan(arrays["validation_volume.npy"][1, 0]))
        self.assertEqual(arrays["validation_timestamps_us.npy"][-1], np.datetime64("2024-03-03T23:45", "us").astype(np.int64))

    def test_first_tamu_validation_only_numeric_complete_contributions_and_future_stop(self):
        #1350 contributions,1125 buses,180 multi-contribution buses, maximum5.
        buses = list(range(1, 1126)) + [b for b in range(1, 16) for _ in range(4)] + list(range(16, 181))
        seen = {}; loads = []
        for bus in buses:
            seen[bus] = seen.get(bus, 0) + 1; loads.append(seen[bus])
        labels = ["Date", "Time", "Num Load", "Total MW Load", "Total Mvar Load"] + [
            "Bus %d #%d MW" % pair for pair in zip(buses, loads)] + [""]
        def rows():
            yield [""] * 1356; yield labels
            for index in range(6576):
                date = datetime(2016, 1, 1) + timedelta(hours=index)
                if index < 4368: cells = ["never-numeric-training"] * 1350
                else:
                    cells = ["0" if index == 4370 else "1"] * 1350
                    if index == 4368: cells[0] = "missing"
                    if index == 4369: cells[0] = "-1"
                yield [date.strftime("%m/%d/%Y"), date.strftime("%I:%M:%S %p"), "", "", ""] + cells + [""]
            raise AssertionError("future row must not be requested")
        bus_ids, load_ids = np.asarray(buses, dtype=np.int64), np.asarray(loads, dtype=np.int64)
        raw, mask, contribution_mask, ids, facts = worker.parse_tamu_rows(iter(rows()), bus_ids, load_ids,
            tamu.aggregate_complete_contributions, np=np)
        self.assertEqual(raw.shape, (2208, 1125))
        self.assertFalse(mask[0, 0]); self.assertTrue(np.isnan(raw[0, 0]))
        self.assertEqual(raw[1, 0], 3.)
        self.assertTrue(mask[2].all()); self.assertTrue((raw[2] == 0.).all())
        self.assertEqual(facts["validation_numeric_rows"], 2208)
        self.assertEqual(facts["negative_finite_contribution_cells"], 1)
        self.assertEqual(int((~contribution_mask).sum()), 1)
        saved = dict(ids=ids, center=np.full(1125, 10.), carry=np.full(1125, 20.))
        arrays = worker.materialize("tamu_load_l0", raw, saved, fill.forward_fill, np=np)
        self.assertEqual(arrays["validation_model_input_centered_mw.npy"][0, 0], 10.)
        self.assertEqual(arrays["validation_model_input_centered_mw.npy"][1, 0], -7.)
        self.assertEqual(arrays["validation_model_input_centered_mw.npy"][2, 0], -10.)
        self.assertEqual(arrays["validation_timestamps_us.npy"][-1], np.datetime64("2016-09-30T23", "us").astype(np.int64))


if __name__ == "__main__": unittest.main()
