"""One TAMU L0 training-only coverage order from the stored t46079 distances.

Controller prerequisite: accepted original topology and partition decisions.
No path recomputation, topology repair, time series, placement score or budget choice.
"""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PREVIOUS = ROOT/"code_snapshots"/"stage2_tamu_load_placement_topology_worker_20261213_r1"
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(1,str(PREVIOUS))
import stage2_tamu_electrical_order_20261213_r1 as order
import stage2_tamu_load_placement_topology_worker_20261213_r1 as topology


NAME = "stage2_tamu_load_electrical_order_worker_20261213_r1"
STATE = "TAMU_ELECTRICAL_COVERAGE_ORDER_PUBLISHED_PENDING_ACCEPTANCE"
CASE,GROUP = "tamu_load_l0","electrical_coverage"
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
PYTHON,NODES,RUNTIME,RESOURCES = topology.PYTHON,topology.NODES,topology.RUNTIME,topology.RESOURCES
N,CANDIDATES,FIXED = 1125,1012,113
BUDGETS = [23,56,113,169,225,338,476,563,713,788,951]
ORDER_FILE = "electrical_coverage_order.json"
ARTIFACT = dict(filename="electrical_target_distances.npy",shape=[N,N],dtype="float64",
                payload_bytes=10125000,maximum=2.0370500000000002,max_transpose_difference=8.881784197001252e-16)
JSON_KEYS = ("raw","graph","partition","topology")
SOURCES = {"topology_source":(topology,13277),"paths_source":(topology.paths,2517)}


def source_inputs():
    """Original publications, target axis, six partition axes and the saved distance matrix."""
    inputs = topology.source_inputs()
    del inputs["bus"],inputs["branch"]
    for key,(module,size) in SOURCES.items():
        inputs[key] = dict(path=str(PREVIOUS/(module.__name__+".py")),max_bytes=size,existing_observed_size=size)
    source = topology.OUTPUT/CASE
    inputs["topology"] = dict(path=str(source/"complete.json"),max_bytes=1745,existing_observed_size=1745)
    inputs["distance"] = dict(path=str(source/ARTIFACT["filename"]),max_bytes=ARTIFACT["payload_bytes"]+512)
    return inputs


def load_modules():
    """Only the previously installed topology metadata/axis interfaces. No CSV parser needed."""
    if ((topology.ROOT,topology.SNAPSHOT,topology.CASE,topology.N,topology.CANDIDATES,
         topology.FIXED,topology.BUDGETS,topology.DISTANCE)!=
            (ROOT,PREVIOUS,CASE,N,CANDIDATES,FIXED,BUDGETS,ARTIFACT["filename"])):
        raise ValueError("wrong topology snapshot or target scope")
    for module,size in SOURCES.values():
        path = Path(PREVIOUS)/(module.__name__+".py")
        if Path(module.__file__).resolve()!=path or path.stat().st_size!=size:
            raise ValueError("original installed topology modules required")
    return topology


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task)
            or task in ("t10578","t11470","t30922","t30932","t30946","t46079")):
        raise ValueError("new coverage task on an approved compute node required")
    return dict(schema=NAME,state=STATE,case=CASE,group=GROUP,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=str(OUTPUT/CASE),runtime=RUNTIME,
                graph_task="t10578",ranking_task="t11470",partition_task="t30932",
                topology_task="t46079",topology_node="node002",target_axis=source_inputs()["node_ids"]["path"],
                source_distance=source_inputs()["distance"]["path"],distance_artifact=ARTIFACT,
                complete_bus_count=2000,N=N,K=951,candidate_count=CANDIDATES,sentinel_count=FIXED,
                budgets=BUDGETS,original_above_capacity_requests=5,order_filename=ORDER_FILE,
                method="candidate_medoid_then_farthest_first_exact_ties_ascending_original_row",
                distances_recomputed=False,distances_symmetrized=False,load_time_series_read=False,
                validation_or_future_read=False,placement_scored=False,budget_selected=False,
                scientific_acceptance=False)


def check_counts(report):
    prefixes = report["prefixes"]
    if (report["order_count"]!=CANDIDATES or report["distinct_physical_ids"]!=CANDIDATES
            or report["sentinel_overlap"]!=0 or report["observed_distance"]!=ARTIFACT
            or [row["budget"] for row in prefixes]!=BUDGETS
            or any(not 0<=r["last_row"]<N for r in prefixes)
            or any(len({r[k] for r in prefixes})!=len(BUDGETS) for k in ("last_row","last_bus_id"))):
        raise ValueError("wrong complete order, prefixes or distance summary")


def compute(task,node,metadata,arrays):
    fixed = expected(task,node)
    published = metadata["topology"]
    wanted = topology.expected("t46079","node002")
    topology.check_counts(published)
    if (any(published[k]!=v for k,v in wanted.items()) or published["topology"]["artifact"]!=ARTIFACT
            or (published["pandas"],published["networkx"])!=("2.2.3","3.4.2")):
        raise ValueError("wrong t46079 publication or precision")
    partition = topology.bind_metadata(metadata["raw"],metadata["graph"],metadata["partition"])
    ids,candidates = topology.bind_axis(partition,arrays)
    sentinel = arrays["fixed_sentinel_row_positions"]
    d = arrays["distance"]
    if d.shape!=(N,N) or d.dtype!=np.float64 or not d.flags.c_contiguous:
        raise ValueError("original C-order float64 distance matrix required")
    measured = dict(filename=topology.DISTANCE,shape=list(d.shape),dtype=str(d.dtype),payload_bytes=d.nbytes,
                    maximum=float(d.max()),max_transpose_difference=float(np.abs(d-d.T).max()))
    if measured!=ARTIFACT:
        raise ValueError("original distance maximum or transpose difference changed")
    rows,buses = order.electrical_order(d,ids,candidates,sentinel)
    if not np.array_equal(np.sort(rows),np.sort(candidates)) or not np.array_equal(buses,ids[rows]):
        raise ValueError("coverage order is not the original candidate permutation")
    prefixes = [dict(budget=k,last_row=int(rows[k-1]),last_bus_id=int(buses[k-1])) for k in BUDGETS]
    report = dict(fixed,observed_distance=measured,order_count=len(rows),distinct_physical_ids=len(np.unique(buses)),
                  sentinel_overlap=len(np.intersect1d(rows,sentinel)),prefixes=prefixes)
    check_counts(report)
    sequence = dict(case=CASE,scheduler_task_id=task,topology_task="t46079",partition_task="t30932",
                    order_name=GROUP,rows=rows.tolist(),physical_ids=buses.tolist())
    return report,sequence


def publish(task,node,started):
    import resource
    load_modules()
    metadata,arrays = {},{}
    for key,ref in source_inputs().items():
        if key in SOURCES:
            continue
        path = Path(ref["path"])
        size = path.stat().st_size
        if not 0<size<=ref["max_bytes"] or size!=ref.get("existing_observed_size",size):
            raise ValueError("original input size differs: "+key)
        if key in JSON_KEYS:
            metadata[key] = json.loads(path.read_bytes())
        else:
            arrays[key] = np.load(path,mmap_mode="r",allow_pickle=False)
    report,sequence = compute(task,node,metadata,arrays)
    directory = Path(report["output"])
    directory.mkdir(parents=True,exist_ok=False)
    for name,obj in ((ORDER_FILE,sequence),("complete.json",report)):
        if name=="complete.json":
            report.update(elapsed_seconds=time.monotonic()-started,
                          peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        body = (json.dumps(obj,allow_nan=False,separators=(",",":"))+"\n").encode()
        if len(body)>32768:
            raise ValueError("coverage publication exceeds small bound")
        with (directory/name).open("xb") as out:
            out.write(body)
    return report


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",choices=[CASE],required=True)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    target = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(order.__file__).resolve()!=Path(SNAPSHOT/(order.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or target.exists()):
        raise RuntimeError("wrong compute context or occupied coverage output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    report = publish(task,node,time.monotonic())
    print(json.dumps(dict(state=report["state"],task=task,prefixes=len(report["prefixes"]))),flush=True)


if __name__=="__main__":
    main()
