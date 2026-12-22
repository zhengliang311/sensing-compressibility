"""First RAM contracts for the new EPA diagnostic, not old-source acceptance."""
import importlib.util
from pathlib import Path
import sys
import unittest

import pandas as pd

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/stage1b_epa_training_source_semantics_20261022_r1.py"
spec = importlib.util.spec_from_file_location("epa_semantics_new", SOURCE)
worker = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = worker
spec.loader.exec_module(worker)


def frame(rows):
    return pd.DataFrame([dict(State_Code="06", County_Code="001", Site_Num="0001", Parameter_Code=parameter,
        POC=poc, Units_of_Measure=unit, Date_GMT=date, Time_GMT=time, Sample_Measurement=value)
        for parameter, poc, unit, date, time, value in rows])


class NewSourceContracts(unittest.TestCase):
    def test_literal_streams_categories_and_calendar(self):
        data = frame([
            ("88101", "1", "A", "2020-01-01", "00:00", "0"),
            ("88101", "2", "A", "2020-01-01", "00:00", "-1"),
            ("88502", "1", "B", "2020-01-01", "01:00", ""),
            ("88101", "1", "A", "2020-01-01", "02:00", "NaN"),
            ("88101", "1", "A", "2020-01-01", "03:00", "inf"),
            ("88101", "1", "A", "bad", "00:00", "9"),
            ("88101", "1", "A", "2022-01-01", "00:00", "not-inspected"),
            ("88101", "1", "A", "2020-01-01", "04:30", "2"),
        ])
        diagnostic = worker.Diagnostic("88101_2020"); diagnostic.add(data)
        summary, streams = diagnostic.finish(); counts = summary["source_row_counts"]
        self.assertEqual(summary["distinct_streams"], 3)
        self.assertEqual(summary["literal_field_row_counts"]["poc"], {"1": 7, "2": 1})
        for name, value in {"source_rows": 8, "finite_training_rows": 3, "negative_finite_training_rows": 1,
                            "zero_finite_training_rows": 1, "empty_measurement_training_rows": 1,
                            "nonnumeric_or_nan_training_rows": 1, "nonfinite_numeric_training_rows": 1,
                            "invalid_gmt_rows": 1, "outside_training_gmt_rows": 1, "non_hour_training_gmt_rows": 1,
                            "parameter_mismatch_rows": 1}.items():
            self.assertEqual(counts[name], value, name)
        self.assertEqual(streams[0]["annual_gmt_coverage"][2]["all_rows"]["calendar_hours"], 8784)
        self.assertEqual(summary["summed_stream_distinct_training_hours"], 5)
        self.assertEqual(summary["summed_stream_distinct_finite_training_hours"], 2)

    def test_counts_and_duplicate_coverage_do_not_depend_on_chunks(self):
        data = frame([
            ("88101", "1", "A", "2019-01-01", "00:00", "1"),
            ("88101", "1", "A", "2019-01-01", "00:00", "2"),
            ("88101", "1", "A", "2019-12-31", "23:00", "3"),
            ("88101", "1", "A", "2018-01-01", "00:00", ""),
        ])
        whole = worker.Diagnostic("88101_2019"); whole.add(data)
        split = worker.Diagnostic("88101_2019")
        for index in range(len(data)):
            split.add(data.iloc[index:index + 1])
        self.assertEqual(whole.finish(), split.finish())
        summary, streams = whole.finish()
        self.assertEqual(streams[0]["counts"]["duplicate_aligned_rows"], 1)
        self.assertEqual(streams[0]["counts"]["duplicate_aligned_finite_rows"], 1)
        self.assertEqual(summary["source_row_counts"]["outside_file_year_gmt_rows"], 1)


if __name__ == "__main__":
    unittest.main()
