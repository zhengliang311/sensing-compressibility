"""First RAM contracts for retained-conflict subsets and literal period evidence."""
import ast
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_eea_conflict_metadata_subset_20261022_r1 as worker
import prepare_submit_stage1b_eea_conflict_subset_once_20261022_r1 as controller


class NewConflictSubsetContracts(unittest.TestCase):
    def row(self, point, latitude, begin=""):
        row = {field: "" for field in worker.FIELDS}
        row.update(AirQualityStationEoICode="LU0101A", SamplingPoint=point, Latitude=latitude, Longitude="6.13806",
            OperationalActivityBegin=begin, years_seen="2018,2019,2020,2021,2022,2023,2024")
        return row

    def test_literal_activity_exclusion_never_uses_years_seen_as_proof(self):
        self.assertEqual(worker.period_evidence(self.row("new", "49.5", "2024-01-01T00:00:00")), worker.EXCLUDED[0])
        self.assertEqual(worker.period_evidence(self.row("unknown", "49.5")), "UNKNOWN_MISSING_ACTIVITY_INTERVAL")
        self.assertEqual(worker.period_evidence(self.row("old", "49.5", "2009-01-01T00:00:00")),
            "TRAINING_OVERLAP_NOT_EXCLUDED_HISTORY_UNVERIFIED")
        row = self.row("contradictory", "49.5", "2024-01-01")
        row["ProcessActivityEnd"] = "2017-12-31"
        self.assertEqual(worker.period_evidence(row), "UNRESOLVED_CONTRADICTORY_ACTIVITY_INTERVAL")

    def test_all_matching_rows_preserved_without_coordinate_choice(self):
        original = [self.row("old", "49.59833", "2009-01-01"), self.row("new", "49.59769", "2024-01-01")]
        records = []
        for role in ("rawdata_links", "series_manifest", "download_manifest"):
            records.extend(worker.extract_rows(original, {"LU0101A"}, role))
        self.assertEqual(len(records), 6)
        summary = worker.summarize(records, {"LU0101A"})[0]
        self.assertEqual(summary["retained_source_rows"], 6)
        self.assertEqual(summary["distinct_metadata_evidence_rows"], 2)
        self.assertEqual(summary["coordinate_variants_all"], 2)
        self.assertEqual(summary["coordinate_variants_not_excluded"], 1)
        self.assertEqual([row["Latitude"] for row in records[:2]], ["49.59833", "49.59769"])

    def test_real_visibility_binds_eight_files_new_commands_and_python310(self):
        self.assertEqual(len(controller.bound_inputs()), 8)
        self.assertNotIn("node001", controller.NODES)
        for key in worker.CASES:
            item = controller.description(key, controller.NODES)
            self.assertEqual((item["cpu"], item["ram_mib"], item["result_sync"]), (1, 512, False))
            self.assertIn("/home/zhengliang01/", item["command"])
            self.assertNotIn("\\", item["command"])
        for module in (worker, controller):
            ast.parse(Path(module.__file__).read_text(), feature_version=(3, 10))
        ast.parse(controller.INSTALL, feature_version=(3, 10)); ast.parse(controller.NODE, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
