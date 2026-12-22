"""Local EPA handoff: accepted map summary -> disjoint new-owner ranges.

The map itself stays on the compute filesystem. No install, science or submission.
"""
from scripts.revision import submit_stage2_epa_placement_fault_map_once_20261213_r1 as maps
from scripts.revision import stage2_epa_placement_fault_shard_worker_20261213_r1 as worker


PASS = "PASS_DETERMINISTIC_PLACEMENT_FAULT_MAP_ONLY"


def accepted_map(case):
    """Bind the existing map publication to its original pilots and two separate decisions."""
    req = maps.binding.request(case)
    receipt = maps.read(maps.path(case, "receipt"))
    task, node = receipt["task_id"], receipt["node"]
    if receipt != dict(maps.descriptor(req, case, node), state=maps.c.original.SUBMITTED,
                       task_id=task, result_sync=False, scientific_acceptance=False):
        raise ValueError("different map submission")
    expected = maps.w.expected(case, req, task, node)
    identity = dict(case=case, task_id=task, pilot_task_id=expected["pilot_task_id"],
                    verification_task_id=expected["verification_task_id"], node=node,
                    original=f"{maps.BASE}_originals/{case}/complete.json")
    copy = maps.read(maps.path(case, "first_copy"))
    if (copy != maps.read(maps.path(case, "collect.disposition"))
            or not 0 < copy["original_bytes"] <= 32768
            or copy != dict(identity, state="MAP_FIRST_COPY_PENDING_ACCEPTANCE",
                            original_bytes=copy["original_bytes"], original_exit_code=0,
                            original_exit_token_matches=True, first_copy_bytes_compared=True,
                            scientific_acceptance=False)):
        raise ValueError("missing original map exit or first copy")
    report = maps.read(identity["original"])
    for role in ("main", "independent"):
        decision = maps.read(maps.path(case, role + "_acceptance"))
        if (decision.get(role) != PASS or any(decision[k] != v for k, v in identity.items())
                or decision["new_owners"] != report["new_owners"]
                or decision["nominal_conditions"] != report["nominal_conditions"]):
            raise ValueError("unaccepted map: " + role)
    maps.check_summary(report, expected, req)
    return report


def remaining(report, budget, max_owners, *, prior_intents):
    """Plan one budget at a measured size. Consume every existing range even without a receipt.

    The caller supplies all original intent coordinates for this case and budget;
    resolution of a held intent and permission to dispatch are separate decisions.
    """
    if type(max_owners) is not int or max_owners < 1 or type(budget) is not int:
        raise ValueError("integer budget and measured capacity required")
    case = report["case"]
    row, = [r for r in report["by_budget"] if r["budget"] == budget]
    n = row["new_owners"]
    occupied = []
    for intent in prior_intents:
        part = worker.coordinate(case, dict(map_report=report, budget=budget,
                                           start=intent["start"], stop=intent["stop"]))
        if (any(intent[k] != v for k, v in part.items())
                or intent["map_task_id"] != report["scheduler_task_id"]):
            raise ValueError("different map or original range")
        occupied.append((part["start"], part["stop"]))
    # A new capacity may move the boundaries of unclaimed work, never of an existing shard.
    cursor, requests = 0, []
    for left, right in sorted(occupied) + [(n, n)]:
        if left < cursor:
            raise ValueError("overlapping original requests")
        for start in range(cursor, left, max_owners):
            req = dict(map_report=report, budget=budget, start=start, stop=min(left, start+max_owners))
            worker.coordinate(case, req)
            requests.append(req)
        cursor = right
    return requests
