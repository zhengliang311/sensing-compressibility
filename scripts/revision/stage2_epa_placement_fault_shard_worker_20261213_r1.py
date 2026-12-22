"""One new-owner slice of an accepted EPA placement/fault map.

The controller binds main and independent acceptance of the original map report
and allocates disjoint half-open ranges. No result here is a merged panel.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_epa_placement_fault_shards_20261213_r1 as shards


NAME = "stage2_epa_placement_fault_shard_worker_20261213_r1"
STATE = "EPA_NEW_CONTROL_OWNER_DAILY_PUBLISHED_PENDING_STORED_CHECK"
MAP = "stage2_epa_placement_fault_map_worker_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
MAP_SOURCE = ROOT/"code_snapshots"/MAP/(MAP+".py")
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
COUNTS = {"L1__full_training":[628980,110248], "L2__full_training":[2561885,328882]}


def load_mapper():
    """Load the existing three-member map installation, not a new copy."""
    loader = importlib.util.spec_from_file_location(MAP, str(MAP_SOURCE))
    mapper = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(mapper)
    if (mapper.SNAPSHOT != MAP_SOURCE.parent or mapper.NAME != MAP or mapper.RUNTIME != RUNTIME
            or any(Path(m.__file__).resolve()!=Path(mapper.SNAPSHOT/(m.__name__+".py"))
                   for m in (mapper.inputs,mapper.expansion))):
        raise ValueError("wrong map snapshot")
    return mapper


def coordinate(case, req):
    report = req["map_report"]
    k,start,stop = req["budget"],req["start"],req["stop"]
    if (case not in COUNTS or set(req)!={"map_report","budget","start","stop"}
            or any(type(v) is not int for v in (k,start,stop))
            or (report["schema"],report["state"],report["case"],report["output"],report["map_file"]) !=
               (MAP,"EPA_DETERMINISTIC_OUTAGE_MAP_ONLY_PENDING_REVIEW",case,str(ROOT/"data"/MAP/case),"map.json")
            or report["method"]!="sample_lmmse" or report["views"]!=list(shards.VIEWS)
            or report["nominal_weights_exact"] is not True or report["future_read"] is not False
            or report["runtime"]!=RUNTIME or report["node"] not in NODES
            or not 0<report["map_bytes"]<=32*1024**2):
        raise ValueError("wrong original map or request")
    counts = [r["new_owners"] for r in report["by_budget"] if r["budget"]==k]
    if len(counts)!=1 or k not in report["budgets"][:-1] or not 0<=start<stop<=counts[0]:
        raise ValueError("empty, reused or out-of-range budget slice")
    return dict(case=case,budget=k,start=start,stop=stop,shard=f"k{k:04d}_{start:04d}_{stop:04d}")


def expected(case, req, task, node):
    part = coordinate(case,req)
    m = req["map_report"]
    tasks = [task,m["scheduler_task_id"],m["pilot_task_id"],m["verification_task_id"]]
    if node not in NODES or len(set(tasks))!=4 or not all(re.fullmatch(r"t\d+",t) for t in tasks):
        raise ValueError("separate worker task required")
    n = part["stop"]-part["start"]
    return dict(**part,schema=NAME,state=STATE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
                output=str(OUTPUT/case/part["shard"]),runtime=RUNTIME,map_task_id=tasks[1],
                pilot_task_id=tasks[2],verification_task_id=tasks[3],method=m["method"],views=m["views"],
                computed_owner_coordinates=n,daily_columns=2*n,calendar_days=365,valid_counts=COUNTS[case],
                json_outputs=["owner_records.json","columns.json","references.json"],
                future_read=False,inference_or_selection=False,scientific_acceptance=False)


def select_piece(case, req, mapping, orders):
    part = coordinate(case,req)
    report = req["map_report"]
    k = part["budget"]
    pool = mapping["new_by_budget"][str(k)]
    budget, = [r for r in report["by_budget"] if r["budget"]==k]
    if (mapping["pilot_task"]!=report["pilot_task_id"] or len(pool)!=budget["new_owners"]
            or len(set(pool))!=len(pool) or mapping["owner_counts"]!=report["owner_counts"]
            or mapping["unavailable"]!=report["unavailable"]):
        raise ValueError("accepted map ownership differs")
    part["keys"] = pool[part["start"]:part["stop"]]
    rows = {r["owner_key"]:r for r in shards._owners(mapping,part)}
    # Preserve every nominal occurrence, not only the first draw for each owner.
    refs = []
    for i,r in enumerate(mapping["ledger"]):
        key = r["control_fault_owner"]
        if key not in rows:
            continue
        arm,priority,rate = r["arm"],r["priority"],r["nominal_percent"]
        if (r["original_budget"]!=k or r["full_set_alias"] or arm not in report["controls"]
                or rows[key]["selected_rows"]!=orders[arm][:k]
                or len(rows[key]["failed_rows"])!=r["failed_count"] or r["failed_count"]!=(k*rate+99)//100
                or (r["weight_numerator"],r["weight_denominator"])!=(1,1 if priority=="leverage" else 99)):
            raise ValueError("wrong physical prefix, fault count or weight")
        refs.append(dict(ledger_row=i, **r))
    if {r["control_key"] for r in refs if r["control_key"]==r["control_fault_owner"]}!=set(rows):
        raise ValueError("missing original owner reference")
    return part, refs


def compute(spec, mapping, piece, refs, loaded, placement, fault, core):
    case = piece["case"]
    cfg = spec["cases"][case]
    if loaded.case!=case:
        raise ValueError("different validation case")
    def truth():
        return core["files"]._array(loaded.sources,"raw_truth",loaded.raw_truth_record,
                                    "validation_pm25.npy",(8760,cfg["N"]),"float64")
    arrays, records = shards.evaluate(mapping,piece,cfg,loaded,fault=fault,placement=placement,
        kernel=core["kernel"],scoring=core["scoring"],truth_loader=truth)
    columns = [dict(column=j,owner_key=row["owner_key"],view=v) for row in records
               for j,v in zip(row["daily_columns"],shards.VIEWS,strict=True)]
    maxima = {k:max(row["diagnostics"][k] for row in records)
              for k in ("maximum_normalized_backward_error","maximum_conservative_forward_error_bound")}
    directed = sum(r["priority"]=="leverage" for r in refs)
    summary = dict(source_tasks=mapping["pilot_source_tasks"],nominal_reference_rows=len(refs),
                   random_reference_rows=len(refs)-directed,leverage_reference_rows=directed,
                   alias_rows=len(refs)-len(records),diagnostic_maxima=maxima)
    return arrays, dict(owner_records=records,columns=columns,references=refs), summary


def main():
    import resource
    import scipy
    mapper = load_mapper()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",choices=COUNTS,required=True)
    parser.add_argument("--request",type=mapper.decode_request,required=True)
    parser.add_argument("--write",action="store_true",required=True)
    args = parser.parse_args()
    case,req = args.case,args.request
    report = expected(case,req,os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0])
    directory = Path(report["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(shards.__file__).resolve()!=Path(SNAPSHOT/(shards.__name__+".py"))
            or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong shard context or occupied output")
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    pilot = mapper.load_pilot()
    if dict(python=sys.version.split()[0],numpy=pilot.np.__version__,scipy=scipy.__version__)!=RUNTIME:
        raise RuntimeError("wrong shard runtime")
    paths = pilot.source_modules()
    placement,fault = (pilot._module(paths[k]) for k in ("placement","fault"))
    read = placement.read_json
    m = req["map_report"]
    folder = Path(mapper.OUTPUT/case)
    if (read(folder/"complete.json",32768)!=m or (folder/"map.json").stat().st_size!=m["map_bytes"]
            or mapper.CASES[case]["pilot"]!=m["pilot_task_id"]):
        raise ValueError("original map publication differs")
    mapping = read(folder/"map.json",m["map_bytes"])
    spec = read(pilot.SNAPSHOT/(pilot.NAME+".json"),65536)
    pilot.validate_spec(spec)
    cfg = spec["cases"][case]
    if (cfg["valid_counts"]!=report["valid_counts"] or cfg["controls"]!=m["controls"]
            or mapping["pilot_source_tasks"]!={k:r["task"] for k,r in pilot._references(case,spec).items()}):
        raise ValueError("pilot and map sources differ")
    core = placement.modules(production=True)
    loaded = core["files"].load_case(case)
    p = ROOT/"data"/cfg["placement"]["directory"]
    orders = placement.bind_orders(case,read(p/"complete.json",32768),
                                   read(p/"placement_orders.json",524288),loaded.binding)
    piece,refs = select_piece(case,req,mapping,orders)
    arrays,tables,stats = compute(spec,mapping,piece,refs,loaded,placement,fault,core)
    directory.mkdir(parents=True,exist_ok=False)
    report.update(stats,artifacts=pilot.publish(directory,arrays,tables))
    usage = resource.getrusage(resource.RUSAGE_SELF)
    report.update(worker_peak_rss_KiB=usage.ru_maxrss,cpu_seconds=usage.ru_utime+usage.ru_stime,
                  input_blocks=usage.ru_inblock,output_blocks=usage.ru_oublock,
                  elapsed_seconds=time.monotonic()-started)
    body = mapper.encode(report,32768)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(case=case,shard=piece["shard"],task_id=report["scheduler_task_id"],state=STATE)))


if __name__=="__main__":
    main()
