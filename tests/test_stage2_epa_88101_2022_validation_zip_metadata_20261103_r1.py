"""FIRST2 header-only and absent-source metadata contracts; memory ZIP only."""
import io
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage2_epa_88101_2022_validation_zip_metadata_20261103_r1 as scope


class FirstMetadataContracts(unittest.TestCase):
    def setUp(self):
        self.namespace = dict(__name__="first_metadata_definitions_only")
        exec(compile(scope.SOURCE, "new_metadata_scope", "exec"), self.namespace)

    def test_first_absent_candidate_is_complete_metadata_not_a_request_to_download(self):
        path = SimpleNamespace(exists=lambda: False)
        result = self.namespace["inspect_archive"](path)
        self.assertTrue(result["metadata_complete"])
        self.assertFalse(result["present"])
        self.assertFalse(result["source_ready_for_new_binding"])
        self.assertFalse(result["archive_extracted_or_downloaded"])
        self.assertEqual(scope.workorder()["timeout_seconds"], 35)
        self.assertEqual(scope.workorder()["path"], scope.ARCHIVE.as_posix())

    def test_first_memory_central_directory_and_header_never_return_values(self):
        body = io.BytesIO()
        header = "State Code,County Code,Site Num,Parameter Code,POC,Units of Measure,Date GMT,Time GMT,Sample Measurement\n"
        with zipfile.ZipFile(body, "w") as archive:
            archive.writestr("hourly_88101_2022/hourly_88101_2022.csv", header + "SECRET_MEASUREMENT_ROW_NEVER_PARSE\n")
        wire = body.getvalue()
        path = SimpleNamespace(exists=lambda: True, is_file=lambda: True,
            stat=lambda: SimpleNamespace(st_size=len(wire)), open=lambda mode: io.BytesIO(wire))
        result = self.namespace["inspect_archive"](path)
        self.assertEqual(result["csv_member"], "hourly_88101_2022/hourly_88101_2022.csv")
        self.assertEqual(result["header_bytes"], len(header.encode()))
        self.assertEqual(result["missing_required_fields"], [])
        self.assertTrue(result["source_ready_for_new_binding"])
        self.assertFalse(result["measurement_values_parsed"])
        self.assertFalse(result["future_archive_opened"])
        self.assertNotIn("SECRET_MEASUREMENT", repr(result))


if __name__ == "__main__":
    unittest.main()
