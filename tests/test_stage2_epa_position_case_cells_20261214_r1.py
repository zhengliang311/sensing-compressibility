"""Installed manifest names and approved declarations, synthetic daily cells only."""
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_position_case_cells_20261214_r1 as target
from scripts.revision import stage2_epa_placement_fault_map_worker_20261213_r1 as mapper
from scripts.revision import stage2_epa_placement_fault_pilots_20261213_r1 as pilot
from scripts.revision import stage2_epa_scenario_worker_20261213_r1 as scenario
from tests.test_stage2_epa_position_daily_sources_20261214_r1 import publications, l1, l2, config


def example(join):
    case = join.CASE
    args, files, _ = publications(case)
    io, worker = args["io"], args["worker"]
    spec = config(pilot.NAME + ".reviewed_inputs.json")
    files[pilot.SNAPSHOT / (pilot.NAME + ".json")] = spec
    files[scenario.INPUTS] = config("stage2_epa_joint792_inference_20261205_r1.accepted_inputs.json")
    cfg = spec["cases"][case]
    if join is l2:
        batches = config(l2.NAME + ".accepted_batches.json")
        files[scenario.BATCHES] = batches
        base, parts = scenario.records.layout(join, files[scenario.INPUTS], batches)
        files[base / "source_bindings.json"] = dict(accepted_batches=batches, original_sources=parts)
    report = args["report"]
    report["priority_plan_task"] = cfg["priority_plan"]["task"]
    req = dict(report=report, ranges=args["ranges"])
    # The shared synthetic map has a fictional pilot ID, but uses real role names.
    maps = SimpleNamespace(load_pilot=lambda: pilot, inputs=mapper.inputs,
                           CASES={case: dict(pilot=report["pilot_task_id"])})
    original = target.sources.load_case

    def synthetic_files(report, spec, parts, ranges, **kwargs):
        # Only replace the hundreds of real publication folders with the few
        # synthetic folders after the full manifest and node handoff.
        if len(parts) != (11 if join is l1 else 246) or not all(p["node"] for p in parts[:-1]):
            raise AssertionError("incomplete primary layout")
        return original(report, spec, args["parts"], ranges, **kwargs)

    def build(operation=target.build):
        with patch.object(worker, "load_mapper", return_value=maps), \
             patch.object(scenario, "modules", return_value=(join, io)), \
             patch.object(target.sources, "load_case", side_effect=synthetic_files):
            return operation(case, req, worker=worker, scenario=scenario)
    return build, req, files


class DailyInventory(TestCase):
    def test_declared_inputs_only_for_both_cases(self):
        for join, groups, width in ((l1, 11, 60), (l2, 246, 40)):
            run, req, files = example(join)
            report = req["report"]
            spec = files[pilot.SNAPSHOT / (pilot.NAME + ".json")]
            root = pilot.ROOT / "data"
            primary = root / spec["normal_primary"]["directory"]
            control = root / spec["cases"][join.CASE]["normal_controls"]["directory"]
            paths = run(target.source_files)
            self.assertEqual(len(paths), 16 + 5 * (groups + len(req["ranges"])))
            self.assertEqual(paths[mapper.OUTPUT / join.CASE / "map.json"], report["map_bytes"])
            self.assertEqual(paths[primary / "model_sse.npy"], 365 * 8 * 88 + 512)
            self.assertNotIn(primary / "columns.json", paths)
            self.assertEqual(paths[control / "valid_count.npy"], 365 * 8 * width + 512)
            self.assertEqual(paths[pilot.OUTPUT / join.CASE / "model_sse.npy"],
                             365 * 8 * 2 * report["owner_counts"]["placement_pilot"] + 512)
            self.assertEqual(paths[join.PILOT / "model_sse.npy"], 365 * 8 * 32 + 512)
            self.assertEqual({p.name for p in paths if p.suffix == ".npy"},
                             {"day_start_us.npy", "valid_count.npy", "model_sse.npy"})
            for r in req["ranges"]:
                directory = PurePosixPath(r["directory"])
                n = r["stop"] - r["start"]
                self.assertEqual(paths[directory / "day_start_us.npy"], 365 * 8 + 512)
                self.assertEqual(paths[directory / "model_sse.npy"], 365 * 8 * 2 * n + 512)
                self.assertEqual(paths[directory / "owner_records.json"], 8192 * n)
                self.assertNotIn(directory / "columns.json", paths)

    def test_reject_repeated_or_misnamed_range(self):
        run, req, _ = example(l1)
        r = req["ranges"][0]
        for change in (dict(directory=req["ranges"][1]["directory"]),
                       dict(check_task_id=r["shard_task_id"])):
            with patch.dict(r, change), self.assertRaisesRegex(ValueError, "scoring publication"):
                run(target.source_files)
        req["ranges"].append(r)
        with self.assertRaisesRegex(ValueError, "repeated daily publication"):
            run(target.source_files)


class CaseCells(TestCase):
    def test_both_declared_layouts_feed_four_cells_without_inference(self):
        for join, expected in ((l1, 264), (l2, 176)):
            build, _, _ = example(join)
            panel = build()
            rows = target.cells.assemble(*panel)
            self.assertEqual(len(rows), expected)
            self.assertEqual(tuple(panel[-1].sum(axis=0)), target.cells.TOTALS[join.CASE])
            self.assertTrue(all(r["case"] == join.CASE for r in rows))

    def test_reject_wrong_priority_and_mismatched_middle_source(self):
        build, req, _ = example(l1)
        with patch.dict(req["report"], priority_plan_task="t39085"), self.assertRaisesRegex(ValueError, "priority"):
            build()
        parts = target.sources.primary_parts

        def swapped(*args, **kwargs):
            result = parts(*args, **kwargs)
            result[0]["task_id"] = result[1]["task_id"]
            return result

        with patch.object(target.sources, "primary_parts", side_effect=swapped), \
             self.assertRaisesRegex(ValueError, "fault source"):
            build()

    def test_l2_must_bind_unmodified_join_before_loading_daily_files(self):
        build, _, files = example(l2)
        files[l2.OUTPUT / "source_bindings.json"]["original_sources"].pop()
        with self.assertRaisesRegex(ValueError, "source assignment"):
            build()
