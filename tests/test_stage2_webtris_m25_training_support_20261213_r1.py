"""Small synthetic volumes and IDs only. No worker inputs are opened."""
import json
import unittest

import numpy as np

from scripts.revision import stage2_webtris_m25_training_support_20261213_r1 as w
from scripts.revision import stage2_webtris_raw_training_mean_20261111_r1 as binding


def sample():
    # Three two-row weeks. Only the first pattern recurs in a later week.
    return np.array([[0,np.nan,1,3,7], [0,np.nan,1,5,7],
                     [0,2,1,2,np.nan], [4,0,np.nan,1,8],
                     [2,np.nan,1,0,7], [np.nan,np.nan,np.nan,1,9]], dtype=float)


def partition():
    ids = np.array([str(i+20000) for i in range(w.N)], dtype="U5")
    ids[[11,12,456,561]] = w.PROBES
    rank = np.concatenate([np.arange(668),np.arange(742,667,-1)]).astype(np.int64)
    held = np.arange(668,743,dtype=np.int64)
    artifacts = {name:dict(shape=shape,dtype=dtype) for name,shape,dtype in w.AXES.values()}
    row = dict(case=w.CASE,ranking_task="t11469",N=743,K_op=123,candidate_capacity=668,
               fixed_sentinel_count=75,original_budgets=list(w.BUDGETS),
               baseline_extra_mandatory_physical_ids=[],artifacts=artifacts,
               fixed_sentinel_row_positions=held.tolist(),fixed_sentinel_physical_ids=ids[held].tolist())
    report = dict(schema=w.PARTITION,scheduler_task_id="t30932",
                  state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",
                  validation_coverage_or_errors_read=False,future_read=False,results=[row])
    return report, dict(ids=ids,ranking=rank,ranked_ids=ids[rank],sentinels=held,sentinel_ids=ids[held])


class TestM25Support(unittest.TestCase):
    def test_sources_partition_and_physical_order(self):
        files = w.source_inputs(binding)
        self.assertEqual(set(files), {"boundary_manifest","boundary_complete","partition_complete",
                                      "raw","mask","timestamps","ids","ranking","ranked_ids",
                                      "sentinels","sentinel_ids"})
        report, arrays = partition()
        np.testing.assert_array_equal(w._bind_partition(report,arrays), [11,12,456,561])
        arrays["ranked_ids"][[1,2]] = arrays["ranked_ids"][[2,1]]
        with self.assertRaisesRegex(ValueError,"physical IDs"):
            w._bind_partition(report,arrays)
        arrays["ranking"][[2,561]] = [561,2]
        arrays["ranked_ids"] = arrays["ids"][arrays["ranking"]]
        with self.assertRaisesRegex(ValueError,"target"):
            w._bind_partition(report,arrays)

    def test_observed_zeros_partial_tuples_and_weekly_frequencies(self):
        raw = sample()
        summary, a = w._census(raw, np.isfinite(raw), np.arange(5), np.array([0,1,2,4]), (1,3), 2)
        self.assertEqual(summary["zero"], 5)
        self.assertEqual(summary["observed"]+summary["missing"], raw.size)
        self.assertTrue(np.isnan(a["minimum"][0,1]) and np.isnan(a["maximum"][0,1]))
        self.assertEqual(a["frequency_offset"][:3].tolist(), [0,1,1])
        self.assertEqual((a["frequency_value"][0],a["frequency_count"][0]), (0,2))
        self.assertEqual(a["joint_mask_week_counts"][[13,7,11,8]].tolist(),
                         [[2,0,1],[0,1,0],[0,1,0],[0,0,1]])
        self.assertEqual(a["joint_week_counts"][a["joint_code"]==13].shape, (2,3))
        self.assertTrue(np.isnan(a["joint_values"][a["joint_code"]==13,1]).all())
        self.assertTrue(all(not v.dtype.hasobject for v in a.values()))

    def test_pattern_ownership_and_strict_prior(self):
        raw = sample()
        summary, a = w._census(raw, np.isfinite(raw), np.arange(5), np.array([0,1,2,4]), (1,3), 2)
        one, two, three = [dict(zip(summary["columns"],row)) for row in summary["cells"][-3:]]
        self.assertIsNone(one["rows_new"])
        self.assertEqual(one["patterns_repeated_in_week"],1)
        self.assertEqual([two[c] for c in ("rows_new","available_cells","no_prior_cells",
                                          "below_prior_cells","above_prior_cells","target_observed")], [2,5,2,0,1,1])
        self.assertEqual([three[c] for c in ("empty_rows","patterns_seen_earlier","patterns_new",
                                            "rows_new","above_prior_cells","below_prior_cells")], [1,1,1,1,0,0])
        indices = a["pattern_by_row"][1]
        self.assertTrue(np.all(indices>=a["pattern_offset"][1]))
        self.assertEqual(a["available_sites_by_row"][1].tolist(), [2,2,3,2,2,0])
        np.testing.assert_array_equal(np.unpackbits(a["pattern_bits"][indices],axis=1,
                                      bitorder="little")[:,:3], np.isfinite(raw[:,:3]))
        self.assertEqual(a["pattern_prior_counts"][indices[4]].tolist(), [0,2,2])
        self.assertEqual(a["pattern_target_week_counts"][indices[4]].tolist(), [2,0,1])
        self.assertEqual(summary["nonempty_patterns_by_budget"], [1,3])

    def test_invalid_raw_encoding(self):
        raw = sample()
        mask = np.isfinite(raw)
        for bad in (np.inf,-1,np.nan):
            raw[0,0] = bad
            with self.assertRaisesRegex(ValueError,"NaN"):
                w._census(raw,mask,np.arange(5),np.array([0,1,2,4]),(1,3),2)

    def test_full_budget_grid_empty_target(self):
        report, arrays = partition()
        probes = w._bind_partition(report,arrays)
        raw = np.zeros((12,w.N))
        raw[:,probes[-1]] = np.nan
        raw[1::2,519] = np.nan
        summary, a = w._census(raw,np.isfinite(raw),arrays["ranking"],probes,w.BUDGETS,2)
        self.assertEqual(len(summary["cells"]),96)
        self.assertEqual(a["pattern_target_week_counts"].sum(),0)
        self.assertEqual(summary["nonempty_patterns_by_budget"],[1]*15+[2])
        self.assertLess(len(json.dumps(summary,allow_nan=False).encode()),32768)


if __name__ == "__main__":
    unittest.main()
