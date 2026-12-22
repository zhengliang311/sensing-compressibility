"""FIRST three synthetic contracts for the new EEA2022 input binding only."""
import importlib.util
import io
from pathlib import Path
import sys
import unittest

import numpy as np

DIRECTORY = Path(__file__).resolve().parents[1] / "scripts" / "revision"


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, DIRECTORY / filename)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


worker = module("eea2022_inputs_first", "stage1b_eea_l0_fixed_validation_inputs_20261104_r1.py")
core = module("stage1b_epa_calendar_boundary_core_20261017", "stage1b_epa_calendar_boundary_core_20261017.py")
adapter = module("eea2022_mapping_first", "stage1b_eea_calendar_boundary_adapter_20261017.py")


class FirstContracts(unittest.TestCase):
    def test_actual_summary_time_precision_only_delta(self):
        summary = dict(name="full_training", retained_stations=146, train_rows=35064,
            train_first="2018-01-01T00:00:00.000000", train_last="2021-12-31T23:00:00.000000")
        published = {**summary, "train_first": "2018-01-01T00:00:00", "train_last": "2021-12-31T23:00:00"}
        facts = dict(metadata_rows=476, physical_stations=375, station_aggregation="simultaneously_available_sampling_point_mean")
        manifest = dict(schema=adapter.SCHEMA, scale_id="eea_hourly_pm25_germany_L0", metadata=worker.SOURCE_MANIFEST.as_posix(),
            source_unit="ug/m3", source_facts=facts, summary=summary)
        complete = dict(schema=adapter.SCHEMA, scheduler_task_id="t7160", state="TRAINING_BOUNDARY_PUBLISHED_ONLY",
            views=dict(full_training=published), source_facts=facts)
        ids = np.asarray(["EE%05d" % index for index in range(worker.N)], dtype="U7")
        coordinates = np.zeros((worker.N, 2)); center, scale, last = np.zeros(worker.N), np.ones(worker.N), np.ones(worker.N)
        saved = worker.bind_training(manifest, complete, ids, coordinates, center, scale, last, np=np)
        np.testing.assert_equal(saved["carry"], np.ones(worker.N))
        different = {**complete, "views": dict(full_training={**published, "retained_stations": 145})}
        with self.assertRaises(RuntimeError):
            worker.bind_training(manifest, different, ids, coordinates, center, scale, last, np=np)

    def test_only_target_npy_slice_is_converted_and_future_not_read(self):
        target = np.arange(worker.ROWS, dtype="<f4")
        target[:3] = [-2, 0, np.nan]
        header = io.BytesIO()
        np.lib.format.write_array_header_1_0(header, dict(descr="<f4", fortran_order=False, shape=(worker.SOURCE_ROWS,)))
        prefix = header.getvalue() + b"X" * (worker.FIRST * 4)
        body = prefix + target.tobytes()

        class ApprovedBytes(io.BytesIO):
            def read(self, size=-1):
                if size < 0 or self.tell() + size > len(body):
                    raise AssertionError("future bytes were requested")
                return super().read(size)

        stream = ApprovedBytes(body + b"FORBIDDEN_FUTURE_VALUES")
        result = worker.decode_validation_slice(stream, np=np)
        self.assertEqual(stream.tell(), len(body))
        self.assertEqual(result.dtype, np.float64)
        np.testing.assert_equal(result, target.astype(np.float64))
        with self.assertRaises(ValueError):
            worker.decode_validation_slice(io.BytesIO(body[:-1]), np=np)

    def test_saved_axis_original_membership_and_simultaneous_finite_mean(self):
        def row(station, sampling, latitude):
            return dict(series_status="cached", AirQualityStationEoICode=station, SamplingPoint=sampling,
                Latitude=str(latitude), Longitude="10", UnitOfAirpollutionLevel="ug/m3", observationFrequency="hour",
                series_path=(adapter.SERIES_RELATIVE / (sampling + ".npz")).as_posix())
        a, b, c = row("STA0001", "A", 50), row("STA0001", "B", 50), row("STA0002", "C", 51)
        rows = [a, b, dict(a), c]
        saved = dict(ids=np.array(["STA0002", "STA0001"]), coordinates=np.array([[51., 10.], [50., 10.]]),
            source_facts=dict(metadata_rows=4, physical_stations=2, unique_sampling_points=3,
                duplicate_sampling_rows_not_reweighted=1, source_filter=adapter.SOURCE_FILTER, calendar_binding=adapter.CALENDAR_BINDING))
        selected = worker.fixed_membership(rows, saved, adapter, np=np)
        values = {key: np.full(worker.ROWS, np.nan) for key in "ABC"}
        values["A"][:2] = [-2, 0]; values["B"][0] = 2
        reads = []
        def read(relative):
            key = Path(relative).stem; reads.append(key); return values[key]
        raw, count = worker.aggregate_selected(selected, read, np=np)
        self.assertEqual(reads, ["C", "A", "B"])
        self.assertEqual(count, 3)
        self.assertEqual(raw.shape, (worker.ROWS, 2))
        self.assertTrue(np.isnan(raw[:, 0]).all())
        np.testing.assert_equal(raw[:3, 1], [0., 0., np.nan])
        self.assertEqual(selected[0]["station"], "STA0002")
        with self.assertRaises(RuntimeError):
            worker.fixed_membership(rows, {**saved, "coordinates": saved["coordinates"] + 1}, adapter, np=np)

    def test_original_training_parameters_carry_mask_and_utc_materialization(self):
        ids = np.asarray(["EE%05d" % index for index in range(worker.N)], dtype="U7")
        coordinates = np.column_stack([np.arange(worker.N, dtype=np.float64), np.zeros(worker.N)])
        center, scale, last = np.arange(worker.N, dtype=np.float64), np.full(worker.N, 2.), np.full(worker.N, 3.)
        facts = dict(metadata_rows=476, physical_stations=375, station_aggregation="simultaneously_available_sampling_point_mean")
        summary = dict(name="full_training", retained_stations=146, train_rows=35064,
            train_first="2018-01-01T00:00:00.000000", train_last="2021-12-31T23:00:00.000000")
        manifest = dict(schema=adapter.SCHEMA, scale_id="eea_hourly_pm25_germany_L0",
            metadata=worker.SOURCE_MANIFEST.as_posix(), source_unit="ug/m3", source_facts=facts, summary=summary)
        complete = dict(schema=adapter.SCHEMA, scheduler_task_id="t7160", state="TRAINING_BOUNDARY_PUBLISHED_ONLY",
            views=dict(full_training=summary), source_facts=facts)
        saved = worker.bind_training(manifest, complete, ids, coordinates, center, scale, last, np=np)
        raw = np.full((worker.ROWS, worker.N), np.nan); raw[1:4, 0] = [-1, 0, 4]
        output = worker.materialize(raw, saved, core.forward_fill, np=np)
        np.testing.assert_equal(output["validation_model_input_z.npy"][:5, 0], [3., -.5, 0., 2., 2.])
        self.assertFalse(output["validation_observed.npy"][:, 1].any())
        self.assertTrue(np.isnan(output["validation_pm25.npy"][:, 1]).all())
        self.assertEqual(output["validation_timestamps_us.npy"][0], np.datetime64("2022-01-01T00", "us").astype(np.int64))
        self.assertEqual(output["validation_timestamps_us.npy"][-1], np.datetime64("2022-12-31T23", "us").astype(np.int64))
        np.testing.assert_equal(output["node_ids.npy"], ids)
        np.testing.assert_equal(saved["center"], center)
        self.assertEqual(worker.CASE, "eea_l0")
        self.assertEqual(len(worker.source_inputs("eea_l0")), 10)
        self.assertEqual(worker.specification("eea_l0")["output"], worker.OUTPUT.as_posix())
        self.assertEqual(worker.binding_definition()["execution"]["ram_mib"], 4096)


if __name__ == "__main__": unittest.main()
