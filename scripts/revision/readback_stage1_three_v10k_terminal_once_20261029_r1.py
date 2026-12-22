"""First terminal small originals for the three fixed V10k tasks; no acceptance."""
import argparse
import base64
import json
import math
import os
from pathlib import Path, PurePosixPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as binding

dispatch = binding.dispatch
LOCAL = dispatch.LOCAL
BASE = LOCAL / "logs/stage1_three_v10k_terminal_readback_20261029_r1"
DESTINATION = LOCAL / "logs/stage1_three_v10k_terminal_originals_20261029_r1"
TARGETS = binding.TARGETS
SUCCESS_NAMES = ("run_exit.json", "run_published.json", "claim_complete.json", "canonical.json",
                 "canonical.time.txt", "solver.stdout.log", "solver.stderr.log")
FAILURE_NAMES = ("run_exit.json", "solver.stdout.log", "solver.stderr.log")

SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,exit_path,token,root,run_id,prefix=sys.argv[1:8];cached_code=int(sys.argv[8]);expected=json.loads(sys.argv[9])
root=pathlib.Path(root);run=root/'.scheduleurm_runs/stage1_v10k'/run_id
canonical=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'/prefix
report=dict(state='V10K_TERMINAL_CAPTURE_INCOMPLETE',capture_complete=False,task_id=task,node=node,
    run_id=run_id,prefix=prefix,interval=expected['interval'],uid=os.getuid(),gid=os.getgid(),
    originals=[],original_bytes=0,arrays_read=False,source_audit=False,initial_chain_read=False,
    new_hashes=False,scientific_execution=False,scientific_acceptance=False)
def small(path,limit,empty=False):
    with pathlib.Path(path).open('rb') as stream:body=stream.read(limit+1)
    if len(body)>limit or(not body and not empty):raise RuntimeError('terminal small original absent/oversized: '+pathlib.Path(path).name)
    return body
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('exact terminal node/account differs')
    raw=small(exit_path,4096);fields=raw.decode().strip().split(chr(9))
    if len(fields)!=3 or fields[2]!=token or int(fields[0])!=cached_code or not math.isfinite(float(fields[1])) or float(fields[1])<=0:
        raise RuntimeError('original terminal scheduler exit/token/time differs')
    report.update(original_scheduler_exit=raw.decode(),original_exit_code=cached_code,original_exit_token_matches=True)
    files=[(run/'exit.json','run_exit.json')]
    if cached_code==0:
        files.extend([(run/'published.json','run_published.json'),
            (root/'.scheduleurm_claims/stage1_v10k'/prefix/'complete.json','claim_complete.json'),
            (canonical.with_suffix('.json'),'canonical.json'),(pathlib.Path(str(canonical)+'.time.txt'),'canonical.time.txt')])
    files.extend([(run/'solver.stdout.log','solver.stdout.log'),(run/'solver.stderr.log','solver.stderr.log')])
    for path,name in files:
        body=small(path,65536,empty=name in ('solver.stdout.log','solver.stderr.log'))
        report['originals'].append(dict(name=name,remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii')))
        report['original_bytes']+=len(body)
        if report['original_bytes']>360448:raise RuntimeError('terminal aggregate exceeds352KiB')
        if name in ('run_exit.json','run_published.json','claim_complete.json'):
            value=json.loads(body)
            if any(value.get(key)!=wanted for key,wanted in expected.items()):raise RuntimeError('terminal original worker identity differs: '+name)
            if name=='run_exit.json' and value.get('exit_code')!=cached_code:raise RuntimeError('worker/scheduler terminal exit codes differ')
    report.update(state='V10K_TERMINAL_SMALL_ORIGINALS_CAPTURED_PENDING_DISPOSITION',capture_complete=True)
except Exception as exc:report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>524288:raise RuntimeError('terminal response exceeds512KiB')
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def paths(item, code):
    root = PurePosixPath(dispatch.ROOT); run = root / ".scheduleurm_runs/stage1_v10k" / item["run"]
    prefix = dispatch.TARGETS[item["key"]]["prefix"]
    canonical = root / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2" / prefix
    result = [("run_exit.json", run / "exit.json")]
    if code == 0:
        result.extend([("run_published.json", run / "published.json"),
            ("claim_complete.json", root / ".scheduleurm_claims/stage1_v10k" / prefix / "complete.json"),
            ("canonical.json", canonical.with_suffix(".json")), ("canonical.time.txt", PurePosixPath(str(canonical) + ".time.txt"))])
    result.extend([("solver.stdout.log", run / "solver.stdout.log"), ("solver.stderr.log", run / "solver.stderr.log")])
    return {name: str(path) for name, path in result}


def decode_originals(item, task, wanted, observed):
    exact = dict(state="V10K_TERMINAL_SMALL_ORIGINALS_CAPTURED_PENDING_DISPOSITION", capture_complete=True,
        task_id=item["task"], node=item["node"], run_id=item["run"], prefix=wanted["prefix"], interval=wanted["interval"],
        uid=1004, gid=1008, original_exit_code=task["exit_code"], original_exit_token_matches=True,
        arrays_read=False, source_audit=False, initial_chain_read=False, new_hashes=False,
        scientific_execution=False, scientific_acceptance=False)
    if any(type(observed.get(key)) is not type(value) or observed[key] != value for key, value in exact.items()):
        raise RuntimeError("retained terminal original target/completeness differs")
    fields = observed.get("original_scheduler_exit", "").strip().split("\t")
    if (len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != task["exit_code"]
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0):
        raise RuntimeError("retained original terminal exit/token/time differs")
    expected_paths = paths(item, task["exit_code"]); originals = observed.get("originals", [])
    if [row.get("name") for row in originals] != list(expected_paths):
        raise RuntimeError("exact terminal original file list required")
    bodies = {}
    for row in originals:
        name = row["name"]; body = base64.b64decode(row["data_base64"], validate=True)
        if (len(body) != row.get("bytes") or len(body) > 65536 or (not body and name not in ("solver.stdout.log", "solver.stderr.log"))
                or row.get("remote_path") != expected_paths[name]):
            raise RuntimeError("terminal original path/byte count differs")
        if name in ("run_exit.json", "run_published.json", "claim_complete.json"):
            value = json.loads(body)
            if any(value.get(key) != expected for key, expected in wanted.items()):
                raise RuntimeError("retained original worker identity differs")
            if name == "run_exit.json" and value.get("exit_code") != task["exit_code"]:
                raise RuntimeError("retained worker/scheduler exits disagree")
        bodies[name] = body
    if sum(map(len, bodies.values())) != observed.get("original_bytes") or sum(map(len, bodies.values())) > 360448:
        raise RuntimeError("terminal original aggregate differs")
    return bodies


def collect(item, task, wanted, session):
    command = dispatch.access.transport.python_command(SOURCE, item["node"], item["task"], task["exit_status_path"],
        task["exit_status_token"], dispatch.ROOT, item["run"], wanted["prefix"], str(task["exit_code"]), json.dumps(wanted),
        environment={"PYTHONDONTWRITEBYTECODE": "1"})
    reply = session.node(item["node"], command, timeout=45)
    save(item["task"] + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError("selected terminal request incomplete; no later request/reconnect/replay")
    observed = json.loads(reply.stdout); bodies = decode_originals(item, task, wanted, observed)
    destination = DESTINATION / item["task"]; destination.mkdir(); copied = []
    for name, body in bodies.items():
        path = destination / name
        with path.open("xb") as stream: stream.write(body)
        if path.read_bytes() != body: raise RuntimeError("first terminal original byte comparison differs; no replay")
        copied.append(dict(name=name, remote_path=paths(item, task["exit_code"])[name], bytes=len(body), first_copy_bytes_compared=True))
    report = dict(state="TERMINAL_SMALL_ORIGINALS_FIRST_COPIED_PENDING_FOCUSED_DISPOSITION", target_key=item["key"],
        task_id=item["task"], node=item["node"], run_id=item["run"], prefix=wanted["prefix"], interval=wanted["interval"],
        original_exit_code=task["exit_code"], original_exit_token_matches=True, original_scheduler_exit=observed["original_scheduler_exit"],
        files=copied, original_bytes=sum(map(len, bodies.values())), destination=str(destination.relative_to(LOCAL)).replace("\\", "/"),
        arrays_read=False, initial_chain_read=False, new_hashes=False, scientific_acceptance=False)
    save(item["task"] + "_disposition", report); return report


def execute():
    if (Path.cwd().resolve() != LOCAL.resolve() or DESTINATION.exists()
            or any(Path(str(BASE) + "." + label + ".json").exists() for label in ("intent", "disposition"))):
        raise RuntimeError("canonical cwd and unused fixed-three terminal identity/destination required")
    tasks = dispatch.records.exact_queue_records([item["task"] for item in TARGETS]); fixed = []
    for item in TARGETS:
        c = dispatch.context(item["key"]); task = tasks[item["task"]]
        if binding.candidate(item, dispatch.load(c, "receipt"), task) != "STARTED_CANDIDATE" or task.get("status") not in ("done", "failed"):
            return dict(state="FIXED_THREE_NOT_ALL_CACHED_TERMINAL_NO_SESSION", task_id=item["task"], remote_requests=0)
        if type(task.get("exit_code")) is not int or (task["status"] == "done") != (task["exit_code"] == 0):
            raise RuntimeError("cached terminal state/exit code differs")
        fixed.append((item, task, binding.expected_metadata(item, dispatch.load(c, "manifest"))))
    save("intent", dict(state="CONSUMED_BEFORE_FIXED_THREE_TERMINAL_SESSION", tasks=[item["task"] for item in TARGETS],
        files_by_exit={"zero": list(SUCCESS_NAMES), "nonzero": list(FAILURE_NAMES)},
        per_file_max_bytes=65536, aggregate_max_bytes=360448, response_max_bytes=524288,
        initial_chain_read=False, arrays_read=False, new_hashes=False, scientific_execution=False))
    DESTINATION.mkdir(); reports = []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        for item, task, wanted in fixed: reports.append(collect(item, task, wanted, session))
    return dict(state="FIXED_THREE_TERMINAL_SMALL_ORIGINALS_FIRST_COLLECTED_NOT_SCIENTIFIC_ACCEPTANCE",
        tasks=[row["task_id"] for row in reports], captures=reports, remote_requests=3, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_THREE_TERMINAL_SCOPE_PREPARED_ONLY", tasks=[row["task"] for row in TARGETS], remote_requests=0))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_THREE_TERMINAL_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "FIXED_THREE_NOT_ALL_CACHED_TERMINAL_NO_SESSION": save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
