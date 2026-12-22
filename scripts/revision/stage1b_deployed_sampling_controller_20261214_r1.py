"""Local contracts for the two deployed sampling jobs. No scheduler or transport calls."""
import base64
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1b_deployed_sampling_upstream_20261214_r1 as upstream
from scripts.revision import submit_stage2_epa_scenario_once_20261213_r1 as common

admission, c = upstream.admission, common.c
w = admission.worker
CASES = tuple(w.inputs.TASKS)
BASE = "logs/" + w.NAME
REVIEW = "logs/" + Path(__file__).stem
match, unique_launch = common.match, common.unique_launch


def reviewed(case):
    """Necessary local decisions only. The actual one-shot entry needs its own review."""
    decision = upstream.accepted(case)
    earlier = upstream._read(upstream.BASE + "_upstream_20261214_r1_preparation_0649.json")
    review = upstream._read(REVIEW + "_independent_review.json")
    tests = upstream._read(REVIEW + "_tests.json")
    if (earlier["independent"] != "PASS_LOCAL_UPSTREAM_BINDING_ONLY" or earlier["tests"]["python_exit"] != 0
            or earlier["module"] != "scripts/revision/" + Path(upstream.__file__).name
            or earlier["cases"][case] != [decision["study_task"], decision["service_task"], len(decision["budgets"])]
            or review["independent"] != "PASS" or review["module"] != "scripts/revision/" + Path(__file__).name
            or tests["file"] != "scripts/revision/test_" + Path(__file__).name or tests["python_exit"] != 0):
        raise ValueError("missing deployed sampling contract review or focused tests")
    return decision


def pack():
    """Four new sources, in the order used by visibility.request and protocol.INSTALL."""
    members = admission.members()
    body = []
    for member in members:
        data = Path(__file__).with_name(member["name"]).read_bytes()
        if len(data) != member["bytes"]:
            raise ValueError("sampling source size changed")
        body.append(dict(member, body_b64=base64.b64encode(data).decode("ascii")))
    wire = common.compact(body).encode("utf-8")
    if len(wire) > 65536:
        raise ValueError("sampling sources exceed installation limit")
    return wire, members


def descriptor(case, node):
    if case not in CASES or node not in w.NODES:
        raise ValueError("one deployed case and one approved CPU node required")
    cmd = shlex.join(["timeout", "3600s", "env", *[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON), "-B", str(w.SNAPSHOT/(w.NAME+".py")), "--case", case, "--write"])
    return dict(case=case, node=node, output=str(w.OUTPUT/case), cmd=cmd, cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case, cpu_cores=1,
                ram_mb=w.MEMORY // 1024**2, allowed_nodes=[node], no_auto_requeue=True)


def arguments(item):
    if item != descriptor(item["case"], item["node"]):
        raise ValueError("different deployed sampling job")
    args = c.arguments(dict(item, family=item["case"]))
    args[args.index("--description")+1] = "Deployed sampling stability " + item["case"]
    args[args.index("--cpu-training-justification")+1] = "Single-thread singular values on fixed observed rows; no fit."
    args.extend(["--ram-resource-family", item["signature"]])
    if len(subprocess.list2cmdline(args)) > 7600:
        raise ValueError("sampling request too long")
    return args


def fresh(item, decision, installed, facts, elapsed):
    """Caller runs no_existing before and after visibility; elapsed is local monotonic time."""
    case, node = item["case"], item["node"]
    q = admission.request(node, case, installed)
    admission.check(q, facts)
    if (item != descriptor(case, node) or not 0 <= elapsed <= 120
            or decision != dict(case=case, study_task=q["study_task"], partition_task="t30932",
                                service_task=q["service_task"], budgets=q["budgets"])):
        raise ValueError("expired or mismatched deployed sampling admission")
    return dict(item, upstream=decision, captured_epoch=facts["captured_epoch"], capacity_reserved=False,
                final_resource_admission="Scheduleurm_live_claim_headroom_node_policy")


def expected(case, task, node):
    item = descriptor(case, node)
    study = admission.study.CASES[case]
    old, service, _ = w.inputs.TASKS[case]
    if not re.fullmatch(r"t[0-9]+", task) or task in (old, service, "t30932"):
        raise ValueError("new sampling task identity required")
    return dict(schema=w.NAME, state="DEPLOYED_SAMPLING_PUBLISHED_PENDING_ACCEPTANCE",
                scheduler_task_id=task, node=node, uid=1004, gid=1008, case=case, output=item["output"],
                observation_task=study["input_task"], graph_task=study["graph_task"], ranking_task=study["ranking_task"],
                static_task=study["sampling_task"], previous_mask_task=old, partition_task="t30932", service_task=service,
                server_only_details="patterns.json", signal_values_read=False, prediction_or_selection=False,
                future_read=False, scientific_acceptance=False, N=study["N"], K=study["K"], rows=study["rows"],
                **admission.RUNTIME)


def check_summary(report, wanted):
    if any(type(report.get(k)) is not type(v) or report[k] != v for k, v in wanted.items()):
        raise ValueError("different sampling provenance or scope")
    rows, k = wanted["rows"], wanted["K"]
    if ([r["budget"] for r in report["by_budget"]] != admission.service.CASES[wanted["case"]]["budgets"]
            or not 0 < report["elapsed_before_publication"] <= 3600
            or not 0 <= report["cpu_before_publication"] <= 3600
            or not 0 < report["peak_rss_before_publication_kib"] <= w.MEMORY // 1024
            or report["memory_available_kib"] < w.MEMORY // 1024):
        raise ValueError("different deployment grid or resources")
    new = reused = 0
    for r in report["by_budget"]:
        b, low, valid = r["budget"], r["below_K"], r["valid_retained"]
        count, sigma = rows-low, r["min_sigma_among_count_sufficient"]
        if (any(type(r[f]) is not int or r[f] < 0 for f in
                ("budget", "below_K", "valid_retained", "passed", "numerical_hold", "new", "reused"))
                or count != r["passed"] + r["numerical_hold"] or count != r["new"] + r["reused"]
                or not count*k <= valid <= count*b + low*min(k-1,b)
                or (b < k and count) or (count == 0) != (sigma is None)
                or (count and not (math.isfinite(sigma) and sigma >= 0))):
            raise ValueError("invalid sampling multiplicities or minimum singular value")
        new += r["new"]
        reused += r["reused"]
    svd, unique = report["new_svd_count"], report["unique_patterns"]
    if (type(svd) is not int or type(unique) is not int or not int(new > 0) <= svd <= new
            or not int(reused > 0) <= unique-svd <= reused):
        raise ValueError("unique patterns differ from recomputed or reused occurrence counts")


def verified_body(value, wanted, code):
    """After retaining the original response. Exclusive local copy and acceptance are separate."""
    if ((value["task_id"], value["node"]) != (wanted["scheduler_task_id"], wanted["node"])
            or code != 0 or value["original_exit_code"] != code or value["original_exit_token_matches"] is not True
            or value["state"] != "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"] != wanted["output"]+"/complete.json"):
        raise ValueError("wrong original exit, node, task or file")
    body = base64.b64decode(value["data_base64"], validate=True)
    if not 0 < len(body) == value["bytes"] <= 32768:
        raise ValueError("invalid deployed sampling summary size")
    check_summary(json.loads(body), wanted)
    return body
