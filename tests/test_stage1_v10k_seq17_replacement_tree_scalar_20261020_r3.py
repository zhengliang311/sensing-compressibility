"""First synthetic cases for the two new seq17 scalar matches, not real science."""
import contextlib
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage1_v10k_postpilot_parent_comparison_20261007 as original
from scripts.revision import stage1_v10k_seq17_replacement_tree_scalar_20261020_r3 as worker


CONFIG = Path(__file__).resolve().parents[1] / "configs" / (worker.NAME + ".json")


def fixture():
    binding = json.loads(CONFIG.read_text(encoding="utf-8"))
    arrays = {}
    for role, count, lo, hi in (("first", 105, .9501, .9561),
                                ("inner_lower", 55, .9563, .9593),
                                ("inner_upper", 59, .9594, .9624)):
        arrays[role] = np.linspace(lo, hi, count), np.linspace(1, 2, count)
    arrays["reference"] = tuple(np.concatenate((arrays["inner_lower"][i], arrays["inner_upper"][i])) for i in (0, 1))
    right = np.linspace(.9626, .9749, 7)
    arrays["parent"] = tuple(np.concatenate((arrays["first"][i], arrays["reference"][i],
                                right if i == 0 else np.ones(7))) for i in (0, 1))
    # Synthetic right count is deliberately seven, not the unknown real split.
    binding["settled_comparisons"]["outer_lower"].update(parent_diagnostic_count=226, diagnostic_upper_count=121)
    summaries = {}
    for role, (values, energy) in arrays.items():
        interval = binding["leaves"][role]["interval"] if role in binding["leaves"] else binding[
            "diagnostic_reference" if role == "reference" else "historical_parent"]["interval"]
        summary = dict(binding["common_identity"], interval=interval,
            parseval_total_energy=original.PARSEVAL_TOTAL, n_eigenpairs=len(values),
            eigenvalue_min=float(values[0]), eigenvalue_max=float(values[-1]),
            modal_energy_sum=float(energy.sum()), relative_residual_max=2e-7)
        if role == "reference":
            summary.update(status="reference_residual_failed", reference_only=True,
                           diagnostics={"raw_modal_energy_sum": float(energy.sum())})
        elif role != "parent":
            summary.update(status="complete", max_relative_residual_allowed=1e-7)
        summaries[role] = summary
    return binding, arrays, summaries


class ReplacementTreeTests(unittest.TestCase):
    def test_fixed_binding_and_original_targets_unchanged(self):
        binding = json.loads(CONFIG.read_text(encoding="utf-8"))
        before = copy.deepcopy(original.TARGETS)
        worker.validate_binding(binding, original)
        binding["files"]["parent_npz"]["path"] = binding["files"]["parent_json"]["path"]
        with self.assertRaisesRegex(ValueError, "diagnostic scalar file"):
            worker.validate_binding(binding, original)
        self.assertEqual(original.TARGETS, before)

    def test_two_new_matches_reuse_old_lower_and_observe_not_invent_right_count(self):
        binding, arrays, summaries = fixture()
        with patch.object(worker, "mode_match", wraps=worker.mode_match) as match:
            result = worker.compare_tree(binding, arrays, summaries, original)
        self.assertTrue(result["comparison_passed"])
        self.assertEqual([len(call.args[0]) for call in match.call_args_list], [59, 114])
        self.assertEqual(result["inner_tree"]["accepted_count"], 114)
        self.assertEqual(result["replacement_tree"]["accepted_count"], 219)
        self.assertEqual(result["historical_parent_boundary"]["actual_right_count"], 7)
        self.assertFalse(result["inner_tree"]["lower_match_recomputed"])
        self.assertFalse(result["replacement_tree"]["lower_match_recomputed"])
        self.assertFalse(result["failed_reference_or_historical_parent_accepted"])
        self.assertTrue(result["downstream_dependency_hold"])

    def test_modal_disagreement_preserved_as_negative_not_forced_pass(self):
        binding, arrays, summaries = fixture()
        arrays["reference"][1][-1] += 2e-6
        result = worker.compare_tree(binding, arrays, summaries, original)
        self.assertFalse(result["comparison_passed"])
        self.assertEqual(result["disposition"], "SCALAR_DISAGREEMENT_HOLD")
        self.assertTrue(result["downstream_dependency_hold"])
        self.assertEqual(result["inner_tree"]["new_upper_to_failed_reference_diagnostic"]["diagnostic_count"], 59)
        self.assertFalse(result["full_stage1_or_energy_promoted"])

    def test_changed_parent_count_retained_without_broadcast_failure(self):
        binding, arrays, summaries = fixture()
        arrays["parent"][0][218] = .96255
        result = worker.compare_tree(binding, arrays, summaries, original)
        self.assertFalse(result["comparison_passed"])
        self.assertEqual((result["historical_parent_boundary"]["actual_lower_count"],
                          result["historical_parent_boundary"]["actual_right_count"]), (218, 8))
        comparison = result["replacement_tree"]["new_inner_to_historical_parent_middle"]
        self.assertFalse(comparison["counts_match"])
        self.assertIsNone(comparison["spectral_match_max_abs"])

    def test_reachable_new_shared_boundary_exclusion(self):
        binding, arrays, summaries = fixture()
        arrays["parent"][0][219] = .9625 + .5e-8
        result = worker.compare_tree(binding, arrays, summaries, original)
        self.assertFalse(result["comparison_passed"])
        self.assertFalse(result["historical_parent_boundary"]["boundary_geometry_passed"])
        self.assertEqual(result["historical_parent_boundary"]["actual_right_count"], 7)

    def test_read_only_four_scalar_keys_no_residual_or_eigenvector_access(self):
        binding, arrays, summaries = fixture()
        bodies, payloads, accesses = {}, {}, []
        for role in ("first", "inner_lower", "inner_upper", "reference", "parent"):
            item = binding["leaves"].get(role, binding[
                "diagnostic_reference" if role == "reference" else "historical_parent"])
            bodies[binding["files"][item["summary_role"]]["path"]] = json.dumps(summaries[role]).encode()
            token = role.encode()
            bodies[binding["files"][item["npz_role"]]["path"]] = token
            keys = ("raw_eigenvalues", "raw_modal_energy") if role == "reference" else ("eigenvalues", "modal_energy")
            payloads[token] = dict(zip(keys, arrays[role]))
        class ScalarsOnly:
            def __init__(self, values): self.values = values
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def __getitem__(self, key):
                accesses.append(key)
                if key not in self.values: raise AssertionError("out-of-scope payload field")
                return self.values[key]
        def fake_load(stream, *, allow_pickle):
            self.assertFalse(allow_pickle)
            return ScalarsOnly(payloads[stream.getvalue()])
        with patch.object(original.np, "load", fake_load):
            observed, _ = worker.read_sources(binding, original, read=lambda record: bodies[record["path"]])
        self.assertEqual(len(accesses), 10)
        self.assertEqual(set(accesses), {"eigenvalues", "modal_energy", "raw_eigenvalues", "raw_modal_energy"})
        self.assertEqual(len(observed["parent"][0]), 226)

    def test_default_does_not_open_inputs_or_execute_science(self):
        output = io.StringIO()
        with patch.object(worker, "read_sources", side_effect=AssertionError("unexpected input read")), \
                patch.object(Path, "read_text", side_effect=AssertionError("unexpected binding read")), \
                contextlib.redirect_stdout(output):
            code = worker.run([])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "SEQ17_REPLACEMENT_TREE_NOT_EXECUTED")


if __name__ == "__main__":
    unittest.main()
