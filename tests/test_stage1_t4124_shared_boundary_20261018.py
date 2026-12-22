import importlib.util
from pathlib import Path
import unittest

import numpy as np

spec = importlib.util.spec_from_file_location('new_boundary', Path(__file__).resolve().parents[1] /
    'scripts/revision/stage1_t4124_lower_shared_boundary_20261018.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class NewScalarComparisonTests(unittest.TestCase):
    def data(self):
        values = np.r_[np.linspace(.95628,.95933,55), np.linspace(.95941,.96247,59)]
        energy = np.linspace(.1,2.,114)
        return values, energy

    def test_new_exact_matching_lower(self):
        values, energy = self.data()
        result = module.compare(values[:55], energy[:55], values, energy)
        self.assertTrue(result['boundary_review_passed'])
        self.assertFalse(result['failed_reference_or_parent_accepted'])

    def test_new_modal_disagreement_holds_only_dependency(self):
        values, energy = self.data()
        changed = energy[:55].copy();changed[10] += 2e-6
        result = module.compare(values[:55], changed, values, energy)
        self.assertFalse(result['boundary_review_passed'])
        self.assertTrue(result['real_lower_child_accepted'])

    def test_new_cut_touch_is_not_a_boundary(self):
        values, energy = self.data();values[55] = module.CUT
        with self.assertRaises(ValueError):
            module.compare(values[:55],energy[:55],values,energy)


if __name__=='__main__':
    unittest.main()
