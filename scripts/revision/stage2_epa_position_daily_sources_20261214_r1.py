"""Compute-node join of the accepted EPA daily sources, one case at a time.

Inputs: reviewed pilot spec and map report, primary_parts(...)
for the original fault publications, coverage.for_join(...) for the accepted
score/check ranges. io is the original L1 join module for both cases.
Leave nominal multiplicities to four_cells.assemble. No scoring or dispatch.
"""
from pathlib import PurePosixPath


DAILY = ("day_start_us", "valid_count", "model_sse")


def _report(io, folder, task, case):
    report = io.read_json(folder / "complete.json", 32768)
    if (report["scheduler_task_id"] != task or report["future_read"] is not False
            or (case is not None and report["case"] != case)):
        raise ValueError("daily publication identity differs: " + str(folder))
    return report


def _indexed(io, folder, report):
    columns = io.read_json(folder / "columns.json", 4194304)
    return str(folder), report, columns, io.load_arrays(folder, report, DAILY)


def primary_parts(join, accepted_inputs, accepted_batches, *, records, io):
    """Attach the originally accepted worker node to each non-pilot publication."""
    base, parts = records.layout(join, accepted_inputs, accepted_batches)
    if join.CASE.startswith("L1"):
        nodes = {r["task_id"]: r["expected"]["node"] for r in join.input_layout()["targets"]}
    else:
        # The original join stored this exact list without node annotations.
        links = io.read_json(base / "source_bindings.json", 262144)
        if links["accepted_batches"] != accepted_batches or links["original_sources"] != parts:
            raise ValueError("original L2 batch or source assignment differs")
        nodes = {r["task_id"]: r["node"] for r in accepted_batches["items"]}
    pilot = records.PILOTS[join.CASE]
    return [p if p["task_id"] == pilot else dict(p, node=nodes[p["task_id"]]) for p in parts]


def _primary(io, case, parts, pilots):
    label = "block" if case.startswith("L1") else "batch"
    for part in parts:
        folder = PurePosixPath(part["source_directory"])
        report = _report(io, folder, part["task_id"], case)
        if (report["daily_columns"] != 2 * part["owners"]
                or (part["task_id"] != pilots[case] and report[label] != part["batch"])):
            raise ValueError("original primary block or batch differs")
        if part["task_id"] != pilots[case] and report["node"] != part["node"]:
            raise ValueError("original primary worker node differs")
        yield _indexed(io, folder, report)


def _pieces(io, worker, report, mapping, ranges):
    case = report["case"]
    for interval in ranges:
        k, start, stop = (interval[key] for key in ("budget", "start", "stop"))
        task = interval["shard_task_id"]
        req = dict(map_report=report, budget=k, start=start, stop=stop)
        expected = worker.expected(case, req, task, interval["node"])
        if (interval["case"] != case or interval["shard"] != expected["shard"]
                or interval["directory"] != expected["output"] or task == interval["check_task_id"]):
            raise ValueError("accepted range does not name its scoring publication")
        folder = PurePosixPath(expected["output"])
        score = _report(io, folder, task, case)
        if any(score[key] != value for key, value in expected.items()) or score["source_tasks"] != mapping["pilot_source_tasks"]:
            raise ValueError("shard attribution differs from original map or range")
        # The offset indexes the owner list, never the file's two-view columns.
        keys = mapping["new_by_budget"][str(k)][start:stop]
        piece = dict(worker.coordinate(case, req), keys=keys)
        owners = io.read_json(folder / "owner_records.json", 8192 * (stop - start))
        yield piece, io.load_arrays(folder, score, DAILY), owners


def load_case(report, spec, parts, ranges, *, io, worker, records, daily, cells):
    """Return the exact panel tuple for family.infer; no decisions or files are written."""
    case = report["case"]
    base = worker.ROOT / "data"
    folder = base / worker.MAP / case
    if (spec["data_root"] != str(base) or spec["future_read"] is not False
            or report["nominal_join_task"] != records.JOINS[case]
            or report["output"] != str(folder) or not 0 < report["map_bytes"] <= 32 * 1024**2
            or io.read_json(folder / "complete.json", 32768) != report):
        raise ValueError("different original case or map report")
    mapping = io.read_json(folder / "map.json", report["map_bytes"])
    if (mapping["case"] != case or mapping["owner_counts"] != report["owner_counts"]
            or mapping["pilot_task"] != report["pilot_task_id"] or mapping["unavailable"] != report["unavailable"]):
        raise ValueError("original map and owner sources differ")
    main = spec["normal_primary"]
    primary = base / main["directory"]
    original = _report(io, primary, main["task"], None)  # shared t30919 has both cases
    control = spec["cases"][case]["normal_controls"]
    other = base / control["directory"]
    pilot = base / spec["schema"] / case
    return daily.join(
        mapping,
        (str(primary), original, io.load_arrays(primary, original, DAILY)),
        _indexed(io, other, _report(io, other, control["task"], case)),
        _primary(io, case, parts, records.PILOTS),
        _indexed(io, pilot, _report(io, pilot, report["pilot_task_id"], case)),
        _pieces(io, worker, report, mapping, ranges),
        cells=cells, shards=worker.shards,
    )
