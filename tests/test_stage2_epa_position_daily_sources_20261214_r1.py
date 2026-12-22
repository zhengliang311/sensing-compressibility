"""New accepted-range -> published files -> joint daily panel interface, in memory only."""
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from scripts.revision import stage2_epa_placement_fault_coverage_20261213_r1 as coverage
from scripts.revision import stage2_epa_placement_fault_map_worker_20261213_r1 as maps
from scripts.revision import stage2_epa_position_daily_join_20261213_r1 as daily
from scripts.revision import stage2_epa_position_daily_sources_20261214_r1 as sources
from scripts.revision import stage2_epa_scenario_records_20261213_r1 as records
from scripts.revision import stage2_epa_l1_fault_join_20261126_r1 as l1
from scripts.revision import stage2_epa_l2_fault_join_20261205_r1 as l2
from tests.test_stage2_epa_position_daily_join_20261213_r1 import fixture, cells
from tests.test_stage2_epa_scenario_records_20261213_r1 import config


def publications(case):
    original = fixture(case)
    spec = json.loads((Path(__file__).parents[1] / "configs" /
                       "stage2_epa_placement_fault_pilot_binding_20261213_r1.json").read_bytes())["worker_spec"]
    worker = coverage.edge.w
    files, values, parts = {}, {}, []

    def add(directory, report, arrays, **tables):
        folder = PurePosixPath(directory)
        files[folder / "complete.json"] = report
        values[folder] = arrays
        for name, content in tables.items():
            files[folder / (name + ".json")] = content

    add(*original["normal_primary"])
    for name in ("controls", "pilot"):
        d, r, cols, a = original[name]
        add(d, r, a, columns=cols)
    label = "block" if case.startswith("L1") else "batch"
    for i, (d, r, cols, a) in enumerate(original["primary_sources"]):
        if r["scheduler_task_id"] != records.PILOTS[case]:
            r.update(scheduler_task_id=f"t7{i}", node="node002", **{label: str(i)})
        r.update(daily_columns=len(cols))
        parts.append(dict(source_directory=d, task_id=r["scheduler_task_id"], batch=str(i), owners=len(cols)//2))
        if r["scheduler_task_id"] != records.PILOTS[case]:
            parts[-1]["node"] = r["node"]
        add(d, r, a, columns=cols)

    mapping = original["mapping"]
    pilot = original["pilot"][1]
    pilot["scheduler_task_id"] = mapping["pilot_task"] = "t9101"
    for ref in mapping["owners"].values():
        if ref["source"] == "placement_pilot":
            ref["task"] = mapping["pilot_task"]
    folder = worker.ROOT / "data" / worker.MAP / case
    report = dict(maps.summarize(mapping, pilot), schema=worker.MAP, state=maps.STATE, case=case,
                  scheduler_task_id="t9102", verification_task_id="t9103", pilot_task_id=mapping["pilot_task"],
                  nominal_join_task=records.JOINS[case], output=str(folder), map_file="map.json", map_bytes=100,
                  node="node002", runtime=worker.RUNTIME, budgets=list(cells.GRID[case]), method="sample_lmmse",
                  views=list(cells.VIEWS), future_read=False)
    files[folder / "complete.json"] = report
    files[folder / "map.json"] = mapping
    intents = {k: [] for k in report["budgets"]}
    accepted = []
    for i, (piece, arrays, owners) in enumerate(original["new_shards"]):
        req = dict(map_report=report, **{k: piece[k] for k in ("budget", "start", "stop")})
        score = worker.expected(case, req, f"t80{i}", "node003")
        selected = set(piece["keys"])
        rows = [r for r in mapping["ledger"] if r["control_fault_owner"] in selected]
        directed = sum(r["priority"] == "leverage" for r in rows)
        score.update(source_tasks=mapping["pilot_source_tasks"], nominal_reference_rows=len(rows),
                     random_reference_rows=len(rows)-directed, leverage_reference_rows=directed,
                     alias_rows=len(rows)-len(owners))
        check = dict(score, state=coverage.check.w.STATE, task_id=score["scheduler_task_id"],
                     scheduler_task_id=f"t81{i}")
        accepted.append((req, score, check))
        intents[piece["budget"]].append(dict(worker.coordinate(case, req), map_task_id=report["scheduler_task_id"]))
        add(score["output"], score, arrays, owner_records=owners)
    ranges = coverage.for_join(report, intents, reversed(accepted))

    def load(folder, complete, names):
        assert tuple(names) == ("day_start_us", "valid_count", "model_sse")
        return values[folder]

    io = SimpleNamespace(read_json=lambda path, bound: files[path], load_arrays=load)
    return dict(report=report, spec=spec, parts=parts, ranges=ranges, io=io,
                worker=worker, records=records, daily=daily, cells=cells), files, values


class DailySources(TestCase):
    def test_primary_nodes_and_unannotated_original_l2_links(self):
        inputs = config("stage2_epa_joint792_inference_20261205_r1.accepted_inputs.json")
        batches = config("stage2_epa_l2_fault_join_20261205_r1.accepted_batches.json")
        west = sources.primary_parts(l1, inputs, None, records=records, io=None)
        self.assertEqual(tuple(p["node"] for p in west[:-1]), l1.BLOCK_NODES)
        self.assertNotIn("node", west[-1])
        base, original = records.layout(l2, inputs, batches)
        links = dict(accepted_batches=batches, original_sources=original)
        io = SimpleNamespace(read_json=lambda path, bound: {(base / "source_bindings.json", 262144): links}[path, bound])
        national = sources.primary_parts(l2, inputs, batches, records=records, io=io)
        self.assertEqual({p["task_id"]: p["node"] for p in national[:-1]},
                         {row["task_id"]: row["node"] for row in batches["items"]})
        self.assertNotIn("node", national[-1])
        self.assertNotIn("node", original[0])
        original[0]["source_directory"] = original[1]["source_directory"]
        with self.assertRaisesRegex(ValueError, "source assignment"):
            sources.primary_parts(l2, inputs, batches, records=records, io=io)

    def test_primary_wrong_worker_rejected_before_reading_its_arrays(self):
        for case in cells.GRID:
            args, files, _ = publications(case)
            part = next(p for p in args["parts"] if p["task_id"] != records.PILOTS[case])
            path = PurePosixPath(part["source_directory"]) / "complete.json"
            files[path]["node"] = "node006"
            io = SimpleNamespace(read_json=args["io"].read_json, load_arrays=lambda *a: self.fail("array read"))
            with self.assertRaisesRegex(ValueError, "primary worker node"):
                next(sources._primary(io, case, [part], records.PILOTS))

    def test_both_grids_from_accepted_ranges_to_cells(self):
        for case, count in zip(cells.GRID, (264, 176)):
            args, files, values = publications(case)
            self.assertTrue(any(r["start"] > 0 for r in args["ranges"]))
            panel = sources.load_case(**args)
            rows = cells.assemble(*panel)
            self.assertEqual(len(rows), count)
            mid, = [r for r in rows if r["arm"] == "physical_degree" and r["budget"] == cells.GRID[case][5]
                    and r["family"] == "random" and r["percent"] == 5]
            self.assertTrue(np.all(mid["cf"] == (50*4 + 49*5)/99))
            self.assertEqual(tuple(panel[-1].sum(axis=0)), cells.TOTALS[case])

    def test_primary_publication_must_match_original_source_not_just_owner_key(self):
        args, files, _ = publications("L2__full_training")
        part = next(p for p in args["parts"] if p["task_id"] != "t38232")
        report = files[PurePosixPath(part["source_directory"]) / "complete.json"]
        report["batch"] = "unrelated"
        with self.assertRaisesRegex(ValueError, "block or batch"):
            sources.load_case(**args)
        part["task_id"] = "t9129"
        with self.assertRaisesRegex(ValueError, "identity"):
            sources.load_case(**args)

    def test_same_directory_different_node_and_interchanged_score_check(self):
        args, _, _ = publications("L1__full_training")
        r = args["ranges"][0]
        r["node"] = "node004"
        with self.assertRaisesRegex(ValueError, "attribution"):
            sources.load_case(**args)
        r["node"] = "node003"
        r["shard_task_id"], r["check_task_id"] = r["check_task_id"], r["shard_task_id"]
        with self.assertRaisesRegex(ValueError, "identity"):
            sources.load_case(**args)

    def test_new_shard_uses_local_pair_and_actual_daily_counts(self):
        args, _, values = publications("L2__full_training")
        r = next(s for s in args["ranges"] if s["start"])
        n = values[PurePosixPath(r["directory"])]["valid_count"]
        n[0, 1] += 1
        n[1, 1] -= 1
        with self.assertRaisesRegex(ValueError, "daily target counts"):
            sources.load_case(**args)
