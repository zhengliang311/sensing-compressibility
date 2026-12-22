"""First RAM contracts for additive EPA diagnostics and pre-Session terminal gate."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/readback_stage1b_epa_source_semantics_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("epa_semantics_readback_new", SOURCE)
reader = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = reader
spec.loader.exec_module(reader)


def fixture(case):
    parameter, year = case.split("_")
    counts = dict(source_rows=10, invalid_gmt_rows=1, outside_training_gmt_rows=1, outside_file_year_gmt_rows=1,
        training_gmt_rows=8, non_hour_training_gmt_rows=1, empty_measurement_training_rows=1,
        nonnumeric_or_nan_training_rows=1, nonfinite_numeric_training_rows=1, finite_training_rows=5,
        negative_finite_training_rows=1, zero_finite_training_rows=1, aligned_training_rows=7,
        aligned_finite_training_rows=4, parameter_mismatch_rows=0, missing_site_code_rows=0)
    return dict(case=case, source_row_counts=counts,
        literal_field_row_counts=dict(parameter_code={parameter: 10}, poc={"1": 7, "2": 3}, units_of_measure={"recorded_unit": 10}),
        parsed_gmt_calendar_year_row_counts={year: 8, "2022": 1}, distinct_source_site_code_triples=1, distinct_streams=2,
        summed_stream_distinct_training_hours=6, summed_stream_distinct_finite_training_hours=3,
        runtime=dict(python="3.10.14", executable=reader.dispatch.worker.PYTHON.as_posix()))


class NewReadbackContracts(unittest.TestCase):
    def test_row_partitions_and_nonadditive_metrics_in_eight_case_merge(self):
        values = [fixture(case) for case in reader.dispatch.worker.SPECS]
        merged = reader.mechanical_merge(values, [])
        self.assertTrue(merged["all_eight_original_successes"])
        self.assertEqual(merged["additive_row_totals_for_successful_cases"]["source_rows"], 80)
        self.assertEqual(merged["additive_row_totals_for_successful_cases"]["duplicate_aligned_rows"], 8)
        self.assertFalse(merged["distinct_sites_or_stream_hours_summed_across_cases"])
        self.assertNotIn("distinct_source_site_code_triples", merged["additive_row_totals_for_successful_cases"])
        self.assertEqual(len(merged["per_successful_case"]), 8)
        for field, value in (("finite_training_rows", 6), ("aligned_finite_training_rows", 2)):
            damaged = deepcopy(values[0]); damaged["source_row_counts"][field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                reader.checked_counts(damaged)
        duplicate = values[:-1] + [deepcopy(values[0])]
        with self.assertRaises(RuntimeError):
            reader.mechanical_merge(duplicate, [])
        partial = reader.mechanical_merge(values[:-1], [dict(key=values[-1]["case"], task_id="t99999", original_exit_code=1)])
        self.assertFalse(partial["all_eight_original_successes"])
        self.assertEqual(partial["additive_row_totals_for_successful_cases"]["source_rows"], 70)

    def test_incomplete_cached_panel_opens_no_session_and_consumes_no_intent(self):
        destination = Mock(); destination.exists.return_value = False
        with patch.object(reader, "DESTINATION", destination), patch.object(reader, "candidates", return_value=None), \
                patch.object(reader, "save", side_effect=AssertionError("no intent before all terminal")), \
                patch.object(reader.dispatch.access, "KeyObservationSession", side_effect=AssertionError("no Session before all terminal")):
            result = reader.run()
        self.assertEqual(result["state"], "EIGHT_EPA_DIAGNOSTICS_NOT_ALL_TERMINAL_NO_SESSION")


if __name__ == "__main__":
    unittest.main()
