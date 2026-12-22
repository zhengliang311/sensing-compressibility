"""Single-node summary of five accepted sensitivity checker tables. No label or forecast access."""
import argparse
import base64
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
from statistics import fmean
import sys
import time
import zlib


NAME = "sensing_v3_sensitivity_summary_20261213_r1"
JOIN = "sensing_v3_operational_join_20261213_r1"
CHECKER = "sensing_v3_sensitivity_check_20261213_r1"
PANEL, CASE = "with_synthetic","five_families"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
FOLD = ROOT/"code_snapshots/sensing_v3_fold_worker_20261213_r1"
PLAN = "sensing_v3_response_sources_20261213_r1.json"
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
RUNTIME = dict(python="3.10.14",numpy="2.1.3")
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
here = Path(__file__).resolve().parent
sys.path.insert(0,str(here))
if here==Path(SNAPSHOT):
    sys.path.insert(1,str(FOLD))
import sensing_v3_operational_join_20261213_r1 as panel


def source_bindings_expected():
    names = ("sensing_v3_fold_handoff_20261213_r1","sensing_v3_fold_predict_20261213_r1",
             "sensing_v3_fold_score_20261213_r1","sensing_v3_response_read_20261213_r1")
    return {JOIN:str(SNAPSHOT/(JOIN+".py")),**{name:str(FOLD/(name+".py")) for name in names}}


def modules(*, production):
    return {k:sys.modules[k] for k in source_bindings_expected()}


def definition():
    return dict(schema=NAME,panel=PANEL,case=CASE,sources=source_bindings_expected(),python=str(PYTHON),
                resources=RESOURCES,output=str(OUTPUT),checker=CHECKER,refit=False,model_selection=False,
                response_or_prediction_read=False,future_read=False)


def encode(obj):
    return (json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()


def original_request(records):
    """Controller binds the five receipts, first copies and decisions to their local originals.

    Compress only the original decision fields used by join. Do not transmit
    checker tables, or synthesize a second decision from the first.
    """
    if set(records)!=set(panel.SENSITIVITY):
        raise ValueError("five sensitivity decisions required")
    shared = ("panel","family","verified_cases","future_read")
    needed = {}
    for f, r in records.items():
        needed[f] = dict(first_copy=r["first_copy"],
            main={k:r["main"][k] for k in (*shared,"decision","checker","original_inputs")},
            independent={k:r["independent"][k] for k in (*shared,"independent","task_id","node","original",
                "original_bytes","original_exit_code","prediction_task","evaluation_task")})
    request = dict(family=CASE,decisions=base64.b64encode(zlib.compress(encode(needed))).decode("ascii"))
    specification(request)
    return request


def _records(request):
    return json.loads(zlib.decompress(base64.b64decode(request["decisions"],validate=True)))


def specification(request):
    records = _records(request)
    if request["family"]!=CASE or set(records)!=set(panel.SENSITIVITY):
        raise ValueError("incomplete sensitivity input")
    sources,identities = {},{}
    for f, cases in panel.SENSITIVITY.items():
        r = records[f]
        cp,main,other = r["first_copy"],r["main"],r["independent"]
        src = main["original_inputs"]
        if (main["decision"]!="PASS_ACCEPTED_SINGLE_SENSITIVITY_HOLDOUT_ONLY" or other["independent"]!="PASS"
                or main["checker"]!=cp or src["family"]!=f
                or any(a["panel"]!=PANEL or a["family"]!=f or a["verified_cases"]!=list(cases)
                       or a["future_read"] is not False for a in (main,other))
                or cp["original"]!=f"logs/{CHECKER}_originals/{f}/complete.json"
                or cp["state"]!="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE"
                or cp["node"] not in NODES or not 0<cp["original_bytes"]<=32768 or cp["original_exit_code"]!=0
                or cp["original_exit_token_matches"] is not True or cp["first_copy_bytes_compared"] is not True
                or any(cp[k]!=other[k] for k in ("task_id","node","original","original_bytes","original_exit_code"))
                or (other["prediction_task"],other["evaluation_task"])!=(src["predict"]["task_id"],src["evaluate"]["task_id"])):
            raise ValueError("missing or inconsistent checker and decisions for "+f)
        identities[f] = dict(checker=cp["task_id"],predict=other["prediction_task"],evaluate=other["evaluation_task"])
        sources[f] = dict(path=str(ROOT/"data"/CHECKER/f/"complete.json"),bytes=cp["original_bytes"],node=cp["node"])
    tasks = {t for ids in identities.values() for t in ids.values()}
    if len(tasks)!=15 or not all(re.fullmatch(r"t\d+",t) for t in tasks):
        raise ValueError("fifteen distinct original tasks required")
    directory = OUTPUT/CASE
    return dict(case=CASE,panel=PANEL,output=str(directory),complete=str(directory/"complete.json"),
        resources=RESOURCES,expected_complete=dict(schema=NAME,state="V3_SENSITIVITY_SUMMARY_PENDING_ACCEPTANCE",
            case=CASE,panel=PANEL,identities=identities,checker_tables=sources,common_subset_of_full=True,
            full_coordinates=154,common_coordinates=96,checked_metric_sets=192,primary_screen=None,
            refit=False,model_selection=False,response_or_prediction_read=False,future_read=False,
            scientific_acceptance=False))


def required_inputs(request):
    paths = {"runtime":dict(path=str(PYTHON),kind="runtime"),
             "plan":dict(path=str(FOLD/PLAN),kind="json",max_bytes=65536)}
    for f,src in specification(request)["expected_complete"]["checker_tables"].items():
        paths[f] = dict(path=src["path"],kind="json",max_bytes=src["bytes"],existing_observed_size=src["bytes"])
    return paths


def summarize(plan, records):
    """Take mean of paired errors, not differences of separately rounded model means."""
    joined = panel.join(plan,records.values(),panel=PANEL)
    if joined.pop("primary_screen") is not None:
        raise ValueError("sensitivity panel must not screen models")
    groups = {"operational":list(panel.REAL),"synthetic":list(panel.route.score.SYNTHETIC)}
    tables = {s:dict(families=names,errors=[],paired=[]) for s,names in groups.items()}
    for row in joined.pop("summaries"):
        out = tables[row["holdout_type"]]
        families = out["families"]
        view,grid,shape,m = keys = [row[k] for k in ("view","grid","shape","model")]
        out["errors"].append([*keys,row["mean_E"],[row["by_family"][f] for f in families]])
        if m=="S":
            continue
        # The join has checked each signed difference and the two-case EPA average.
        values = [records[f]["report"]["table"]["family_reference_minus_S"][view][grid][shape][m]
                  for f in families]
        omitted = [fmean(values[:i]+values[i+1:]) for i in range(len(values))]
        out["paired"].append([*keys,fmean(values),values,omitted])
    if any(len(t["errors"])!=32 or len(t["paired"])!=24 for t in tables.values()):
        raise ValueError("incomplete stratified comparisons")
    axes = ["view","grid","shape","model"]
    return dict(joined,primary_screen=None,strata=tables,
                error_columns=axes+["mean_E","E_by_family"],
                paired_columns=axes+["mean_reference_minus_S","reference_minus_S_by_family","mean_omitting_each_family"],
                vector_order="families within stratum; omit one evaluated family without refitting",
                detail_index="checker_tables[family]: table.rows by case, view, grid, shape and model")


def check_saved(request):
    paths = required_inputs(request)
    def read(role):
        src = paths[role]
        path = Path(src["path"])
        size = path.stat().st_size
        if not 0<size<=src["max_bytes"] or size!=src.get("existing_observed_size",size):
            raise ValueError("stored summary or plan size differs")
        return json.loads(path.read_bytes())
    records = _records(request)
    for f,r in records.items():
        r["report"] = read(f)
        if r["report"]["holdout_family"]!=f:
            raise ValueError("unexpected checker path")
    return summarize(read("plan"),records)


def main():
    import resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family",choices=(CASE,),required=True)
    parser.add_argument("--request",type=json.loads,required=True)
    parser.add_argument("--write",action="store_true",required=True)
    request = parser.parse_args().request
    spec = specification(request)
    fixed = spec["expected_complete"]
    task = os.environ.get("SCHEDULEURM_TASK_ID","")
    node = socket.gethostname().split(".",1)[0]
    directory = Path(spec["output"])
    if (not re.fullmatch(r"t\d+",task) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or any(task in row.values() for row in fixed["identities"].values())
            or node not in NODES or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or here!=Path(SNAPSHOT) or directory.exists()
            or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))
            or dict(python=sys.version.split()[0],numpy=panel.route.predict.np.__version__)!=RUNTIME
            or {k:str(Path(m.__file__).resolve()) for k,m in modules(production=True).items()}!=source_bindings_expected()
            or json.loads(Path(SNAPSHOT/(NAME+".json")).read_bytes())!=definition()):
        raise RuntimeError("wrong summary context or occupied output")
    started = time.monotonic()
    free = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if free<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("resources unavailable")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,resource.getrlimit(resource.RLIMIT_AS)[1]))
    verified = check_saved(request)
    report = dict(fixed,**verified,scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=RUNTIME,
                  elapsed_seconds=time.monotonic()-started,max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if any(report[k]!=v for k,v in fixed.items()):
        raise RuntimeError("different checker identity or coverage")
    body = encode(report)
    if len(body)>32768:
        raise RuntimeError("summary exceeds 32 KiB")
    directory.mkdir(parents=True,exist_ok=False)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(state=report["state"],task_id=task,complete=spec["complete"])))


if __name__=="__main__":
    main()
