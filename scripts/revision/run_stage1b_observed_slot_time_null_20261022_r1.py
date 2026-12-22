"""One original training-internal fold's exact conditional time-null mean."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_observed_slot_time_null_20261022_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
BASE_CONFIG = ROOT / "code_snapshots/stage1b_all_single_layer_samek_20261020_r2/stage1b_all_single_layer_samek_20261020_r2.json"
ASSETS = SNAPSHOT / "stage1b_observed_slot_time_null_assets_20261022_r1.json"
MEMORY_BYTES = 4 * 1024**3
CASES = ("epa_train2018_hold2019", "epa_train2018_2019_hold2020", "epa_train2018_2020_hold2021",
    "eea_train2018_hold2019", "eea_train2018_2019_hold2020", "eea_train2018_2020_hold2021",
    "webtris_train2w_hold2w", "webtris_train4w_hold2w", "pems_l0", "tamu_janfeb", "tamu_janapr")
LOADERS = {
    "epa": ROOT / "code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/run_stage1b_epa_fixed_basis_held_operational_20261017.py",
    "eea": ROOT / "code_snapshots/stage1b_eea_fixed_basis_held_operational_20261018_r1/run_stage1b_eea_fixed_basis_held_operational_20261018.py",
    "webtris": ROOT / "code_snapshots/stage1b_webtris_fixed_basis_held_operational_20261018_r1/run_stage1b_webtris_fixed_basis_held_operational_20261018.py",
    "pems_l0": ROOT / "code_snapshots/stage1b_pems_l0_fixed_basis_held_20261018_r1/run_stage1b_pems_l0_fixed_basis_held_20261018.py",
    "tamu_load": ROOT / "code_snapshots/stage1b_tamu_load_fixed_basis_held_20261020_r1/stage1b_tamu_load_fixed_basis_held_20261020_r1.py"}


def definition(base, case):
    if (tuple(base.get("cases", {})) != CASES or base.get("root") != str(ROOT)
            or base.get("schema") != "stage1b_all_single_layer_samek_20261020_r2"):
        raise ValueError("the original ordered eleven-fold bindings are required")
    return dict(base["families"][base["cases"][case]["family"]], **base["cases"][case], case=case)


def locations(item):
    source = ROOT / "data" / item["boundary"] / item["view"]
    graph = ROOT / "data" / (item["graph_prefix"] + item["view"])
    primary = ROOT / "data" / (item.get("primary_directory") or item["primary_prefix"] + item["view"]) / "complete.json"
    return source, graph, primary, ROOT / "data" / (NAME + "__" + item["case"])


def required_files(base, case):
    item = definition(base, case)
    source, graph, primary, _ = locations(item)
    paths = [str(PYTHON), str(LOADERS[item["family"]]), str(BASE_CONFIG), str(primary),
        str(source / "manifest.json"), str(graph / "complete.json")]
    paths += [str(source / name) for name in (item["held"], "held_training_observed.npy",
        "held_training_timestamps_us.npy", item["axis"])]
    paths += [str(graph / name) for name in ("node_basis.npy", item["center"], item["axis"])]
    if item["family"] == "pems_l0":
        paths.append(str(graph / "fitting_impute_log1p.npy"))
    return sorted(set(paths))


def import_source(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def original_loaded_inputs(item, loader, np):
    """Call only existing readers/PeMS fill, never an old score or entry point."""
    source, graph, _, _ = locations(item)
    if item["family"] in ("epa", "eea", "webtris"):
        arguments = (Path(source), Path(graph), item["view"])
        if item["family"] == "webtris":
            arguments += (item["K"],)
        held, basis, center, mask, publication, times = loader.read_inputs(*arguments, np)
    else:
        inputs, fitted, times = (loader.read_inputs(np) if item["family"] == "pems_l0"
            else loader.read_inputs(item["view"], np))
        mask, basis, center = inputs["held_training_observed.npy"], fitted["node_basis.npy"], fitted[item["center"]]
        held = (loader.fill_held_log1p(inputs[item["held"]], mask, fitted["fitting_impute_log1p.npy"], np)
            if item["family"] == "pems_l0" else inputs[item["held"]])
        publication = None
    if center.dtype != np.float64 or center.shape != (held.shape[1],) or not np.isfinite(center).all():
        raise RuntimeError("original fitted analysis center differs")
    return np.asarray(held) - center[None, :], mask, basis, publication, times


def load_fold(item, loader, np):
    source, graph, primary_path, _ = locations(item)
    y, mask, basis, publication, times = original_loaded_inputs(item, loader, np)
    if publication is None:
        publication = json.loads(Path(graph / "complete.json").read_text(encoding="utf-8"))
    primary = json.loads(Path(primary_path).read_text(encoding="utf-8"))
    boundary = json.loads(Path(source / "manifest.json").read_text(encoding="utf-8"))
    if (primary.get("scheduler_task_id") != item["primary_task"] or primary.get("view") != item["view"]
            or primary.get("original_fitting_graph_task") != item["graph_task"]
            or primary.get("original_graph_complete") != str(graph / "complete.json")
            or (primary.get("physical_nodes"), primary.get("fixed_K"), primary.get("held_rows")) != (item["N"], item["K"], item["rows"])
            or primary.get("source_unit") != item["source_unit"]
            or any(primary.get(key) is not False for key in ("basis_refit", "K_reselected", "held_mean_reestimated", "validation_or_future_read"))
            or item["K"] not in publication["summary"]["certified_eigenspace_block_ends"]
            or boundary["artifacts"].get("held_training_observed.npy") != dict(shape=[item["rows"], item["N"]], dtype="bool")
            or publication["artifacts"].get("node_basis.npy") != dict(shape=[item["N"], item["N"]], dtype="float64")
            or y.shape != (item["rows"], item["N"])):
        raise RuntimeError("original main summary, mask/basis declarations or complete-block rank differ")
    if item["family"] == "pems_l0" and (primary.get("boundary_z_used") is not False
            or primary.get("held_filling") != "existing_fitting_observed_log1p_median"):
        raise RuntimeError("original PeMS median/log1p endpoint differs")
    if item["family"] == "tamu_load" and primary.get("boundary_training_center_subtracted_again") is not False:
        raise RuntimeError("TAMU boundary fitting mean must not be subtracted again")
    return y, mask, basis, primary, times


def scalar_publication(result):
    scalar = dict(result)
    details = {name: scalar.pop(name) for name in ("observed_counts", "observed_population_sums")}
    counts = details["observed_counts"]
    scalar.update(observed_count=sum(counts), observed_coverage=sum(counts) / (result["held_rows"] * result["physical_nodes"]),
        observed_count_per_node_min=min(counts), observed_count_per_node_max=max(counts),
        per_node_details="node_population_details.json", per_node_details_server_only=True)
    return scalar, details


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="TIME_NULL_NOT_EXECUTED", case=args.case)))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / ("run_" + NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual fixed-source Scheduleurm CPU-node/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("time-null projection needs one affinity CPU and4GiB available")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    core = import_source("fixed_new_conditional_time_null_core", SNAPSHOT / (NAME + ".py"))
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted scientific Python/NumPy runtime differs")
    base = json.loads(Path(BASE_CONFIG).read_text(encoding="utf-8"))
    assets = json.loads(Path(ASSETS).read_text(encoding="utf-8"))
    if (assets.get("schema") != "stage1b_observed_slot_time_null_assets_20261022_r1"
            or assets["fixed_new_stat_scope"]["case_order"] != list(CASES)):
        raise RuntimeError("adopted eleven-fold time-null asset bindings differ")
    item = definition(base, args.case)
    source, graph, primary_path, output = locations(item)
    Path(output).mkdir()
    loader = import_source("original_held_input_reader_" + item["family"], LOADERS[item["family"]])
    y, mask, basis, primary, times = load_fold(item, loader, np)
    result = core.conditional_time_null(y, mask, basis, rank=item["K"],
        accepted_main_fraction=primary["captured_fraction_at_fixed_K"], accepted_denominator=primary["held_operational_input_energy"])
    summary, details = scalar_publication(result)
    with Path(output / "node_population_details.json").open("x", encoding="utf-8") as stream:
        json.dump(details, stream, sort_keys=True, allow_nan=False)
    summary.update(schema=NAME, state="EXACT_CONDITIONAL_TIME_NULL_PUBLISHED_ONLY", case=args.case,
        family=item["family"], panel=item["panel"], view=item["view"], scale_id=item["scale_id"],
        source_unit=item["source_unit"], model_domain=item["model_domain"], original_graph_task=item["graph_task"],
        original_primary_task=item["primary_task"], original_graph_complete=str(graph / "complete.json"),
        original_primary_complete=str(primary_path), original_boundary_manifest=str(source / "manifest.json"),
        original_input_reader=str(LOADERS[item["family"]]), original_case_config=str(BASE_CONFIG),
        held_first_timestamp_us=times[0], held_last_timestamp_us=times[1],
        validation_or_future_read=False, scientific_acceptance=False, complete_stage1b_mechanism=False,
        detector_quantity_or_service_performance=False, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity, mem_available_kib=memory, virtual_limit_bytes=MEMORY_BYTES))
    with Path(output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(summary, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
