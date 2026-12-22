"""Size one probe wave from the same EPA case's accepted high-budget range.

Only local acceptance metadata and existing scoring intents are used. No node
selection, dispatch, new results or automatic promotion to further waves.
"""
from math import floor, isfinite

from scripts.revision import stage2_epa_placement_fault_coverage_20261213_r1 as coverage
from scripts.revision.stage2_epa_placement_fault_expansion_20261213_r1 import GRID


def first_wave(case, *, target_seconds, parallel_slots):
    """Return ordinary score requests, not reservations.

    target_seconds is a planning target for one scoring task, not a new timeout.
    parallel_slots is the caller's explicit ceiling AFTER quota, CPU, 4096 MiB
    per task plus headroom, and shared I/O constraints. Cached reads can show
    zero blocks. Neither a block count nor a past RSS is a live capacity sample.
    Each score needs its own later, same-node stored verification.
    """
    if (case not in GRID or type(target_seconds) not in (int, float)
            or not isfinite(target_seconds) or not 0 < target_seconds <= 3600
            or type(parallel_slots) is not int or parallel_slots < 0):
        raise ValueError("original EPA case, scoring target and available slots required")
    grid = GRID[case]
    # One high, low, middle, second-high and second-low range. The last grid
    # point is the fully reused set; the middle pilot is already outside new_by_budget.
    budgets = (grid[-2], grid[0], grid[5], grid[-3], grid[1])
    cap = 24 if case == "L1__full_training" else 16  # original pilot maxima
    score, checked, holes = coverage.after_edge(case, {k: cap for k in budgets})
    n = score["computed_owner_coordinates"]
    if (score["case"] != case or checked["case"] != case or score["budget"] != grid[-2]
            or score["start"] != 0 or score["stop"] != n or not 0 < n <= cap):
        raise ValueError("wrong measured edge")

    # Charge fixed read/startup overhead to the observed owners. A different
    # mask mix or a shorter range can still miss the target; measure each probe.
    seconds = max(score["elapsed_seconds"], score["cpu_seconds"])
    width = min(n, floor(n * target_seconds / seconds))
    if not width:
        raise ValueError("target shorter than one observed owner-equivalent")
    requests = []
    for k in budgets:
        if len(requests) >= parallel_slots:
            break
        # Do not silently advance this first wave past an earlier probe intent.
        start = n if k == grid[-2] else 0
        gap = next((r for r in holes if r["budget"] == k and r["start"] == start), None)
        if gap is not None:
            requests.append(dict(gap, stop=min(gap["stop"], start+width)))

    measured = {key: score[key] for key in (
        "map_task_id", "scheduler_task_id", "shard", "node", "computed_owner_coordinates",
        "elapsed_seconds", "cpu_seconds", "worker_peak_rss_KiB", "input_blocks", "output_blocks")}
    measured.update(check_task_id=checked["scheduler_task_id"],
                    check_elapsed_seconds=checked["elapsed_seconds"],
                    check_peak_rss_KiB=checked["worker_peak_rss_KiB"])
    return dict(case=case, measured=measured, target_seconds=target_seconds,
                parallel_slots=parallel_slots, max_owners=width, requests=requests,
                cpu_cores_per_task=1, ram_mib_per_task=4096, timeout_seconds=3600,
                capacity_reserved=False, dispatch_authorized=False)
