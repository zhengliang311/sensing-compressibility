"""Finite L1 owner batches after the original edge and three measured waves."""
from collections import deque
from math import ceil, floor

from scripts.revision import stage2_epa_placement_fault_third_wave_20261214_r1 as third

CASE, SECONDS = third.CASE, third.SECONDS
binding, coverage = third.prior.binding, third.prior.coverage
THIRD = ((53, 168, 340, "t46169"), (47, 144, 355, "t46170"), (15, 0, 202, "t46171"),
         (11, 0, 219, "t46172"), (8, 0, 124, "t46173"))
MEASURED = ((53, 0, 24, "t46142"), *third.prior.PROBES, *third.SECOND, *THIRD)
STARTS = {k: hi for k, _, hi, _ in MEASURED if k != 2}


def _batches(totals, limits):
    """Balance each original suffix once, independently of intents and current slots."""
    pending = {}
    for k, start in STARTS.items():
        n = totals[k] - start
        if n < 1 or limits[k] < 1:
            raise ValueError("no measured capacity for this suffix")
        pieces = ceil(n / limits[k])
        width, extra = divmod(n, pieces)
        pending[k] = deque()
        for i in range(pieces):
            end = start + width + (i < extra)
            pending[k].append([k, start, end])
            start = end
    batches = []
    while pending:
        # Longest queues first, at most one range per budget and five per batch.
        group = sorted(pending, key=lambda k: (len(pending[k]), k), reverse=True)[:5]
        batches.append([pending[k].popleft() for k in group])
        for k in group:
            if not pending[k]:
                del pending[k]
    return batches


def remainder(case, *, parallel_slots):
    """Only unused members of the first unfinished batch can be proposed.

    Supply slots after live quota, node headroom and shared I/O limits. A zero
    block count is not free storage bandwidth. No reservation or submission.
    """
    if case != CASE or type(parallel_slots) is not int or parallel_slots < 0:
        raise ValueError("L1 and measured available slots required")
    first, edge, check = coverage.accepted_edge(case)
    report = first["map_report"]
    occupied = coverage.occupied(report)
    leading = coverage.edge.descriptor(first, case, edge["node"])
    if (report["scheduler_task_id"] != "t46136" or check["scheduler_task_id"] != "t46148"
            or dict(leading, state="CONSUMED_BEFORE_SHARD_ADMISSION") not in occupied[53]):
        raise ValueError("different measured edge or original map")
    totals = {r["budget"]: r["new_owners"] for r in report["by_budget"]}
    claimed = set()
    for k, n in totals.items():
        coverage.edge.plan.remaining(report, k, max(n, 1), prior_intents=occupied[k])
        claimed.update((k, r["start"], r["stop"]) for r in occupied[k])
    if sum(totals.values()) - sum(hi-lo for _, lo, hi, _ in MEASURED) != 5843:
        raise ValueError("different L1 owner total")

    def request(k, lo, hi):
        return dict(map_report=report, budget=k, start=lo, stop=hi)

    used = {report[k] for k in ("scheduler_task_id", "pilot_task_id", "verification_task_id")}

    def identities(score, verified):
        ids = {score["scheduler_task_id"], verified["scheduler_task_id"]}
        if len(ids) != 2 or ids & used:
            raise ValueError("shared score or verification ID")
        used.update(ids)

    measured, rates = [], {}
    for k, lo, hi, task in MEASURED:
        if (k, lo, hi) not in claimed:
            raise ValueError("missing measured intent")
        claimed.remove((k, lo, hi))
        _, s, v = ((first, edge, check) if task == "t46142"
                   else binding.accepted(request(k, lo, hi)))
        if s["scheduler_task_id"] != task or s["computed_owner_coordinates"] != hi-lo:
            raise ValueError("wrong original measured range")
        identities(s, v)
        rate = max(s["elapsed_seconds"], s["cpu_seconds"]) / (hi-lo)
        rates[k] = max(rates.get(k, 0.), rate)
        measured.append(dict({f: s[f] for f in (
            "scheduler_task_id", "budget", "shard", "node", "computed_owner_coordinates",
            "elapsed_seconds", "cpu_seconds", "worker_peak_rss_KiB", "input_blocks", "output_blocks")},
            check_task_id=v["scheduler_task_id"], check_elapsed_seconds=v["elapsed_seconds"],
            check_peak_rss_KiB=v["worker_peak_rss_KiB"]))

    limits = {k: min(240, floor(SECONDS / rates[k])) for k in STARTS}
    batches = _batches(totals, limits)
    batch_number, requests = None, []
    for number, batch in enumerate(batches, 1):
        free = [part for part in batch if tuple(part) not in claimed]
        claimed.difference_update(map(tuple, batch))
        if free:
            batch_number = number
            requests = [request(*part) for part in free[:parallel_slots]]
            break
        # Claims alone never release the next batch. Every previous range must
        # have its own accepted same-node verification and both decisions.
        for part in batch:
            _, s, v = binding.accepted(request(*part))
            identities(s, v)
    if claimed:
        raise ValueError("unplanned range or intent beyond the active batch")
    return dict(case=case, map_task_id=report["scheduler_task_id"], measured=measured,
                target_seconds=SECONDS, max_owners=limits, parallel_slots=parallel_slots,
                batches=batches, batch_number=batch_number, requests=requests,
                cpu_cores_per_task=1, ram_mib_per_task=4096, timeout_seconds=3600,
                capacity_reserved=False, dispatch_authorized=False)
