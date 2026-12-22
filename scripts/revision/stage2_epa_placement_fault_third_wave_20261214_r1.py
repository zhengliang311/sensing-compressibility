"""Five fixed L1 follow-up ranges. Read local acceptance records only."""
from math import ceil, floor

from scripts.revision import stage2_epa_placement_fault_scaleout_20261214_r1 as prior

CASE, SECONDS = prior.CASE, prior.SECONDS
SECOND = ((53, 48, 168, "t46159"), (47, 24, 144, "t46160"),
          (23, 24, 264, "t46161"), (38, 0, 120, "t46162"), (32, 0, 120, "t46163"))
# At most twice the second-wave high-budget width, never more than the tested
# 240-owner maximum. For unmeasured intermediate budgets use the slower neighbour.
TARGETS = ((53, 168, 240, (53,)), (47, 144, 240, (47,)), (15, 0, 240, (4, 23)),
           (11, 0, 240, (4, 23)), (8, 0, 240, (4, 23)))


def third_wave(case, *, parallel_slots):
    """Return proposals only; slots limit the list, not the eligible start points."""
    if case != CASE or type(parallel_slots) is not int or parallel_slots < 0:
        raise ValueError("only the western EPA case and measured available slots")
    coverage = prior.coverage
    first, score, checked = coverage.accepted_edge(case)
    report = first["map_report"]
    if (report["scheduler_task_id"], first["budget"], first["start"], first["stop"],
            score["scheduler_task_id"], checked["scheduler_task_id"]) != (
            "t46136", 53, 0, 24, "t46142", "t46148"):
        raise ValueError("wrong L1 map or measured edge")
    occupied = coverage.occupied(report)
    leading = coverage.edge.descriptor(first, case, score["node"])
    if dict(leading, state="CONSUMED_BEFORE_SHARD_ADMISSION") not in occupied[53]:
        raise ValueError("missing original edge intent")
    accepted = [(score, checked)]
    for k, lo, hi, task in (*prior.PROBES, *SECOND):
        req = dict(map_report=report, budget=k, start=lo, stop=hi)
        _, score, checked = prior.binding.accepted(req)
        if score["scheduler_task_id"] != task or not any(
                (r["start"], r["stop"]) == (lo, hi) for r in occupied[k]):
            raise ValueError("wrong measured task or missing intent")
        accepted.append((score, checked))

    used = {report[k] for k in ("scheduler_task_id", "pilot_task_id", "verification_task_id")}
    rates, measured = {}, []
    for s, v in accepted:
        ids = {s["scheduler_task_id"], v["scheduler_task_id"]}
        if len(ids) != 2 or ids & used:
            raise ValueError("shared measurement or verification ID")
        used.update(ids)
        k = s["budget"]
        rate = max(s["elapsed_seconds"], s["cpu_seconds"]) / s["computed_owner_coordinates"]
        rates[k] = max(rates.get(k, 0.), rate)
        measured.append(dict({key: s[key] for key in (
            "scheduler_task_id", "budget", "shard", "node", "computed_owner_coordinates",
            "elapsed_seconds", "cpu_seconds", "worker_peak_rss_KiB", "input_blocks", "output_blocks")},
            check_task_id=v["scheduler_task_id"], check_elapsed_seconds=v["elapsed_seconds"],
            check_peak_rss_KiB=v["worker_peak_rss_KiB"]))

    # Check even non-target budgets. An intent without a receipt still occupies its range.
    totals = {r["budget"]: r["new_owners"] for r in report["by_budget"]}
    holes = {k: coverage.edge.plan.remaining(report, k, max(1, n), prior_intents=occupied[k])
             for k, n in totals.items()}
    widths, requests = {}, []
    for k, start, cap, refs in TARGETS:
        limit = min(cap, floor(SECONDS / max(rates[b] for b in refs)))
        remaining = totals[k] - start
        if limit < 1 or remaining < 1:
            raise ValueError("no valid measured range for this target")
        # Balance the original suffix to avoid a tiny final piece. Later intents
        # cannot move either endpoint or promote the next piece in this wave.
        width = ceil(remaining / ceil(remaining / limit))
        widths[k] = width
        if any(g["start"] == start and g["stop"] >= start + width for g in holes[k]):
            requests.append(dict(map_report=report, budget=k, start=start, stop=start + width))
    return dict(case=case, map_task_id=report["scheduler_task_id"], measured=measured,
                target_seconds=SECONDS, parallel_slots=parallel_slots, max_owners=widths,
                requests=requests[:parallel_slots], cpu_cores_per_task=1, ram_mib_per_task=4096,
                timeout_seconds=3600, capacity_reserved=False, dispatch_authorized=False)
