"""Small synthetic scalar contracts; no accepted originals or numerical work."""
import copy
import importlib.util
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/qualify_stage1_l5_tamu_remaining_20261029_r1.py"
SPEC = importlib.util.spec_from_file_location("new_tamu_l5_scalar_qualifier", SOURCE)
q = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(q)


def fixture():
    case = "tamu_load"
    item = dict(N=1125, T=8784, n_modes_max=1600, scale_id="tamu_load_N1125")
    baseline = [dict(epsilon=str(eps), best_rho="0.9") for eps in q.EPSILONS]
    targets = q.frozen.coordinates(case)
    records = []
    for index, target in enumerate(targets):
        count = len(target["subset"].split("+"))
        records.append(dict(schema="fixture", target=target, scheduler_task_id="t" + str(30000 + index), node="node002",
            N=1125, T=8784, subset_size=count, n_modes_max=1600, modes_returned=1600,
            spectrum_complete=False, solver_call="original_super_eigendecompose_eigsh_SM_ARPACK_default_tol_0",
            spectral_contract=q.CONTRACT, runtime=q.RUNTIME, decomposition_count=1, epsilon_decompositions_shared=True,
            baseline_rows_reused_without_recomputation=baseline, total_full_lifted_energy=1000.0 * count,
            captured_energy_fraction=1.000000000000002, layer5_metrics={"n_l5_slices": 12.0},
            quality=dict(finite=True, ascending=True, maximum_relative_residual=1e-12,
                gram_max_abs_error=1e-12, numerical_candidate=True),
            results=[dict(epsilon=eps, r_super=rank, k_star=rank / count, rho=1 - rank / (1125 * count),
                resolved=True, cap_hit=False) for eps, rank in zip(q.EPSILONS, (1000, 800, 500, 50))]))
    proof = dict(task_id="t21152", original="logs/retired_pilot.json", main_record="logs/retired_main.json",
        independent_record="logs/retired_independent.json")
    identity = dict(state=q.frozen.PILOT_STATE, case=case, N=1125, T=8784, subset="L5", omega=1,
        task_id="t21152", original=proof["original"], scientific_acceptance=True)
    main = dict(identity, main="PASS", node="node006", epsilon_order=q.EPSILONS, r_super_order=[984, 803, 493, 36])
    independent = dict(identity, independent="PASS")
    pilot = q.pilot_reference(case, item, main, independent, proof)
    return case, item, baseline, targets, records, pilot


def qualify(item, baseline, targets, records):
    return [q.qualify_coordinate(record, target, item, baseline, {"schema": "fixture"})
        for record, target in zip(records, targets)]


class NewScalarContracts(unittest.TestCase):
    def test_exact_key_join_ignores_input_order_reuses_pilot_and_retains_roundoff(self):
        case, item, baseline, targets, records, pilot = fixture()
        rows = qualify(item, baseline, targets, records)
        report = q.join_case(case, item, list(reversed(rows)), pilot, baseline)
        self.assertEqual(report["coordinates"], 10)
        self.assertEqual([row["target"] for row in report["coordinate_qualifications"]], targets)
        self.assertTrue(report["all_four_union_best_certified"])
        self.assertFalse(report["scientific_acceptance"])
        self.assertFalse(report["global_count_promotion"])
        self.assertEqual(rows[0]["captured_energy_fraction"], 1.000000000000002)
        self.assertEqual(pilot["state"], "REUSED_FINAL_PILOT_ACCEPTANCE_NOT_REVALIDATED")

    def test_unresolved_upper_bound_is_retained_and_quality_failure_blocks_union(self):
        case, item, baseline, targets, records, pilot = fixture()
        record = records[0]
        record["results"][0] = dict(epsilon=0.05, r_super=1600, k_star=320.0,
            rho=1 - 1600 / 5625, resolved=False, cap_hit=True)
        rows = qualify(item, baseline, targets, records)
        report = q.join_case(case, item, rows, pilot, baseline)
        self.assertEqual(rows[0]["state"], "NUMERICALLY_VALID_TRUNCATED_STATIC_L5_COORDINATE_PARTIAL_RESOLUTION")
        self.assertFalse(rows[0]["results"][0]["accepted_resolved_scientific_point"])
        self.assertEqual(report["summaries"][0]["unresolved_quality_pass_keys"], [targets[0]["key"]])
        self.assertTrue(report["all_four_union_best_certified"])
        records[1]["quality"].update(maximum_relative_residual=2e-7, numerical_candidate=False)
        rows = qualify(item, baseline, targets, records)
        report = q.join_case(case, item, rows, pilot, baseline)
        self.assertEqual(rows[1]["state"], "NUMERICAL_QUALITY_FAILED_RETAINED_NOT_ACCEPTED")
        self.assertEqual(report["numerical_quality_failed_keys"], [targets[1]["key"]])
        self.assertFalse(report["all_four_union_best_certified"])

    def test_missing_duplicate_and_inconsistent_rank_or_quality_are_not_merged(self):
        case, item, baseline, targets, records, pilot = fixture()
        rows = qualify(item, baseline, targets, records)
        for broken in (rows[:-1], rows[:-1] + [rows[0]]):
            with self.assertRaises(ValueError):
                q.join_case(case, item, broken, pilot, baseline)
        for field, value in (("r_super", 10), ("rho", 0.5)):
            broken = copy.deepcopy(records[0]); broken["results"][0][field] = value
            with self.assertRaises(ValueError):
                q.qualify_coordinate(broken, targets[0], item, baseline, {"schema": "fixture"})
        broken = copy.deepcopy(records[0]); broken["quality"]["maximum_relative_residual"] = 2e-7
        with self.assertRaises(ValueError):
            q.qualify_coordinate(broken, targets[0], item, baseline, {"schema": "fixture"})


if __name__ == "__main__":
    unittest.main()
