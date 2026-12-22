"""Small artificial saved tables, no EPA observations, predictions, files or scheduler."""
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import verify_stage2_epa_placement_fault_pilots_20261213_r1 as v


def example():
    # Both priorities fail A in the primary and C in the control. One new owner, two conditions.
    cfg = dict(budget=2, controls=["geo"], failed_counts=[1], nominal_new_controls=2, valid_counts=[730, 365],
               primary_fault=dict(owner_field="owner_block", owner_group="base", directory="base"))
    spec = dict(cases={"toy": cfg}, method="sample_lmmse", primary="main", data_root="/toy",
                priorities=["random00", "leverage"], nominal_percent=[10])
    pk = "toy/k0002/random00/p10/sample_lmmse"
    plan = dict(physical_ids=list("ABCD"), full_candidate_priorities={"random00": [0, 2, 1], "leverage": [2, 0, 1]},
                owners={pk: dict(case="toy", method=spec["method"], original_budget=2, owner_block="base",
                                 source_directory="/toy/base", failed_physical_ids=["A"])},
                ledger=[dict(coordinate_key=pk.replace("random00", p), owner_key=pk, failed_count=1,
                             weight_numerator=1, weight_denominator=den) for p, den in (("random00", 99), ("leverage", 1))])
    primary = [["toy", spec["method"], 2, view, "available", j] for j, view in enumerate(v.VIEWS)]
    control = [dict(coordinate_key="toy/geo/k2", owner_key="toy/geo/k2", status="computed", selected_rows=[2, 1],
                    daily_columns=dict(zip(v.VIEWS, [0, 1])))]
    normal_cols = [dict(coordinate_key="toy/geo/k2", view=view) for view in v.VIEWS]
    fault_cols = [dict(column=j, owner_key=pk, view=view, case="toy", original_budget=2, method=spec["method"],
                       normal_daily_column=j) for j, view in enumerate(v.VIEWS)]
    owners, pairs = v.reconstruct(spec, "toy", dict(main=[0, 1, 2], geo=[2, 1, 0]), plan,
                                  primary, control, normal_cols, fault_cols)
    counts = np.tile([2, 1], (365, 1))
    refs = {name: dict(model_sse=np.tile([2*x, x], (365, 1)), valid_count=counts.copy())
            for name, x in (("normal_primary", 1.), ("normal_controls", 5.), ("primary_fault", 2.))}
    arrays = dict(day_start_us=v.DAY.copy(), valid_count=counts, model_sse=np.tile([8., 4.], (365, 1)),
                  matched_reference_sse=np.tile([10., 5.], (365, 1)),
                  position_delta_sse=np.tile([4., 2., 4., 2.], (365, 1)),
                  degradation_delta_sse=np.tile([-4., -2., -4., -2.], (365, 1)))
    owner = "toy/geo/k0002/random00/p10/sample_lmmse"
    record = dict(owner_key=owner, selected_rows=[2, 1], failed_rows=[2], survivors=[1], daily_columns=[0, 1],
                  diagnostics=dict(maximum_normalized_backward_error=1e-14, maximum_conservative_forward_error_bound=1e-8,
                                   original_fit_reused=True, original_primary_binding_mutated=False, fixed_time_block_rows=256),
                  totals={view: dict(valid_count=n, model_sse=4.*n, matched_reference_sse=5.*n)
                          for view, n in zip(v.VIEWS, [730, 365])})
    mse = dict(control_fault=4., primary_fault=2., control_normal=5., primary_normal=1.)
    tables = dict(owner_records=[record], pairs=[dict(p) for p in pairs],
                  columns=[dict(column=j, owner_key=owner, view=view) for j, view in enumerate(v.VIEWS)], contrasts=[])
    for i, priority in enumerate(spec["priorities"]):
        for j, view in enumerate(v.VIEWS):
            tables["contrasts"].append(dict(column=2*i+j, control_key=owner.replace("random00", priority),
                control_fault_column=j, view=view, valid_count=cfg["valid_counts"][j], mse=mse,
                rmse={k: x**.5 for k, x in mse.items()}, control_fault_increment=-1., primary_fault_increment=1.,
                control_rmse_increment=2.-5.**.5, primary_rmse_increment=2.**.5-1.,
                position_gain=2., degradation_difference=-2.))
    return dict(cfg=cfg, owners=owners, pairs=pairs, arrays=arrays, tables=tables, refs=refs)


class StoredVerification(unittest.TestCase):
    def test_original_exit_and_exact_first_copy(self):
        case = v.CASES[0]
        report = dict(case=case, scheduler_task_id="t42", node="node003", schema=v.NAME, uid=1004, gid=1008,
                      state="PLACEMENT_FAULT_PILOT_DAILY_PUBLISHED_PENDING_STORED_ACCEPTANCE",
                      output=(v.ROOT / "data" / v.NAME / case).as_posix(), future_read=False,
                      inference_or_selection=False, scientific_acceptance=False)
        request = dict(case=case, task_id="t42", node="node003", original_exit_code=0,
                       original_exit_token_matches=True, first_copy_bytes_compared=True, expected=report)
        v.check_original(request, report)
        for change in (dict(task_id="t43"), dict(original_exit_code=1), dict(first_copy_bytes_compared=False),
                       dict(original_exit_token_matches=False)):
            with self.assertRaises(ValueError):
                v.check_original(dict(request, **change), report)
        with self.assertRaises(ValueError):
            v.check_original(request, dict(report, node="node005"))

    def test_six_daily_artifacts_wrong_axis_and_calendar(self):
        data = example()["arrays"]
        report = dict(artifacts={k+".npy": dict(shape=list(a.shape), dtype=str(a.dtype)) for k, a in data.items()})
        with patch.object(Path, "stat") as stat, patch.object(v.np, "load", side_effect=lambda path, **kw: data[path.stem]):
            stat.return_value.st_size = 512
            self.assertEqual(len(v._daily(Path("toy"), report, 2, 4)), 6)
            data["day_start_us"][0] += 1
            with self.assertRaisesRegex(ValueError, "GMT"):
                v._daily(Path("toy"), report, 2, 4)
            data["day_start_us"][0] -= 1
            data["position_delta_sse"] = data["position_delta_sse"][:, :2]
            with self.assertRaisesRegex(ValueError, "axes"):
                v._daily(Path("toy"), report, 2, 4)

    def test_nominal_alias_and_opposing_directions(self):
        data = example()
        result = v.verify_values(**data)
        self.assertEqual((result["computed_owner_coordinates"], result["aliases"], result["paired_columns"]), (1, 1, 4))
        signs = result["nominal_point_directions"]
        self.assertEqual((signs["position_gain"]["positive"], signs["degradation_difference"]["negative"]), (4, 4))
        data["tables"]["pairs"][1]["control_fault_owner"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "alias"):
            v.verify_values(**data)

    def test_reference_changes_detected_even_if_published_annual_totals_unchanged(self):
        for role in ("normal_primary", "normal_controls", "primary_fault"):
            data = example()
            source = data["refs"][role]
            source["model_sse"][:2, 0] += [1., -1.]
            with self.assertRaisesRegex(ValueError, "four-cell"):
                v.verify_values(**data)
            source["valid_count"][:2, 0] += [1, -1]
            with self.assertRaisesRegex(ValueError, "daily count"):
                v.verify_values(**data)

    def test_diagnostics_reference_total_and_signed_difference(self):
        data = example()
        record = data["tables"]["owner_records"][0]
        record["diagnostics"]["maximum_conservative_forward_error_bound"] = 1e-3
        with self.assertRaisesRegex(ValueError, "numerical"):
            v.verify_values(**data)
        data = example()
        data["arrays"]["matched_reference_sse"][0, 1] += 0.1
        with self.assertRaisesRegex(ValueError, "matched_reference"):
            v.verify_values(**data)
        data = example()
        data["arrays"]["degradation_delta_sse"][2, 3] *= -1
        with self.assertRaisesRegex(ValueError, "degradation_delta"):
            v.verify_values(**data)
