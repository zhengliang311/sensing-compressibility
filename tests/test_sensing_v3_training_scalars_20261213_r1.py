"""Synthetic training-only checks. No case arrays or service responses are opened."""
import json
import unittest

import numpy as np

from scripts.revision import sensing_v3_training_scalars_20261213_r1 as w


def sample(case):
    s = dict(w.CASES[case], training_rows=4, N=2, K=1, n_candidate=1, n_sentinel=1, observed_cells=7)
    step = s["step_minutes"] * 60_000_000
    if "first_timestamp_us" in s:
        first = s["first_timestamp_us"]
        s["last_timestamp_us_inclusive"] = first + 3 * step
    else:
        first = int(np.datetime64(s["first"], "us").astype(np.int64))
        if "end_exclusive" in s:
            s["end_exclusive"] = str(np.datetime64(first + 4 * step, "us"))
        else:
            s["last_inclusive"] = str(np.datetime64(first + 3 * step, "us"))
    ids = np.asarray([12, 23], dtype=s["id_dtype"])
    a = dict(id=ids, time=first + step * np.arange(4, dtype=np.int64),
             candidate_row_positions=np.array([1], dtype=np.int64), candidate_physical_ids=ids[1:],
             fixed_sentinel_row_positions=np.array([0], dtype=np.int64), fixed_sentinel_physical_ids=ids[:1])
    if s["source_group"] == "simbench":
        s["observed_cells"] = 8
        a.update(model=np.array([[-1., 0.], [1., 0.], [-1., 0.], [1., 0.]]),
                 center=np.ones(2), scale=np.array([2e-6, 1e-6]))
    else:
        raw = np.array([[0., 5.], [2., np.nan], [6., 7.], [4., 9.]])
        a.update(raw=raw, mask=np.isfinite(raw), center=np.nanmean(raw, axis=0))
        filled = raw.copy()
        filled[1, 1] = raw[0, 1]
        if s["holdout_family"] == "WebTRIS":
            a.update(center_ids=ids, model_center=np.nanmean(np.log1p(raw), axis=0))
            a["model"] = np.log1p(filled) - a["model_center"]
        elif s["scale_file"]:
            a.update(scale=np.nanstd(raw, axis=0))
            a["model"] = (filled - a["center"]) / a["scale"]
        else:
            a["model"] = filled - a["center"]
    return s, a


class TrainingScalarsTest(unittest.TestCase):
    def test_cases_report_training_only_inputs_and_separate_outputs(self):
        self.assertEqual(len(w.CASES), 6)
        self.assertEqual(len({w.specification(k)["complete"] for k in w.CASES}), 6)
        for case, s in w.CASES.items():
            with self.subTest(case=case):
                inputs = w.source_inputs(case)
                self.assertFalse(any("covariance.npy" in v["path"] or "validation" in v["path"]
                                     or "future" in v["path"] for v in inputs.values()))
                self.assertEqual("partition" in inputs, s["source_group"] == "epa")
                self.assertEqual("raw" in inputs, s["source_group"] != "simbench")
                self.assertEqual("center_ids" in inputs, s["holdout_family"] == "WebTRIS")
                self.assertFalse(w.specification(case)["expected_complete"]["service_labels_read"])

    def test_observed_variation_and_all_row_entropy_against_svd(self):
        for case, target in w.CASES.items():
            if target["source_group"] == "simbench":
                continue
            with self.subTest(case=case):
                s, a = sample(case)
                result = w.extract_scalars(s, a)
                self.assertEqual(result["raw_missing_fraction"], 1 / 8)
                self.assertAlmostEqual(result["s_tr"], 2.)  # (20 + 8) / 7, including raw zero.
                model = a["model"]
                variance = np.linalg.svd(model - model.mean(axis=0), compute_uv=False)**2 / len(model)
                p = variance / variance.sum()
                self.assertAlmostEqual(result["covariance_trace"], variance.sum())
                self.assertAlmostEqual(result["covariance_effective_rank_ratio"], np.exp(-sum(p * np.log(p))) / 2)
                json.dumps(result, allow_nan=False)

    def test_voltage_floor_is_not_variance_and_zero_trace_is_unavailable(self):
        s, a = sample("simbench_power_L0")
        result = w.extract_scalars(s, a)
        self.assertAlmostEqual(result["s_tr"], np.sqrt(2) * 1e-6, places=15)
        self.assertEqual(result["covariance_effective_rank"], 1.)
        a["model"][:] = 0.
        result = w.extract_scalars(s, a)
        self.assertIsNone(result["s_tr"])
        self.assertIsNone(result["covariance_effective_rank_ratio"])
        self.assertEqual(len(result["unavailable"]), 2)

    def test_spectrum_distinguishes_roundoff_from_indefinite(self):
        result = w.spectral_entropy(np.array([-1e-16, 1., 1.]), 4)
        self.assertEqual(result["roundoff_negative_count"], 1)
        self.assertAlmostEqual(result["covariance_effective_rank"], 2.)
        with self.assertRaises(ValueError):
            w.spectral_entropy(np.array([-0.01, 1., 1.]), 4)

    def test_original_epa_ranking_tail_must_match(self):
        s, a = sample("epa_88101_L2")
        row = dict(case=s["source_case"], original_training_N=2, original_K=1, guidance_task=s["ranking_task"],
                   fit_task=s["fit_task"], ranking_row_positions=[1, 0], ranked_physical_ids=["23", "12"],
                   **{k: a[k].tolist() for k in w.PARTITION})
        report = dict(state="ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY",
                      scheduler_task_id=s["partition_task"], results=[{"case": "L1__full_training"}, row])
        w.check_axes(s, dict(a, **w.epa_partition(s, report)))
        row["ranking_row_positions"].reverse()
        with self.assertRaises(ValueError):
            w.epa_partition(s, report)

    def test_physical_calendar_coordinate_and_mask_mismatch_stop(self):
        s, a = sample("webtris_m25_L0")
        for patch in (dict(center_ids=a["id"][::-1]), dict(time=a["time"] + 1),
                      dict(mask=np.ones_like(a["mask"])), dict(model=a["model"][:, ::-1]),
                      dict(candidate_row_positions=a["fixed_sentinel_row_positions"])):
            with self.subTest(key=next(iter(patch))), self.assertRaises(ValueError):
                w.extract_scalars(s, dict(a, **patch))
        with self.assertRaises(ValueError):
            w.extract_scalars(dict(s, observed_cells=8), a)


if __name__ == "__main__":
    unittest.main()
