"""EEA 2022 full-year availability before any new deterministic control scores."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import time
from types import SimpleNamespace

import numpy as np
import scipy.sparse as sp

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_eea_control_validation_panel_20261213_r1 as panel

NAME = "stage2_eea_control_mask_worker_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
CASE,GROUP = "eea_l0","annual_control_masks"
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
NODES = tuple(f"node{i:03d}" for i in range(1,7))
JOIN = "stage2_eea_controls_join_worker_20261213_r1"
SOURCES = dict(service=("stage2_three_mature_retained_service_20261112_r1",22586),
               daily=("stage2_eea_webtris_matched_placement_scoring_20261117_r1",22333),
               calibration=("stage2_eea_train_only_tikhonov_calibration_20261125_r1",13513))
GRID = [(a,k) for a in panel.ORDERS for k in panel.BUDGETS]


def source_inputs(service):
    raw = service.source_inputs(CASE)
    out = {key:raw[key] for key in ("input_complete","sentinel_complete","boundary_manifest","validation_ids",
                                    "timestamps","mask","ranking","sentinel_rows","boundary_ids","center","scale")}
    for key,(name,n) in SOURCES.items():
        path = ROOT/"code_snapshots"/name/(name+".py")
        out[key+"_source"] = dict(path=str(path),max_bytes=n,existing_observed_size=n)
    graph = ROOT/"data/stage1b_eea_air_graph_20261017_r1__full_training"
    placement = ROOT/"data/stage2_eea_webtris_training_placement_ids_20261115_r1"/CASE
    daily = ROOT/"data"/SOURCES["daily"][0]/CASE/"deterministic"
    for key,path,n in (("join",ROOT/"data"/JOIN/CASE/"complete.json",32768),
                       ("graph",graph/"complete.json",65536),("graph_ids",graph/"node_ids.npy",146*28+512),
                       ("operator",graph/"normalized_node_operator.npz",8*1024**2),
                       ("placement",placement/"complete.json",32768),("orders",placement/"placement_orders.json",524288),
                       ("sample",daily/"complete.json",32768),("days",daily/"day_start_us.npy",365*8+512),
                       ("counts",daily/"valid_count.npy",365*96*8+512)):
        out[key] = dict(path=str(path),max_bytes=n)
    return out


def load_modules():
    modules = {}
    for key,(name,n) in SOURCES.items():
        path = Path(ROOT/"code_snapshots"/name/(name+".py"))
        if path.stat().st_size!=n:
            raise ValueError("installed EEA source length differs: "+key)
        spec = importlib.util.spec_from_file_location(name,path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules[key] = module
    return SimpleNamespace(**modules)


def binding(joined,original_bytes):
    """Caller first verifies both real join decisions and join.check_counts(joined,owners)."""
    rows = joined["parameters"]
    if ((joined["schema"],joined["state"],joined["output"],joined["case"],joined["shard"],
         joined["parameter_count"],joined["seven_lambda_factorization_coordinates"],joined["validation_or_future_read"])
            !=(JOIN,"EEA_DETERMINISTIC_TRAINING_PARAMETERS_JOINED_ONLY",str(ROOT/"data"/JOIN/CASE),
               CASE,"parameter_join",36,812434,False)
            or not re.fullmatch(r"t\d+",joined["scheduler_task_id"]) or joined["node"] not in NODES
            or not 0<original_bytes<=32768 or [(r["order_name"],r["budget"]) for r in rows]!=GRID
            or len({r["task_id"] for r in rows})!=36):
        raise ValueError("original accepted 36-fit join required")
    return dict(task_id=joined["scheduler_task_id"],node=joined["node"],original_bytes=original_bytes,
                parameters=[[r["task_id"],r["selected_lambda"]] for r in rows])


def expected(task,node):
    if not re.fullmatch(r"t\d+",task) or node not in NODES:
        raise ValueError("Scheduleurm task on an approved CPU node required")
    return dict(schema=NAME,state="EEA_2022_CONTROL_AVAILABILITY_ONLY",case=CASE,shard=GROUP,
                scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=RUNTIME,output=str(OUTPUT/CASE),
                input_task="t28704",placement_task="t30979",partition_task="t30932",graph_task="t7273",
                sample_daily_task="t30981",validation_rows=8760,calendar_days=365,pattern_limit=4096,
                views=["all_network","fixed_sentinel"],valid_counts=[1259446,129892],
                parameters_checked=36,validation_truth_read=False,model_input_read=False,
                future_read=False,prediction_or_scoring=False,parameter_selection=False)


def check_counts(report,request=None):
    fixed = expected(report["scheduler_task_id"],report["node"])
    rows,owner = report["controls"],report["join"]
    if (any(report[k]!=v for k,v in fixed.items()) or (request is not None and request!=owner)
            or [(r["order_name"],r["budget"]) for r in rows]!=GRID
            or [r["calibration_task"] for r in rows]!=[p[0] for p in owner["parameters"]]
            or report["within_limit"]!=sum(r["eligible"] for r in rows)
            or report["blocked"]!=36-report["within_limit"] or not report["daily_counts_equal"]):
        raise ValueError("control coverage, accepted owners or shared counts differ")
    for i,r in enumerate(rows):
        n = r["availability_pattern_count"]
        empty = r["empty_availability_observation_count"]
        if (not 1<=n<=min(8760,2**r["budget"]) or not 0<=empty<=8760 or r["eligible"]!=(n<=4096)
                or r["unavailable_reason"]!=(None if n<=4096 else "annual_availability_pattern_limit")
                or r["nonempty_factorizations"]!=n-int(empty>0)
                or (i%12 and (n<rows[i-1]["availability_pattern_count"]
                    or empty>rows[i-1]["empty_availability_observation_count"]))):
            raise ValueError("annual mask counts or nested-prefix availability differ")


def summarize(task,node,request,cells,timestamps,days,counts):
    if (days.dtype!=np.int64 or not np.array_equal(days,timestamps[::24]) or counts.dtype!=np.int64
            or not np.array_equal(counts,np.tile(cells[GRID[0]].daily_valid_count,(1,48)))):
        raise ValueError("original t30981 day axis or shared 96 daily denominators differ")
    rows = []
    for key in GRID:
        c = cells[key]
        n,e = c.availability_pattern_count,c.empty_availability_observation_count
        rows.append(dict(order_name=c.order_name,budget=c.budget,calibration_task=c.calibration_task,
                         availability_pattern_count=n,empty_availability_observation_count=e,
                         nonempty_factorizations=n-int(e>0),eligible=c.eligible,unavailable_reason=c.unavailable_reason))
    eligible = sum(r["eligible"] for r in rows)
    report = dict(expected(task,node),join=request,controls=rows,within_limit=eligible,blocked=36-eligible,
                  daily_counts_equal=True)
    check_counts(report,request)
    return report


def compute(task,node,request,modules):
    service,cal,daily = modules.service,modules.calibration,modules.daily
    inputs = source_inputs(service)
    def path(key):
        return service._path(inputs,key)
    def read(key):
        return daily.read_json(str(path(key)),inputs[key]["max_bytes"])
    def array(key):
        return np.load(path(key),mmap_mode="r",allow_pickle=False)
    joined = read("join")
    if binding(joined,path("join").stat().st_size)!=request or task==request["task_id"]:
        raise ValueError("accepted parameter join identity differs")
    val,partition,boundary = read("input_complete"),read("sentinel_complete"),read("boundary_manifest")
    s = service.CASES[CASE]
    if ((val["schema"],val["case"],val["scheduler_task_id"],val["state"],val["training_task"],
         val["future_numeric_values_read"],val["raw_mask_is_scoring_truth"],boundary["schema"])!=
            (s["input_name"],CASE,"t28704",s["input_state"],"t7160",False,True,s["boundary"])):
        raise ValueError("original 2022 EEA service inputs required")
    part, = [r for r in partition["results"] if r["case"]==CASE]
    # Explicit projection: never call load_case(), open model/fit arrays, or request raw truth.
    a = {k:service._array(inputs,k,record["artifacts"]) for record,keys in (
        (val,("validation_ids","timestamps","mask")),(part,("ranking","sentinel_rows")),
        (boundary,("boundary_ids","center","scale"))) for k in keys}
    ids = a["validation_ids"]
    if (not np.array_equal(ids,a["boundary_ids"]) or not np.isfinite(a["center"]).all()
            or not np.isfinite(a["scale"]).all() or np.any(a["scale"]<=0)):
        raise ValueError("training and validation axes or original transforms differ")
    primary = cal.bind_partition(partition,ids,a["ranking"],a["sentinel_rows"],np=np)
    b = SimpleNamespace(case=CASE,physical_ids=ids,complete_ranking=primary,sentinel_rows=a["sentinel_rows"],
                        training_center_transformed=a["center"],training_scale_transformed=a["scale"],
                        inverse_transform=s["inverse"])
    orders = daily.bind_orders(CASE,read("placement"),read("orders"),b)
    graph = read("graph")
    cal.bind_graph(graph)
    lap = sp.load_npz(path("operator"))
    if graph["artifacts"]["normalized_node_operator.npz"]!=dict(format="scipy_csr_npz",shape=[146,146],
                                                               dtype="float64",nnz=lap.nnz):
        raise ValueError("original EEA graph declaration differs")
    sample = read("sample")
    if (sample["schema"],sample["state"],sample["scheduler_task_id"],sample["node"],sample["case"],
        sample["shard"],sample["order_names"],sample["budgets"],sample["views"],sample["common_day_view_raw_mask_counts"])!=(
            daily.NAME,daily.STATE,"t30981","node003",CASE,"deterministic",list(daily.DETERMINISTIC),
            list(panel.BUDGETS),list(daily.VIEWS),True):
        raise ValueError("t30981 deterministic daily panel required")
    loaded = SimpleNamespace(binding=b,mask=a["mask"],timestamps=a["timestamps"])
    cells = panel.bind_panel(loaded,joined,orders,array("graph_ids"),lap)
    return summarize(task,node,request,cells,loaded.timestamps,array("days"),array("counts"))


def main():
    import resource
    import socket
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",required=True,choices=[CASE])
    parser.add_argument("--binding",required=True,type=json.loads)
    parser.add_argument("--write",required=True,action="store_true")
    args = parser.parse_args()
    node,task = socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    target = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(panel.__file__).resolve()!=Path(SNAPSHOT/(panel.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("installed EEA mask worker and original compute environment required")
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    modules = load_modules()
    target.mkdir(parents=True,exist_ok=False)
    report = compute(task,node,args.binding,modules)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("oversized annual mask summary")
    with (target/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(task_id=task,shard=GROUP,complete_bytes=len(body))))


if __name__=="__main__":
    main()
