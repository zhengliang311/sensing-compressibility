"""EPA deterministic placements: one two-sided family, pooled model MSE.

Caller binds the reviewed owner map, day-aligned model SSEs and equal raw
counts across all owners. No reference-model SSE or new fault generation.
The original EPA day sampler supplies weights; only the general two-sided
max-statistic function (not its EEA calendar) is reused.
"""
import math

import numpy as np


TOTALS = {"L1__full_training": (628980,110248), "L2__full_training": (2561885,328882)}
VIEWS = ("all_network","fixed_sentinel")
ENDPOINTS = ("position_gain","degradation_difference")


def _family(cells, counts, weights, simultaneous, rank):
    """One column per distinct non-structural contrast; restore all nominal rows."""
    rows, columns, lookup = [], [], {}
    usable = {case:(weights @ n > 0).all(axis=0) for case,n in counts.items()}
    for cell in cells:
        case = cell["case"]
        budget = cell["budget"]
        base = {key:cell[key] for key in ("case","arm","budget","family","percent","failed_count")}
        base["realized_fraction"] = cell["failed_count"]/budget
        base["structural"] = cell["structural"]
        for j,view in enumerate(VIEWS):
            n = counts[case][:,j]
            denominator = int(n.sum())
            m0,c0,mf,cf = (cell[key][:,j] for key in ("m0","c0","mf","cf"))
            if denominator <= 0:
                raise ValueError("no original scoring population")
            totals = [float(x.sum())/denominator for x in (m0,c0,mf,cf)]
            errors = dict(zip(("primary_normal","control_normal","primary_fault","control_fault"),totals))
            rmse = {key:math.sqrt(loss) for key,loss in errors.items()}
            change = {arm:rmse[arm+"_fault"]-rmse[arm+"_normal"] for arm in ("primary","control")}
            for endpoint in ENDPOINTS:
                # Paired differences of totals, divided once by the common count.
                left,right = (mf,cf) if endpoint=="position_gain" else (mf-m0,cf-c0)
                position = len(rows)
                key = (case,cell["arm"],budget,cell["family"],view,endpoint)
                full_key = (*key,cell["percent"])
                if full_key in lookup:
                    raise ValueError("duplicate nominal comparison")
                lookup[full_key] = position
                row = dict(base,coordinate=position,view=view,endpoint=endpoint,count=denominator,
                           mse=errors,rmse=rmse,rmse_increment=change,normal_position_gain=totals[1]-totals[0],
                           point=float((right-left).sum())/denominator,alias_of=None,
                           bootstrap_sd=None,lower=None,upper=None,undefined_reason=None)
                if cell["structural"]:
                    if not np.array_equal(mf,cf) or not np.array_equal(m0,c0):
                        raise ValueError("structural alias differs")
                    row["undefined_reason"]="structural_zero"
                elif cell["alias_of"] is not None:
                    owner = lookup[(*key,cell["alias_of"])]
                    if owner>=position or rows[owner]["alias_of"] is not None or rows[owner]["mse"]!=errors:
                        raise ValueError("condition alias is not an equal direct reference")
                    row["alias_of"]=owner
                elif not usable[case][j]:
                    row["undefined_reason"]="no_resampled_denominator"
                else:
                    columns.append((position,left,right,n))
                rows.append(row)
    critical = None
    if columns:
        left,right,n = (np.column_stack([c[j] for c in columns]) for j in (1,2,3))
        point,sd,varying,critical = simultaneous(left,right,n,weights,rank)
        for (index,*_),value,scale,ok in zip(columns,point,sd,varying,strict=True):
            row = rows[index]
            row["point"] = float(value)
            if ok:
                row.update(bootstrap_sd=float(scale),lower=float(value-critical*scale),
                           upper=float(value+critical*scale))
            else:
                row["undefined_reason"]="zero_bootstrap_sd"
    for row in rows:
        if row["alias_of"] is not None:
            direct=rows[row["alias_of"]]
            for name in ("point","bootstrap_sd","lower","upper","undefined_reason"):
                row[name]=direct[name]
    return critical,rows


def infer(panels, assemble, day_math, simultaneous):
    """panels[case] = (owner_map, normal_daily, fault_daily, common_valid_count).

    Use only after both daily panels and their source identities are accepted.
    """
    if (set(panels)!=set(TOTALS) or
            (day_math.REPLICATES,day_math.SEED,tuple(day_math.QUARTER_DAYS),tuple(day_math.BLOCK_DAYS))
            !=(9999,20261109,(90,91,92,92),(28,21,21,35))):
        raise ValueError("need the two original scales and joint EPA calendar")
    cells,counts=[],{}
    for case,totals in TOTALS.items():
        mapping,normal,faults,n = panels[case]
        if (mapping["case"]!=case or tuple(mapping["views"])!=VIEWS or n.shape!=(365,2)
                or tuple(n.sum(axis=0))!=totals):
            raise ValueError("wrong case, views or valid counts")
        assembled = assemble(mapping,normal,faults,n)
        if len(assembled)!=(264 if case=="L1__full_training" else 176):
            raise ValueError("incomplete deterministic comparison panel")
        cells.extend(assembled)
        counts[case]=n
    weights = np.empty((9999,365),dtype=float)
    for i in range(9999):
        weights[i]=np.bincount(day_math.day_indices(i),minlength=365)
    critical,rows = _family(cells,counts,weights,simultaneous,9500)
    full = sum(row["structural"] for row in rows)
    if full!=160 or len(rows)-full!=1600:
        raise ValueError("joint family or full-set coverage incomplete")
    return dict(two_sided_confidence=0.95,critical_order=9500,critical=critical,
                nominal_contrasts=1600,structural_zeros=full,
                condition_aliases=sum(row["alias_of"] is not None for row in rows),
                distinct_estimable=sum(row["alias_of"] is None and row["lower"] is not None for row in rows),
                rows=rows)
