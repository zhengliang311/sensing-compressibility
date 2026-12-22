"""One saved with_synthetic pair. No source responses, fitting, forecast or panel merge."""
import argparse
import json
from math import isclose
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time


NAME = "sensing_v3_sensitivity_check_20261213_r1"
VERIFIER = "verify_sensing_v3_sensitivity_pair_20261213_r1"
PREVIOUS = "sensing_v3_operational_check_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
here = Path(__file__).resolve().parent
sys.path.insert(0,str(here))
if here == Path(SNAPSHOT):
    sys.path.insert(1,str(ROOT/"code_snapshots"/PREVIOUS))
# The immutable original checker imports the fold and original verifier snapshots.
import sensing_v3_operational_check_20261213_r1 as prior
import verify_sensing_v3_sensitivity_pair_20261213_r1 as verifier

fold, compact, require = prior.fold, prior.compact, verifier.require
PANEL, PYTHON, NODES, ARTIFACT = verifier.PANEL, fold.PYTHON, fold.NODES, prior.ARTIFACT
ORIGINALS = dict(EPA=("t46118","node005"),TAMU=("t46119","node003"),SimBench=("t46120","node001"),
                 WebTRIS=("t46121","node005"),EEA=("t46122","node003"))
TRAINING = dict(prior.TRAINING,tamu_load_N1125="t46045",simbench_power_L0="t46046")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
DECISION = "PASS_FORECAST_ONLY"
SUBMITTED = "SCHEDULEURM_SUBMITTED_NOT_ACCEPTED"


def source_bindings_expected():
    return {**prior.source_bindings_expected(),PREVIOUS:str(prior.SNAPSHOT/(PREVIOUS+".py")),
            VERIFIER:str(SNAPSHOT/(VERIFIER+".py"))}


def modules(*, production):
    return {k:sys.modules[k] for k in source_bindings_expected()}


def definition():
    return dict(schema=NAME,panel=PANEL,original_forecasts={k:list(v) for k,v in ORIGINALS.items()},
                training_tasks=TRAINING,sources=source_bindings_expected(),python=str(PYTHON),
                resources=RESOURCES,output=str(OUTPUT),refit=False,source_responses_read=False,
                panel_merge=False,future_read=False)


def _summary(family, phase, summary, packet, plan):
    pred = ORIGINALS[family][0] if phase=="evaluate" else None
    spec = fold.specification(plan,PANEL,family,phase,pred)
    expected = dict(schema=fold.NAME,state=fold.STATE[phase],spec=spec,training=packet,runtime=fold.RUNTIME,
                    uid=1004,gid=1008,scientific_acceptance=False,future_read=False)
    require(packet["panel"]==PANEL and {k:r["task_id"] for k,r in packet["cases"].items()}==TRAINING
            and all(type(summary[k]) is type(v) and summary[k]==v for k,v in expected.items()),
            "wrong phase, source tasks or training panel")
    return dict(task_id=summary["scheduler_task_id"],node=summary["node"],artifact_bytes=summary["artifact_bytes"],
                elapsed_seconds=summary["elapsed_seconds"],max_rss_kib=summary["max_rss_kib"])


def original_request(family, prediction_copy, prediction_summary, evaluation_copy, evaluation_summary,
                     packet, plan, *, main, independent, evaluation_receipt):
    """Controller binds original receipts and first-copy dispositions before this handoff."""
    request = dict(family=family)
    for phase, copied, summary in (("predict",prediction_copy,prediction_summary),
                                   ("evaluate",evaluation_copy,evaluation_summary)):
        data = _summary(family,phase,summary,packet,plan)
        require(copied["state"]=="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE"
                and copied["original"]==f"logs/{fold.NAME}_originals/{PANEL}/{family}/{phase}/complete.json"
                and (copied["task_id"],copied["node"])==(data["task_id"],data["node"])
                and copied["scientific_acceptance"] is False, "wrong first copy")
        request[phase] = dict(data,summary_bytes=copied["original_bytes"],original_exit_code=copied["original_exit_code"],
                              original_exit_token_matches=copied["original_exit_token_matches"],
                              first_copy_bytes_compared=copied["first_copy_bytes_compared"])
    p,e = request["predict"],request["evaluate"]
    identity = dict(family=family,panel=PANEL,original=prediction_copy["original"],original_exit_code=0,
                    **{k:p[k] for k in ("task_id","node","artifact_bytes","max_rss_kib")},future_read=False)
    expected_path = f"logs/sensing_v3_operational_folds_20261213_r1.{PANEL}.{family}.prediction_independent.json"
    require(main["independent_record"]==expected_path and all(
        all(record[k]==v for k,v in identity.items()) and isclose(record["elapsed_seconds"],p["elapsed_seconds"],rel_tol=1e-12)
        for record in (main,independent)), "forecast decisions for another original")
    receipt = evaluation_receipt
    require((receipt["task_id"],receipt["node"],receipt["family"],receipt["spec"],receipt["output"])==
            (e["task_id"],e["node"],family,evaluation_summary["spec"],evaluation_summary["spec"]["output"])
            and receipt["no_auto_requeue"] is True and receipt["result_sync"] is False
            and receipt["scientific_acceptance"] is False, "wrong evaluation receipt")
    request.update(main=main["main"],independent=independent["independent"],evaluation_state=receipt["state"],
                   prediction_task=evaluation_copy["prediction_task"])
    specification(request)
    return request


def specification(request):
    family = request["family"]
    p,e = request["predict"],request["evaluate"]
    require(family in ORIGINALS and (p["task_id"],p["node"])==ORIGINALS[family]
            and p["task_id"]==request["prediction_task"] and request["main"]==request["independent"]==DECISION
            and request["evaluation_state"]==SUBMITTED and e["task_id"] not in
            {v[0] for v in ORIGINALS.values()} | set(TRAINING.values()), "wrong forecast, decisions or evaluation")
    for r in (p,e):
        require(r["node"] in NODES and re.fullmatch(r"t\d+",r["task_id"])
                and type(r["original_exit_code"]) is int and r["original_exit_code"]==0
                and r["original_exit_token_matches"] is True and r["first_copy_bytes_compared"] is True
                and 0<r["summary_bytes"]<=32768 and type(r["artifact_bytes"]) is int and r["artifact_bytes"]>0
                and 0<r["elapsed_seconds"]<=3600 and 0<r["max_rss_kib"]<=4096*1024, "exit or resources differ")
    cases = list(verifier.FAMILIES[family])
    directory = OUTPUT/family
    return dict(case=family,panel=PANEL,output=str(directory),complete=str(directory/"complete.json"),resources=RESOURCES,
                expected_complete=dict(schema=NAME,state="V3_STORED_PAIR_CHECKED_PENDING_ACCEPTANCE",
                    panel=PANEL,holdout_family=family,holdout_type="synthetic" if family in verifier.POWER else "operational",
                    originals=request,verified_cases=cases,checked_metric_sets=32*len(cases),
                    full_coordinates=2*sum(len(verifier.AXES[k][3])+8 for k in cases),common_coordinates=16*len(cases),
                    verified_against_stored_curves=True,refit=False,source_responses_read=False,panel_merge=False,
                    scientific_acceptance=False,future_read=False))


def required_inputs(request):
    family = specification(request)["case"]
    paths = {"runtime":dict(path=str(PYTHON),kind="runtime")}
    for name in (fold.PLAN,fold.TRAIN,"SOURCE_READY.json"):
        paths[name] = dict(path=str(fold.SNAPSHOT/name),kind="json",max_bytes=65536)
    name = PANEL+".training.json"
    paths[name] = dict(path=str(fold.SNAPSHOT/name),kind="json",max_bytes=32768)
    for phase, artifact in ARTIFACT.items():
        folder = fold.DATA/fold.NAME/PANEL/family/phase
        for filename, field in (("complete.json","summary_bytes"),(artifact,"artifact_bytes")):
            n = request[phase][field]
            paths[phase+"."+filename] = dict(path=str(folder/filename),kind="json",max_bytes=n,existing_observed_size=n)
    return paths


def check_saved(request):
    files = required_inputs(request)
    def read(key):
        entry = files[key]
        path = Path(entry["path"])
        size = path.stat().st_size
        require(0<size<=entry["max_bytes"] and entry.get("existing_observed_size",size)==size,"stored size differs")
        return json.loads(path.read_bytes())
    ready = read("SOURCE_READY.json")
    require(ready["state"]=="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY" and ready["first_copy_bytes_compared"] is True,
            "original fold installation missing")
    family = request["family"]
    plan,packet = read(fold.PLAN),read(PANEL+".training.json")
    features = fold.accepted_features(packet,read(fold.TRAIN),PANEL,family)
    for phase in ARTIFACT:
        actual = _summary(family,phase,read(phase+".complete.json"),packet,plan)
        require(all(request[phase][k]==v for k,v in actual.items()), "stored summary differs")
    forecast,scores = read("predict.forecast.json"),read("evaluate.scores.json")
    checked = verifier.verify_pair(forecast,scores,plan,features)
    require(checked["holdout_family"]==family,"different held family")
    table = compact(scores,features)
    require(len(table["rows"])==checked["checked_metric_sets"],"compact row coverage differs")
    return dict(checked,table=table)


def main():
    import resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family",choices=tuple(ORIGINALS),required=True)
    parser.add_argument("--request",type=json.loads,required=True)
    parser.add_argument("--write",action="store_true",required=True)
    args = parser.parse_args()
    started = time.monotonic()
    spec = specification(args.request)
    node = socket.gethostname().split(".",1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID","")
    require(args.family==spec["case"] and re.fullmatch(r"t\d+",task) and os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            and task not in {args.request[p]["task_id"] for p in ARTIFACT} and node in NODES
            and (os.getuid(),os.getgid())==(1004,1008) and here==Path(SNAPSHOT)
            and Path(sys.executable).resolve()==Path(PYTHON).resolve() and Path.cwd().resolve()==Path(ROOT)
            and all(os.environ.get(k)=="1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))
            and dict(python=sys.version.split()[0],numpy=fold.np.__version__)==fold.RUNTIME
            and {k:str(Path(m.__file__).resolve()) for k,m in modules(production=True).items()}==source_bindings_expected()
            and json.loads(Path(SNAPSHOT/(NAME+".json")).read_bytes())==definition(), "verification context differs")
    directory = Path(spec["output"])
    memory = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    require(memory>=4096*1024 and os.sched_getaffinity(0) and not directory.exists(),"resources or output unavailable")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,resource.getrlimit(resource.RLIMIT_AS)[1]))
    checked = check_saved(args.request)
    report = dict(spec["expected_complete"],**checked,scheduler_task_id=task,node=node,uid=1004,gid=1008,
                  runtime=fold.RUNTIME,elapsed_seconds=time.monotonic()-started,max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    require(all(report[k]==v for k,v in spec["expected_complete"].items()),"checked coverage differs")
    body = (json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    require(len(body)<=32768,"verified table exceeds 32 KiB")
    directory.mkdir(parents=True,exist_ok=False)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(state=report["state"],family=args.family,complete=spec["complete"])))


if __name__=="__main__":
    main()
