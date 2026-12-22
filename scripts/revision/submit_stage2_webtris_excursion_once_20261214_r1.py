"""Dispatch one forward training window at a time; only weekly M25 totals return."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import stage2_webtris_excursion_visibility_20261214_r1 as admission
from scripts.revision import submit_stage2_epa_scenario_once_20261213_r1 as common

w, c = admission.worker, common.c
prior, read, access, records = c.original.prior, c.read, c.access, c.records
compact, WATCH = common.compact, common.WATCH
BASE = "logs/" + w.NAME
SOURCE = "source"
REVIEW = "logs/stage2_webtris_excursion_controller_20261214_r1"
VIEWS = tuple(w.assets.GRAPHS)


def path(key, label):
    return c.LOCAL / (BASE + "." + key + "." + label + ".json")


def save(key, label, record):
    with path(key, label).open("x", encoding="utf-8") as out:
        out.write(compact(record) + "\n")


def upstream():
    """Use the accepted boundaries and the two internal graphs, never the six-week graph."""
    prefix = "logs/stage1b_webtris_"
    b = read(prefix + "t7278_training_boundary_acceptance_20261017_r1.json")
    bi = read(prefix + "t7278_training_boundary_independent_qualification_20261017_r1.json")
    a = read(prefix + "t8398_graph_acceptance_20261018_r1.json")
    ai = read(a["independent_qualification"])
    g = read(prefix + "remaining_two_graph_acceptance_20261018_r1.json")
    gi = read(g["independent_qualification"])
    if (b["task_id"] != "t7278" or b["state"] != "SCIENTIFICALLY_ACCEPTED_TRAINING_BOUNDARY_ONLY"
            or bi["state"] != "PASS_ACCEPTED_WEBTRIS_T7278_TRAINING_BOUNDARY_ONLY"
            or a["state"] != "MAIN_PASS_TRAINING_GRAPH_AND_NODE_STRUCTURE_ONLY"
            or ai["verdict"] != "PASS_TRAINING_GRAPH_AND_NODE_STRUCTURE_ONLY"
            or g["state"] != "MAIN_PASS_TWO_TRAINING_GRAPHS_AND_NODE_STRUCTURES_ONLY"
            or gi["verdict"] != "PASS_TWO_TRAINING_GRAPHS_AND_NODE_STRUCTURES_ONLY"):
        raise RuntimeError("accepted M25 source records required")
    for view, task in w.assets.GRAPHS.items():
        main = a if task == "t8398" else next(r for r in g["results"] if r["task_id"] == task)
        independent = ai if task == "t8398" else next(r for r in gi["results"] if r["task_id"] == task)
        length, n, k = w.assets.prefixes.FOLDS[view]
        if (any((row["view"], row["task_id"]) != (view, task) for row in (main, independent))
                or (main.get("fitting_rows", main.get("rows")), main.get("physical_nodes", main.get("N")),
                    main["K_op"]) != (length, n, k)):
            raise ValueError("different graph or physical support")


def reviewed():
    upstream()
    conf = read("logs/stage2_webtris_excursion_components_20261214_0249_r1.json")
    diag = read(conf["earlier_diagnostic"])["webtris"]
    pref = read(conf["earlier_prefix"])["webtris"]
    if (conf["main"] != "PASS_NEW_LOCAL_CONTRACTS_ONLY" or conf["independent"] != "PASS_STATIC_ONLY"
            or any(r["exit"] or not r["independent"] for r in conf["files"])
            or diag["python_exit"] or diag["independent"]["decision"] != "PASS_PURE_DIAGNOSTIC_ONLY"
            or pref["first_test"]["exit_code"] or not pref["independent"]
            or {Path(r["file"]).name for r in conf["files"]} | {Path(diag["file"]).name,
                Path(pref["prefixes"]).name} != set(admission.NAMES)):
        raise RuntimeError("six reviewed M25 sources required")
    review = read(REVIEW + "_independent_review.json")
    tests = read(REVIEW + "_tests.json")
    files = ["scripts/revision/" + Path(f).name for f in (admission.__file__, __file__)]
    if (review["independent"] != "PASS" or review["files"] != files
            or tests["main"] != "PASS" or [x["module"] for x in tests["results"]] !=
            ["tests.test_" + Path(f).stem for f in files] or any(x["python_exit"] for x in tests["results"])):
        raise RuntimeError("M25 controller requires independent review and tests")


def pack():
    bodies=[(c.LOCAL/"scripts/revision"/n).read_bytes() for n in admission.NAMES]
    members=[dict(name=n,bytes=len(b)) for n,b in zip(admission.NAMES,bodies)]
    wire=compact([dict(m,body_b64=base64.b64encode(b).decode()) for m,b in zip(members,bodies)]).encode()
    if len(wire)>65536:
        raise ValueError("M25 source package too large")
    return wire,members


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install():
    if any(path(SOURCE,k).exists() for k in ("installation_intent","installation_result","prepared","install.disposition")):
        raise RuntimeError("single shared installation already consumed")
    for view in VIEWS:
        prior.no_existing(descriptor(view, w.NODES[0]))
    wire,members = pack()
    save(SOURCE,"installation_intent",dict(members=members,scientific_execution=False))
    command = access.transport.python_command(c.protocol.INSTALL,str(w.SNAPSHOT),
              compact([m["name"] for m in members]),str(w.OUTPUT),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        stdin,stdout,stderr = session.hpc.exec_command(command,timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537),"installation output"),
            access.transport.channel_text(stderr.read(65537),"installation stderr"),stdout.channel.recv_exit_status())
        result = retain(SOURCE,"installation_result",reply,session.selected_gateway)
    if result!=prior.retained.prepared(members):
        raise RuntimeError("installation unconfirmed")
    save(SOURCE,"prepared",result)
    return result


def descriptor(view, node):
    if node not in w.NODES or view not in VIEWS:
        raise ValueError("expected a training-internal window and approved CPU node")
    cmd = shlex.join(["timeout", "3600s", "env", *[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON), "-B", str(w.SNAPSHOT/(w.NAME+".py")), "--view", view, "--write"])
    return dict(view=view, node=node, output=str(w.OUTPUT/view), cmd=cmd, cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+view,
                cpu_cores=1, ram_mb=4096, allowed_nodes=[node], no_auto_requeue=True)


def arguments(item):
    args = c.arguments(dict(item, family=item["view"]))
    args[args.index("--description")+1] = "WebTRIS M25 forward excursion " + item["view"]
    args[args.index("--cpu-training-justification")+1] = "Train-only ordering and covariance; forward diagnostics on two training weeks."
    args.extend(["--ram-resource-family", item["signature"]])
    if len(subprocess.list2cmdline(args)) > 7600:
        raise ValueError("request exceeds the local Scheduleurm command bound")
    return args


def submit(view,node):
    if any(path(view,k).exists() for k in ("submission_intent","submission_result","receipt","submit.disposition")):
        raise RuntimeError("submission consumed; follow original only")
    item=descriptor(view,node)
    query=admission.request(node,view,read(path(SOURCE,"prepared")))
    args=arguments(item)
    command = access.transport.python_command(admission.NODE,compact(query),environment=c.ENV)
    prior.no_existing(item)
    save(view,"submission_intent",dict(item,state="CONSUMED_BEFORE_M25_VISIBILITY",watch_start=WATCH.stat().st_size))
    start=time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts=retain(view,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    admission.check(query,facts)

    prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    save(view,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                                       final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(view,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    save(view,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in ("t7278", *w.assets.GRAPHS.values())):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = common.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(view,"receipt",result)
    save(view,"submission_status",status)
    return result


def verified_body(value, wanted, code):
    task, node = wanted["scheduler_task_id"], wanted["node"]
    if ((value["task_id"], value["node"], value["original_exit_code"], value["original_exit_token_matches"])
            != (task, node, code, True) or code != 0):
        raise RuntimeError("failed M25 worker or mismatched original exit")
    if (value["state"] != "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"] != wanted["output"] + "/complete.json"):
        raise RuntimeError("wrong M25 result")
    body = base64.b64decode(value["data_base64"], validate=True)
    if not 0 < len(body) == value["bytes"] <= 32768:
        raise RuntimeError("wrong weekly report size")
    report = json.loads(body)
    w.check_summary(report, wanted)
    if (not 0 < report["peak_rss_kib"] <= 4194304 or not 0 < report["elapsed_seconds"] <= 3600
            or not report["worker_pid"] > 0 or not report["started_epoch"] > 0):
        raise ValueError("invalid worker time, process or peak memory")
    return body


def collect(view):
    dest = c.LOCAL/(BASE+"_originals")/view
    if dest.exists() or any(path(view,k).exists() for k in ("readback_intent","readback_result","first_copy","collect.disposition")):
        raise RuntimeError("first collection consumed")
    receipt=read(path(view,"receipt"))
    task,node=receipt["task_id"],receipt["node"]
    item=descriptor(view,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong M25 receipt")
    row = records.exact_queue_records([task])[task]
    state = common.match(row,item,task)
    if row.get("launch_fail_count") or row.get("launch_ack_uncertain"):
        raise RuntimeError("ambiguous M25 launch history; reconcile original attempts first")
    if row["status"] not in ("done","failed") or row.get("terminal_transition_deferred") or not row.get("finished_at"):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("M25 launch identity incomplete")
    intent = read(path(view,"submission_intent"))
    fresh = read(path(view,"fresh_admission"))
    if (any(intent[k]!=v or fresh[k]!=v for k,v in item.items())
            or read(path(view,"submit.disposition"))!=receipt):
        raise ValueError("different window, admission or submission")
    with WATCH.open("rb") as log:
        log.seek(intent["watch_start"])
        common.unique_launch((json.loads(line) for line in log if task.encode() in line), task, node)
    wanted = w.expected(view,task,node)
    save(view,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(view,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    body = verified_body(value, wanted, row["exit_code"])
    dest.mkdir(parents=True,exist_ok=False)
    target=dest/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("M25 first copy differs")
    result=dict(state="M25_FIRST_COPY_PENDING_ACCEPTANCE",task_id=task,graph_task=wanted["graph_task"],
                node=node,view=view,original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(view,"first_copy",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("phase", choices=("install", "submit", "collect"))
    parser.add_argument("--view", choices=VIEWS)
    parser.add_argument("--node", choices=w.NODES)
    args = parser.parse_args()
    if (Path.cwd().resolve() != c.LOCAL.resolve() or (args.phase == "submit") != bool(args.node)
            or (args.phase != "install") != bool(args.view)):
        parser.error("canonical cwd; install once, submit --view --node, collect --view")
    key = args.view or SOURCE
    try:
        if path(key, args.phase+".disposition").exists():
            print(compact(dict(state="PRIOR_DISPOSITION_NO_FURTHER_ACTION")))
            return 2
        reviewed()
        if args.phase == "install":
            result = install()
        elif args.phase == "submit":
            result = submit(args.view, args.node)
        else:
            result = collect(args.view)
        code = 0
    except Exception as exc:
        result = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__)
        code = 2
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if result["state"] != c.original.NOT_TERMINAL:
        save(key, args.phase+".disposition", result)
    print(compact(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
