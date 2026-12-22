"""New pilot-to-original-core contracts; all numerical inputs are synthetic."""
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.revision import stage2_epa_persistent_fault_pilot_20261125_r1 as worker
# Reuse only the synthetic fixture, never its already-settled test cases.
from test_stage2_epa_88101_retained_prediction_service_20261108_r1 import synthetic_assets


def fixture():
    math = worker.modules()
    binding = math["service"].bind_training_assets(worker.CASE, **synthetic_assets())
    times = math["service"].START_US + np.arange(8760, dtype=np.int64) * math["service"].HOUR_US
    truth = np.full((8760, 76), 2., dtype=np.float64)
    mask = np.ones_like(truth, dtype=bool)
    mask[0, 0] = False
    loaded = SimpleNamespace(binding=binding, model_input_z=np.zeros_like(truth), raw_mask=mask,
        physical_ids=binding.physical_ids, timestamps_us=times, sources={}, raw_truth_record={})
    cols = {(m, v): 2*i+j for i, m in enumerate(worker.METHODS) for j, v in enumerate(worker.VIEWS)}
    counts = np.column_stack([mask[:, nodes].reshape(365, 24, -1).sum(axis=(1, 2), dtype=np.int64)
        for m in worker.METHODS for nodes in (np.arange(76), binding.sentinel_rows)])
    normal = dict(model_sse=np.ones((365, 4)), matched_reference_sse=np.ones((365, 4)),
        valid_count=counts, day_start_us=math["daily"].DAY_START_US)
    return math, loaded, truth, normal, cols


def reference_metadata():
    calibration = dict(schema=worker.CALIBRATION_NAME,
        state="TRAIN_ONLY_TIKHONOV_LAMBDA_CALIBRATION_PUBLISHED_NOT_SERVICE_ACCEPTANCE",
        scheduler_task_id="t30696", case=worker.CASE, validation_2022_or_future_read=False,
        selected_lambda_by_budget=[dict(budget=63, selected_lambda=.0001)])
    normal = dict(schema=worker.NORMAL_NAME, state="DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE",
        scheduler_task_id="t30919", future_read=False,
        ledger_rows=[[worker.CASE, m, 63, v, "available", 2*i+j] for i,m in enumerate(worker.METHODS)
            for j,v in enumerate(worker.VIEWS)])
    return calibration, normal


class FirstPersistentFaultPilot(unittest.TestCase):
    def test_adopted_definition_seed_station_binding_and_metadata(self):
        self.assertEqual(json.loads((REPO/"configs"/(worker.NAME+".json")).read_text(encoding="utf-8")), worker.definition())
        math, loaded, _, _, _ = fixture()
        manifest = worker.fault_manifest(loaded.binding, math["fault"])
        self.assertEqual(manifest, worker.fault_manifest(loaded.binding, math["fault"]))
        self.assertEqual([s["failed_count"] for s in manifest["scenarios"]], [4,7,13,19]*2)
        for family in worker.definition()["families"]:
            rows = [s for s in manifest["scenarios"] if s["family"] == family]
            for first, second in zip(rows, rows[1:]):
                self.assertTrue(set(first["failed_rows"]) < set(second["failed_rows"]))
            self.assertFalse(set(rows[-1]["failed_rows"]) & set(loaded.binding.sentinel_rows))
        cal, norm = reference_metadata()
        self.assertEqual(len(worker.bind_reference_metadata(cal, norm, math["service"])), 4)
        cal["selected_lambda_by_budget"][0]["selected_lambda"] = .01
        with self.assertRaisesRegex(ValueError, "lambda differs"):
            worker.bind_reference_metadata(cal, norm, math["service"])
        sources = worker.source_inputs()
        self.assertEqual(sources["normal_model_sse"]["read_phase"], "accepted_normal_daily_statistics_only")
        self.assertEqual(sources["calibration_complete"]["path"], worker.CALIBRATION.as_posix())

    def test_original_both_predictors_receive_fault_mask_and_nominal_lambda(self):
        math, loaded, _, _, _ = fixture()
        service = math["service"]
        scenario = worker.fault_manifest(loaded.binding, math["fault"])["scenarios"][0]
        available = math["fault"].persistent_input_availability(loaded.raw_mask[:3], scenario["failed_rows"])
        z = np.zeros((3, 76)); z[:, scenario["failed_rows"]] = 1e8
        def retained(values):
            return service.retain_inputs(loaded.binding, sensor_budget=63, model_input_z=values, raw_mask=available,
                physical_ids=loaded.physical_ids, timestamps_us=loaded.timestamps_us[:3])
        for method in worker.METHODS:
            first = service.predict_retained(loaded.binding, retained(z), method=method)
            z[:, scenario["failed_rows"]] *= -2.
            second = service.predict_retained(loaded.binding, retained(z), method=method)
            np.testing.assert_array_equal(first.prediction_original, second.prediction_original)
            self.assertEqual(first.budget, 63)
            if method == "tikhonov": self.assertEqual(first.diagnostics["lambda"], .0001)
            np.testing.assert_array_equal(first.selected_observation_mask,
                available[:, loaded.binding.complete_ranking[:63]])

    def test_full_pilot_count_closure_failed_truth_not_substituted_and_zero_reuse(self):
        math, loaded, truth, normal, normal_cols = fixture()
        manifest = worker.fault_manifest(loaded.binding, math["fault"])
        calls, truth_reads = [], []
        def predict(binding, retained, *, method):
            calls.append((method, retained.budget.k))
            return SimpleNamespace(prediction_original=np.zeros_like(truth),
                selected_observation_mask=retained.budget.selected_observation_mask,
                diagnostics=dict(lambda_at_original_budget=.0001 if method=="tikhonov" else None))
        def truth_loader():
            self.assertEqual(len(calls), 1)
            truth_reads.append(True)
            return truth
        before_mask = loaded.raw_mask.copy()
        with patch.object(math["service"], "predict_retained", side_effect=predict):
            arrays, columns, records, sites = worker.evaluate(loaded, manifest, math, truth_loader, normal, normal_cols)
        self.assertEqual(len(calls), 16)
        self.assertEqual(truth_reads, [True])
        self.assertEqual(arrays["model_sse"].shape, (365, 32))
        self.assertEqual(len(columns), 32)
        self.assertEqual(len(records), 16)
        np.testing.assert_array_equal(loaded.raw_mask, before_mask)
        for r in records:
            failed = r["failed_count"]
            # All13 sentinels plus failed retained sites keep their truth targets.
            expected = 4 * (8760*(13+failed)-1)
            self.assertEqual(r["totals"]["all_network"]["model_sse"], expected)
            self.assertEqual(r["totals"]["all_network"]["valid_count"], 8760*76-1)
            self.assertEqual(r["totals"]["fixed_sentinel"]["valid_count"], 8760*13-1)
            self.assertEqual(r["totals"]["fixed_sentinel"]["model_sse"], 4*(8760*13-1))
        np.testing.assert_array_equal(arrays["fault_minus_normal_sse"], arrays["model_sse"]-1.)
        # Publication size is checked here without touching files.
        encoded = json.dumps(dict(records=records, columns=columns), allow_nan=False)
        self.assertLess(len(encoded.encode()), 32768)
        self.assertEqual(len(sites), 16)

    def test_changed_original_daily_count_stops_pilot(self):
        math, loaded, truth, normal, columns = fixture()
        normal["valid_count"][0,0] -= 1
        def predict(binding, retained, *, method):
            return SimpleNamespace(prediction_original=np.zeros_like(truth),
                selected_observation_mask=retained.budget.selected_observation_mask, diagnostics={})
        with patch.object(math["service"], "predict_retained", side_effect=predict):
            with self.assertRaisesRegex(ValueError, "original daily valid-truth count"):
                worker.evaluate(loaded, worker.fault_manifest(loaded.binding, math["fault"]), math,
                    lambda: truth, normal, columns)

    def test_actual_synthetic_worker_publication_uses_both_old_predictors_and_original_daily(self):
        math, loaded, truth, normal, _ = fixture()
        calibration, complete = reference_metadata()
        for key in ("model_sse", "matched_reference_sse", "valid_count"):
            normal[key] = np.column_stack([normal[key], np.zeros((365, 84), dtype=normal[key].dtype)])
        complete["artifacts"] = {key+".npy": dict(shape=list(value.shape), dtype=str(value.dtype))
            for key, value in normal.items()}
        usage = SimpleNamespace(ru_maxrss=1024)
        fake_resource = SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _: usage)
        # In-memory filesystem avoids this host's Python0700 temporary-dir ACL
        # behavior. Actual prediction, scoring, reference binding and np.save run.
        publications = {}
        def publish(path, value, *, limit=None):
            body=json.dumps(value,allow_nan=False,separators=(",", ":")).encode()
            if limit: self.assertLessEqual(len(body),limit)
            publications[Path(path).name]=value
        with patch.dict(sys.modules,{"resource":fake_resource}), \
                patch.object(Path,"mkdir",side_effect=[None,FileExistsError]), \
                patch.object(Path,"stat",return_value=SimpleNamespace(st_size=1000)), \
                patch.object(Path,"open",side_effect=lambda *a,**k:io.BytesIO()), \
                patch.object(worker,"read_json",side_effect=[complete,calibration]), \
                patch.object(worker,"_write_json",side_effect=publish), \
                patch.object(np,"load",side_effect=[normal[k] for k in ("model_sse","matched_reference_sse","valid_count","day_start_us")]), \
                patch.object(math["files"],"load_case",return_value=loaded) as load, \
                patch.object(math["files"],"_array",return_value=truth) as raw:
            report = worker.run(task="t99999",node="synthetic_only",math=math,runtime={})
            with self.assertRaises(FileExistsError):
                worker.run(task="t99999",node="synthetic_only",math=math,runtime={})
        load.assert_called_once_with(worker.CASE)
        raw.assert_called_once_with({},"raw_truth",{},"validation_pm25.npy",(8760,76),"float64")
        self.assertEqual(report["coordinates"],16)
        self.assertTrue(report["truth_counts_exactly_equal_to_original_daily"])
        self.assertFalse(report["normal_prediction_recomputed"])
        for row in report["records"]:
            self.assertNotIn("blocks",row["diagnostics"])
            if row["method"]=="sample_lmmse": self.assertEqual(row["diagnostics"]["block_count"],35)
            else: self.assertEqual(row["diagnostics"]["lambda"],.0001)
        for key,value in publications["point_scores.json"].items():
            if key.endswith("sample_lmmse"):
                self.assertEqual(len(value["numerical_diagnostics"]["blocks"]),35)


if __name__ == "__main__":
    unittest.main()
