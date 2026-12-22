"""Local Scheduleurm contracts for the two fully observed power deployments."""
import base64
import json
from pathlib import Path
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1b_power_deployed_sampling_upstream_20261214_r1 as upstream
import stage1b_power_deployed_sampling_visibility_20261214_r1 as admission
from scripts.revision import submit_stage2_epa_scenario_once_20261213_r1 as common

w, c = admission.worker, common.c
CASES = tuple(w.inputs.TASKS)
BASE = "logs/" + w.NAME
REVIEW = "logs/" + Path(__file__).stem
match, unique_launch, check_summary = common.match, common.unique_launch, w.check_summary


def reviewed(case):
    """The worker review includes its summary checker. The driver reviews itself."""
    for module in (w.core, w.inputs, w, upstream, admission, sys.modules[__name__]):
        path = Path(module.__file__)
        review = common.read("logs/" + path.stem + "_independent_review.json")
        tests = common.read("logs/" + path.stem + "_tests.json")
        if (review["independent"] != "PASS" or review["module"] != "scripts/revision/" + path.name
                or tests["main"] != "PASS" or tests["python_exit"] != 0
                or tests["test_module"] != "test_" + path.stem):
            raise ValueError("missing power sampling review or focused tests: " + path.stem)
    return upstream.accepted(case)


def pack():
    """The shared snapshot contains only the four new node files."""
    members = admission.members()
    body = []
    for member in members:
        data = Path(__file__).with_name(member["name"]).read_bytes()
        if len(data) != member["bytes"]:
            raise ValueError("power sampling source size changed")
        body.append(dict(member, body_b64=base64.b64encode(data).decode("ascii")))
    wire = common.compact(body).encode("utf-8")
    if len(wire) > 65536:
        raise ValueError("power sampling package too large")
    return wire, members


def descriptor(case, node):
    if case not in CASES or node not in w.NODES:
        raise ValueError("one power case and one approved CPU node required")
    cmd = shlex.join(["timeout", "3600s", "env", *[k+"="+v for k, v in c.ENV.items()],
                      str(w.PYTHON), "-B", str(w.SNAPSHOT/(w.NAME+".py")), "--case", case, "--write"])
    return dict(case=case, node=node, output=str(w.OUTPUT/case), cmd=cmd, cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case, cpu_cores=1,
                ram_mb=w.MEMORY // 1024**2, allowed_nodes=[node], no_auto_requeue=True)


def arguments(item):
    if item != descriptor(item["case"], item["node"]):
        raise ValueError("different deployed power job")
    args = c.arguments(dict(item, family=item["case"]))
    args[args.index("--description")+1] = "Power deployed sampling " + item["case"]
    args[args.index("--cpu-training-justification")+1] = "Single-thread fixed bus subspace sampling; no fitting."
    args.extend(["--ram-resource-family", item["signature"]])
    if len(subprocess.list2cmdline(args)) > 7600:
        raise ValueError("power sampling request too long")
    return args


def fresh(item, decision, installed, facts, elapsed):
    """Both no-existing checks and the local monotonic timer belong to the driver."""
    case, node = item["case"], item["node"]
    q = admission.request(node, case, installed)
    admission.check(q, facts)
    if (item != descriptor(case, node) or not 0 <= elapsed <= 120
            or any(decision[k] != q[k] for k in ("case", "study_task", "partition_task", "service_task", "budgets"))
            or decision["fit_task"] != w.core.CASES[case]["fit_task"]):
        raise ValueError("expired or mismatched power sampling admission")
    return dict(item, upstream=decision, captured_epoch=facts["captured_epoch"], capacity_reserved=False,
                final_resource_admission="Scheduleurm_live_claim_headroom_node_policy")


def expected(case, task, node):
    wanted = w.expected(case, task, node)
    if task in (wanted["static_task"], wanted["partition_task"], wanted["service_task"],
                w.core.CASES[case]["fit_task"], "t10578", "t28706"):
        raise ValueError("a new deployed sampling task is required")
    return wanted


def verified_body(value, wanted, code):
    """Only the original successful task can supply its bounded first summary."""
    if ((value["task_id"], value["node"]) != (wanted["scheduler_task_id"], wanted["node"])
            or code != 0 or value["original_exit_code"] != code or value["original_exit_token_matches"] is not True
            or value["state"] != "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"] != wanted["output"]+"/complete.json"):
        raise ValueError("wrong original exit, node, task or file")
    body = base64.b64decode(value["data_base64"], validate=True)
    if not 0 < len(body) == value["bytes"] <= 32768:
        raise ValueError("invalid power sampling summary size")
    check_summary(json.loads(body), wanted)
    return body
