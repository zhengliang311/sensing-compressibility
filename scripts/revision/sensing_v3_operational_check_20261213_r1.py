"""One saved operational V3 forecast/evaluation pair on a Scheduleurm CPU node."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

NAME = "sensing_v3_operational_check_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT/"code_snapshots"/NAME
OUTPUT = ROOT/"data"/NAME
FOLD = "sensing_v3_fold_worker_20261213_r1"
FOLD_SNAPSHOT = ROOT/"code_snapshots"/FOLD
VERIFIER = "verify_sensing_v3_operational_pair_20261213_r1"
ORIGINALS = {"EPA": ("t46048","node001"), "WebTRIS": ("t46050","node003")}
TRAINING = dict(epa_88101_L1="t46040",epa_88101_L2="t46041",eea_germany_L0="t46042",webtris_m25_L0="t46043")
ARTIFACT = {"predict":"forecast.json","evaluate":"scores.json"}

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
if here == Path(SNAPSHOT):
    sys.path.insert(1, str(FOLD_SNAPSHOT))
import verify_sensing_v3_operational_pair_20261213_r1 as verifier
import sensing_v3_fold_worker_20261213_r1 as fold

PYTHON, NODES, require = fold.PYTHON, fold.NODES, verifier.require


def modules(*, production):
    return {k: sys.modules[k] for k in source_bindings_expected()}


def source_bindings_expected():
    names = (FOLD, "sensing_v3_fold_handoff_20261213_r1", "sensing_v3_fold_predict_20261213_r1",
             "sensing_v3_fold_score_20261213_r1", "sensing_v3_response_read_20261213_r1")
    return {**{name:str(FOLD_SNAPSHOT/(name+".py")) for name in names}, VERIFIER:str(SNAPSHOT/(VERIFIER+".py"))}


def definition():
    return dict(schema=NAME, panel="operational", original_forecasts={k:list(v) for k,v in ORIGINALS.items()},
                installed_folds=str(FOLD_SNAPSHOT), sources=source_bindings_expected(), python=str(PYTHON),
                resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600), output=str(OUTPUT),
                refit=False, source_responses_read=False, panel_merge=False, future_read=False)


def _summary(family, phase, summary, packet, plan):
    prediction = ORIGINALS[family][0] if phase=="evaluate" else None
    spec = fold.specification(plan,"operational",family,phase,prediction)
    expected = dict(schema=FOLD, state=fold.STATE[phase], spec=spec, training=packet, runtime=fold.RUNTIME,
                    uid=1004, gid=1008, scientific_acceptance=False, future_read=False)
    require(all(type(summary[k]) is type(v) and summary[k]==v for k,v in expected.items())
            and {k:v["task_id"] for k,v in packet["cases"].items()}==TRAINING,
            "original training, forecast or score identity")
    return dict(task_id=summary["scheduler_task_id"],node=summary["node"],artifact_bytes=summary["artifact_bytes"],
                elapsed_seconds=summary["elapsed_seconds"],max_rss_kib=summary["max_rss_kib"])


def original_request(family, prediction_copy, prediction_summary, evaluation_copy, evaluation_summary, packet, plan):
    """Controller supplies the two first copies after checking the original receipts and forecast decisions."""
    require(family in ORIGINALS, "unreleased family")
    req = dict(family=family)
    for phase, copied, summary in (("predict",prediction_copy,prediction_summary),
                                   ("evaluate",evaluation_copy,evaluation_summary)):
        match = _summary(family,phase,summary,packet,plan)
        require(copied["state"]=="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE"
                and copied["original"]==f"logs/{FOLD}_originals/operational/{family}/{phase}/complete.json"
                and copied["node"]==match["node"] and copied["task_id"]==match["task_id"]
                and copied["scientific_acceptance"] is False, "original first copy identity differs")
        req[phase] = dict(match, summary_bytes=copied["original_bytes"], original_exit_code=copied["original_exit_code"],
                          original_exit_token_matches=copied["original_exit_token_matches"],
                          first_copy_bytes_compared=copied["first_copy_bytes_compared"])
    require(evaluation_copy["prediction_task"]==req["predict"]["task_id"], "forecast ID not bound to score")
    specification(req)
    return req


def specification(request):
    family = request["family"]
    require(family in ORIGINALS, "only EPA and WebTRIS released")
    p, e = request["predict"],request["evaluate"]
    require((p["task_id"],p["node"])==ORIGINALS[family]
            and e["task_id"] not in {v[0] for v in ORIGINALS.values()} | set(TRAINING.values()) | {"t46049"},
            "wrong original pair")
    for r in (p,e):
        require(r["node"] in NODES and re.fullmatch(r"t\d+",r["task_id"])
                and type(r["original_exit_code"]) is int and r["original_exit_code"]==0
                and r["original_exit_token_matches"] is True and r["first_copy_bytes_compared"] is True
                and 0<r["summary_bytes"]<=32768 and type(r["artifact_bytes"]) is int and r["artifact_bytes"]>0
                and 0<r["elapsed_seconds"]<=3600 and 0<r["max_rss_kib"]<=4096*1024,
                "missing exit, first copy, artifact or resources")
    path = OUTPUT/family
    return dict(case=family, output=str(path),complete=str(path/"complete.json"),resources=definition()["resources"],
                expected_complete=dict(schema=NAME,state="V3_STORED_PAIR_CHECKED_PENDING_ACCEPTANCE",
                    panel="operational",holdout_family=family,originals=request,
                    verified_cases=list(verifier.FAMILIES[family]),checked_metric_sets=64 if family=="EPA" else 32,
                    full_coordinates=44 if family=="EPA" else 32,common_coordinates=32 if family=="EPA" else 16,
                    verified_against_stored_curves=True,refit=False,source_responses_read=False,panel_merge=False,
                    scientific_acceptance=False,future_read=False))


def required_inputs(request):
    family = specification(request)["case"]
    paths = {"runtime":dict(path=str(PYTHON),kind="runtime")}
    for name in (fold.PLAN,fold.TRAIN,"operational.training.json","SOURCE_READY.json"):
        paths[name] = dict(path=str(FOLD_SNAPSHOT/name),kind="json",max_bytes=65536)
    for phase,filename in ARTIFACT.items():
        folder = fold.DATA/FOLD/"operational"/family/phase
        for member,size in (("complete.json","summary_bytes"),(filename,"artifact_bytes")):
            n = request[phase][size]
            paths[phase+"."+member] = dict(path=str(folder/member),kind="json",max_bytes=n,existing_observed_size=n)
    return paths


def compact(scores, features):
    """One row per case, view, grid, shape and model; paired difference is E(model) minus E(S)."""
    columns = ["case","view","grid","shape","model","E","error_original_units","max_underestimate",
               "max_underestimate_original_units","worst_budgets","max_absolute_error","max_absolute_error_original_units",
               "max_absolute_budgets","opposite_slope_intervals","paired_minus_S"]
    rows, cases, family_pairs = [], {}, {}
    for view in verifier.VIEWS:
        scored = scores["views"][view]
        family_pairs[view] = scored["paired"]
        for k, case in scored["cases"].items():
            x = features[k]
            if k not in cases:
                cases[k] = dict(unit=x["unit"],s_tr=x["s_tr"],common=case["common"]["budgets"],
                                full=case["full"]["budgets"],common_to_full_sign_flips={})
            cases[k]["common_to_full_sign_flips"][view] = case["common_to_full_sign_flips"]
            for grid,models in verifier.MODELS.items():
                for shape in verifier.SHAPES:
                    data = case[grid][shape]
                    for model in models:
                        metrics = data["metrics"][model]
                        rows.append([k,view,grid,shape,model,*[metrics[n] for n in columns[5:-1]],
                                     None if model=="S" else data["paired"][model]])
    return dict(columns=columns,rows=rows,cases=cases,family_reference_minus_S=family_pairs)


def check_saved(request):
    inputs = required_inputs(request)
    def read(key):
        row = inputs[key]
        path = Path(row["path"])
        size = path.stat().st_size
        require(0<size<=row["max_bytes"] and row.get("existing_observed_size",size)==size, "stored size differs")
        return json.loads(path.read_bytes())

    ready = read("SOURCE_READY.json")
    require(ready["state"]=="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY" and ready["first_copy_bytes_compared"] is True,
            "original installation missing")
    plan, packet = read(fold.PLAN), read("operational.training.json")
    family = request["family"]
    features = fold.accepted_features(packet, read(fold.TRAIN), "operational",family)
    for phase in ARTIFACT:
        actual = _summary(family,phase,read(phase+".complete.json"),packet,plan)
        require(all(request[phase][k]==v for k,v in actual.items()), "stored summary differs from first copy")
    forecast, scores = read("predict.forecast.json"), read("evaluate.scores.json")
    checked = verifier.verify_pair(forecast,scores,plan,features)
    table = compact(scores,features)
    require(len(table["rows"])==checked["checked_metric_sets"],"metric coverage differs")
    return dict(checked,table=table)


def main():
    import resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=tuple(ORIGINALS), required=True)
    parser.add_argument("--request",type=json.loads,required=True)
    parser.add_argument("--write",action="store_true",required=True)
    args = parser.parse_args()
    started = time.monotonic()
    spec = specification(args.request)
    node = socket.gethostname().split(".",1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID","")
    require(args.family==spec["case"] and re.fullmatch(r"t\d+",task) and os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            and task not in {args.request[p]["task_id"] for p in ARTIFACT}
            and node in NODES and (os.getuid(),os.getgid())==(1004,1008)
            and Path(sys.executable).resolve()==Path(PYTHON).resolve()
            and Path.cwd().resolve()==Path(ROOT) and here==Path(SNAPSHOT)
            and all(os.environ.get(k)=="1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))
            and dict(python=sys.version.split()[0],numpy=fold.np.__version__)==fold.RUNTIME
            and {k:str(Path(m.__file__).resolve()) for k,m in modules(production=True).items()}==source_bindings_expected()
            and json.loads(Path(SNAPSHOT/(NAME+".json")).read_bytes())==definition(), "verification context differs")
    memory = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    require(memory>=4096*1024 and os.sched_getaffinity(0),"verification resources unavailable")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,resource.getrlimit(resource.RLIMIT_AS)[1]))
    checked = check_saved(args.request)
    report = dict(spec["expected_complete"], **checked, scheduler_task_id=task,node=node,uid=1004,gid=1008,
                  runtime=fold.RUNTIME,elapsed_seconds=time.monotonic()-started,max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    require(all(report[k]==v for k,v in spec["expected_complete"].items()),"checked coverage differs")
    body = (json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    require(len(body)<=32768,"verified table exceeds 32 KiB")
    Path(spec["output"]).mkdir(parents=True,exist_ok=False)
    with Path(spec["complete"]).open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(state=report["state"],family=args.family,complete=spec["complete"])))


if __name__=="__main__":
    main()
