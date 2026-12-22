"""One new paired physical/random-control task per accepted held fold."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SCHEMA = "stage1b_fixed_basis_paired_controls_20261018_r1"
MEMORY_BYTES = 4 * 1024**3
CPU_NODES = tuple(f"node{i:03d}" for i in range(1, 7))
ANNUAL_VIEWS = ("train2018_hold2019", "train2018_2019_hold2020", "train2018_2020_hold2021")
FAMILIES = {
    "epa": dict(index=0, graph_prefix="stage1b_epa_air_graph_20261017_r1__",
        boundary="stage1b_epa_california_calendar_boundary_20261017_r1",
        primary_prefix="stage1b_epa_fixed_basis_held_operational_20261017_r1__",
        source_unit="Micrograms/cubic meter (LC)", center="analysis_center_z.npy",
        held="held_training_model_input_z.npy", sampling_minutes=60,
        folds={view: dict(index=index, nodes=nodes, rank=rank, rows=rows, graph_task=graph, primary_task=primary,
                          held_start=f"{2019 + index}-01-01T00:00")
               for index, (view, nodes, rank, rows, graph, primary) in enumerate(zip(ANNUAL_VIEWS,
                   (97, 94, 88), (81, 81, 74), (8760, 8784, 8760),
                   ("t7162", "t7163", "t7164"), ("t7309", "t7310", "t7311")))}),
    "eea": dict(index=1, graph_prefix="stage1b_eea_air_graph_20261017_r1__",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1",
        primary_prefix="stage1b_eea_fixed_basis_held_operational_20261018_r1__",
        source_unit="ug/m3", center="analysis_center_z.npy", held="held_training_model_input_z.npy",
        sampling_minutes=60,
        folds={view: dict(index=index, nodes=nodes, rank=rank, rows=rows, graph_task=graph, primary_task=primary,
                          held_start=f"{2019 + index}-01-01T00:00")
               for index, (view, nodes, rank, rows, graph, primary) in enumerate(zip(ANNUAL_VIEWS,
                   (149, 147, 144), (99, 100, 99), (8760, 8784, 8760),
                   ("t7274", "t7275", "t7276"), ("t8386", "t8387", "t8388")))}),
    "webtris": dict(index=2, graph_prefix="stage1b_webtris_traffic_graph_20261018_r1__",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1",
        primary_prefix="stage1b_webtris_fixed_basis_held_operational_20261018_r1__",
        source_unit="vehicles_per_15_minute_reporting_interval", center="analysis_center_model_input.npy",
        held="held_training_model_input_centered_log1p.npy", sampling_minutes=15,
        folds={"train2w_hold2w": dict(index=0, nodes=749, rank=73, rows=1344,
                   graph_task="t8398", primary_task="t8439", held_start="2024-01-15T00:00"),
               "train4w_hold2w": dict(index=1, nodes=746, rank=109, rows=1344,
                   graph_task="t8399", primary_task="t8440", held_start="2024-01-29T00:00")})
}


def paths_for(family, view):
    definition = FAMILIES[family]
    if view not in definition["folds"]:
        raise ValueError("view is not one of this family's fixed folds")
    source = ROOT / "data" / definition["boundary"] / view
    graph = ROOT / "data" / (definition["graph_prefix"] + view)
    primary = ROOT / "data" / (definition["primary_prefix"] + view) / "complete.json"
    output = ROOT / "data" / (SCHEMA + "__" + family + "__" + view)
    return source, graph, primary, output


def read_inputs(family, view, np, sp):
    definition = FAMILIES[family]
    fold = definition["folds"][view]
    source, graph, primary_path, _ = paths_for(family, view)
    original = json.loads((graph / "complete.json").read_text(encoding="utf-8"))
    primary = json.loads(primary_path.read_text(encoding="utf-8"))
    nodes, rank, rows = fold["nodes"], fold["rank"], fold["rows"]
    if (original["scheduler_task_id"] != fold["graph_task"] or original["view"] != view
            or original["source_view"] != str(source) or original["source_unit"] != definition["source_unit"]
            or original["summary"]["physical_node_count"] != nodes or original["summary"]["K_op"] != rank
            or original["summary"]["complete_spectrum"] is not True or original["summary"]["resolved"] is not True
            or primary["scheduler_task_id"] != fold["primary_task"] or primary["view"] != view
            or primary["original_fitting_graph_task"] != fold["graph_task"]
            or primary["original_graph_complete"] != str(graph / "complete.json")
            or primary["physical_nodes"] != nodes or primary["fixed_K"] != rank or primary["held_rows"] != rows
            or primary["source_unit"] != definition["source_unit"]
            or primary["basis_refit"] is not False or primary["K_reselected"] is not False
            or primary["held_mean_reestimated"] is not False or primary["validation_or_future_read"] is not False):
        raise RuntimeError("accepted main graph/held diagnostic and frozen fold binding differ")
    for name in ("W_dist.npz", "eigenvalues.npy", "node_basis.npy", definition["center"], "node_ids.npy"):
        if name not in original["artifacts"]:
            raise RuntimeError("original graph does not declare a required control asset")
    held = np.load(source / definition["held"], mmap_mode="r", allow_pickle=False)
    ticks = np.load(source / "held_training_timestamps_us.npy", mmap_mode="r", allow_pickle=False)
    source_ids = np.load(source / "node_ids.npy", allow_pickle=False)
    graph_ids = np.load(graph / "node_ids.npy", allow_pickle=False)
    center = np.load(graph / definition["center"], allow_pickle=False)
    values = np.load(graph / "eigenvalues.npy", allow_pickle=False)
    basis = np.load(graph / "node_basis.npy", mmap_mode="r", allow_pickle=False)
    physical = sp.load_npz(graph / "W_dist.npz")
    step = definition["sampling_minutes"] * 60000000
    start = np.datetime64(fold["held_start"], "us").astype(np.int64)
    if (held.shape != (rows, nodes) or ticks.shape != (rows,) or ticks.dtype != np.int64
            or ticks[0] != start or ticks[-1] != start + (rows - 1) * step
            or not np.all(np.diff(ticks) == step) or source_ids.shape != (nodes,)
            or not np.array_equal(source_ids, graph_ids) or physical.shape != (nodes, nodes)):
        raise RuntimeError("new paired controls do not have the exact original held/node axes")
    return held, center, physical.toarray(), values, basis, original, primary


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=tuple(FAMILIES), required=True)
    parser.add_argument("--view", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    definition = FAMILIES[args.family]
    source, graph, primary_path, output = paths_for(args.family, args.view)
    fold = definition["folds"][args.view]
    if not args.write:
        print(json.dumps(dict(state="LOCAL_CONTROL_SCOPE_NOT_EXECUTED", family=args.family, view=args.view,
            source=str(source), graph=str(graph), original_primary=str(primary_path), output=str(output),
            resources=dict(cpu=1, memory_mib=4096), fold=fold, remote_preparation_performed=False)))
        return
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in CPU_NODES or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("actual Scheduleurm CPU-node/original Python context required")
    affinity = len(os.sched_getaffinity(0))
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if affinity < 1 or available < MEMORY_BYTES // 1024:
        raise RuntimeError("new paired-control task requires one affinity CPU and 4GiB available")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    import stage1b_fixed_basis_paired_controls_20261018 as controls
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("original shared scientific runtime differs")
    output.mkdir()
    held, center, physical, values, basis, original, primary = read_inputs(args.family, args.view, np, sp)
    result = controls.paired_controls(held, center, physical, values, basis,
        original["summary"]["certified_eigenspace_block_ends"], rank=fold["rank"],
        accepted_main_fraction=primary["captured_fraction_at_fixed_K"],
        accepted_denominator=primary["held_operational_input_energy"], family=definition["index"], fold=fold["index"])
    result.update(schema=SCHEMA, state="PAIRED_TRAINING_INTERNAL_CONTROLS_PUBLISHED_ONLY",
        family=args.family, view=args.view, source_unit=definition["source_unit"],
        model_input_domain="log1p" if args.family == "webtris" else "fitting_standardized_z",
        original_graph_complete=str(graph / "complete.json"), original_graph_task=fold["graph_task"],
        original_primary_complete=str(primary_path), original_primary_task=fold["primary_task"],
        inputs=dict(held_model_input=str(source / definition["held"]), fitted_center=str(graph / definition["center"]),
            physical_adjacency=str(graph / "W_dist.npz"), original_main_eigenvalues=str(graph / "eigenvalues.npy"),
            original_main_basis=str(graph / "node_basis.npy")),
        saved_main_zero_rule="exact_zero_values_already_set_and_saved_by_original_node_math_PSD_tolerance",
        numerical_tolerances=dict(symmetry=controls.SYMMETRY_TOLERANCE, original_PSD=controls.PSD_TOLERANCE,
            complete_block_relative=controls.EIGENSPACE_TOLERANCE, Gram=controls.ORTHOGONALITY_TOLERANCE,
            relative_residual=controls.RESIDUAL_LIMIT),
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        start_resources=dict(affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES),
        new_control_core=str(Path(controls.__file__).resolve()),
        original_main_summary_referenced_not_modified=True, old_main_scientific_acceptance_repeated=False,
        validation_or_future_read=False, scientific_acceptance=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
