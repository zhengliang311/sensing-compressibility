"""Scheduleurm: a frozen adjacent TAMU budget pair, subject to pilot acceptance."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import socket
import sys
import time
from types import SimpleNamespace

import numpy as np


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PREVIOUS = ROOT/"code_snapshots"/"stage2_tamu_load_position_pilot_worker_20261213_r1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(PREVIOUS))
import stage2_tamu_load_position_remaining_20261213_r1 as panel
import stage2_tamu_load_position_pilot_worker_20261213_r1 as pilot


NAME = "stage2_tamu_load_position_remaining_worker_20261213_r1"
STATE = "TAMU_DETERMINISTIC_POSITION_BUDGET_PAIR_PUBLISHED_PENDING_ACCEPTANCE"
CASE, GROUPS = pilot.CASE, panel.GROUPS
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
PYTHON, NODES, RUNTIME, RESOURCES = pilot.PYTHON, pilot.NODES, pilot.RUNTIME, pilot.RESOURCES
SOURCES = {"pilot_source":(pilot,16271), "owners_source":(pilot.owners,7621), "sources_source":(pilot.sources,7371)}


def source_inputs(service, placement, group):
    files = pilot.sources.source_inputs(service, placement)
    # No original k0023 prediction, score, per-site output or daily panel.
    del files["primary_prediction"], files["primary_score"]
    files["pilot_complete"] = dict(path=str(pilot.OUTPUT/CASE/"complete.json"), max_bytes=32768)
    for role,(module,size) in SOURCES.items():
        files[role] = dict(path=str(PREVIOUS/(module.__name__+".py")), max_bytes=size, existing_observed_size=size)
    for k in GROUPS[group]:
        primary = service.OUTPUT/CASE/f"k{k:04d}"
        files[f"primary_score_{k}"] = dict(path=str(primary/"score.json"), max_bytes=1024**2)
        files[f"primary_prediction_{k}"] = dict(path=str(primary/"prediction_original.npy"), max_bytes=2208*1125*8+512)
    return files


def load_modules():
    for module,size in SOURCES.values():
        path = Path(PREVIOUS)/(module.__name__+".py")
        if Path(module.__file__).resolve()!=path or path.stat().st_size!=size:
            raise ValueError("wrong original TAMU validation module")
    if pilot.SNAPSHOT!=PREVIOUS or pilot.K!=23 or not callable(pilot.published_daily):
        raise ValueError("wrong TAMU pilot interface")
    return pilot.sources.load_modules()


def expected(group, task, node):
    if group not in GROUPS or task in ("t8507","t46115"):
        raise ValueError("new TAMU pair task and original group required")
    report = pilot.expected(task,node)
    del report["budget"]
    return dict(report, schema=NAME, state=STATE, group=group, output=str(OUTPUT/CASE/group),
                pilot_task="t46115", pilot_node="node005", pilot_artifacts_read="complete.json",
                budgets=list(GROUPS[group]), original_budgets=pilot.owners.BUDGETS,
                original_above_capacity_requests=5, daily_owner_path="kNNNN/order_name/daily.npz")


def check_counts(report):
    panel.check_results(pilot, report)


def identities(files, modules):
    """As for the pilot, but retain original t30946 results for this pair, not k0023."""
    read = pilot.sources.read_json
    topo = modules.placement.coverage.topology
    partition = read(files,"sentinel_complete")
    topo.bind_metadata(read(files,"transfer_complete"), read(files,"graph_complete"), partition)
    axes = {key:pilot.sources.read_array(files,pilot.sources.SHARED.get(key,key)) for key in ("node_ids",*topo.AXES)}
    return SimpleNamespace(complete=read(files,"placement_complete"), record=read(files,"placement_orders"),
                           partition=partition, axes=axes, primary=read(files,"primary_complete"))


def predict_new(service, ledger, panels, directory):
    """Persist both budgets' new predictions before opening any scoring truth."""
    saved = {}
    for r in ledger:
        if r["status"]!="new_owner_required":
            continue
        k, name = r["budget"], r["order_name"]
        prediction, ids, diag = service.predict_coordinate(panels[name],k)
        pilot._diagnostics(diag)
        if (ids.tolist()!=r["selected_physical_ids"] or prediction.shape!=pilot.SHAPE
                or prediction.dtype!=np.float64 or not np.isfinite(prediction).all()):
            raise ValueError("new TAMU prediction axes or coverage differ")
        own = directory/f"k{k:04d}"/name
        own.mkdir()
        with (own/"prediction_original.npy").open("xb") as stream:
            np.save(stream,prediction,allow_pickle=False)
        saved[r["coordinate_key"]] = diag
    return saved


def collect_daily(modules, files, originals, ledger, panels, directory, diagnostics):
    service = modules.service
    loaded = panels[pilot.owners.PRIMARY]
    truth = service._array(loaded.sources,"truth",loaded.truth_artifacts)
    daily = {}
    for r in ledger:
        key, k, name = r["coordinate_key"], r["budget"], r["order_name"]
        if key != r["owner_key"]:
            continue
        context = panels[name]
        own = directory/f"k{k:04d}"/name
        if name==pilot.owners.PRIMARY:
            own.mkdir()
            prediction = pilot.sources.read_array(files,f"primary_prediction_{k}")
            if prediction.shape!=pilot.SHAPE or prediction.dtype!=np.float64:
                raise ValueError("t30946 original prediction layout differs")
            score = pilot.sources.read_json(files,f"primary_score_{k}")
            original = originals[k]
            if service.summary_views(score["views"]) != original["views"]:
                raise ValueError("t30946 original point and score differ")
            diagnostics[key] = original["numerical_diagnostics"]
        else:
            prediction = np.load(own/"prediction_original.npy", mmap_mode="r", allow_pickle=False)
            score = service.score_coordinate(context,k,prediction,truth)
            service._write_json(own/"score.json",score)
        arrays = panel.daily_arrays(pilot,modules.daily,context,k,prediction,truth,score)
        daily[key] = pilot.published_daily(own/"daily.npz",arrays)
    return daily


def publish(group, task, node, modules, started):
    import resource
    report = expected(group,task,node)
    service = modules.service
    files = source_inputs(service,modules.placement,group)
    service._compute_node()
    receipt = pilot.sources.read_json(files,"pilot_complete")
    meta = identities(files,modules)
    loaded = service.load_case(CASE)
    ledger, panels = panel.bind(pilot,modules,meta,loaded,receipt,group)
    originals = {r["budget"]:r for r in meta.primary["results"] if r["budget"] in GROUPS[group]}
    directory = Path(report["output"])
    directory.mkdir(parents=True,exist_ok=False)
    for k in GROUPS[group]:
        (directory/f"k{k:04d}").mkdir()
    service._write_json(directory/"prefixes.json",ledger)
    diag = predict_new(service,ledger,panels,directory)
    count = len(diag)
    daily = collect_daily(modules,files,originals,ledger,panels,directory,diag)
    report.update(results=panel.compact_rows(pilot,ledger,daily,diag), new_predictions=count,
                  aliases={r["coordinate_key"]:r["owner_key"] for r in ledger if r["status"]=="exact_set_alias"})
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    service._write_json(directory/"complete.json",report,small=True)
    return report


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--shard",choices=tuple(GROUPS),required=True)
    parser.add_argument("--write",action="store_true",required=True)
    group = parser.parse_args().shard
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    target = Path(expected(group,task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(panel.__file__).resolve()!=Path(SNAPSHOT/(panel.__name__+".py"))
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or target.exists()):
        raise RuntimeError("wrong context or occupied TAMU budget pair")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    started = time.monotonic()
    report = publish(group,task,node,load_modules(),started)
    print(json.dumps(dict(state=STATE,task_id=task,new_predictions=report["new_predictions"])), flush=True)


if __name__=="__main__":
    main()
