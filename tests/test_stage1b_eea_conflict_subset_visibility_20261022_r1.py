"""Only the new eight-path stat scope; no CSV bodies, remote or old science."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts/revision/observe_stage1b_eea_conflict_subset_visibility_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("new_eea_subset_visibility", PATH)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)


class NewVisibilityContracts(unittest.TestCase):
    def test_exact_eight_metadata_paths_and_python310(self):
        rows = module.inputs()
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(row["path"].endswith(".csv") for row in rows), 6)
        self.assertEqual(sum(row["path"].endswith("/details.json") for row in rows), 2)
        self.assertFalse(any("annual" in row["path"] for row in rows))
        ast.parse(PATH.read_text(), feature_version=(3, 10)); ast.parse(module.SOURCE, feature_version=(3, 10))

    def test_stat_only_does_not_open_files_and_marks_changed_metadata_not_ready(self):
        declared = module.inputs(); output = io.StringIO()
        by_path = {row["path"]: (row["expected_bytes"] or 100) for row in declared}
        by_path[declared[0]["path"]] += 1
        with mock.patch.object(sys, "argv", ["scope", json.dumps(declared)]), \
                mock.patch("socket.gethostname", return_value="zndx"), mock.patch("os.getuid", return_value=1004, create=True), \
                mock.patch("os.getgid", return_value=1008, create=True), mock.patch.object(Path, "is_file", return_value=True), \
                mock.patch.object(Path, "stat", new=lambda path: SimpleNamespace(st_size=by_path[path.as_posix()])), \
                mock.patch.object(Path, "open", side_effect=AssertionError("body opened")), contextlib.redirect_stdout(output):
            exec(compile(module.SOURCE, "<new-fixed-stat>", "exec"), {})
        observed = json.loads(output.getvalue())
        self.assertFalse(observed["all_declared_present_unchanged"])
        self.assertFalse(observed["files"][0]["ready"])
        self.assertFalse(observed["csv_details_or_observational_bodies_opened"])


if __name__ == "__main__":
    unittest.main()
