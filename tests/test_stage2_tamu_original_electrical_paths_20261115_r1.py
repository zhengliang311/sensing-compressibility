"""First synthetic checks for the new complete-path callable only."""
import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
from stage2_tamu_original_electrical_paths_20261115_r1 import original_electrical_path_distances


class OriginalTamuPaths(unittest.TestCase):
    def test_parallel_impedance_intermediate_bus_and_exact_target_order(self):
        targets = np.array([500, 100, 77], dtype=np.int64)
        all_buses = np.array([900, 100, 500, 77], dtype=np.int64)
        branches = [(100, 900, 4.), (900, 100, 12.), (900, 500, 7.),
                    (500, 77, 2.), (100, 500, 30.)]
        original_targets = targets.copy()
        result = original_electrical_path_distances(targets, all_buses, branches)
        # 4 and12 in parallel give3; unselected bus900 supplies the shorter path.
        np.testing.assert_allclose(result, [[0., 10., 2.], [10., 0., 12.], [2., 12., 0.]], rtol=0, atol=1e-14)
        self.assertEqual(result.dtype, np.dtype("float64"))
        np.testing.assert_array_equal(targets, original_targets)

    def test_original_nonfinite_nonpositive_fallback_before_parallel_reduction(self):
        result = original_electrical_path_distances(
            [4, 1], [1, 2, 3, 4],
            [(1, 2, float("nan")), (1, 2, .001), (2, 3, 0.), (3, 4, -7.)],
        )
        # Original fallback1e-3, not abs(BR_X); first pair becomes0.0005.
        np.testing.assert_allclose(result, [[0., .0025], [.0025, 0.]], rtol=0, atol=1e-15)

    def test_unreachable_target_pair_is_explicit_not_filled_or_dropped(self):
        with self.assertRaisesRegex(ValueError, r"unreachable TAMU target pair: BUS_I 3 -> 1"):
            original_electrical_path_distances([3, 1], [1, 2, 3, 99], [(1, 2, 2.)])


if __name__ == "__main__":
    unittest.main()
