"""New synthetic EPA boundary tests; no real arrays or remote requests."""
import io
import pickle
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_epa_calendar_boundary_core_20261017 as core
import run_stage1b_epa_calendar_boundary_20261017 as worker


def dates(start, stop):
    return np.arange(np.datetime64(start), np.datetime64(stop), np.timedelta64(1, "h"))


class BoundaryTests(unittest.TestCase):
    def test_new_resource_check_accepts_declared_minimum(self):
        facts = worker.validate_resource_facts(4 * 1024**2, 1)
        self.assertEqual(facts["mem_available_kib"], 4194304)
        self.assertEqual(facts["affinity_logical_cpu_count"], 1)

    def test_new_resource_check_stops_before_payload_when_insufficient(self):
        for memory, cpus in ((4 * 1024**2 - 1, 1), (4 * 1024**2, 0)):
            with self.assertRaises(RuntimeError):
                worker.validate_resource_facts(memory, cpus)

    def test_calendar_counts_include_leap_years(self):
        roles = core.calendar_roles(dates(core.START, core.END))
        self.assertEqual([roles[name]["count"] for name in ("training", "validation", "future")],
                         [35064, 8760, 17544])
        self.assertEqual(roles["future"]["half_open_rows"], [43824, 61368])

    def test_qualification_and_statistics_do_not_use_held_block(self):
        values = np.tile(np.arange(24, dtype=float)[:, None], (1, 3))
        values[:12, 1] = np.where(np.arange(12) % 2, np.nan, np.arange(12))
        values[:12, 2] = np.nan
        ticks = dates("2018-01-01T00", "2018-01-02T00")
        ids, coordinates = np.asarray(["a", "b", "c"]), np.ones((3, 2))
        original = core.prepare_view(values, ticks, ids, coordinates,
                                     train_stop=12, held_stop=24, name="test")
        changed = values.copy()
        changed[12:, :] = -1000000
        later = core.prepare_view(changed, ticks, ids, coordinates,
                                  train_stop=12, held_stop=24, name="test")
        self.assertEqual(original.arrays["node_ids.npy"].tolist(), ["a", "b"])
        self.assertEqual(original.summary, later.summary)
        for name in original.arrays:
            if name.startswith("held_"):
                continue
            np.testing.assert_array_equal(original.arrays[name], later.arrays[name])

    def test_forward_fill_is_prefix_invariant(self):
        values = np.asarray([[np.nan, 1], [2, np.nan], [np.nan, np.nan], [9, 4]])
        filled = core.forward_fill(values, np.asarray([10, 20]))
        np.testing.assert_array_equal(filled, [[10, 1], [2, 1], [2, 1], [9, 4]])
        np.testing.assert_array_equal(filled[:3], core.forward_fill(values[:3], np.asarray([10, 20])))

    def test_three_training_only_folds_reestimate_local_statistics(self):
        ticks = dates(core.START, core.TRAIN_STOP)
        values = np.column_stack((np.arange(len(ticks), dtype=float),
                                  np.arange(len(ticks), dtype=float) * 2 + 3))
        views = core.prepare_training_views(values, ticks, np.asarray(["a", "b"]), np.ones((2, 2)))
        self.assertEqual([view.summary["train_rows"] for view in views.values()],
                         [35064, 8760, 17520, 26304])
        self.assertEqual([views[name].summary["held_rows"] for name, _, _ in core.FOLDS],
                         [8760, 8784, 8760])
        self.assertEqual(views[core.FOLDS[0][0]].arrays["train_center_pm25.npy"][0], 4379.5)
        self.assertEqual(views["full_training"].arrays["train_center_pm25.npy"][0], 17531.5)

    def test_pure_core_rejects_validation_date(self):
        with self.assertRaisesRegex(ValueError, "validation or future"):
            core.prepare_view(np.ones((2, 2)), dates("2022-01-01T00", "2022-01-01T02"),
                              np.asarray(["a", "b"]), np.ones((2, 2)),
                              train_stop=2, held_stop=None, name="invalid")

    def test_original_pickle_loader_slices_before_numeric_conversion(self):
        ticks = dates(core.START, core.END)
        a = np.ones(len(ticks), dtype=np.float32)
        b = np.ones(len(ticks), dtype=np.float32) * 2
        a[35064:], b[35064:] = np.inf, -np.inf
        raw = pickle.dumps({"dates": ticks, "arrays": {"a": a, "b": b}})
        text = "node_id,latitude,longitude,unit,completeness,max_gap_hours\na,1,2,ug_m3,0,99999\nb,3,4,ug_m3,0,99999\n"
        with patch.object(worker, "SOURCE") as source, patch.object(worker, "METADATA") as metadata:
            source.open.return_value = io.BytesIO(raw)
            metadata.open.return_value = io.StringIO(text)
            values, selected_dates, ids, coords, units, roles = worker.load_training_source(core, np)
        self.assertEqual(values.shape, (35064, 2))
        self.assertTrue(np.isfinite(values).all())
        self.assertEqual(roles["validation"]["count"], 8760)
        view = core.prepare_view(values, selected_dates, ids, coords,
                                 train_stop=35064, held_stop=None, name="full_training")
        self.assertEqual(view.summary["retained_stations"], 2)
        self.assertEqual(units, ["ug_m3", "ug_m3"])


if __name__ == "__main__":
    unittest.main()
