"""WebTRIS M25 primary error by report week, from t30982 daily statistics.

Pass the original fixed-window analysis module as window. No file I/O, refitting,
new predictions, random-placement aggregation, resampling or selection.
"""
from math import fsum, isclose, isfinite, sqrt

WINDOW = "stage2_webtris_matched_placement_window_analysis_20261125_r1"
DIAGNOSIS = "logs/stage2_webtris_saved_output_formula_diagnostic_20261113_r1_result_acceptance.json"
WEEKS = ((0, 7), (7, 14), (14, 21))
CHANGES = ((369, 372), (372, 492), (492, 520), (372, 520))
WEEK_FIELDS = ["budget", "view", "week", "valid_count", "SSE", "RMSE", "MSE_contribution_21d",
               "fraction_of_21d_SSE", "peak_SSE_day_indices", "single_day_share_of_week_SSE",
               "max_abs_error_lower", "max_abs_error_upper"]


def source_inputs(window):
    """Only the deterministic producer, not any of the nine random-placement blocks."""
    if window.NAME != WINDOW or tuple(window.GROUPS[0][:4]) != ("deterministic",0,"t30982","node004"):
        raise ValueError("wrong WebTRIS source")
    return {k:v for k,v in window.source_inputs().items() if k.startswith("deterministic/")}


def _bounds(loss, count, budget, view, start, stop):
    """Bound a native station-by-interval maximum, not the maximum daily total.

    Fixed sentinels are part of the full network. At most 96*(668-budget)
    other observations per day can have nonzero error: observed retained values
    were copied, but still count towards the original scoring denominator.
    """
    lower = upper = 0.
    for d in range(start, stop):
        all_n, sentinel_n = map(int,count[d])
        total, sentinel = map(float,loss[d])
        other = total - sentinel
        if (not 0 <= sentinel_n <= 75*96 or not 0 <= all_n-sentinel_n <= 668*96
                or other < 0 and not isclose(total,sentinel,rel_tol=1e-12,abs_tol=1e-8)):
            raise ValueError("sentinel counts or loss not nested in network")
        parts = [(sentinel,sentinel_n)]
        if view == "all_network":
            parts.append((max(0.,other), min(all_n-sentinel_n, (668-budget)*96)))
        for mass, capacity in parts:
            if not capacity:
                if mass:
                    raise ValueError("loss without possible observations")
                continue
            lower, upper = max(lower,mass/capacity), max(upper,mass)
    return sqrt(lower), sqrt(upper)


def decompose(window, report, ledger, columns, points, arrays):
    """Input follows the accepted check_block interface; only the primary curve is analysed."""
    source_inputs(window)
    scores, count, _ = window.check_block(window.GROUPS[0],report,ledger,columns,points,arrays)
    # check_block binds the 21 dates, the 16 ordered prefixes, both views, the
    # aligned raw-valid daily counts and each saved column to its pooled total.
    primary = window.PRIMARY
    prefixes = [r["selected_rows"] for r in ledger if r["order_name"] == primary]
    if any(a != b[:len(a)] for a,b in zip(prefixes,prefixes[1:])):
        raise ValueError("primary budget prefixes no longer nested")
    totals = [int(x) for x in count.sum(axis=0)]
    rows, pooled, changes = [], [], []
    for k in window.BUDGETS:
        loss = scores[primary,k]
        for j,view in enumerate(window.VIEWS):
            total = fsum(loss[:,j])
            pooled.append([k,view,total,sqrt(total/totals[j])])
            for w,(start,stop) in enumerate(WEEKS,1):
                daily = loss[start:stop,j]
                n = int(count[start:stop,j].sum())
                mass, peak = fsum(daily), float(max(daily))
                if not n:
                    raise ValueError("week has no targets")
                ties = [start+i for i,x in enumerate(daily) if x==peak] if peak else []
                rows.append([k,view,w,n,mass,sqrt(mass/n),mass/totals[j],mass/total if total else None,
                             ties,peak/mass if mass else None,*_bounds(loss,count,k,view,start,stop)])
    for a,b in CHANGES:
        for j,view in enumerate(window.VIEWS):
            lo,hi = scores[primary,a][:,j],scores[primary,b][:,j]
            parts = [fsum(float(hi[d])-float(lo[d]) for d in range(start,stop))/totals[j]
                     for start,stop in WEEKS]
            delta = (fsum(hi)-fsum(lo))/totals[j]
            tolerance = 1e-8 + 1e-12 * max(fsum(hi),fsum(lo))/totals[j]
            if not isfinite(delta) or abs(fsum(parts)-delta)>tolerance:
                raise ValueError("weekly changes do not recover the full-window MSE difference")
            changes.append([a,b,view,delta,*parts])
    return dict(case=window.CASE, source_task=report["scheduler_task_id"], primary_task=report["primary_task"],
                order=primary, unit=report["unit"], calendar=["2024-02-12","2024-03-04"],
                original_report_days_zero_based_half_open=WEEKS, weeks_one_based=True,
                views=list(window.VIEWS), valid_counts=totals,
                pooled_columns=["budget","view","SSE","RMSE"], pooled=pooled,
                weekly_columns=WEEK_FIELDS, weekly=rows,
                change_columns=["from","to","view","MSE_to_minus_from","week1","week2","week3"],
                changes=changes, prior_diagnostic=DIAGNOSIS,
                scope="Conditional on these 21 report days. Weekly MSE contributions use the full-view 21-day denominator.",
                limits="Daily SSE and counts alone do not identify a station, 15-minute maximum, MAE, error sign or cause. "
                       "Separate diagnosis at station 5622 implicated three intervals on report day 12 (week 2) "
                       "in the 492/520 full-network losses. No event amounts are inferred from reported shares.",
                future_read=False, prediction_recomputed=False, confidence_intervals=False)
