"""FIRST synthetic contracts for the new bounded cross-archive diagnostic."""
import ast
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import stage1b_epa_cross_archive_stream_overlap_20261025_r1 as worker
import prepare_submit_stage1b_epa_cross_archive_overlap_once_20261025_r1 as entry


def frame(rows):
    import pandas as pd
    values = []
    for year, clock, measurement, site, poc in rows:
        values.append(dict(state_code="6", county_code="1", site_num=site, parameter_code="88101", poc=poc,
            units_of_measure="Micrograms/cubic meter (LC)", date_gmt=f"{year}-01-01", time_gmt=clock,
            sample_measurement=measurement))
    return pd.DataFrame(values)


def snapshot(diagnostic):
    return {key: deepcopy(value) for key, value in diagnostic.groups.items()}


class FirstNewCrossArchiveContracts(unittest.TestCase):
    def test_chunk_independent_literal_decimal_join_preserves_nonhour_and_future_filter(self):
        left = frame([(2018, "00:00", "11", "9", "1"), (2019, "00:15", "-0", "7", "1"),
                      (2019, "01:00", "1.00", "8", "1"), (2019, "02:00", "2.5", "6", "1")])
        right = frame([(2019, "00:15", "0", "7", "1"), (2019, "01:00", "1", "8", "1"),
                       (2019, "02:00", "3.5", "6", "1"), (2019, "01:00", "999", "8", "2"),
                       (2022, "00:00", "outside-must-not-be-compared", "7", "1")])
        original_classifier = worker.numeric_value
        def classify(text):
            if text == "outside-must-not-be-compared":
                raise AssertionError("outside-training measurement was inspected")
            return original_classifier(text)
        with patch.object(worker, "numeric_value", classify):
            one, chunks = worker.Overlap("88101"), worker.Overlap("88101")
            one.add_frame(left, 2018, Counter(), Counter()); one.add_frame(right, 2019, Counter(), Counter())
            for data, nominal in ((left, 2018), (right, 2019)):
                for offset in range(0, len(data), 2):
                    chunks.add_frame(data.iloc[offset:offset + 2], nominal, Counter(), Counter())
        self.assertEqual(snapshot(one), snapshot(chunks))
        self.assertEqual(one.foreign_rows, 3)
        self.assertEqual(len(one.groups), 3)
        self.assertEqual(sorted(value["rows"] for value in one.groups.values()), [2, 2, 2])
        by_site = {key[2]: value for key, value in one.groups.items()}
        self.assertTrue(by_site["0007"]["numeric_equal"])
        self.assertEqual(by_site["0007"]["zero_finite_rows"], 2)
        self.assertFalse(by_site["0008"]["literal_equal"])
        self.assertTrue(by_site["0008"]["numeric_equal"])
        self.assertFalse(by_site["0006"]["numeric_equal"])
        self.assertTrue(all(key[:2] == ("06", "001") for key in one.groups))
        self.assertTrue(all(10**18 < key[-1] < 2 * 10**18 for key in one.groups))
        self.assertEqual(worker.numeric_value("-1.50")[1], worker.Decimal("-1.5"))

    def test_observed_calendar_and_retained_row_bounds_hold_without_complete_source(self):
        diagnostic = worker.Overlap("88101")
        self.assertEqual(diagnostic.limit, 14899)
        self.assertEqual(worker.Overlap("88502").limit, 5802)
        calendar = Counter(worker.CALENDARS["88101_2018"])
        counts = Counter(source_rows=sum(calendar.values()), training_gmt_rows=sum(calendar.values()))
        diagnostic.finish_file(2018, counts, calendar)
        bad = Counter(calendar); bad[2017] = bad.pop(2018)
        with self.assertRaises(RuntimeError):
            diagnostic.finish_file(2018, counts, bad)
        with self.assertRaises(RuntimeError):
            diagnostic.finish()
        diagnostic.foreign_rows = diagnostic.limit
        with self.assertRaises(RuntimeError):
            diagnostic.add_candidate(("06", "001", "0007", "88101", "1", "LC", 1), 2018, "0", True)

    def test_new_sole_dispatch_scope_and_python310_syntax(self):
        self.assertEqual(len(entry.bound_sources()), 8)
        self.assertNotIn("node001", entry.NODES)
        descriptions = [entry.description(parameter, ["node003"]) for parameter in worker.PARAMETERS]
        self.assertEqual(len({item["signature"] for item in descriptions}), 2)
        for item in descriptions:
            self.assertEqual((item["cpu"], item["ram_mib"], item["result_sync"]), (1, 4096, False))
            self.assertIn("7200s", item["command"])
            self.assertIn("--allow-cpu-training", item["argv"])
            self.assertIn("--cpu-training-justification", item["argv"])
        with patch.object(entry.records, "queue_tasks", return_value=[dict(signature=descriptions[0]["signature"], cmd="")]):
            with self.assertRaises(RuntimeError):
                entry.unattempted()
        for path in (Path(worker.__file__), Path(entry.__file__), Path(__file__)):
            ast.parse(path.read_bytes(), feature_version=(3, 10))
        for source in (entry.INSTALL, entry.NODE):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
