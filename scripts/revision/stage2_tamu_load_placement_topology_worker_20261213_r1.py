"""TAMU L0: bind the original topology and fixed target IDs, not load observations.

Use only after separate admission against the original transfer, graph and
partition decisions. No affinity inversion, siting order, QR or service score.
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

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_tamu_original_electrical_paths_20261115_r1 as paths


NAME = "stage2_tamu_load_placement_topology_worker_20261213_r1"
STATE = "TAMU_LOAD_TOPOLOGY_REACHABILITY_PUBLISHED_PENDING_ACCEPTANCE"
CASE, GROUP = "tamu_load_l0", "electrical_topology"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
RAW = ROOT/"data/stage1b_tamu_load_raw_20261018_r1"
GRAPH = "stage1b_tamu_load_training_graph_20261018_r1"
IDS = "stage2_three_mature_random_sentinel_ids_20261111_r1"
BUSES,N,K,CANDIDATES,FIXED = 2000,1125,951,1012,113
BUDGETS = [23,56,113,169,225,338,476,563,713,788,951]
AXES = dict(candidate_row_positions=CANDIDATES,candidate_physical_ids=CANDIDATES,
            fixed_sentinel_row_positions=FIXED,fixed_sentinel_physical_ids=FIXED,
            constrained_ranking_rows=N,constrained_ranked_physical_ids=N)
DISTANCE = "electrical_target_distances.npy"


def source_inputs():
    graph = ROOT/"data"/(GRAPH+"__full_training")
    partition = ROOT/"data"/IDS/"three_cases"
    def member(path,cap):
        return dict(path=str(path),max_bytes=cap)
    src = dict(raw=member(RAW/"complete.json",32768),
               bus=dict(member(RAW/"bus.csv",145710),existing_observed_size=145710),
               branch=dict(member(RAW/"branch.csv",266519),existing_observed_size=266519),
               graph=member(graph/"complete.json",32768),node_ids=member(graph/"node_ids.npy",8*N+512),
               partition=dict(member(partition/"complete.json",9136),existing_observed_size=9136))
    for key,n in AXES.items():
        src[key] = member(partition/CASE/(key+".npy"),8*n+512)
    return src


def load_modules():
    """Visibility check imports only; no input reads or assumed package versions."""
    import networkx
    import pandas
    return pandas,networkx


def bind_metadata(raw,graph,partition):
    if ((raw["schema"],raw["state"],raw["target"],raw["owner"],raw["file_count"],raw["payload_bytes"])!=(
            "stage1b_tamu_existing_load_source_transfer_20261018_r1","TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE",
            str(RAW),"stage1b_tamu_load_source_stream_upload_20261018_r1",3,107115910)
            or raw["destination_readback_digests_match"] is not True or raw["complete_published_last"] is not True):
        raise ValueError("original TAMU source publication differs")
    if ((graph["schema"],graph["state"],graph["scheduler_task_id"],graph["node"],graph["view"],graph["scale_id"])!=(
            GRAPH,"TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY","t10578","node006","full_training","tamu_load_N1125")
            or graph["summary"]["complete_topology_nodes"]!=BUSES
            or graph["artifacts"]["node_ids.npy"]!=dict(shape=[N],dtype="int64")
            or graph["validation_or_future_read"] is not False):
        raise ValueError("original target graph differs")
    if ((partition["schema"],partition["state"],partition["scheduler_task_id"],partition["node"],partition["case"])!=(
            IDS,"ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY","t30932","node003","three_cases")
            or partition["future_read"] is not False):
        raise ValueError("original partition differs")
    p, = [row for row in partition["results"] if row["case"]==CASE]
    if ((p["ranking_task"],p["N"],p["K_op"],p["candidate_capacity"],p["fixed_sentinel_count"],p["original_budgets"],
         p["original_above_capacity_requests"],p["baseline_extra_mandatory_physical_ids"])!=(
            "t11470",N,K,CANDIDATES,FIXED,BUDGETS,5,[])
            or any(p["artifacts"][key+".npy"]!=dict(shape=[n],dtype="int64") for key,n in AXES.items())):
        raise ValueError("wrong TAMU case or ID declaration")
    return p


def bind_axis(p,arrays):
    for key,n in dict(AXES,node_ids=N).items():
        if arrays[key].shape!=(n,) or arrays[key].dtype!=np.int64:
            raise ValueError("wrong axis: "+key)
    targets,order = arrays["node_ids"],arrays["constrained_ranking_rows"]
    selected,fixed = arrays["candidate_row_positions"],arrays["fixed_sentinel_row_positions"]
    if (not np.all(targets[1:]>targets[:-1]) or not np.array_equal(np.sort(order),np.arange(N))
            or not np.array_equal(order[:CANDIDATES],selected)
            or not np.array_equal(np.sort(order[CANDIDATES:]),fixed)
            or not np.array_equal(targets[order],arrays["constrained_ranked_physical_ids"])
            or not np.array_equal(targets[selected],arrays["candidate_physical_ids"])
            or not np.array_equal(targets[fixed],arrays["fixed_sentinel_physical_ids"])
            or fixed.tolist()!=p["fixed_sentinel_row_positions"]
            or targets[fixed].tolist()!=p["fixed_sentinel_physical_ids"]):
        raise ValueError("target physical IDs or original fixed partition differ")
    return targets,selected


def read_static(pd,bus_path,branch_path):
    # Same columns, CSV parser and row order as t10578. No status filtering.
    bus = pd.read_csv(bus_path,usecols=["BUS_I"])["BUS_I"].to_numpy(dtype=np.int64)
    frame = pd.read_csv(branch_path,usecols=["F_BUS","T_BUS","BR_X"])
    return bus,list(frame[["F_BUS","T_BUS","BR_X"]].itertuples(index=False,name=None))


def topology(nx,targets,candidates,buses,branches):
    """Count components on the complete unweighted incidence before computing distances."""
    g = nx.Graph()
    g.add_nodes_from(map(int,buses))
    if len(g)!=len(buses) or not set(targets.tolist()).issubset(g):
        raise ValueError("duplicate bus or missing target")
    fallback = 0
    for u,v,x in branches:
        u,v,z = int(u),int(v),float(x)
        if u not in g or v not in g:
            raise ValueError("branch endpoint outside original bus axis")
        if not np.isfinite(z) or z<=0:
            fallback += 1
        g.add_edge(u,v)
    parts = list(nx.connected_components(g))
    component = {bus:i for i,part in enumerate(parts) for bus in part}
    t = len({component[b] for b in targets})
    c = len({component[b] for b in targets[candidates]})
    summary = dict(branch_rows=len(branches),undirected_edges=g.number_of_edges(),
                   parallel_reductions=len(branches)-g.number_of_edges(),reactance_fallback_rows=fallback,
                   full_components=len(parts),target_components=t,candidate_components=c,
                   all_targets_reachable=t==1,all_candidates_reachable=c==1)
    if t!=1:
        return dict(summary,path_status="UNAVAILABLE_DISCONNECTED_TARGETS",artifact=None),None
    distance = paths.original_electrical_path_distances(targets,buses,branches)
    shape = (len(targets),)*2
    if (distance.shape!=shape or distance.dtype!=np.float64 or not np.isfinite(distance).all()
            or np.any(distance<0) or np.any(np.diag(distance)) or np.count_nonzero(distance)!=distance.size-len(targets)):
        raise ValueError("invalid original target distances")
    artifact = dict(filename=DISTANCE,shape=list(shape),dtype="float64",payload_bytes=distance.nbytes,
                    maximum=float(distance.max()),max_transpose_difference=float(np.abs(distance-distance.T).max()))
    return dict(summary,path_status="ALL_TARGET_PATHS_STORED",artifact=artifact),distance


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task)
            or task in ("t10578","t11470","t30922","t30932","t30946")):
        raise ValueError("new topology task and approved compute node required")
    return dict(schema=NAME,state=STATE,case=CASE,group=GROUP,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=str(OUTPUT/CASE),runtime=RUNTIME,graph_task="t10578",
                ranking_task="t11470",partition_task="t30932",complete_bus_count=BUSES,
                N=N,K=K,candidate_count=CANDIDATES,sentinel_count=FIXED,budgets=BUDGETS,
                original_above_capacity_requests=5,target_axis=source_inputs()["node_ids"]["path"],
                method="original_order_BR_X_nonpositive_or_nonfinite_to_0.001_reciprocal_parallel_Dijkstra",
                load_time_series_read=False,validation_or_future_read=False,graph_or_ranking_recomputed=False,
                placement_selected=False,scientific_acceptance=False)


def check_counts(report):
    r = report["topology"]
    t,c = r["target_components"],r["candidate_components"]
    if (not 1<=c<=t<=r["full_components"]<=BUSES or t>N or c>CANDIDATES or t-c>FIXED
            or r["all_targets_reachable"] is not (t==1) or r["all_candidates_reachable"] is not (c==1)
            or not 0<=r["reactance_fallback_rows"]<=r["branch_rows"]
            or not 0<=r["undirected_edges"]<=r["branch_rows"]
            or r["parallel_reductions"]!=r["branch_rows"]-r["undirected_edges"]):
        raise ValueError("electrical connectivity or branch counts differ")
    a = r["artifact"]
    if t!=1:
        if a is not None or r["path_status"]!="UNAVAILABLE_DISCONNECTED_TARGETS":
            raise ValueError("disconnected targets must stay unavailable")
    elif (r["path_status"]!="ALL_TARGET_PATHS_STORED" or a is None
          or (a["filename"],a["shape"],a["dtype"],a["payload_bytes"])!=(DISTANCE,[N,N],"float64",N*N*8)
          or not 0<a["maximum"]<float("inf") or not 0<=a["max_transpose_difference"]<=a["maximum"]):
        raise ValueError("missing or inconsistent distance summary")


def publish(task,node,started):
    import resource
    fixed = expected(task,node)
    pd,nx = load_modules()
    inputs = source_inputs()
    files = {}
    for role,item in inputs.items():
        path = Path(item["path"])
        size = path.stat().st_size
        if not 0<size<=item["max_bytes"] or size!=item.get("existing_observed_size",size):
            raise ValueError("wrong source size: "+role)
        files[role] = path
    p = bind_metadata(*(json.loads(files[k].read_text(encoding="utf-8")) for k in ("raw","graph","partition")))
    targets,candidates = bind_axis(p,{k:np.load(files[k],allow_pickle=False) for k in ("node_ids",*AXES)})
    buses,branches = read_static(pd,files["bus"],files["branch"])
    if len(buses)!=BUSES:
        raise ValueError("expected the complete 2000-bus topology")
    profile,distance = topology(nx,targets,candidates,buses,branches)
    report = dict(fixed,topology=profile,pandas=pd.__version__,networkx=nx.__version__)
    check_counts(report)
    output = Path(fixed["output"])
    output.mkdir(parents=True,exist_ok=False)
    if distance is not None:
        with (output/DISTANCE).open("xb") as out:
            np.save(out,distance,allow_pickle=False)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,separators=(",",":"),sort_keys=True,allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("topology report exceeds small bound")
    with (output/"complete.json").open("xb") as out:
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
    directory = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(paths.__file__).resolve()!=Path(SNAPSHOT/(paths.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong context or occupied topology output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    report = publish(task,node,time.monotonic())
    print(json.dumps(dict(task=task,state=report["state"],path_status=report["topology"]["path_status"])),flush=True)


if __name__=="__main__":
    main()
