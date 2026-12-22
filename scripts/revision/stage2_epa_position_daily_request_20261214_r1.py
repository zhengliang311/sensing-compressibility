"""Local accepted EPA ranges for position_daily_sources.load_case, one case only."""
from scripts.revision import stage2_epa_placement_fault_range_binding_20261213_r1 as binding

coverage = binding.coverage


def request(case):
    """Return report and ranges only; no repartition, launch or data access."""
    first = coverage.accepted_edge(case)
    req, score, _ = first
    report = req["map_report"]
    intents = coverage.occupied(report)
    # The measured edge predates per-range watcher offsets and has its own intake.
    original = dict(coverage.edge.descriptor(req, case, score["node"]),
                    state="CONSUMED_BEFORE_SHARD_ADMISSION")
    if original not in intents[req["budget"]]:
        raise ValueError("missing original measured range intent")
    accepted = [first]
    for budget, entries in intents.items():
        for item in entries:
            if item != original:
                accepted.append(binding.accepted(dict(map_report=report, budget=budget,
                                                      start=item["start"], stop=item["stop"])))
    return dict(report=report, ranges=coverage.for_join(report, intents, accepted))
