"""FIRST RAM contracts for the exact five-parent metadata scope."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/observe_stage1_v10k_five_parent_scalar_metadata_once_20261025_r1.py"
spec = importlib.util.spec_from_file_location("five_parent_metadata_new", PATH)
entry = importlib.util.module_from_spec(spec); sys.modules[spec.name] = entry; spec.loader.exec_module(entry)


class FirstNewFiveParentStatContracts(unittest.TestCase):
    def test_actual_matrix_binds_only_ten_fixed_parent_paths(self):
        matrix = json.loads(entry.MATRIX.read_text(encoding="utf-8"))
        self.assertEqual([row["right_sequence"] for row in matrix["targets"]], [10, 12, 14, 16, 20])
        self.assertEqual([row["accepted_left"]["n_eigenpairs"] for row in matrix["targets"]], [202, 246, 157, 93, 191])
        scope = entry.exact_scope()
        self.assertEqual(len(scope), 10)
        self.assertEqual([row["role"] for row in scope], ["parent_json", "parent_npz"] * 5)
        self.assertTrue(all("/v10k_slepc_slices/" in row["path"] for row in scope))
        matrix["targets"][0]["historical_parent"]["npz"]["path"] += ".different"
        with patch.object(entry.Path, "read_text", return_value=json.dumps(matrix)):
            with self.assertRaises(RuntimeError): entry.exact_scope()

    def test_complete_stats_bind_sizes_but_missing_or_partial_do_not_release(self):
        scope = entry.exact_scope()
        report = dict(state="FIRST_TEN_PARENT_SCALAR_STATS_ONLY", host="zndx", uid=1004, gid=1008,
            capture_complete=True, paths=[dict(row, metadata=dict(exists=True, kind="regular_file", bytes=1024)) for row in scope],
            **{key: False for key in ("file_contents_read", "npz_opened", "arrays_read", "new_hashes",
                "directory_scan", "producer_runtime_import", "filesystem_modified", "scientific_execution")})
        accepted = entry.qualify(report, scope)
        self.assertTrue(accepted["bounded_regular_files"])
        self.assertFalse(accepted["scientific_execution_authorized"])
        missing = deepcopy(report); missing["paths"][0]["metadata"] = dict(exists=False, kind=None, bytes=None)
        self.assertFalse(entry.qualify(missing, scope)["bounded_regular_files"])
        partial = deepcopy(report); partial["capture_complete"] = False
        with self.assertRaises(RuntimeError): entry.qualify(partial, scope)


if __name__ == "__main__":
    unittest.main()
