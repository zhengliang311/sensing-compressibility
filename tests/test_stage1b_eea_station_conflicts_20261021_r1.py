"""New CSV-only conflict diagnostic cases; no files, arrays or old science."""
import ast
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "scripts/revision"
sys.path.insert(0, str(FOLDER))
import stage1b_eea_station_conflicts_20261021_r1 as worker
import prepare_submit_stage1b_eea_station_conflicts_once_20261021_r1 as controller


class NewStationConflictCases(unittest.TestCase):
    def row(self, station="DE0001", point="S1", latitude="50.00000", longitude="8.0", country="DE", year="2018"):
        return dict(AirQualityStationEoICode=station, SamplingPoint=point, Latitude=latitude, Longitude=longitude,
            CountryCode=country, ReportingYear=year, AQStationName="original station", years_seen=year)

    def test_representation_only_does_not_become_a_numeric_or_country_conflict(self):
        summary, conflicts, collisions = worker.analyze_rows([self.row(), self.row(point="S2", latitude="50.0", longitude="8.000")])
        self.assertEqual(summary["distinct_eoi_station_keys"], 1)
        self.assertEqual(summary["same_numeric_coordinates_different_text_station_keys"], 1)
        self.assertEqual(conflicts, [])
        self.assertEqual(collisions, [])

    def test_coordinate_country_and_sampling_key_conflicts_are_separate_evidence(self):
        rows = [self.row(), self.row(point="S2", latitude="50.00001", year="2021"),
            self.row(station="BE0002", point="S3", country="BE"), self.row(station="BE0002", point="S4", country="NL"),
            self.row(station="BE0003", point="S1", country="BE")]
        summary, conflicts, collisions = worker.analyze_rows(rows)
        self.assertEqual(summary["conflicting_station_keys"], 2)
        self.assertEqual(summary["numeric_coordinate_conflict_station_keys"], 1)
        self.assertEqual(summary["country_conflict_station_keys"], 1)
        self.assertEqual(summary["sampling_points_with_multiple_eoi_keys"], 1)
        self.assertGreater(summary["maximum_station_coordinate_separation_meters"], 0)
        self.assertTrue(summary["no_automatic_rounding_tolerance"])
        numeric = next(row for row in conflicts if row["station"] == "DE0001")
        self.assertEqual([row["ReportingYear"] for row in numeric["records"]], ["2018", "2021"])
        self.assertEqual(collisions[0]["sampling_point"], "S1")

    def test_two_new_posix_commands_and_small_deterministic_examples_python310(self):
        summary, conflicts, _ = worker.analyze_rows([self.row(), self.row(point="S2", latitude="50.00001")])
        self.assertLess(len(json.dumps(dict(summary=summary, examples=worker.compact_examples(conflicts))).encode()), 16384)
        self.assertNotIn("node001", controller.NODES)
        for key in worker.CASES:
            item = controller.description(key, controller.NODES)
            self.assertEqual((item["cpu"], item["ram_mib"]), (1, 512))
            self.assertIn("/home/zhengliang01/", item["command"])
            self.assertNotIn("\\", item["command"])
        controller.failed_source_binding()
        for module in (worker, controller):
            ast.parse(Path(module.__file__).read_text(), feature_version=(3, 10))
        ast.parse(controller.INSTALL, feature_version=(3, 10)); ast.parse(controller.NODE, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
