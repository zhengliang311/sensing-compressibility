"""Synthetic IDs, permutations and report calendars, no training arrays."""
import unittest
import numpy as np

from scripts.revision import stage2_webtris_excursion_prefixes_20261214_r1 as folds


def inputs(view):
    split = "2024-01-15" if view == "train2w_hold2w" else "2024-01-29"
    stop = "2024-01-29" if view == "train2w_hold2w" else "2024-02-12"
    def axis(start, end):
        return np.arange(np.datetime64(start), np.datetime64(end),
                         np.timedelta64(15, "m")).astype("datetime64[us]").astype(np.int64)
    n = 749 if view == "train2w_hold2w" else 746
    ids = np.arange(10000, 10000+n).astype("<U5")
    rank = np.arange(n, dtype=np.int64)[::-1]
    return [view, axis("2024-01-01", split), axis(split, stop), ids, ids.copy(), rank, ids[rank]]


class Prefixes(unittest.TestCase):
    def test_alias_and_full_fold_grids(self):
        a, b = (folds.budgets(view) for view in ("train2w_hold2w", "train4w_hold2w"))
        self.assertEqual(list(a), [15,37,55,73,75,91,110,112,146,150,219,225,292,375,524])
        self.assertEqual(a[37], [("retention_fraction_q", .05), ("sensor_count_over_K_op", .5)])
        self.assertEqual(list(b), [15,37,55,75,82,109,112,136,149,164,218,224,327,373,436,522])
        self.assertEqual(sum(map(len,b.values())), 16)

    def test_stable_order_excludes_random_set(self):
        for view in folds.FOLDS:
            args = inputs(view)
            panel = folds.bind(*args)
            n = len(args[3])
            expected = np.random.Generator(np.random.PCG64(
                np.random.SeedSequence([20261111,102,0]))).choice(n, 75, replace=False)
            np.testing.assert_array_equal(panel["fixed_ids"], args[3][np.sort(expected)])
            np.testing.assert_array_equal(panel["candidate_order"],
                                          np.setdiff1d(np.arange(n),expected)[::-1])

    def test_calendar_station_and_ranking_mixups(self):
        for index in (1, 2, 4, 5, 6):
            args = inputs("train2w_hold2w")
            args[index] = np.roll(args[index], 1)
            with self.assertRaises(ValueError):
                folds.bind(*args)
        a, b = (inputs(view) for view in ("train2w_hold2w", "train4w_hold2w"))
        with self.assertRaises(ValueError):
            folds.bind(*a[:3], *b[3:])
