"""Synthetic metadata only; no real EPA observations, predictions or fitted arrays."""

import unittest
from types import SimpleNamespace

import numpy as np

from scripts.revision.stage2_epa_persistent_fault_inputs_20261125_r1 import persistent_fault_design
from scripts.revision.stage2_epa_placement_fault_inputs_20261213_r1 import pair_pilot


def fixture():
    case = "toy"
    views = ["all_network", "fixed_sentinel"]
    primary, a, b = "multilayer_informed_primary", "physical_degree", "spatial_coverage"
    spec = dict(data_root="/toy", method="sample_lmmse", views=views, primary=primary,
                priorities=["random00", "leverage"], nominal_percent=[10],
                cases={case: dict(K=5, budget=3, controls=[a, b], failed_counts=[1],
                                  nominal_new_controls=4, primary_fault=dict(
                                      owner_field="owner_batch", owner_group="k0003_p000",
                                      directory="p000", source_columns=2))})
    binding = SimpleNamespace(physical_ids=np.array(list("ABCDEF")), complete_ranking=np.arange(6),
                              sentinel_rows=np.array([5]))
    orders = {primary: [0, 1, 2, 3, 4], a: [1, 2, 3, 4, 0], b: [3, 1, 4, 2, 0]}
    # Same primary failure A twice, while controls share D only for random00.
    pk = "toy/k0003/random00/p10/sample_lmmse"
    plan = dict(case=case, physical_ids=list("ABCDEF"), complete_training_ranking=list(range(6)),
                fixed_sentinel_rows=[5], full_candidate_priorities=dict(
                    random00=[0, 3, 1, 2, 4], leverage=[0, 2, 3, 1, 4]),
                owners={pk: dict(owner_batch="k0003_p000", source_directory="/toy/p000",
                                 failed_physical_ids=["A"])},
                ledger=[dict(coordinate_key=pk.replace("random00", p), owner_key=pk, failed_count=1,
                             weight_numerator=1, weight_denominator=den)
                        for p, den in [("random00", 99), ("leverage", 1)]])
    normal = [[case, "sample_lmmse", 3, v, "available", 6+i] for i, v in enumerate(views)]
    columns = [dict(column=i, owner_key=pk, view=v, case=case, method="sample_lmmse",
                    original_budget=3, normal_daily_column=6+i) for i, v in enumerate(views)]
    controls, control_cols = [], []
    for i, arm in enumerate((a, b)):
        key = "toy/" + arm + "/k3"
        controls.append(dict(coordinate_key=key, owner_key=key, status="computed",
                             selected_rows=orders[arm][:3], daily_columns=dict(zip(views, [2*i, 2*i+1]))))
        control_cols.extend(dict(coordinate_key=key, view=v) for v in views)
    return dict(spec=spec, case=case, binding=binding, orders=orders, plan=plan, fault_columns=columns,
                primary_normal_ledger=normal, control_ledger=controls, control_columns=control_cols,
                fault_design=persistent_fault_design)


class PilotInputTests(unittest.TestCase):
    def test_aliases_keep_distinct_prefixes_and_four_cells(self):
        direct, pairs = pair_pilot(**fixture())
        self.assertEqual([r["failed_rows"] for r in direct], [[3], [3], [2]])
        self.assertEqual([r["survivors"] for r in direct], [[1, 2], [1, 4], [1, 3]])
        self.assertEqual(len(pairs), 4)
        self.assertEqual(pairs[1]["control_fault_owner"], pairs[3]["control_fault_owner"])
        self.assertNotEqual(pairs[0]["control_fault_owner"], pairs[1]["control_fault_owner"])
        self.assertEqual(pairs[3]["primary_normal"]["fixed_sentinel"], 7)
        self.assertEqual(pairs[3]["control_normal"]["fixed_sentinel"], 3)
        self.assertEqual(pairs[3]["primary_fault"]["fixed_sentinel"], 1)

    def test_wrong_priority_or_owner_cannot_pair(self):
        data = fixture()
        data["plan"]["full_candidate_priorities"]["leverage"] = [1, 0, 2, 3, 4]
        with self.assertRaisesRegex(ValueError, "failed set"):
            pair_pilot(**data)
        data = fixture()
        data["plan"]["ledger"][0]["weight_denominator"] = 1
        with self.assertRaisesRegex(ValueError, "weight"):
            pair_pilot(**data)

    def test_wrong_view_or_normal_column_is_not_reused(self):
        data = fixture()
        data["control_columns"][0]["view"] = "fixed_sentinel"
        with self.assertRaisesRegex(ValueError, "control column"):
            pair_pilot(**data)
        data = fixture()
        data["fault_columns"][1]["normal_daily_column"] = 6
        with self.assertRaisesRegex(ValueError, "primary fault column"):
            pair_pilot(**data)
