"""One L1 width experiment after all five probes. No admission or dispatch."""
from math import floor

from scripts.revision import stage2_epa_placement_fault_range_binding_20261213_r1 as binding


coverage = binding.coverage
CASE = "L1__full_training"
PROBES = ((53, 24, 48, "t46149"), (2, 0, 6, "t46150"), (23, 0, 24, "t46151"),
          (47, 0, 24, "t46152"), (4, 0, 24, "t46153"))
# Budget, first unmeasured owner, maximum width, cost references. The unmeasured
# high budgets use the slower of the two neighbouring measured budgets.
TARGETS = ((53, 48, 120, (53,)), (47, 24, 120, (47,)), (23, 24, 240, (23,)),
           (38, 0, 120, (23, 47)), (32, 0, 120, (23, 47)))
SECONDS = 120


def second_wave(case, *, parallel_slots):
    """Return at most five distinct proposals, never a second slice at any budget.

    Slots are a caller-supplied ceiling after resource and shared I/O allowances.
    Elapsed and CPU observations include startup; charge the larger per owner.
    The observed RSS and I/O are context, not predictions for the larger widths.
    """
    if case != CASE or type(parallel_slots) is not int or parallel_slots < 0:
        raise ValueError("original L1 and available slots required")
    first, scored, checked = coverage.accepted_edge(case)
    report = first["map_report"]
    if (report["scheduler_task_id"] != "t46136" or
            (first["budget"], first["start"], first["stop"], scored["scheduler_task_id"],
             checked["scheduler_task_id"]) != (53, 0, 24, "t46142", "t46148")):
        raise ValueError("not the accepted L1 edge and map")
    occupied = coverage.occupied(report)
    leading = coverage.edge.descriptor(first, case, scored["node"])
    if dict(leading, state="CONSUMED_BEFORE_SHARD_ADMISSION") not in occupied[53]:
        raise ValueError("missing original edge intent")

    results = [(scored, checked)]
    for k, start, stop, task in PROBES:
        req = dict(map_report=report, budget=k, start=start, stop=stop)
        _, score, check = binding.accepted(req)
        if score["scheduler_task_id"] != task or not any(
                (i["start"], i["stop"]) == (start, stop) for i in occupied[k]):
            raise ValueError("wrong L1 probe or missing intent")
        results.append((score, check))
    used = {report[k] for k in ("scheduler_task_id", "pilot_task_id", "verification_task_id")}
    rates, measured = {}, []
    for score, check in results:
        ids = {score["scheduler_task_id"], check["scheduler_task_id"]}
        if len(ids) != 2 or ids & used:
            raise ValueError("shared scoring or verification task")
        used.update(ids)
        k = score["budget"]
        cost = max(score["elapsed_seconds"], score["cpu_seconds"])/score["computed_owner_coordinates"]
        rates[k] = max(rates.get(k, 0.), cost)
        measured.append(dict({name: score[name] for name in (
            "scheduler_task_id", "budget", "shard", "node", "computed_owner_coordinates",
            "elapsed_seconds", "cpu_seconds", "worker_peak_rss_KiB", "input_blocks", "output_blocks")},
            check_task_id=check["scheduler_task_id"], check_elapsed_seconds=check["elapsed_seconds"],
            check_peak_rss_KiB=check["worker_peak_rss_KiB"]))

    # Subtract every scoring intent, including attempts with no receipt. A gap
    # before the next claim can be shortened; never skip over an occupied start.
    widths = {k: min(cap, floor(SECONDS/max(rates[b] for b in refs)))
              for k, _, cap, refs in TARGETS}
    if min(widths.values()) < 1:
        raise ValueError("one measured owner already exceeds target")
    candidates = {}
    starts = {k: start for k, start, _, _ in TARGETS}
    for row in report["by_budget"]:
        k = row["budget"]
        entries = occupied[k]
        if k not in starts and not entries:
            continue
        holes = coverage.edge.plan.remaining(report, k, widths.get(k, max(1, row["new_owners"])),
                                             prior_intents=entries)
        if k in starts and holes and holes[0]["start"] == starts[k]:
            candidates[k] = holes[0]
    requests = [candidates[k] for k in starts if k in candidates]
    return dict(case=case, map_task_id=report["scheduler_task_id"], measured=measured,
                target_seconds=SECONDS, parallel_slots=parallel_slots, max_owners=widths,
                requests=requests[:parallel_slots], cpu_cores_per_task=1,
                ram_mib_per_task=4096, timeout_seconds=3600,
                capacity_reserved=False, dispatch_authorized=False)
