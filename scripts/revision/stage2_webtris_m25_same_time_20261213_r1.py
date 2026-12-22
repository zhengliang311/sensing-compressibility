"""Retrospective, paired training changes at M25 station 5622; no I/O or fit.

Only original t46075 tables in producer row order. A caller must bind that
provenance: ordinal and nested-mask checks cannot recover missing timestamps.
"""
import numpy as np


BUDGETS = (15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520)
COST = (4,10,22,26,32,40,43,52,52,58,73,79,125,125,175,182)
REFERENCE, FOCUS = 372,(492,520)
TERMS = ("4212","508","3802","all_other_available")
N,WEEK = 4032,672
ROLES = ("local_pattern","pattern_backward_forward","gain_l1","named_available","signed_terms","fitted_log")


def _check(original,tables):
    if ((original["scheduler_task_id"],original["node"],original["case"],original["target"],
         original["fit_task"],original["profile_task"],original["calendar"],original["weeks"],
         original["rows_per_week"],original["term_order"],original["budgets"]) !=
            ("t46075","node002","webtris_l0","5622","t30921","t46062",["2024-01-01","2024-02-12"],
             6,WEEK,list(TERMS),list(BUDGETS))
            or original["all_probes_observed_each_row"] is not True or original["validation_or_future_read"]
            or original["fit_updated"] or any(original[k] for k in ("empty_rows","excluded_rows","nonfinite_rows"))
            or (len(original["costs"]),len(original["cells"]),len(original["reference"]))!=(16,96,6)
            or set(tables)!=set(BUDGETS)):
        raise ValueError("wrong training source or scope")
    prior = []
    for w,(week,n,missing,lo,hi) in enumerate(original["reference"]):
        if ((week,n,missing)!=(w+1,WEEK*w,0 if w else WEEK)
                or (not w and (lo,hi)!=(None,None)) or (w and not 0<=lo<=hi)):
            raise ValueError("wrong earlier-week reference")
        prior.append((lo,hi))
    previous = None
    for i,k in enumerate(BUDGETS):
        labels,errors,gain,used,terms,z = (tables[k][key] for key in ROLES)
        count = COST[i]
        if (labels.shape!=(N,) or labels.dtype.kind!="i" or used.shape!=(N,3) or used.dtype!=np.bool_
                or any(x.shape!=shape or x.dtype!=np.float64 or not np.isfinite(x).all()
                       for x,shape in ((errors,(count,2)),(gain,(N,)),(terms,(N,4)),(z,(N,))))):
            raise ValueError(f"k={k}: wrong training table axes or values")
        groups,first = np.unique(labels,return_index=True)
        # Every larger retained mask restricts to exactly one preceding prefix mask.
        if (not np.array_equal(groups,np.arange(count)) or np.any(gain<0)
                or not np.array_equal(gain[first[labels]],gain)
                or (previous is not None and not np.array_equal(previous[first[labels]],previous))):
            raise ValueError(f"k={k}: inconsistent same-row pattern ownership")
        previous = labels
        backward,forward = errors.max(axis=0)
        present = [k>=369,k>=62,k>=492]
        if (np.any(errors<0) or backward>1e-10 or forward>1e-4
                or original["costs"][i]!=[k,sum(COST[:i]),count,backward,forward,*present]
                or np.any(used!=present) or np.any(terms[:,:3][~used]!=0)):
            raise ValueError(f"k={k}: pattern diagnostics or retained terms differ")
        for w,(lo,hi) in enumerate(prior):
            block = slice(w*WEEK,(w+1)*WEEK)
            g,v = gain[block],z[block]
            below,above = (int((v<lo).sum()),int((v>hi).sum())) if w else (None,None)
            cell = [k,w+1,float(g.mean()),float(g.max()),float(v.min()),float(v.max()),
                    below,above,*terms[block].sum(axis=0).tolist()]
            if original["cells"][6*i+w]!=cell:
                raise ValueError(f"k={k} week={w+1}: stored weekly summary differs")


def _allowance(k,gain):
    # Consistency screen, not a new solver tolerance. Nonnegative finite float64
    # counts give 0 <= log1p < 710. Training observed-mean centering and mean /
    # forward filling keep the centered coordinate and fitted mean within ±1024.
    # Thus 2048 * ||b||_1 bounds the absolute product mass conservatively,
    # including cancellation within "others". The producer used 2*k+4 or fewer
    # eps units times that mass; allow 12 more for the four-term sum, intercept
    # additions, differences, and rounding of the scale. The true mass and
    # individual products were not stored; this cannot certify the original dot.
    return np.finfo(np.float64).eps*(2*k+16)*2048*(1.+gain)


def compare(original,tables):
    """Return a compact summary and three server-only arrays (in BUDGETS/FOCUS order)."""
    _check(original,tables)
    ref = tables[REFERENCE]
    allowance = _allowance(REFERENCE,ref["gain_l1"])
    residual = np.empty((len(BUDGETS),N))
    focus = np.empty((len(FOCUS),N,4))
    rows,ties,probes = [],[],[]
    largest_bound = 0.
    for i,k in enumerate(BUDGETS):
        table = tables[k]
        with np.errstate(over="raise",invalid="raise"):
            change = table["fitted_log"]-ref["fitted_log"]
            difference = table["signed_terms"]-ref["signed_terms"]
            residual[i] = change-difference.sum(axis=1)
            limit = _allowance(k,table["gain_l1"])+allowance
        bad = np.flatnonzero(np.abs(residual[i])>limit)
        if len(bad):
            t = int(bad[0])
            raise ValueError(f"k={k} row={t}: signed closure residual {residual[i,t]} exceeds {limit[t]}")
        largest_bound = max(largest_bound,float(limit.max()))
        if k in FOCUS:
            focus[FOCUS.index(k)] = difference
        for w in range(7):
            start,stop = ((w-1)*WEEK,w*WEEK) if w else (0,N)
            values = change[start:stop]
            row = [k,w,int((values>0).sum()),int((values==0).sum()),int((values<0).sum())]
            for side,extreme in ((-1,values.min()),(1,values.max())):
                ids = start+np.flatnonzero(values==extreme)
                first = int(ids[0])
                ties.extend((k,w,side,int(t)) for t in ids)
                row.extend([float(extreme),first,len(ids)])
                if k in FOCUS:
                    probes.append([k,w,side,first,*difference[first].tolist()])
            rows.append(row)
    report = dict(source="t46075",target="5622",budgets=list(BUDGETS),reference=REFERENCE,focus=list(FOCUS),
                  term_order=list(TERMS),coordinate="fitted_log_k_minus_fitted_log_372",
                  week_zero="all_six_weeks",row_origin=0,minimum_side=-1,maximum_side=1,
                  columns=["budget","week","positive","zero","negative","min","min_first","min_n",
                           "max","max_first","max_n"],cells=rows,
                  focus_columns=["budget","week","side","first",*TERMS],focus_changes=probes,
                  tie_columns=["budget","week","side","row"],tie_count=len(ties),
                  maximum_absolute_residual=float(np.abs(residual).max()),maximum_screen_bound=largest_bound,
                  weekly_cells_checked=96,patterns_checked=sum(COST),fit_updated=False,
                  validation_or_future_read=False,scientific_acceptance=False)
    return report,dict(closure_residual=residual,focus_term_differences=focus,ties=np.asarray(ties,dtype=np.int64))
