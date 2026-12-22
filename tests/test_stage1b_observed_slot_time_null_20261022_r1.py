"""First three RAM contracts for the new exact conditional time-null mean."""
import itertools
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
from stage1b_observed_slot_time_null_20261022_r1 import conditional_time_null


def exact_enumeration(y, mask, basis, rank):
    slots = [np.flatnonzero(mask[:, j]) for j in range(y.shape[1])]
    permutations = [list(itertools.permutations(y[index, j])) for j, index in enumerate(slots)]
    energies = []
    denominator = float(np.einsum("ij,ij->", y, y))
    for draws in itertools.product(*permutations):
        candidate = y.copy()
        for j, values in enumerate(draws):
            candidate[slots[j], j] = values
        np.testing.assert_array_equal(candidate[~mask], y[~mask])
        np.testing.assert_allclose(np.einsum("ij,ij->", candidate, candidate), denominator)
        coefficients = candidate @ basis[:, :rank]
        energies.append(float(np.einsum("ij,ij->", coefficients, coefficients)))
    return float(np.mean(energies)), len(energies)


class ConditionalTimeNullTests(unittest.TestCase):
    def score(self, y, mask, basis, rank):
        denominator = float(np.einsum("ij,ij->", y, y))
        main = float(np.sum((y @ basis[:, :rank]) ** 2)) / denominator
        return conditional_time_null(y, mask, basis, rank=rank,
            accepted_main_fraction=main, accepted_denominator=denominator)

    def test_mixed_missing_matches_all_twelve_permutations(self):
        y = np.array([[1., 2., 9.], [3., 4., 8.], [7., 6., 5.]])
        mask = np.array([[True, True, False], [True, True, False], [False, True, False]])
        basis, _ = np.linalg.qr(np.array([[1., 2., 3.], [2., -1., 1.], [3., 1., -2.]]))
        result = self.score(y, mask, basis, 2)
        exact, count = exact_enumeration(y, mask, basis, 2)
        self.assertEqual(count, 12)
        self.assertEqual(result["observed_population_sums"], [2., 8., 0.])
        self.assertEqual(result["zero_observed_columns"], 1)
        np.testing.assert_allclose(result["expected_time_null_energy"], exact, rtol=1e-14)

    def test_zero_and_one_observed_are_fixed_not_sample_variance(self):
        y = np.array([[2., 9., 1.], [5., 8., 3.], [6., 7., 4.]])
        mask = np.array([[True, False, True], [False, False, True], [False, False, False]])
        basis, _ = np.linalg.qr(np.array([[1., 1., 0.], [1., -1., 1.], [0., 1., 1.]]))
        result = self.score(y, mask, basis, 1)
        exact, count = exact_enumeration(y, mask, basis, 1)
        self.assertEqual(count, 2)
        self.assertEqual(result["one_observed_columns"], 1)
        self.assertEqual(result["observed_population_sums"], [0., 0., 2.])
        np.testing.assert_allclose(result["expected_time_null_energy"], exact, rtol=1e-14)
        fixed = self.score(y, np.zeros_like(mask), basis, 1)
        self.assertEqual(fixed["status"], "not_identified_no_effective_temporal_variation")
        np.testing.assert_allclose(fixed["expected_time_null_fraction"], fixed["accepted_main_fraction"])
        constant = np.full((3, 3), .1, dtype=np.float64)
        same = self.score(constant, np.ones_like(mask), basis, 1)
        self.assertEqual(same["status"], "not_identified_no_effective_temporal_variation")
        self.assertEqual(same["observed_population_sums"], [0., 0., 0.])

    def test_common_row_permutation_is_identity_and_full_rank_uninformative(self):
        y = np.array([[1., 3.], [2., 4.], [5., 8.]])
        basis = np.array([[1., 1.], [1., -1.]]) / np.sqrt(2.)
        reference = float(np.sum((y @ basis[:, :1]) ** 2))
        for permutation in itertools.permutations(range(len(y))):
            candidate = y[list(permutation)]
            np.testing.assert_allclose(np.sum((candidate @ basis[:, :1]) ** 2), reference)
        result = self.score(y, np.ones_like(y, dtype=bool), basis, 2)
        self.assertEqual(result["status"], "uninformative_full_rank")
        self.assertEqual(result["simulated_instances"], 0)
        self.assertIsNone(result["root_seed"])
        np.testing.assert_allclose(result["expected_time_null_fraction"], 1.)


if __name__ == "__main__":
    unittest.main()
