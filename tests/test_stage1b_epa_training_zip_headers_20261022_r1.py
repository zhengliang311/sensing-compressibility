"""Only the new missing-source/header-only branches; no real files or remote IO."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

ENTRY = Path(__file__).resolve().parents[1] / "scripts/revision/observe_stage1b_epa_training_zip_headers_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("fixed_epa_header_observation", ENTRY)
entry = importlib.util.module_from_spec(spec); spec.loader.exec_module(entry)


class FixedHeaderScope(unittest.TestCase):
    def execute_source(self, present):
        output = io.StringIO()
        archive, stream = MagicMock(), MagicMock()
        archive.__enter__.return_value = archive
        archive.namelist.return_value = ["README.txt", "first.csv", "other.csv"]
        stream.__enter__.return_value = stream
        stream.readline.return_value = b'State Code,Date GMT,Time GMT,Sample Measurement\n'
        archive.open.return_value = stream
        with patch("socket.gethostname", return_value="zndx"), patch("os.getuid", return_value=1004, create=True), patch("os.getgid", return_value=1008, create=True), patch.object(Path, "is_file", return_value=present), patch.object(Path, "stat", return_value=type("Size", (), {"st_size": 123})()), patch("zipfile.ZipFile", return_value=archive) as zipped, contextlib.redirect_stdout(output):
            exec(compile(entry.SOURCE, "<fixed_epa_training_headers>", "exec"), {})
        return json.loads(output.getvalue()), zipped, archive, stream

    def test_missing_sources_reported_without_archive_body(self):
        report, zipped, _, _ = self.execute_source(False)
        self.assertEqual(len(report["files"]), 8)
        self.assertFalse(report["all_eight_present"])
        zipped.assert_not_called()

    def test_only_producer_first_csv_header_and_training_years(self):
        report, zipped, archive, stream = self.execute_source(True)
        self.assertEqual({row["year"] for row in report["files"]}, {2018, 2019, 2020, 2021})
        self.assertEqual(zipped.call_count, 8)
        self.assertEqual(archive.open.call_count, 8)
        self.assertTrue(all(call.args == ("first.csv",) for call in archive.open.call_args_list))
        self.assertTrue(all(call.args == (16385,) for call in stream.readline.call_args_list))
        stream.read.assert_not_called()
        self.assertFalse(report["observation_rows_read"])
        ast.parse(entry.SOURCE, feature_version=(3, 10))
        ast.parse(ENTRY.read_text(encoding="utf-8"), feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
