"""Exact scheduled TAMU all-pair target rows, then complete-view graph assembly."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BOUNDARY = ROOT / "data/stage1b_tamu_load_calendar_boundary_20261018_r1"
RAW = ROOT / "data/stage1b_tamu_load_raw_20261018_r1"
SNAPSHOT = ROOT / "code_snapshots/stage1b_tamu_load_training_graph_20261018_r1"
SHARED = ROOT / "code_snapshots/stage1b_epa_air_graph_20261017_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
VIEWS = {"train_janfeb_hold_marapr": (1440, 1125, 2),
         "train_janapr_hold_mayjun": (2904, 1125, 4), "full_training": (4368, 1125, 6)}
ROW_SIZE = 25
SCHEMA = "stage1b_tamu_load_training_graph_20261018_r1"
INPUTS = ("node_ids.npy", "train_model_input_centered_mw.npy", "train_timestamps_us.npy")


def row_directory(view, layer, start):
    return ROOT / f"data/stage1b_tamu_load_training_graph_rows_20261018_r1__{view}__{layer}__{start:04d}_{start + ROW_SIZE:04d}"


def graph_directory(view):
    return ROOT / ("data/stage1b_tamu_load_training_graph_20261018_r1__" + view)


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_fitting(view, np):
    source = BOUNDARY / view
    manifest = json.loads((source / "manifest.json").read_text())
    rows, nodes, _ = VIEWS[view]
    if (manifest.get("schema") != "stage1b_tamu_load_calendar_boundary_20261018_r1"
            or manifest.get("scale_id") != "tamu_load_N1125" or manifest.get("source_unit") != "MW"
            or manifest["summary"].get("name") != view or manifest["summary"]["train_rows"] != rows
            or manifest["summary"]["retained_buses"] != nodes
            or manifest["summary"].get("model_signal") != "causally_filled_MW_minus_this_view_fitting_complete_observation_mean_MW"
            or manifest.get("validation_or_future_numeric_cells_parsed") is not False):
        raise RuntimeError("accepted TAMU own-view MW fitting definition differs")
    arrays = {name: np.load(source / name, mmap_mode="r", allow_pickle=False) for name in INPUTS}
    for name, value in arrays.items():
        if manifest["artifacts"][name] != dict(shape=list(value.shape), dtype=str(value.dtype)):
            raise RuntimeError("TAMU own-view fitting input axes differ")
    return arrays, manifest


def resource_context(phase):
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("actual Scheduleurm CPU-node/shared-runtime context required")
    cpus, gib = (1, 4) if phase == "rows" else (4, 8)
    if any(os.environ.get(name) != str(cpus) for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")):
        raise RuntimeError("TAMU graph workers require the explicit phase-specific BLAS allocation")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if affinity < cpus or available < gib * 1024**2:
        raise RuntimeError("new TAMU graph worker resources below its actual phase allocation")
    import resource
    limit = gib * 1024**3
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    return dict(node=node, scheduler_task_id=task, uid=1004, gid=1008,
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity,
                             allocated_cpu_count=cpus, virtual_limit_bytes=limit))


def write_rows(args, arrays, core, np, context):
    output = row_directory(args.view, args.layer, args.start)
    output.mkdir()
    targets = np.arange(args.start, args.start + ROW_SIZE, dtype=np.int64)
    block = core.compute_target_rows(arrays["train_model_input_centered_mw.npy"], targets,
        layer=args.layer, view=args.view, node_ids=arrays["node_ids.npy"])
    with (output / "target_rows.npz").open("xb") as stream:
        np.savez(stream, node_ids=block.node_ids, targets=block.targets, target_major_weights=block.target_major_weights)
    report = dict(schema=SCHEMA, state="FINAL_ALL_PAIR_TARGET_ROWS_PUBLISHED_ONLY", **context,
        view=args.view, layer=args.layer, target_start=args.start, target_stop=args.start + ROW_SIZE,
        target_count=ROW_SIZE, fitting_rows=block.fitting_rows, physical_node_count=len(block.node_ids),
        directed_layout="target_by_other_feature" if args.layer == "mi" else "target_by_cause",
        source_model=str(BOUNDARY / args.view / "train_model_input_centered_mw.npy"), source_unit="MW",
        payload=str(output / "target_rows.npz"), weight_shape=list(block.target_major_weights.shape),
        weight_dtype=str(block.target_major_weights.dtype), all_fitting_rows_used=True,
        all_feature_columns_in_original_order=True, no_pilot_or_discarded_calibration=True,
        global_symmetry_or_topk_applied=False, held_block_read=False, validation_or_future_read=False,
        scientific_acceptance=False)
    write_json(output / "complete.json", report)
    return report


def read_row_predecessors(view, core, np):
    """Consume exact final row products after original exit-zero reconciliation."""
    path = SNAPSHOT / ("row_predecessors__" + view + ".json")
    predecessor = json.loads(path.read_text())
    expected = [(layer, start) for layer in core.ROW_LAYERS for start in range(0, VIEWS[view][1], ROW_SIZE)]
    if (predecessor.get("schema") != SCHEMA or predecessor.get("view") != view
            or predecessor.get("state") != "ALL_EXACT_ROW_PREDECESSORS_ORIGINAL_EXIT_ZERO"
            or [(item["layer"], item["start"]) for item in predecessor["rows"]] != expected
            or len({item["task_id"] for item in predecessor["rows"]}) != len(expected)):
        raise RuntimeError("TAMU complete original row-predecessor identity/coverage differs")
    blocks = {layer: [] for layer in core.ROW_LAYERS}
    for item in predecessor["rows"]:
        layer, start = item["layer"], item["start"]
        output = row_directory(view, layer, start)
        complete = json.loads((output / "complete.json").read_text())
        exact = dict(schema=SCHEMA, state="FINAL_ALL_PAIR_TARGET_ROWS_PUBLISHED_ONLY", view=view, layer=layer,
            scheduler_task_id=item["task_id"], node=item["node"], uid=1004, gid=1008,
            target_start=start, target_stop=start + ROW_SIZE, target_count=ROW_SIZE,
            fitting_rows=VIEWS[view][0], physical_node_count=VIEWS[view][1],
            source_unit="MW", all_fitting_rows_used=True, all_feature_columns_in_original_order=True,
            no_pilot_or_discarded_calibration=True, global_symmetry_or_topk_applied=False,
            held_block_read=False, validation_or_future_read=False)
        if (item.get("original_exit_code") != 0 or item.get("original_exit_token_matches") is not True
                or any(complete.get(key) != value for key, value in exact.items())):
            raise RuntimeError("new TAMU row original publication differs; no partial merge")
        with np.load(output / "target_rows.npz", allow_pickle=False) as saved:
            if set(saved.files) != {"node_ids", "targets", "target_major_weights"}:
                raise RuntimeError("new TAMU row payload members differ")
            block = core.TargetRowBlock(layer, view, saved["node_ids"], VIEWS[view][0],
                                       saved["targets"], saved["target_major_weights"])
        if not np.array_equal(block.targets, np.arange(start, start + ROW_SIZE)):
            raise RuntimeError("new TAMU row payload exact target coordinates differ")
        blocks[layer].append(block)
    return blocks, path


def write_graph(args, arrays, manifest, core, np, context):
    import pandas as pd
    import scipy.sparse as sp

    output = graph_directory(args.view)
    output.mkdir()  # Preserve an occupied partial namespace on any assembly failure.
    blocks, predecessor_path = read_row_predecessors(args.view, core, np)
    signal, ids = arrays["train_model_input_centered_mw.npy"], arrays["node_ids.npy"]
    layers = {"W_mi": core.merge_and_finalize(blocks["mi"], layer="mi", view=args.view,
        node_ids=ids, fitting_rows=len(signal)), "W_gran": core.merge_and_finalize(blocks["granger"],
        layer="granger", view=args.view, node_ids=ids, fitting_rows=len(signal))}
    branch = pd.read_csv(RAW / "branch.csv", usecols=["F_BUS", "T_BUS", "BR_X"])
    buses = pd.read_csv(RAW / "bus.csv", usecols=["BUS_I"])["BUS_I"].to_numpy(dtype=np.int64)
    if len(buses) != 2000 or len(np.unique(buses)) != 2000:
        raise RuntimeError("TAMU electrical topology must retain the complete 2000-bus axis")
    layers["W_dist"] = core.electrical_distance_knn(ids, buses, branch[["F_BUS", "T_BUS", "BR_X"]].itertuples(index=False, name=None))
    layers["W_corr"] = core.original_graphs.correlation_pearson(signal, k=4, keep_negative=False)
    labels, slices = core.fitting_calendar(signal, arrays["train_timestamps_us.npy"], ids, month_count=VIEWS[args.view][2])
    layers["W_layer5"] = [core.original_graphs.correlation_pearson(signal[part], k=4, keep_negative=False) for part in slices]
    operator, node_arrays, summary = core.construct_node_structure(layers, signal)
    artifacts = {}
    for name, value in dict(layers, normalized_node_operator=operator).items():
        members = zip(labels, value) if name == "W_layer5" else ((None, value),)
        for month, matrix in members:
            filename = (name + "__" + month if month is not None else name) + ".npz"
            with (output / filename).open("xb") as stream:
                sp.save_npz(stream, matrix)
            artifacts[filename] = dict(format="scipy_csr_npz", shape=list(matrix.shape), dtype=str(matrix.dtype), nnz=int(matrix.nnz))
    for name, value in dict(node_arrays, **{"node_ids.npy": ids}).items():
        with (output / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name] = dict(shape=list(value.shape), dtype=str(value.dtype))
    mask = np.load(BOUNDARY / args.view / "train_observed.npy", mmap_mode="r", allow_pickle=False)
    if mask.dtype != np.bool_ or mask.shape != signal.shape:
        raise RuntimeError("TAMU original complete-contribution observation mask axes differ")
    summary.update(fitting_rows=len(signal), first_fitting_timestamp_us=int(arrays["train_timestamps_us.npy"][0]),
        last_fitting_timestamp_us=int(arrays["train_timestamps_us.npy"][-1]), monthly_slice_labels=labels,
        monthly_slice_hours=[part.stop - part.start for part in slices], complete_topology_nodes=2000,
        directed_target_rows_per_layer=len(ids), directed_target_coordinates_complete=True,
        observed_bus_hour_fraction=float(np.asarray(mask).mean()), source_model_input="causally_filled_centered_MW",
        filled_input_not_unobserved_truth_energy=True)
    report = dict(schema=SCHEMA, state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", **context,
        view=args.view, scale_id="tamu_load_N1125", source_unit="MW", source_view=str(BOUNDARY / args.view),
        source_model=str(BOUNDARY / args.view / "train_model_input_centered_mw.npy"),
        raw_observation_mask=str(BOUNDARY / args.view / "train_observed.npy"),
        complete_row_predecessors=str(predecessor_path), final_row_shards_consumed=90,
        graph_policy=core.POLICY, summary=summary, artifacts=artifacts,
        held_block_read=False, validation_or_future_read=False, source_boundary_reaccepted_or_modified=False,
        complete_stage1b_mechanism=False, stage2_prediction_or_budget_selection=False, scientific_acceptance=False)
    write_json(output / "complete.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("rows", "finalize"), required=True)
    parser.add_argument("--view", choices=tuple(VIEWS), required=True)
    parser.add_argument("--layer", choices=("mi", "granger"))
    parser.add_argument("--start", type=int)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if (args.phase == "rows" and (args.layer is None or args.start not in range(0, VIEWS[args.view][1], ROW_SIZE))
            or args.phase == "finalize" and (args.layer is not None or args.start is not None)):
        parser.error("rows require one fixed25-target block; finalize takes no row subset")
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", phase=args.phase, view=args.view,
            output=str(row_directory(args.view, args.layer, args.start) if args.phase == "rows" else graph_directory(args.view)))))
        return 0
    context = resource_context(args.phase)
    import numpy as np
    import stage1b_tamu_load_training_graph_20261018 as core
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original shared Python/NumPy runtime differs")
    context["runtime"] = dict(python=sys.version.split()[0], numpy=np.__version__)
    import sensingcompress.graphs.multilayer as original
    if (Path(core.__file__).resolve() != (SNAPSHOT / "stage1b_tamu_load_training_graph_20261018.py").resolve()
            or Path(original.__file__).resolve() != (SHARED / "sensingcompress/graphs/multilayer.py").resolve()):
        raise RuntimeError("new TAMU row math or original all-pair estimator source path differs")
    if args.phase == "finalize":
        import stage2_actionable_node_bandwidth as node_math
        if Path(node_math.__file__).resolve() != (SHARED / "scripts/revision/stage2_actionable_node_bandwidth.py").resolve():
            raise RuntimeError("existing physical-node mathematical source path differs")
    arrays, manifest = read_fitting(args.view, np)
    core.fitting_calendar(arrays["train_model_input_centered_mw.npy"], arrays["train_timestamps_us.npy"],
        arrays["node_ids.npy"], month_count=VIEWS[args.view][2])
    report = (write_rows(args, arrays, core, np, context) if args.phase == "rows"
              else write_graph(args, arrays, manifest, core, np, context))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
