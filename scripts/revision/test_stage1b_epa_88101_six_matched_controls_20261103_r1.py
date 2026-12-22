"""FIRST new EPA bindings and six-case scalar join only; no scientific math run."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import stage1b_epa_88101_six_matched_controls_20261103_r1 as worker


def metadata(case):
    target, paths = worker.specification(case), worker.paths_for(case)
    graph = dict(schema=worker.GRAPH_NAME, scheduler_task_id=target["graph_task"], case=case,
        view=target["view"], scale_id=target["scale_id"], source_view=paths["boundary"], boundary_task_id=target["boundary_task"],
        state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", summary=dict(physical_node_count=target["N"], K_op=target["K_op"],
        complete_spectrum=True, resolved=True, certified_eigenspace_block_ends=[target["N"]]), held_block_read=False, validation_or_future_read=False)
    boundary = dict(schema=worker.BOUNDARY_NAME, scale_id=target["scale_id"], source_task_id="t24652",
        source_unit="Micrograms/cubic meter (LC)", training_cohort_definition=dict(primary_parameter="88101", fitting_view=target["view"]),
        validation_or_future_read=False, summary=dict(case=case, retained_stations=target["N"], train_rows=target["fitting_rows"],
        held_rows=target["held_rows"], held_first_timestamp_us=target["held_first_timestamp_us"],
        held_last_timestamp_us=target["held_last_timestamp_us"], held_observed_count=target["held_observed_count"]))
    primary = dict(schema=worker.PRIMARY_NAME, state="FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY",
        scheduler_task_id=target["primary_task"], original_fitting_graph_task=target["graph_task"], original_boundary_task=target["boundary_task"],
        target={**target, "boundary": paths["boundary"], "graph": paths["graph"]}, physical_nodes=target["N"], fixed_K=target["K_op"], held_rows=target["held_rows"],
        captured_operational_input_energy=target["accepted_main_numerator"], held_operational_input_energy=target["accepted_full_held_denominator"],
        captured_fraction_at_fixed_K=target["accepted_main_fraction"], observed_coverage=dict(count=target["held_observed_count"]),
        mask_role="coverage_only_not_filled_values_as_truth", denominator="full_held_operational_input_energy_not_energy_in_supplied_modes",
        basis_refit=False, K_reselected=False, held_mean_reestimated=False, validation_or_future_read=False, matched_controls_run=False)
    return graph, boundary, primary


def complete(case, task):
    target = worker.specification(case); main = target["accepted_main_fraction"]
    return dict(schema=worker.NAME, state="SIX_CASE_PAIRED_CONTROLS_PUBLISHED_ONLY", case=case, target=target,
        scheduler_task_id=task, main_method_rescored=False, main_basis_refit=False, main_K_reselected=False,
        held_mean_reestimated=False, validation_or_future_read=False, physical_nodes=target["N"], fixed_K=target["K_op"], held_rows=target["held_rows"],
        accepted_main_fraction=main, accepted_main_numerator=target["accepted_main_numerator"],
        accepted_full_held_denominator=target["accepted_full_held_denominator"], control_full_held_denominator=target["accepted_full_held_denominator"],
        control_computed_full_held_energy=target["accepted_full_held_denominator"],
        physical=dict(fixed_K=target["K_op"], lower_complete_block_rank=target["K_op"], upper_complete_block_rank=target["K_op"],
            captured_fraction_lower=.4, captured_fraction_upper=.4, delta_physical_bounds=[main - .4, main - .4],
            exact_rank_K_status="identified", captured_fraction_at_fixed_K=.4, delta_physical_at_fixed_K=main - .4),
        random=dict(zero_block_dimension=0, degenerate_fixed_subspace=False, root_seed=20261018,
            family_index=target["family_index"], fold_index=target["fold_index"], replicate_count=99, replicate_indices=list(range(99)),
            replicates=[dict(replicate=i, fraction=.5, delta=main - .5) for i in range(99)], mean_fraction=.5, delta_random=main - .5))


class NewSixCaseBindings(unittest.TestCase):
    def test_first_source_inputs_posix_paths_and_real_shape_size_bounds(self):
        for case in worker.CASES:
            inputs = worker.source_inputs(case)
            self.assertEqual(len(inputs), 12)
            self.assertTrue(all(set(record) == {"path", "max_bytes"} and record["path"].startswith("/home/")
                and "\\" not in record["path"] and record["max_bytes"] > 0 for record in inputs.values()))
            target = worker.specification(case)
            self.assertEqual(inputs["held"]["max_bytes"], target["N"] * target["held_rows"] * 8 + 65536)
            self.assertEqual(inputs["graph_ids"]["max_bytes"], target["N"] * 44 + 65536)
            self.assertEqual(inputs["basis"]["max_bytes"], target["N"] ** 2 * 8 + 65536)
            self.assertEqual(inputs["physical"]["max_bytes"], 8 * 1024**2)
            self.assertEqual(inputs["original_math"], dict(path=worker.CONTROL_SOURCE.as_posix(), max_bytes=65536))
            self.assertFalse(any("train_model_input" in row["path"] or "observed.npy" in row["path"] for row in inputs.values()))

    def test_fixed_config_matches_six_actual_primaries_and_seed_coordinates(self):
        config = json.loads((Path(__file__).resolve().parents[2] / "configs" / (worker.NAME + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(config, worker.binding_definition())
        self.assertEqual([worker.specification(c)["primary_task"] for c in worker.CASES], ["t26968", "t26969", "t26970", "t26971", "t26972", "t26973"])
        self.assertEqual([(worker.specification(c)["family_index"], worker.specification(c)["fold_index"]) for c in worker.CASES],
            [(5, 0), (5, 1), (5, 2), (6, 0), (6, 1), (6, 2)])
        self.assertEqual(config["replicate_indices"], list(range(99)))
        for case in worker.CASES:
            self.assertEqual(worker.specification(case)["output"], worker.paths_for(case)["output"])

    def test_new_metadata_rejects_wrong_primary_denominator_or_cohort(self):
        case = next(iter(worker.CASES)); graph, boundary, primary = metadata(case)
        worker.validate_metadata(case, graph, boundary, primary)
        for field, value in [("scheduler_task_id", "t7309"), ("held_operational_input_energy", 123.0)]:
            wrong = copy.deepcopy(primary); wrong[field] = value
            with self.assertRaisesRegex(RuntimeError, "primary"):
                worker.validate_metadata(case, graph, boundary, wrong)
        wrong = copy.deepcopy(boundary); wrong["training_cohort_definition"]["primary_parameter"] = "88502"
        with self.assertRaisesRegex(RuntimeError, "boundary"):
            worker.validate_metadata(case, graph, wrong, primary)

    def test_thin_call_reuses_primary_and_calls_original_pair_once(self):
        case = next(iter(worker.CASES)); target = worker.specification(case)
        graph, _, primary = metadata(case)
        arrays = {role: object() for role in ("held", "center", "physical", "values", "basis")}
        controls = SimpleNamespace(paired_controls=Mock(return_value={"synthetic": True}))
        self.assertEqual(worker.compute(case, arrays, graph, primary, controls), {"synthetic": True})
        controls.paired_controls.assert_called_once_with(arrays["held"], arrays["center"], arrays["physical"], arrays["values"], arrays["basis"],
            graph["summary"]["certified_eigenspace_block_ends"], rank=target["K_op"], accepted_main_fraction=target["accepted_main_fraction"],
            accepted_denominator=target["accepted_full_held_denominator"], family=5, fold=0)

    def test_unique_six_join_rejects_missing_duplicate_denominator_and_replica(self):
        tasks = {case: "t" + str(90000 + i) for i, case in enumerate(worker.CASES)}
        records = [complete(case, task) for case, task in tasks.items()]
        result = worker.merge_six_cases(list(reversed(records)), tasks)
        self.assertEqual([row["case"] for row in result["cases"]], list(worker.CASES))
        self.assertFalse(result["folds_pooled_as_independent_networks"])
        with self.assertRaises(ValueError):
            worker.merge_six_cases(records[:-1], tasks)
        bad = copy.deepcopy(records); bad[-1] = copy.deepcopy(bad[0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            worker.merge_six_cases(bad, tasks)
        bad = copy.deepcopy(records); bad[0]["control_full_held_denominator"] = 123.0
        with self.assertRaisesRegex(ValueError, "denominator"):
            worker.merge_six_cases(bad, tasks)
        bad = copy.deepcopy(records); bad[0]["random"]["replicates"][-1]["replicate"] = 97
        with self.assertRaisesRegex(ValueError, "0..98"):
            worker.merge_six_cases(bad, tasks)


if __name__ == "__main__":
    unittest.main()
