"""First memory-only cases for the four new metadata shards; no old science."""
import ast
import importlib.util
import io
import json
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "scripts/revision"


def load(name):
    spec = importlib.util.spec_from_file_location(name, FOLDER / (name + ".py"))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


worker = load("stage1b_expanded_air_source_axis_20261021_r1")
controller = load("prepare_submit_stage1b_expanded_air_source_axis_once_20261021_r1")
CONFIG = json.loads((ROOT / ("configs/" + worker.NAME + ".json")).read_text())


class NewMetadataShardContracts(unittest.TestCase):
    def test_epa_preserves_string_axis_and_never_opens_original_pickle(self):
        case = CONFIG["cases"][0]
        rows = [dict(node_id="06-001-0001", state_code="06", county_code="001", site_num="0001",
            latitude="36", longitude="-121", unit=case["unit"], n_streams_merged="2",
            completeness="0.00001", max_gap_hours="99999")]
        with mock.patch.object(worker.Path, "stat", return_value=SimpleNamespace(st_size=case["source_bytes"])), \
                mock.patch.object(worker.Path, "open", side_effect=AssertionError("pickle body must stay unopened")):
            axis, facts = worker.inspect_epa(case, rows)
        self.assertEqual(axis[0]["node_id"], "06-001-0001")
        self.assertEqual(facts["physical_candidate_stations"], 1)
        self.assertEqual(facts["original_values_shape"], "UNOBSERVED")
        self.assertFalse(facts["original_pickle_body_opened"])
        self.assertFalse(facts["validation_future_objects_mechanically_deserialized"])

    def test_eea_sampling_streams_count_physical_stations_and_conflicts_hold(self):
        case = CONFIG["cases"][2]
        row = dict(AirQualityStationEoICode="DE00001", SamplingPoint="sampling001", Latitude="50",
            Longitude="8", UnitOfAirpollutionLevel="ug/m3", observationFrequency="hour", CountryCode="DE",
            series_status="cached", series_path=case["series_directory"] + "/sampling001.npz")
        second = dict(row, SamplingPoint="sampling002", series_path=case["series_directory"] + "/sampling002.npz")
        grouped, sampling, duplicates = worker.eea_axis([row, second, dict(row)], case)
        self.assertEqual((len(grouped), len(sampling), duplicates), (1, 2, 1))
        self.assertEqual(grouped["DE00001"]["coordinates"], (50.0, 8.0))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            worker.eea_axis([row, dict(row, AirQualityStationEoICode="DE00002")], case)

    def test_values_header_stops_before_any_observation_byte(self):
        header = repr(dict(descr="<f4", fortran_order=False, shape=(61368,))).encode("latin1") + b"\n"
        body = b"\x93NUMPY\x01\x00" + struct.pack("<H", len(header)) + header
        class HeaderOnly(io.BytesIO):
            def read(self, size=-1):
                if size < 0 or self.tell() + size > len(body):
                    raise AssertionError("observation payload requested")
                return super().read(size)
        stream = HeaderOnly(body)
        self.assertEqual(worker.values_header(stream), len(body))
        self.assertEqual(stream.tell(), len(body))

    def test_four_commands_exclude_unknown_node_and_new_sources_bind_original_observation(self):
        members = controller.source_members()
        self.assertEqual([row["name"] for row in members], [worker.NAME + ".py", worker.NAME + ".json"])
        self.assertEqual(controller.KEYS, worker.KEYS)
        for key in controller.KEYS:
            item = controller.description(key, controller.NODES)
            self.assertEqual((item["cpu"], item["ram_mib"], item["result_sync"]), (1, 512, False))
            self.assertNotIn("node001", item["allowed_nodes"])
            self.assertIn("--max-auto-retry", item["argv"])
            self.assertIn("--case " + key, item["command"])
        for module in (worker, controller):
            ast.parse(Path(module.__file__).read_text(), feature_version=(3, 10))
        ast.parse(controller.INSTALL, feature_version=(3, 10))
        ast.parse(controller.NODE, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
