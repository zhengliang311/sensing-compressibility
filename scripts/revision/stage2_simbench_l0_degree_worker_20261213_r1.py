"""SimBench L0: fixed physical-degree prefixes, original sample-LMMSE service.

The controller checks both acceptance records for each of t30954 and t46059.
Use degree.source_inputs(original_service) for local visibility declarations.
Only pooled validation points are collected. No placement or budget selection.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_simbench_l0_degree_binding_20261213_r1 as degree


NAME = "stage2_simbench_l0_degree_worker_20261213_r1"
STATE = "SIMBENCH_DEGREE_VALIDATION_POINTS_PUBLISHED_PENDING_ACCEPTANCE"
ROOT, CASE = degree.ROOT, degree.CASE
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
BACK = "maximum_normalized_backward_error"
FORWARD = "maximum_conservative_forward_error_bound"


def load_modules():
    """Original service and its installed numerical closure; no scientific arrays."""
    path = Path(degree.SERVICE_SOURCE)
    if path.resolve()!=path or path.stat().st_size!=16275:
        raise ValueError("original SimBench service source differs")
    spec = importlib.util.spec_from_file_location(degree.SERVICE,path)
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    sources = degree.source_inputs(service)
    service._path(sources,"service_source")
    paths = service.load_math()
    shared = service.shared_module()
    core = shared._modules()["lmmse"]
    if (paths["service_worker"]!=str(service.SHARED_PATH) or shared.NUMERICAL_SNAPSHOT!=service.NUMERICAL_SNAPSHOT
            or shared.MODULE_NAMES!=service.MODULE_NAMES or service.PYTHON!=PYTHON or service.MEMORY_BYTES!=4096*1024**2
            or (core.SOLVE_BACKWARD_ERROR_MAX,core.SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX)!=(1e-10,1e-4)):
        raise ValueError("original shared numerical modules or limits differ")
    return service,shared


def expected(task,node):
    if node not in NODES or not re.fullmatch(r"t[0-9]+",task) or task in ("t30930","t30949","t30954","t46059"):
        raise ValueError("new degree task on approved compute node required")
    return dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=str(OUTPUT/CASE),runtime=RUNTIME,method="sample_lmmse",placement=degree.DEGREE,
        primary_task="t30954",placement_task="t46059",fit_task="t30930",partition_task="t30949",
        expected_budgets=degree.BUDGETS,N=1942,K=81,sentinel_count=195,candidate_capacity=1747,
        validation_rows=3514,sampling_seconds=900,unit="voltage_pu",
        validation_first_timestamp_us=1470580200000000,validation_last_timestamp_us=1473741900000000,
        time_basis="original_simulated_calendar_no_timezone_conversion",raw_valid_truth_only=True,
        primary_views=list(degree.VIEWS),secondary_view="dynamic_unretained",same_information_reference=True,
        training_or_ID_redraw=False,physical_qr_available=False,formal_inference_or_count_selection=False,
        future_read=False,scientific_acceptance=False)


def check_counts(report):
    """Also usable by the controller on the first compact receipt."""
    rows = report["results"]
    if [r["budget"] for r in rows]!=degree.BUDGETS:
        raise ValueError("incomplete degree budget ledger")
    aliases = []
    for r in rows:
        k = r["budget"]
        degree.check_views(r["views"],k)
        d = r["numerical_diagnostics"]
        if r["owner"]==degree.PRIMARY and r["status"]=="exact_set_alias" and d is None:
            aliases.append(k)
        elif ((r["owner"],r["status"])!=(degree.DEGREE,"new_degree") or d is None
                or not 0<=d[BACK]<=1e-10 or not 0<=d[FORWARD]<=1e-4):
            raise ValueError("wrong degree owner or numerical diagnostics")
    if report["aliases"]!=aliases or report["new_predictions"]!=len(rows)-len(aliases):
        raise ValueError("degree ownership totals differ")


def _curve(service,shared,control,ledger,points,directory):
    # Finish and persist every non-alias prediction before opening scoring truth.
    saved = {}
    for entry in ledger:
        k = entry["budget"]
        if entry["owner"]==degree.PRIMARY:
            continue
        prediction,ids,diag = shared.predict_coordinate(control,k)
        if (ids.tolist()!=entry["selected_physical_ids"] or prediction.shape!=(degree.ROWS,degree.N)
                or prediction.dtype!=np.float64 or not 0<=diag[BACK]<=1e-10 or not 0<=diag[FORWARD]<=1e-4):
            raise ValueError(f"degree prefix, prediction or numerical diagnostics differ at k={k}")
        own = directory/f"k{k:04d}"
        own.mkdir()
        with (own/"prediction_original.npy").open("xb") as stream:
            np.save(stream,prediction,allow_pickle=False)
        saved[k] = own,ids,diag
        del prediction
    truth = service.scoring_truth(control) if saved else None
    results = []
    for entry in ledger:
        k = entry["budget"]
        if entry["owner"]==degree.PRIMARY:
            views,diag = points[k],None
        else:
            own,ids,diag = saved[k]
            prediction = np.load(own/"prediction_original.npy",mmap_mode="r",allow_pickle=False)
            score = shared.score_coordinate(control,k,prediction,truth)
            degree.check_degree_score(control,entry,ids,score)
            shared._write_json(own/"score.json",score)
            views = shared.summary_views(score["views"])
            del prediction,score
        results.append(dict(budget=k,owner=entry["owner"],status=entry["status"],views=views,
                            numerical_diagnostics=diag))
    return dict(results=results,new_predictions=len(saved),aliases=[k for k in degree.BUDGETS if k not in saved])


def publish(task,node,service,shared,started):
    import resource
    fixed = expected(task,node)
    sources = degree.source_inputs(service)
    for key in ("placement_complete","primary_complete"):
        if service._path(sources,key).stat().st_size!=sources[key]["existing_observed_size"]:
            raise ValueError("original metadata size differs: "+key)
    points = degree.bind_primary(service._json(sources,"primary_complete"))
    complete = service._json(sources,"placement_complete")
    record = service._json(sources,"placement_orders")
    control,ledger = degree.bind_degree(service.load_case(CASE),complete,record)
    directory = Path(fixed["output"])
    directory.mkdir(parents=True,exist_ok=False)
    shared._write_json(directory/"degree_prefixes.json",ledger)
    report = dict(fixed,**_curve(service,shared,control,ledger,points,directory))
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    shared._write_json(directory/"complete.json",report,small=True)
    return report


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",choices=[CASE],default=CASE)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    directory = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(degree.__file__).resolve()!=Path(SNAPSHOT/(degree.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(key)!="1" for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong context or occupied degree output")
    started = time.monotonic()
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    report = publish(task,node,*load_modules(),started)
    print(json.dumps(dict(state=report["state"],task_id=task,new_predictions=report["new_predictions"])),flush=True)


if __name__=="__main__":
    main()
