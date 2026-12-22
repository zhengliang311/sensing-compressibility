"""Bind a non-leading EPA score and its same-node stored check, without dispatch.

The caller binds the accepted map/edge and excludes all other occupied ranges.
The original two installations and per-shard publication layouts remain unchanged.
"""
import re
import shlex

from scripts.revision import stage2_epa_placement_fault_coverage_20261213_r1 as coverage

edge, check = coverage.edge, coverage.check


def score_descriptor(req, node):
    report = req["map_report"]
    case = report["case"]
    part = edge.w.coordinate(case, req)
    width = report["owner_counts"]["placement_pilot"]
    if (node not in edge.w.NODES or width <= 0 or
            (part["budget"] == report["budgets"][-2] and part["start"] < width)):
        raise ValueError("unapproved node or overlap with original measured edge")
    packed = check.w.encode_request(req)
    if edge.maps.w.decode_request(packed) != req:
        raise ValueError("different map report or range after transport")
    w = edge.w
    cmd = shlex.join(["timeout", "3600s", "env", *[k+"="+v for k,v in edge.c.ENV.items()],
                      str(w.PYTHON), "-B", str(w.SNAPSHOT/(w.NAME+".py")),
                      "--case", case, "--request", packed, "--write"])
    return dict(part, node=node, map_task_id=report["scheduler_task_id"],
                output=str(w.OUTPUT/case/part["shard"]), cmd=cmd, cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case+"/"+part["shard"],
                cpu_cores=1, ram_mb=4096, allowed_nodes=[node], no_auto_requeue=True)


def _publication(control, key, item, receipt, intent_state):
    intent = control.read(control.path(key, "submission_intent"))
    start = intent.get("watch_start")
    if (type(start) is not int or start < 0 or
            intent != dict(item, state=intent_state, watch_start=start)):
        raise ValueError("different range intent or watcher offset")
    task = receipt["task_id"]
    if (not re.fullmatch(r"t[0-9]+", task) or
            receipt != dict(item, state=control.c.original.SUBMITTED, task_id=task,
                            result_sync=False, scientific_acceptance=False)):
        raise ValueError("different range receipt")
    copied = control.read(control.path(key, "first_copy"))
    if copied != control.read(control.path(key, "collect.disposition")):
        raise ValueError("different per-range collection disposition")
    name = f"{control.BASE}_originals/{item['case']}/{item['shard']}/complete.json"
    return task, copied, name, control.read(name)


def checked_input(req):
    """Original score intake for check.descriptor and check.admission.request."""
    case = req["map_report"]["case"]
    key = edge.key_for(case, req)
    receipt = edge.read(edge.path(key, "receipt"))
    node = receipt["node"]
    item = score_descriptor(req, node)
    task, copied, _, score = _publication(edge, key, item, receipt, "CONSUMED_BEFORE_SHARD_ADMISSION")
    edge.check_summary(score, edge.w.expected(case, req, task, node))
    return check.w.original_request(case, task, node, copied, score, req, edge.w)


def accepted(req):
    """Return one validated triple for coverage.for_join, not a complete panel."""
    original = checked_input(req)
    score = original["expected"]
    item = check.descriptor(original)
    key = item["case"]+"."+item["shard"]
    receipt = check.read(check.path(key, "receipt"))
    task, copied, name, verified = _publication(
        check, key, item, receipt, "CONSUMED_BEFORE_SHARD_CHECK_ADMISSION")
    lineage = {k:score[k] for k in ("node","case","shard","pilot_task_id","verification_task_id","map_task_id")}
    if (task in (score["scheduler_task_id"], score["pilot_task_id"], score["verification_task_id"], score["map_task_id"])
            or not 0 < copied["original_bytes"] <= 32768
            or copied != dict(lineage, state="SHARD_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",
                              task_id=task, shard_task_id=score["scheduler_task_id"], original=name,
                              original_bytes=copied["original_bytes"], original_exit_code=0,
                              original_exit_token_matches=True, first_copy_bytes_compared=True,
                              scientific_acceptance=False)):
        raise ValueError("different range verification identity or original exit")
    expected = check.w.specification(original, edge.w)["expected_complete"]
    check.check_summary(verified, dict(expected, scheduler_task_id=task))
    identity = dict(lineage, shard_task_id=score["scheduler_task_id"], check_task_id=task,
                    original=original["first_copy"]["original"], check_original=name,
                    valid_counts=score["valid_counts"], computed_owner_coordinates=score["computed_owner_coordinates"],
                    nominal_reference_rows=score["nominal_reference_rows"], alias_rows=score["alias_rows"])
    for role in ("main", "independent"):
        decision = check.read(check.path(key, role+"_acceptance"))
        if decision.get(role) != coverage.PASS or any(decision[k] != v for k,v in identity.items()):
            raise ValueError("missing or different range acceptance: " + role)
    return req, score, verified
