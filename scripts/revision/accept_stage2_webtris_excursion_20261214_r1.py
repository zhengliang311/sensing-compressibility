"""Interpret M25 training-internal weekly summaries, after original receipt
and worker.check_summary checks. No I/O, pooling of losses or model selection.
"""
from collections import Counter
from datetime import date, timedelta

from scripts.revision import stage2_webtris_excursion_prefixes_20261214_r1 as prefixes


def _contrast(w):
    """Only nonempty groups with positive total SSE admit a q versus p comparison."""
    if w["valid_count"] == 0:
        return "no_truth"
    if w["sse"] == 0:
        return "zero_sse"
    if w["flagged_valid"] == 0:
        return "no_scored_alerts"
    if w["unflagged_valid"] == 0:
        return "all_scored_alerts"
    if w["q"] == w["p"]:
        return "equal"
    return "enriched" if w["q"] > w["p"] else "depleted"


def validate(summary, fold):
    """One original fold. Counts of directions describe budget-weeks, not trials."""
    t, n, k = prefixes.FOLDS[fold]
    if (summary["view"], summary["fitted_rows"], summary["held_rows"], summary["N"],
            summary["K_op"], summary["fixed_sites"], summary["candidates"],
            summary["scoring"]) != (fold, t, 1344, n, k, 75, n-75, "observed_unretained_only"):
        raise ValueError("different fold or scoring population")
    grid = prefixes.budgets(fold)
    if [item["budget"] for item in summary["budgets"]] != list(grid):
        raise ValueError("expected every distinct prefix once, in ascending order")

    start = date(2024, 1, 1) + timedelta(weeks=t//672)
    previous = {}
    rows = []
    for item in summary["budgets"]:
        b = item["budget"]
        sources = grid[b]
        if ([tuple(s) for s in item["sources"]] != sources
                or [w["week"] for w in item["weeks"]] != [1, 2]):
            raise ValueError("different prefix sources or scoring weeks")
        common = next((frac for axis, frac in sources if axis == "retention_fraction_q"), None)
        for w in item["weeks"]:
            i = w["week"]
            valid = w["valid_count"]
            total = 672*(n-b)
            missing = total-valid
            unscored = w["flagged_count"]-w["flagged_valid"]
            if (w["unretained_count"] != total or not 0 <= unscored <= missing
                    or valid != w["flagged_valid"] + w["unflagged_valid"]):
                raise ValueError("different unretained scoring or missing-target support")
            # Adding sites removes entire columns from the same raw mask:
            # neither observed nor missing nonretained counts can increase.
            if i in previous and (valid > previous[i][0] or missing > previous[i][1]):
                raise ValueError("non-nested weekly support across prefixes")
            previous[i] = valid, missing
            rows.append(dict(w, budget=b, sources=item["sources"], common_fraction=common,
                             week_start=(start+timedelta(weeks=i-1)).isoformat(),
                             missing_count=missing, unscored_flags=unscored,
                             valid_coverage=valid/total, contrast=_contrast(w)))
    return dict(view=fold, task_id=summary["scheduler_task_id"], node=summary["node"],
                budget_count=len(grid), budget_weeks=len(rows),
                common_budget_weeks=sum(r["common_fraction"] is not None for r in rows),
                counts=dict(Counter(r["contrast"] for r in rows)), rows=rows)


def joint(summaries):
    """Keep fold-specific axes and denominators. Never align cases by station count."""
    if set(summaries) != set(prefixes.FOLDS):
        raise ValueError("both M25 internal forward folds required")
    folds = {key: validate(summaries[key], key) for key in prefixes.FOLDS}
    weeks = {r["week_start"] for f in folds.values() for r in f["rows"]}
    totals = {key: sum(f[key] for f in folds.values())
              for key in ("budget_count", "budget_weeks", "common_budget_weeks")}
    if (len(weeks) != 4 or len({f["task_id"] for f in folds.values()}) != 2
            or (totals["budget_count"], totals["budget_weeks"], totals["common_budget_weeks"]) != (31, 62, 32)):
        raise ValueError("incomplete or duplicated fold coverage")
    return dict(**totals, week_starts=sorted(weeks), folds=folds)
