"""Report all original primary single layers at the accepted multilayer K."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_all_single_layer_samek_20261020_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
OLD_CORE = ROOT / "code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py"
NODE_MATH = ROOT / "code_snapshots/stage1b_epa_air_graph_20261017_r1/scripts/revision/stage2_actionable_node_bandwidth.py"
PEMS_HELPER = ROOT / "code_snapshots/stage1b_pems_tamu_matched_controls_20261020_r1/stage1b_pems_tamu_matched_controls_20261020_r1.py"
MEMORY_BYTES = 4 * 1024**3


def case_definition(config, case):
    specific = config["cases"][case]
    return dict(config["families"][specific["family"]], **specific, case=case)


def temporal_files(item):
    definition = item["temporal"]
    if definition is None:
        return []
    if definition["kind"] == "week":
        return [f"W_layer5__week{index:02d}.npz" for index in range(definition["count"])]
    year, month = map(int, definition["first"].split("-"))
    first = year * 12 + month - 1
    return [f"W_layer5__{value // 12:04d}-{value % 12 + 1:02d}.npz"
            for value in range(first, first + definition["count"])]


def paths_for(config, case):
    item = case_definition(config, case)
    source = ROOT / "data" / item["boundary"] / item["view"]
    graph = ROOT / "data" / (item["graph_prefix"] + item["view"])
    primary_directory = item.get("primary_directory") or item["primary_prefix"] + item["view"]
    primary = ROOT / "data" / primary_directory / "complete.json"
    control = ROOT / "data" / item["control_directory"] / "complete.json"
    output = ROOT / "data" / (NAME + "__" + case)
    return source, graph, primary, control, output


def input_paths(config, case):
    item = case_definition(config, case)
    source, graph, primary, control, _ = paths_for(config, case)
    files = [str(PYTHON), str(OLD_CORE), str(NODE_MATH), str(source / "manifest.json"),
        str(source / item["held"]), str(source / item["axis"]), str(source / "held_training_timestamps_us.npy"),
        str(graph / "complete.json"), str(graph / item["axis"]), str(graph / item["center"]), str(primary), str(control)]
    if item["family"] == "pems_l0":
        files += [str(PEMS_HELPER), str(source / "held_training_observed.npy"), str(graph / "fitting_impute_log1p.npy")]
    for layer in item["layers"]:
        if layer == item["reused_layer"]:
            continue
        files += [str(graph / name) for name in (temporal_files(item) if layer == "W_layer5" else [layer + ".npz"])]
    return sorted(set(files))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def stable_adjacency(slices, *, node_math, sp):
    """Original stable reduction, omitting only its unused digest records."""
    if not slices:
        raise ValueError("accepted temporal layer has no saved slices")
    values = [node_math._canonical_undirected_adjacency(value, label=f"W_layer5[{index}]",
        symmetry_tolerance=1e-11) for index, value in enumerate(slices)]
    if any(value.shape != values[0].shape for value in values):
        raise ValueError("original temporal slice axes differ")
    summed = sp.csr_matrix(values[0].shape, dtype="float64")
    presence_sum = sp.csr_matrix(values[0].shape, dtype="float64")
    for value in values:
        summed = summed + value
        presence = value.copy()
        if presence.nnz:
            presence.data[:] = 1.0
        presence_sum = presence_sum + presence
    mean = (summed * (1.0 / len(values))).tocsr()
    persistence = (presence_sum * (1.0 / len(values))).tocsr()
    collapsed = mean.multiply(persistence).tocsr()
    collapsed = ((collapsed + collapsed.T) * 0.5).tocsr()
    collapsed.sum_duplicates()
    collapsed.sort_indices()
    collapsed.eliminate_zeros()
    return collapsed


def single_layer_record(value):
    """Use generic labels for the unchanged physical-control mathematics."""
    result = dict(value)
    result["normalization"] = "D^-1/2(D-W)D^-1/2_isolated_diagonal_zero"
    for old, new in (("delta_physical_at_fixed_K", "delta_multilayer_minus_single_at_fixed_K"),
                     ("delta_physical_bounds", "delta_multilayer_minus_single_bounds"), ("physical_edges", "layer_edges")):
        result[new] = result.pop(old)
    return result


def score_all(signal, *, item, primary, old_control, adjacencies, controls, np):
    denominator = float(primary["held_operational_input_energy"])
    fraction = float(primary["captured_fraction_at_fixed_K"])
    total = float(np.einsum("ij,ij->", signal, signal))
    if (signal.shape != (item["rows"], item["N"]) or signal.dtype != np.float64 or not np.isfinite(signal).all()
            or not np.isfinite(total) or total <= 0.0 or not 0.0 <= fraction <= 1.0
            or not np.isclose(total, denominator, rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE)
            or old_control["accepted_main_fraction"] != fraction
            or old_control["accepted_full_held_denominator"] != denominator):
        raise ValueError("all single layers require the same accepted complete held denominator and main scalar")
    expected_new = [layer for layer in item["layers"] if layer != item["reused_layer"]]
    if list(adjacencies) != expected_new:
        raise ValueError("every missing primary single layer must be scored exactly once in the fixed order")
    records = {}
    for layer in item["layers"]:
        if layer == item["reused_layer"]:
            value = old_control["physical"]
            if value["fixed_K"] != item["K"]:
                raise ValueError("retained original physical result has a different K")
            records[layer] = dict(origin="retained_accepted_physical_summary_not_recomputed",
                source_adjacency=layer + ".npz", result=single_layer_record(value), recomputed=False)
        else:
            value = controls.physical_control(signal, adjacencies[layer].toarray(), item["K"], denominator, fraction)
            records[layer] = dict(origin="new_same_K_single_layer", source_adjacency=layer + ".npz" if layer != "W_layer5"
                else "stable_mean_times_persistence_of_original_saved_slices", result=single_layer_record(value), recomputed=True)
    return dict(physical_nodes=item["N"], fixed_K=item["K"], held_rows=item["rows"],
        accepted_main_fraction=fraction, accepted_full_held_denominator=denominator,
        new_computed_full_held_energy=total, single_layers=records,
        new_single_layer_eigensolves=len(expected_new), reused_primary_physical_results=int(item["reused_layer"] is not None),
        all_primary_layers_reported=True, single_layer_selected_using_held=False,
        original_geographic_proxy_reference=(dict(layer="W_dist", result=single_layer_record(old_control["physical"]),
            source="retained_old_geographic_proxy_not_road_primary_layer", recomputed=False)
            if item["family"] == "webtris" else None))


def array(directory, name, declarations, np):
    value = np.load(Path(directory / name), mmap_mode="r", allow_pickle=False)
    if declarations.get(name) != dict(shape=list(value.shape), dtype=str(value.dtype)):
        raise RuntimeError("original input shape or dtype differs: " + name)
    return value


def read_inputs(config, case, *, np, sp, node_math, pems_helper=None):
    item = case_definition(config, case)
    source, graph_path, primary_path, control_path, _ = paths_for(config, case)
    graph, boundary, primary, old = [json.loads(Path(path).read_text(encoding="utf-8")) for path in
        (graph_path / "complete.json", source / "manifest.json", primary_path, control_path)]
    names = {name for component in graph["summary"]["operator_construction"]["components"]
             for name in component["logical_component_names"]}
    if (graph.get("schema") != item["graph_schema"] or graph.get("scheduler_task_id") != item["graph_task"]
            or graph.get("view") != item["view"] or graph.get("source_view") != str(source)
            or graph.get("scale_id") != item["scale_id"] or graph.get("source_unit") != item["source_unit"]
            or names != set(item["layers"]) or graph["summary"].get("K_op") != item["K"]
            or graph["summary"].get("physical_node_count") != item["N"]
            or boundary.get("scale_id") != item["scale_id"] or boundary["summary"].get("name") != item["view"]
            or primary.get("scheduler_task_id") != item["primary_task"] or primary.get("original_fitting_graph_task") != item["graph_task"]
            or primary.get("original_graph_complete") != str(graph_path / "complete.json") or primary.get("view") != item["view"]
            or (primary.get("physical_nodes"), primary.get("fixed_K"), primary.get("held_rows")) != (item["N"], item["K"], item["rows"])
            or primary.get("source_unit") != item["source_unit"] or any(primary.get(key) is not False
                for key in ("basis_refit", "K_reselected", "held_mean_reestimated", "validation_or_future_read"))
            or old.get("scheduler_task_id") != item["control_task"] or old.get("original_graph_task") != item["graph_task"]
            or old.get("original_primary_task") != item["primary_task"] or old.get("view") != item["view"]
            or (old.get("physical_nodes"), old.get("fixed_K"), old.get("held_rows")) != (item["N"], item["K"], item["rows"])):
        raise RuntimeError("original accepted graph/main/control task, primary layer or fold binding differs")
    ids = array(source, item["axis"], boundary["artifacts"], np)
    graph_ids = array(graph_path, item["axis"], graph["artifacts"], np)
    held = array(source, item["held"], boundary["artifacts"], np)
    ticks = array(source, "held_training_timestamps_us.npy", boundary["artifacts"], np)
    center = array(graph_path, item["center"], graph["artifacts"], np)
    first = np.datetime64(item["held_start"], "us").astype(np.int64)
    step = item["step_minutes"] * 60000000
    if (ids.shape != (item["N"],) or ids.dtype.kind not in "iuU" or graph_ids.dtype != ids.dtype
            or not np.array_equal(ids, graph_ids) or len(np.unique(ids)) != item["N"]
            or held.dtype != np.float64 or held.shape != (item["rows"], item["N"])
            or center.dtype != np.float64 or center.shape != (item["N"],) or not np.isfinite(center).all()
            or ticks.dtype != np.int64 or ticks.shape != (item["rows"],) or ticks[0] != first
            or ticks[-1] != first + (item["rows"] - 1) * step or not np.all(np.diff(ticks) == step)):
        raise RuntimeError("new single-layer input physical axis, original held calendar or fitted center differs")
    if item["family"] == "pems_l0":
        mask = array(source, "held_training_observed.npy", boundary["artifacts"], np)
        impute = array(graph_path, "fitting_impute_log1p.npy", graph["artifacts"], np)
        if (primary.get("boundary_z_used") is not False
                or primary.get("held_filling") != "existing_fitting_observed_log1p_median"):
            raise RuntimeError("original PeMS held log1p/median convention differs")
        held = pems_helper.pems_held_log1p(held, mask, impute, np)
    elif item["family"] == "tamu_load" and (primary.get("boundary_training_center_subtracted_again") is not False
            or primary.get("normalization") != "none_no_log1p_no_standard_deviation_scaling"):
        raise RuntimeError("original TAMU already-centered MW must not be centered twice")
    signal = np.asarray(held) - center[None, :]
    def adjacency(name):
        value = sp.load_npz(Path(graph_path / name))
        declared = graph["artifacts"].get(name, {})
        if (declared.get("format") != "scipy_csr_npz" or declared.get("shape") != list(value.shape)
                or declared.get("dtype") != str(value.dtype) or declared.get("nnz") != value.nnz
                or value.shape != (item["N"], item["N"])):
            raise RuntimeError("original fitting adjacency metadata or node axes differ: " + name)
        return value
    adjacencies = {}
    for layer in item["layers"]:
        if layer == item["reused_layer"]:
            continue
        if layer == "W_layer5":
            files = temporal_files(item)
            actual_files = sorted(name for name in graph["artifacts"] if name.startswith("W_layer5__") and name.endswith(".npz"))
            if files != actual_files:
                raise RuntimeError("original fitting temporal slice coordinates differ")
            adjacencies[layer] = stable_adjacency([adjacency(name) for name in files], node_math=node_math, sp=sp)
        else:
            adjacencies[layer] = adjacency(layer + ".npz")
    return signal, primary, old, adjacencies


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="ALL_SINGLE_LAYER_SAME_K_NOT_EXECUTED", case=args.case,
            output=str(ROOT / "data" / (NAME + "__" + args.case)), cpu=1, memory_mib=4096)))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual Scheduleurm CPU-node/fixed source/runtime/BLAS1 context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("new single-layer fold needs one affinity CPU and4GiB available")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("accepted original scientific runtime differs")
    config = json.loads(Path(BINDING).read_text(encoding="utf-8"))
    if config.get("schema") != NAME or config.get("root") != str(ROOT):
        raise RuntimeError("new single-layer source configuration differs")
    item = case_definition(config, args.case)
    source, graph, primary_path, control_path, output = paths_for(config, args.case)
    Path(output).mkdir()
    controls = load_module("original_single_layer_samek_controls", OLD_CORE)
    node_math = load_module("original_single_layer_samek_node_math", NODE_MATH)
    pems_helper = load_module("original_pems_samek_input_transform", PEMS_HELPER) if item["family"] == "pems_l0" else None
    signal, primary, old, adjacencies = read_inputs(config, args.case, np=np, sp=sp, node_math=node_math, pems_helper=pems_helper)
    result = score_all(signal, item=item, primary=primary, old_control=old, adjacencies=adjacencies, controls=controls, np=np)
    result.update(schema=NAME, state="ALL_PRIMARY_SINGLE_LAYER_SAME_K_PUBLISHED_ONLY", case=args.case,
        family=item["family"], panel=item["panel"], view=item["view"], scale_id=item["scale_id"],
        source_unit=item["source_unit"], model_domain=item["model_domain"],
        original_graph_task=item["graph_task"], original_primary_task=item["primary_task"], original_control_task=item["control_task"],
        original_graph_complete=str(graph / "complete.json"), original_primary_complete=str(primary_path), original_control_complete=str(control_path),
        original_boundary_manifest=str(source / "manifest.json"), primary_layers=list(item["layers"]),
        inputs=dict(held=str(source / item["held"]), fitted_center=str(graph / item["center"]),
            node_axis=str(graph / item["axis"]), temporal_slices=[str(graph / name) for name in temporal_files(item)]),
        old_physical_and_random_recomputed=False, main_projection_recomputed=False, main_basis_or_graph_refit=False,
        main_K_reselected=False, held_mean_reestimated=False, original_layer_weights_changed=False,
        new_hashes_computed=False, validation_or_future_read=False, formal_p_value_or_confidence_interval=False,
        complete_stage1b_mechanism=False, detector_quantity_or_service_performance=False, scientific_acceptance=False,
        old_eight_and_new_three_fold_panels_pooled=False, arrays_returned_to_local=False,
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES),
        original_pure_control_source=str(OLD_CORE), original_node_math_source=str(NODE_MATH))
    with Path(output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
