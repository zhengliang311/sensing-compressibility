"""One accepted placement/outage request -> the case panel for family.infer.

Compute-node use only. The caller supplies the shard and scenario modules
from the existing shard-check and stored-scenario load_worker() functions.
No fitting, prediction, resampling, file publication or scientific decision.
"""
from pathlib import PurePosixPath


if __package__:
    from . import stage2_epa_position_daily_sources_20261214_r1 as sources
    from . import stage2_epa_position_daily_join_20261213_r1 as daily
    from . import stage2_epa_placement_fault_four_cells_20261213_r1 as cells
else:
    import stage2_epa_position_daily_sources_20261214_r1 as sources
    import stage2_epa_position_daily_join_20261213_r1 as daily
    import stage2_epa_placement_fault_four_cells_20261213_r1 as cells


def _declarations(case, request, worker, scenario):
    """Resolve the installed case declarations before either inventory or reading."""
    report = request["report"]
    if (case not in cells.GRID or report["case"] != case or not request["ranges"]
            or report["budgets"] != list(cells.GRID[case]) or scenario.ROOT != worker.ROOT
            or report["nominal_join_task"] != scenario.records.JOINS[case]):
        raise ValueError("different case, budget grid or primary join")

    mapper = worker.load_mapper()
    pilot = mapper.load_pilot()
    join, io = scenario.modules(case)
    spec = io.read_json(pilot.SNAPSHOT / (pilot.NAME + ".json"), 65536)
    pilot.validate_spec(spec)
    inputs = io.read_json(scenario.INPUTS, 65536)
    mapper.inputs.source_inputs(case, spec, inputs)
    cfg = spec["cases"][case]
    if (report["pilot_task_id"] != mapper.CASES[case]["pilot"]
            or report["priority_plan_task"] != cfg["priority_plan"]["task"]
            or report["controls"] != cfg["controls"] or cfg["valid_counts"] != list(cells.TOTALS[case])):
        raise ValueError("original pilot, priority plan or control scope differs")

    batches = io.read_json(scenario.BATCHES, 65536) if case == scenario.dist.L2 else None
    parts = sources.primary_parts(join, inputs, batches, records=scenario.records, io=io)
    # The middle-budget source used by the placement pilot must be the very
    # same publication in the original full-panel join, not an extra source.
    ref = cfg["primary_fault"]
    matches = [p for p in parts if p["batch"] == ref["owner_group"]]
    if (len(matches) != 1 or matches[0]["task_id"] != ref["task"]
            or matches[0]["source_directory"] != str(worker.ROOT / "data" / ref["directory"])
            or 2 * matches[0]["owners"] != ref["source_columns"]):
        raise ValueError("original fault source for the placement pilot differs")

    return report, pilot, spec, parts, io


def source_files(case, request, *, worker, scenario):
    """Path -> byte limit for load_case only. No stat or opening these publications."""
    report, pilot, spec, parts, _ = _declarations(case, request, worker, scenario)
    base = worker.ROOT / "data"
    folder = base / worker.MAP / case
    paths = {folder / "complete.json": 32768, folder / "map.json": report["map_bytes"]}

    def arrays(directory, width):
        if directory / "complete.json" in paths:
            raise ValueError("repeated daily publication")
        paths[directory / "complete.json"] = 32768
        for field in sources.DAILY:
            columns = 1 if field == "day_start_us" else width
            paths[directory / (field + ".npy")] = 365 * 8 * columns + 512

    def indexed(directory, width):
        arrays(directory, width)
        paths[directory / "columns.json"] = 4194304

    widths = pilot._widths(case, spec)
    arrays(base / spec["normal_primary"]["directory"], widths["normal_primary"])
    indexed(base / spec["cases"][case]["normal_controls"]["directory"], widths["normal_controls"])
    indexed(base / spec["schema"] / case, 2 * report["owner_counts"]["placement_pilot"])
    for part in parts:
        indexed(PurePosixPath(part["source_directory"]), 2 * part["owners"])
    for interval in request["ranges"]:
        req = dict(map_report=report, **{k: interval[k] for k in ("budget", "start", "stop")})
        task = interval["shard_task_id"]
        score = worker.expected(case, req, task, interval["node"])
        if (interval["case"] != case or interval["shard"] != score["shard"]
                or interval["directory"] != score["output"] or task == interval["check_task_id"]):
            raise ValueError("different scoring publication")
        directory = PurePosixPath(score["output"])
        arrays(directory, score["daily_columns"])
        paths[directory / "owner_records.json"] = 8192 * score["computed_owner_coordinates"]
    return paths


def build(case, request, *, worker, scenario):
    """Use position_daily_request.request(case), retaining the original owner and day axes."""
    report, pilot, spec, parts, io = _declarations(case, request, worker, scenario)
    panel = sources.load_case(report, spec, parts, request["ranges"], io=io, worker=worker,
                              records=scenario.records, daily=daily, cells=cells)
    if panel[0]["pilot_source_tasks"] != {k: r["task"] for k, r in pilot._references(case, spec).items()}:
        raise ValueError("map does not reference the original five pilot inputs")
    return panel
