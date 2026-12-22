"""TAMU L0: original modules, training IDs and t30946's 23-bus owner only.

The controller passes local service/placement modules for declarations. The
node loads their installed originals. The worker, not this ID join, calls
service.load_case and opens truth only after the new predictions are stored.
"""
import importlib.util
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import numpy as np


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
RESOURCES = dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600)
CASE = "tamu_load_l0"
SERVICE = "stage2_three_mature_retained_service_20261112_r1"
PLACEMENT = "stage2_tamu_load_placement_worker_20261213_r1"
DAILY = "stage2_epa_88101_validation_daily_statistics_20261110_r2"
COVERAGE = "stage2_tamu_load_electrical_order_worker_20261213_r1"
TOPOLOGY = "stage2_tamu_load_placement_topology_worker_20261213_r1"
NUMERICAL = "stage2_epa_88101_validation_service_20261109_r1"
SNAPSHOTS = ROOT/"code_snapshots"
CODE = {
    "service": (SERVICE, SERVICE, 22586), "placement": (PLACEMENT, PLACEMENT, 10653),
    "daily": (DAILY, DAILY, 20361),
    "placement_core": (PLACEMENT, "stage2_tamu_load_training_placement_20261213_r1", 4636),
    "coverage": (COVERAGE, COVERAGE, 9552),
    "order": (COVERAGE, "stage2_tamu_electrical_order_20261213_r1", 2197),
    "topology": (TOPOLOGY, TOPOLOGY, 13277),
    "paths": (TOPOLOGY, "stage2_tamu_original_electrical_paths_20261115_r1", 2517),
    "lmmse": (NUMERICAL, "scripts/revision/stage2_train_only_sample_lmmse_validation", 81931),
    "prefix": (NUMERICAL, "scripts/revision/stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1", 5928),
    "matched": (NUMERICAL, "scripts/revision/stage2_epa_guideline_scoring_20261109_r1", 10480),
    "metrics": (NUMERICAL, "scripts/revision/stage2_retention_service_validation", 116232),
    "guided": (NUMERICAL, "scripts/revision/stage2_stage1_guided_complete_ranking", 23488),
}
SHARED = {"constrained_ranking_rows": "ranking", "fixed_sentinel_row_positions": "sentinel_rows",
          "fixed_sentinel_physical_ids": "sentinel_ids"}


def load_modules():
    """Import paths only; re-use the original numerical package, not a new scripts package."""
    paths = {role: Path(SNAPSHOTS/folder/(name+".py")) for role, (folder, name, _) in CODE.items()}
    for role, path in paths.items():
        if path.resolve() != path or path.stat().st_size != CODE[role][2]:
            raise ValueError("wrong installed TAMU dependency: "+role)

    def original(role):
        spec = importlib.util.spec_from_file_location(CODE[role][1], paths[role])
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    service, placement, daily = (original(role) for role in ("service", "placement", "daily"))
    service.load_math()
    math = service._modules()
    coverage = placement.coverage
    imported = dict(service=service, placement=placement, daily=daily, placement_core=placement.placement,
                    coverage=coverage, order=coverage.order, topology=coverage.topology,
                    paths=coverage.topology.paths, guided=math["metrics"].guided_ranking, **math)
    if ({k: Path(m.__file__).resolve() for k, m in imported.items()} != paths
            or math["prefix"].math_core is not math["lmmse"]
            or (daily.NAME, daily.CLOSURE_RTOL, daily.CLOSURE_ATOL) != (DAILY, 1e-12, 1e-8)
            or any((m.ROOT, m.PYTHON, m.NODES) != (ROOT, PYTHON, NODES) for m in (daily, service, placement))
            or not all(map(callable, (daily.daily_statistics, daily.close_totals, service.load_case,
                                      service.predict_coordinate, service.score_coordinate,
                                      coverage.topology.bind_metadata, coverage.topology.bind_axis)))):
        raise ValueError("original TAMU numerical, ID or daily interfaces differ")
    return SimpleNamespace(placement=placement, service=service, daily=daily)


def source_inputs(service, placement):
    """Static declarations shared by local admission and the computation node."""
    if (service.NAME, placement.NAME, placement.CASE, service.ROOT, placement.ROOT) != (
            SERVICE, PLACEMENT, CASE, ROOT, ROOT):
        raise ValueError("original TAMU service and placements required")
    files = service.source_inputs(CASE)
    topo = placement.coverage.topology
    old = topo.source_inputs()
    for key, role in dict(SHARED, partition="sentinel_complete").items():
        if files[role]["path"] != old[key]["path"]:
            raise ValueError("service and fixed ID partition differ: "+role)
    files["sentinel_complete"] = old["partition"]
    files.update(graph_complete=old["graph"], transfer_complete=old["raw"], node_ids=old["node_ids"])
    files.update({key: old[key] for key in topo.AXES if key not in SHARED})
    for role, (folder, name, size) in CODE.items():
        files[role+"_source"] = dict(path=str(SNAPSHOTS/folder/(name+".py")),
                                     max_bytes=size, existing_observed_size=size)
    for key, module, n in (("primary_complete", service, 18030), ("placement_complete", placement, 7026)):
        files[key] = dict(path=str(module.OUTPUT/CASE/"complete.json"), max_bytes=n, existing_observed_size=n)
    files["placement_orders"] = dict(path=str(placement.OUTPUT/CASE/"placement_orders.json"), max_bytes=131072)
    primary = service.OUTPUT/CASE/"k0023"
    files["primary_score"] = dict(path=str(primary/"score.json"), max_bytes=1024**2)
    files["primary_prediction"] = dict(path=str(primary/"prediction_original.npy"), max_bytes=2208*1125*8+512)
    return files


def _path(files, role):
    info = files[role]
    path = Path(info["path"])
    n = path.stat().st_size
    if not 0 < n <= info["max_bytes"] or n != info.get("existing_observed_size", n):
        raise ValueError("different TAMU file size: "+role)
    return path


def read_json(files, role):
    return json.loads(_path(files, role).read_bytes())


def read_array(files, role):
    value = np.load(_path(files, role), mmap_mode="r", allow_pickle=False)
    if role == "primary_prediction" and (value.dtype != np.float64 or value.shape != (2208, 1125)):
        raise ValueError("wrong t30946 k0023 prediction")
    return value


def read_id_inputs(files, modules):
    """Return just the arguments needed for bind_owners, prior to any new prediction."""
    modules.service._compute_node()
    topo = modules.placement.coverage.topology
    partition = read_json(files, "sentinel_complete")
    topo.bind_metadata(read_json(files, "transfer_complete"), read_json(files, "graph_complete"), partition)
    axes = {key: read_array(files, SHARED.get(key, key)) for key in ("node_ids", *topo.AXES)}
    primary = read_json(files, "primary_complete")
    primary["results"] = [r if r["budget"] == 23 else dict(budget=r["budget"]) for r in primary["results"]]
    return SimpleNamespace(complete=read_json(files, "placement_complete"), record=read_json(files, "placement_orders"),
                           partition=partition, axes=axes, primary=primary)
