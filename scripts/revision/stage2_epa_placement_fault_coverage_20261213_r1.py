"""EPA owner ranges: occupied at intent, usable only after independent daily checks.

No launch or data read. The leading high-budget measurement is an ordinary
part of the original map's new-owner axis, not another placement pilot.
"""
from scripts.revision import submit_stage2_epa_placement_fault_edge_check_once_20261213_r1 as check

edge = check.edge
PASS = "PASS_STORED_EPA_PLACEMENT_FAULT_RANGE_ONLY"


def accepted_edge(case):
    """Bind the two original tasks, their first copies and both range decisions."""
    request = check.original(case)
    scored = request["expected"]
    item = check.descriptor(request)
    key = case + "." + item["shard"]
    receipt = check.read(check.path(key, "receipt"))
    task = receipt["task_id"]
    if (receipt != dict(item, state=check.c.original.SUBMITTED, task_id=task,
                        result_sync=False, scientific_acceptance=False)
            or task in [scored[k] for k in ("scheduler_task_id","pilot_task_id","verification_task_id","map_task_id")]):
        raise ValueError("verification requires its own original task")
    expected = dict(check.w.specification(request, edge.w)["expected_complete"], scheduler_task_id=task)
    name = f"{check.BASE}_originals/{case}/{item['shard']}/complete.json"
    copied = check.read(check.path(key, "first_copy"))
    lineage = {k:scored[k] for k in ("node","case","shard","pilot_task_id","verification_task_id","map_task_id")}
    if (copied != check.read(check.path(case+".edge_check", "collect.disposition"))
            or not 0 < copied["original_bytes"] <= 32768
            or copied != dict(lineage, state="SHARD_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",
                              task_id=task, shard_task_id=scored["scheduler_task_id"], original=name,
                              original_bytes=copied["original_bytes"], original_exit_code=0,
                              original_exit_token_matches=True, first_copy_bytes_compared=True,
                              scientific_acceptance=False)):
        raise ValueError("different stored verification exit, first copy or disposition")
    checked = check.read(name)
    check.check_summary(checked, expected)
    identity = dict(lineage, shard_task_id=scored["scheduler_task_id"], check_task_id=task,
                    original=request["first_copy"]["original"], check_original=name,
                    valid_counts=scored["valid_counts"], computed_owner_coordinates=scored["computed_owner_coordinates"],
                    nominal_reference_rows=scored["nominal_reference_rows"], alias_rows=scored["alias_rows"])
    for role in ("main", "independent"):
        decision = check.read(check.path(key, role+"_acceptance"))
        if decision.get(role) != PASS or any(decision[k] != v for k,v in identity.items()):
            raise ValueError("missing or different range acceptance: " + role)
    return request["shard_request"], scored, checked


def occupied(report):
    """Read only scoring intents, including ones with no confirmed submission."""
    case = report["case"]
    if case not in edge.w.COUNTS:
        raise ValueError("unknown EPA case")
    groups = {k:[] for k in report["budgets"]}
    for path in (edge.c.LOCAL/"logs").glob(edge.w.NAME+"."+case+".*.submission_intent.json"):
        item = edge.read(path)
        req = dict(map_report=report, **{k:item[k] for k in ("budget","start","stop")})
        part = edge.w.coordinate(case,req)
        if (path != edge.path(case+"."+part["shard"], "submission_intent")
                or any(item[k] != v for k,v in part.items())
                or item["map_task_id"] != report["scheduler_task_id"]):
            raise ValueError("different score range, case or map")
        groups[part["budget"]].append(item)
    return groups


def after_edge(case, limits):
    """Return measured cost facts and holes, not a dispatch or a capacity claim.

    limits is an explicit per-budget size choice by the caller. A changed
    width can affect only work with no previous scoring intent.
    """
    req, scored, checked = accepted_edge(case)
    report = req["map_report"]
    groups = occupied(report)
    leading = edge.descriptor(req,case,scored["node"])
    if dict(leading,state="CONSUMED_BEFORE_SHARD_ADMISSION") not in groups[req["budget"]]:
        raise ValueError("missing original measured range intent")
    pending = []
    for k, entries in groups.items():
        if k in limits:
            pending.extend(edge.plan.remaining(report,k,limits[k],prior_intents=entries))
        elif entries:
            # Detect conflicting earlier ranges even if that budget is not scheduled now.
            edge.plan.remaining(report,k,report["new_owners"],prior_intents=entries)
    if not limits or not set(limits) <= set(groups):
        raise ValueError("explicit original budget limits required")
    return scored,checked,pending


def for_join(report, intents, accepted):
    """Build the server's ordered read list from already accepted range triples.

    Each triple is (request, scoring summary, stored check summary). Caller
    must bind the originals and two decisions per range as in accepted_edge.
    No truth, SSE or owner keys leave the server. Never offset local columns.
    """
    case = report["case"]
    grouped = {k:[] for k in report["budgets"]}
    used = {report[k] for k in ("scheduler_task_id","pilot_task_id","verification_task_id")}
    for req, score, verified in accepted:
        part = edge.w.coordinate(case,req)
        k = part["budget"]
        if req["map_report"] != report:
            raise ValueError("foreign map")
        task, node = score["scheduler_task_id"],score["node"]
        check_task = verified["scheduler_task_id"]
        if task == check_task or {task,check_task} & used:
            raise ValueError("reused task ID")
        used.update((task,check_task))
        expected = edge.w.expected(case,req,task,node)
        shared = ("case","node","shard","budget","start","stop","map_task_id","pilot_task_id","verification_task_id",
                  "valid_counts","daily_columns","computed_owner_coordinates","nominal_reference_rows",
                  "alias_rows","random_reference_rows","leverage_reference_rows")
        if (any(score[f] != v for f,v in expected.items()) or verified["task_id"] != task
                or verified["state"] != check.w.STATE or any(verified[f] != score[f] for f in shared)
                or score["nominal_reference_rows"] != score["computed_owner_coordinates"] + score["alias_rows"]
                or score["nominal_reference_rows"] != score["random_reference_rows"] + score["leverage_reference_rows"]):
            raise ValueError("range and stored verification do not agree")
        grouped[k].append((part,score,check_task))

    if set(grouped) != set(intents):
        raise ValueError("intent budget scope differs")
    result = []
    for row in report["by_budget"]:
        k,n = row["budget"],row["new_owners"]
        entries = sorted(grouped[k], key=lambda t:t[0]["start"])
        if (edge.plan.remaining(report,k,max(n,1),prior_intents=intents[k])
                or [part["shard"] for part,_,_ in entries] !=
                   [v["shard"] for v in sorted(intents[k],key=lambda v:v["start"])]):
            raise ValueError("unclaimed or unaccepted range")
        refs = sum(s["nominal_reference_rows"] for _,s,_ in entries)
        if (sum(s["computed_owner_coordinates"] for _,s,_ in entries) != n
                or sum(s["alias_rows"] for _,s,_ in entries) != row["new_alias_rows"]
                or refs + row["pilot_reference_rows"] + row["full_set_reference_rows"] != row["nominal_controls"]):
            raise ValueError("budget owner, alias or reference totals differ")
        for part,score,task in entries:
            result.append(dict(part, directory=score["output"], shard_task_id=score["scheduler_task_id"],
                               check_task_id=task, node=score["node"]))
    return result
