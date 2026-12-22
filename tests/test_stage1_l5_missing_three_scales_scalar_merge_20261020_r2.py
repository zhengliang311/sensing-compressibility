"""First tests of scalar convergence, not a new eigensolve or old test replay."""
import copy
from pathlib import Path
import sys
import unittest

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import merge_stage1_l5_missing_three_scales_scalars_once_20261020_r2 as merge


class NewScalarMergeTests(unittest.TestCase):
    def fixture(self):
        config, targets = merge.dispatch.definition()
        baselines = {case: merge.dispatch.worker.baseline_rows(LOCAL / item["accepted_baseline"], item) for case, item in config["cases"].items()}
        records = []
        for target in targets:
            item = config["cases"][target["case"]]; count = len(target["subset"].split("+"))
            modes = min(item["n_modes_max"], item["N"] * count)
            record = dict(schema=merge.dispatch.NAME, state="STATIC_L5_NATURAL_SHARD_CANDIDATE_PUBLISHED", target=target,
                source_cache=item["cache"], N=item["N"], T=item["T"], n_modes_max=item["n_modes_max"], subset_size=count,
                baseline_reference=str(merge.dispatch.worker.SNAPSHOT / item["snapshot_baseline"]),
                baseline_rows_reused_without_recomputation=baselines[target["case"]], spectral_contract=config["spectral_contract"],
                decomposition_count=1, epsilon_decompositions_shared=True, modes_returned=modes, total_full_lifted_energy=1000.0 * count,
                quality=dict(finite=True, ascending=True, maximum_relative_residual=1e-12, gram_max_abs_error=1e-12, numerical_candidate=True),
                results=[dict(epsilon=eps, r_super=rank, k_star=rank / count, rho=1 - rank / (item["N"] * count), resolved=True, cap_hit=False)
                         for eps, rank in zip(config["epsilons"], (4, 3, 2, 1))])
            record.update({key: False for key in ("static_baseline_recomputed", "new_hashes_computed", "arrays_published", "stage1b_or_stage2_science", "scientific_acceptance", "global_count_promotion")})
            records.append(record)
        return config, targets, records, baselines

    def test_complete_matrix_has12_summaries_but_no_automatic_acceptance(self):
        result = merge.converge(*self.fixture())
        self.assertEqual(result["coordinates"], 33)
        self.assertEqual(len(result["summaries"]), 12)
        self.assertFalse(result["scientific_acceptance"])
        self.assertTrue(all(not row["global_count_promotion"] for row in result["summaries"]))

    def test_failed_quality_cannot_certify_or_hide_behind_resolved_rank(self):
        config, targets, records, baselines = self.fixture()
        records[0]["quality"].update(maximum_relative_residual=1e-5, numerical_candidate=False)
        result = merge.converge(config, targets, records, baselines)
        affected = [row for row in result["summaries"] if row["case"] == targets[0]["case"]]
        self.assertTrue(all(not row["best_including_accepted_static_certified_by_original_upper_bound_rule"] for row in affected))
        self.assertEqual(result["numerical_quality_failed_keys"], [targets[0]["key"]])

    def test_missing_coordinate_or_wrong_shared_parseval_denominator_holds(self):
        config, targets, records, baselines = self.fixture()
        with self.assertRaisesRegex(ValueError, "every distinct"):
            merge.converge(config, targets, records[:-1], baselines)
        wrong = copy.deepcopy(records)
        wrong[1]["total_full_lifted_energy"] *= 2
        with self.assertRaisesRegex(ValueError, "same full node-signal denominator"):
            merge.converge(config, targets, wrong, baselines)


if __name__ == "__main__":
    unittest.main()
