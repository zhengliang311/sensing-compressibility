"""Synthetic compact producer records; only metadata plans are read from disk."""
import csv
import json
from pathlib import Path
import unittest

from scripts.revision import sensing_v3_response_read_20261213_r1 as reader


ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "configs/sensing_v3_response_sources_20261213_r1.json").read_text(encoding="utf-8"))
TRAIN = {c["case_id"]: c for c in json.loads((ROOT / PLAN["training_inputs"]).read_text(encoding="utf-8"))["cases"]}
with (ROOT / PLAN["grid"]).open(encoding="utf-8-sig", newline="") as stream:
    GRID = {r["case_id"]: [int(r[k]) for k in PLAN["common_grid_fields"]] for r in csv.DictReader(stream)}


def synthetic(case_id):
    case = next(c for c in PLAN["cases"] if c["case_id"] == case_id)
    layout, tr = PLAN["layouts"][case["layout"]], TRAIN[case_id]
    reports = {}
    for f in case["files"]:
        directory = PLAN["data_root"] + "/" + f["remote_directory"]
        task = f["scheduler_task_id"]
        report = dict(schema=layout["schema"], state=layout["state"], scheduler_task_id=task,
                      uid=1004, gid=1008, case=tr["source_case"], method="sample_lmmse", output=directory,
                      expected_budgets=f["expected_budgets"].copy(), validation_rows=case["validation_rows"],
                      future_read=False, formal_inference_or_count_selection=False, results=[])
        if "shard" in f:
            report.update(shard=f["shard"], validation_GMT=case["validation_GMT"], retraining=False,
                          prediction_semantics="decoder_output_before_retained_observed_truth_substitution",
                          scoring_definition="stage2_epa_guideline_scoring_20261109_r1",
                          all_network_scoring_uses_matched_retained_observations=True)
        else:
            report.update(N=tr["N"], unit=tr["unit"], candidate_capacity=tr["n_candidate"],
                          sentinel_count=tr["n_sentinel"], partition_task=tr["partition_task"],
                          fit_task=tr["fit_task"], placement="accepted_stage1_ranking_excluding_fixed_sentinels",
                          time_basis=case["time_basis"], same_information_reference=True,
                          five_placement_comparison=False, raw_valid_truth_only=True, training_or_ID_redraw=False)
            if case["layout"] == "simbench":
                report.update(validation_first_timestamp_us=1470580200000000,
                              validation_last_timestamp_us=1473741900000000, sampling_seconds=900,
                              all_finite_mask_from_original_boundary_semantics=True)
            else:
                report.update(validation_interval=case["validation_interval"],
                              original_above_capacity_requests=case["original_above_capacity_requests"])
        for b in report["expected_budgets"]:
            row, views = dict(budget=b), {}
            for j, name in enumerate(("all_network", "fixed_sentinel")):
                n = reader.SOURCES[case_id].counts[j]
                values = dict(target_observation_count=n, sum_squared_error=n * (b + j)**2)
                if "shard" in f:
                    values["requested_target_count"] = 8760 * (tr["N"] if j == 0 else tr["n_sentinel"])
                else:
                    values["prediction_coverage_given_observed_truth"] = 1.
                views[name] = values
            if "shard" in f:
                path = directory + "/k%04d" % b
                row.update(hourly=views, daily={}, selected_lambda=None, prediction_available=True,
                           prediction_shape=[8760, tr["N"]], prediction_dtype="float64",
                           prediction_path=path + "/prediction_original.npy", score_path=path + "/score.json",
                           status="scored_no_service_acceptance")
            else:
                row["views"] = views
            report["results"].append(row)
        reports[task] = report
    return reports


class Unreadable(dict):
    def __getitem__(self, key):
        raise AssertionError("unselected label accessed")

    get = __getitem__


class ResponseReaderTest(unittest.TestCase):
    def test_all_families_grids_and_views(self):
        total = 0
        for case in PLAN["cases"]:
            key = case["case_id"]
            for j, view in enumerate(reader.VIEWS):
                for common, b in ((True, GRID[key]), (False, case["full_budgets"])):
                    with self.subTest(case=key, view=view, common=common):
                        data = reader.extract_case(PLAN, key, synthetic(key), view, common_only=common)
                        self.assertEqual(data, dict(view=view, budgets=b, rmse=[float(v+j) for v in b]))
                        total += len(b)
        self.assertEqual(total, 154 + 96)

    def test_common_has_no_access_to_other_losses(self):
        for key in GRID:
            reports = synthetic(key)
            for report in reports.values():
                for row in report["results"]:
                    field = "hourly" if "shard" in report else "views"
                    if row["budget"] not in GRID[key]:
                        row[field] = Unreadable()
                    else:
                        row[field]["fixed_sentinel"] = Unreadable()
            result = reader.extract_case(PLAN, key, reports, "all_network", common_only=True)
            self.assertEqual(result["budgets"], GRID[key])
            with self.assertRaises(AssertionError):
                reader.extract_case(PLAN, key, reports, "all_network", common_only=False)

    def test_shard_and_metadata_mismatches(self):
        for key, patch in (("epa_88101_L2", dict(shard="high5")),
                           ("epa_88101_L1", dict(validation_GMT=[])),
                           ("simbench_power_L0", dict(validation_last_timestamp_us=0)),
                           ("simbench_power_L0", dict(all_finite_mask_from_original_boundary_semantics=False)),
                           ("tamu_load_N1125", dict(unit="kW")), ("eea_germany_L0", dict(validation_interval=[])),
                           ("webtris_m25_L0", dict(placement="physical_degree")),
                           ("eea_germany_L0", dict(raw_valid_truth_only=False)),
                           ("eea_germany_L0", dict(scheduler_task_id="t99999")),
                           ("webtris_m25_L0", dict(method="tikhonov")),
                           ("eea_germany_L0", dict(future_read=True)), ("eea_germany_L0", dict(state="done"))):
            reports = synthetic(key)
            next(iter(reports.values())).update(patch)
            with self.subTest(key=key, patch=patch), self.assertRaises(ValueError):
                reader.extract_case(PLAN, key, reports, "all_network", common_only=True)

    def test_reject_mixed_sources_and_incomplete_noncommon_grid(self):
        key = "epa_88101_L1"
        reports = synthetic(key)
        for wrong in ({"t30797": reports["t30797"]}, {**reports, **synthetic("eea_germany_L0")}):
            with self.assertRaises(ValueError):
                reader.extract_case(PLAN, key, wrong, "fixed_sentinel", common_only=True)
        rows = reports["t30802"]["results"]
        rows[0]["budget"] = rows[1]["budget"]
        with self.assertRaises(ValueError):
            reader.extract_case(PLAN, key, reports, "fixed_sentinel", common_only=True)

    def test_preserve_extreme_and_zero_sse_reject_invalid_or_wrong_coverage(self):
        key = "webtris_m25_L0"
        reports = synthetic(key)
        rows = reports["t30945"]["results"]
        rows[-2]["views"]["all_network"]["sum_squared_error"] = 1326638 * 10**18
        point = rows[-1]["views"]["all_network"]
        point["sum_squared_error"] = 0.
        self.assertEqual(reader.extract_case(PLAN, key, reports, "all_network",
                                            common_only=False)["rmse"][-2:], [1e9, 0.])
        for patch in (dict(sum_squared_error=-1.), dict(sum_squared_error=float("nan")),
                      dict(target_observation_count=1326637), dict(prediction_coverage_given_observed_truth=.99)):
            rows[-1]["views"]["all_network"] = dict(point, **patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                reader.extract_case(PLAN, key, reports, "all_network", common_only=True)
        epa = synthetic("epa_88101_L2")
        epa["t30798"]["results"][0]["hourly"]["fixed_sentinel"]["requested_target_count"] = 1
        with self.assertRaises(ValueError):
            reader.extract_case(PLAN, "epa_88101_L2", epa, "fixed_sentinel", common_only=True)
