"""Scheduleurm: TAMU L0 training IDs only, using t10578, t30932 and t46111."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import socket
import sys
import time

import numpy as np


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PREVIOUS = ROOT/"code_snapshots"/"stage2_tamu_load_electrical_order_worker_20261213_r1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(PREVIOUS))
import stage2_tamu_load_training_placement_20261213_r1 as placement
import stage2_tamu_load_electrical_order_worker_20261213_r1 as coverage


NAME = "stage2_tamu_load_placement_worker_20261213_r1"
STATE = "TAMU_LOAD_TRAINING_PLACEMENTS_PUBLISHED_PENDING_ACCEPTANCE"
CASE, GROUP = coverage.CASE, "deterministic_positions"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
PYTHON, NODES, RUNTIME, RESOURCES = coverage.PYTHON, coverage.NODES, coverage.RUNTIME, coverage.RESOURCES
ARTIFACTS = ("placement_orders.json", "physical_eigenvalues.npy", "physical_basis.npy")
EU = "stage2_eea_webtris_training_placement_ids_20261115_r1"
EPA = "stage2_epa_training_placement_ids_20261114_r1"
SOURCES = {"coverage_source": (PREVIOUS/(coverage.NAME+".py"), 9552),
           "order_source": (PREVIOUS/(coverage.order.__name__+".py"), 2197),
           "europe_source": (ROOT/"code_snapshots"/EU/(EU+".py"), 14294),
           "epa_source": (ROOT/"code_snapshots"/EPA/(EPA+".py"), 14131),
           "rank_source": (ROOT/"code_snapshots/stage1b_full_training_complete_ranking_20261020_r1"/
                           "stage2_stage1_guided_complete_ranking.py", 23488)}


def source_inputs():
    inputs = coverage.source_inputs()
    del inputs["topology"], inputs["distance"]
    for key, (path, size) in SOURCES.items():
        inputs[key] = dict(path=str(path), max_bytes=size, existing_observed_size=size)
    inputs["weights"] = dict(path=str(PurePosixPath(inputs["graph"]["path"]).with_name("W_dist.npz")),
                             max_bytes=1024**2)
    inputs["coverage"] = dict(path=str(coverage.OUTPUT/CASE/"complete.json"),
                              max_bytes=2612, existing_observed_size=2612)
    inputs["sequence"] = dict(path=str(coverage.OUTPUT/CASE/coverage.ORDER_FILE), max_bytes=32768)
    return inputs


def load_modules():
    """Import original installed code only. No data reads in the visibility check."""
    coverage.load_modules()
    paths = {key: Path(path) for key, (path, size) in SOURCES.items()}
    if (coverage.SNAPSHOT != PREVIOUS or coverage.BUDGETS != placement.BUDGETS
            or Path(coverage.__file__).resolve() != paths["coverage_source"]
            or Path(coverage.order.__file__).resolve() != paths["order_source"]
            or any(path.resolve() != path or path.stat().st_size != SOURCES[key][1]
                   for key, path in paths.items())):
        raise ValueError("original order or placement snapshot differs")
    spec = importlib.util.spec_from_file_location(EU, paths["europe_source"])
    europe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(europe)
    if (europe.ROOT != ROOT or europe.PYTHON != PYTHON or europe.NODES != NODES
            or Path(europe.EPA_SOURCE) != paths["epa_source"] or Path(europe.RANK_SOURCE) != paths["rank_source"]
            or not callable(europe.complete_physical_order)):
        raise ValueError("original physical comparator differs")
    epa, core = europe.modules()
    if (Path(epa.__file__).resolve() != paths["epa_source"] or Path(core.__file__).resolve() != paths["rank_source"]
            or epa.RANK_CORE != europe.RANK_SOURCE or core.INDEPENDENCE_TOL != 1e-12
            or not all(map(callable, (epa.physical_order, core._rank_revealing_seed, core._stable_descending_nodes)))):
        raise ValueError("original physical seed or full ranking interface differs")
    return europe, epa, core


def expected(task, node):
    coverage.expected(task, node)
    if task == "t46111":
        raise ValueError("new training placement task required")
    return dict(schema=NAME, state=STATE, case=CASE, group=GROUP, scheduler_task_id=task, node=node,
                uid=1004, gid=1008, runtime=RUNTIME, output=str(OUTPUT/CASE), outputs=list(ARTIFACTS),
                graph_task="t10578", ranking_task="t11470", partition_task="t30932",
                topology_task="t46079", coverage_task="t46111", coverage_node="node002",
                N=placement.N, K=placement.K, candidate_count=placement.CANDIDATES, sentinel_count=placement.FIXED,
                budgets=placement.BUDGETS, original_above_capacity_requests=5,
                physical_graph="W_dist.npz", nonzeros=placement.KERNEL["nnz"],
                degree="unweighted_full_affinity_degree_descending_then_original_row_ascending",
                primary_order_reused=True, electrical_coverage_reused=True, distances_read=False,
                fixed_sentinels_redrawn=False, random_replicates=0, load_time_series_read=False,
                validation_or_future_read=False, placement_scored=False, budget_selected=False,
                scientific_acceptance=False)


def check_counts(report):
    qr = report["physical_qr_available"]
    status = report["physical_only_QR"]
    placement.check_qr(status, qr)
    names = placement.BASE + ([placement.QR] if qr else [])
    if (report["order_names"] != names or report["order_count"] != len(names)
            or report["held"] != ({} if qr else {placement.QR: status["state"]})
            or report["order_sizes"] != dict.fromkeys(names, placement.CANDIDATES)
            or report["sentinel_overlap"] != 0
            or [r["budget"] for r in report["electrical_prefixes"]] != placement.BUDGETS):
        raise ValueError("training placements or coverage prefixes differ")


def compute(task, node, meta, axes, graph, modules):
    fixed = expected(task, node)
    orders, qr, held, values, basis = placement.make_orders(meta, axes, graph, coverage, *modules)
    sentinel = axes["fixed_sentinel_row_positions"].tolist()
    ids = axes["node_ids"].tolist()
    sizes = {name: len(set(rows)) for name, rows in orders.items()}
    report = dict(fixed, order_names=list(orders), order_count=len(orders), order_sizes=sizes,
                  physical_only_QR=qr, held=held, physical_qr_available=placement.QR in orders,
                  sentinel_overlap=sum(len(set(sentinel).intersection(rows)) for rows in orders.values()),
                  electrical_prefixes=meta["coverage"]["prefixes"])
    check_counts(report)
    record = dict(schema=NAME, case=CASE, scheduler_task_id=task, node=node,
                  partition_task="t30932", coverage_task="t46111", graph_task="t10578",
                  physical_node_ids=ids, candidate_rows=axes["candidate_row_positions"].tolist(),
                  fixed_sentinel_rows=sentinel, budgets=placement.BUDGETS, orders=orders,
                  physical_only_QR=qr, held=held, primary_order_recomputed=False, validation_or_future_read=False)
    return report, record, values, basis


def publish(task, node, started):
    import resource
    import scipy.sparse as sp
    modules = load_modules()
    meta, axes = {}, {}
    for role, ref in source_inputs().items():
        if role in SOURCES or role in coverage.SOURCES:
            continue
        path = Path(ref["path"])
        size = path.stat().st_size
        if not 0 < size <= ref["max_bytes"] or size != ref.get("existing_observed_size", size):
            raise ValueError("wrong placement input size: "+role)
        if role == "weights":
            graph = sp.load_npz(path)
        elif role in ("raw", "graph", "partition", "coverage", "sequence"):
            meta[role] = json.loads(path.read_bytes())
        else:
            axes[role] = np.load(path, allow_pickle=False)
    report, record, values, basis = compute(task, node, meta, axes, graph, modules)
    n = placement.N
    if (values.shape != (n,) or basis.shape != (n, n)
            or values.dtype != np.float64 or basis.dtype != np.float64):
        raise ValueError("physical eigensystem axes differ")
    target = Path(report["output"])
    target.mkdir(parents=True, exist_ok=False)
    with (target/ARTIFACTS[0]).open("xb") as out:
        out.write(json.dumps(record, separators=(",", ":"), allow_nan=False).encode())
    for filename, array in zip(ARTIFACTS[1:], (values, basis), strict=True):
        with (target/filename).open("xb") as out:
            np.save(out, array, allow_pickle=False)
    report.update(elapsed_seconds=time.monotonic()-started,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report, separators=(",", ":"), allow_nan=False)+"\n").encode()
    if len(body) > 32768:
        raise ValueError("training placement summary too large")
    with (target/"complete.json").open("xb") as out:
        out.write(body)
    return len(body)


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case", choices=[CASE], required=True)
    parser.add_argument("--write", action="store_true", required=True)
    parser.parse_args()
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    node = socket.gethostname().split(".", 1)[0]
    target = Path(expected(task, node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(), os.getgid()) != (1004, 1008)
            or Path.cwd().resolve() != Path(ROOT) or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py"))
            or Path(placement.__file__).resolve() != Path(SNAPSHOT/(placement.__name__+".py"))
            or dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__) != RUNTIME
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))
            or target.exists()):
        raise RuntimeError("wrong compute context or occupied placement output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available < RESOURCES["ram_mib"]*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS, (RESOURCES["ram_mib"]*1024**2,)*2)
    size = publish(task, node, time.monotonic())
    print(json.dumps(dict(state=STATE, scheduler_task_id=task, complete_bytes=size)), flush=True)


if __name__ == "__main__":
    main()
