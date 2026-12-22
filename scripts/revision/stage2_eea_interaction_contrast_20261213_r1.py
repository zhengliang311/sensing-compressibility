"""EEA retrospective placement x decoder interaction. Pure arithmetic, no file I/O.

The caller verifies original publications, fit/owner decisions and hourly physical
axes. For each decoder yield 1236 nominal cells in original placement/budget
order, including aliases. Each cell carries coordinate_key, owner_key and
selected_rows from its placement ledger and the two-column daily arrays in
VIEWS order (resolve owner columns first). Pass the original EEA placement
inference module, not its work order. Never infer on a partial family.
"""
from math import isfinite, sqrt

import numpy as np


BUDGETS = (3,7,15,22,29,44,52,73,77,102,103,129)
VIEWS = ("all_network","fixed_sentinel")
PRIMARY = "multilayer_informed_primary"
CONTROLS = ("physical_degree","spatial_coverage","physical_only_QR","uniform_random_mean")
RANDOM = tuple(f"uniform_random_{i:02d}" for i in range(99))
ORDERS = (PRIMARY,*CONTROLS[:3],*RANDOM)
DAYS = np.arange(1640995200000000,1672531200000000,86400000000,dtype=np.int64)
TOTALS = (1259446,129892)
QUARTERS,BLOCK,REPLICATES,SEED,RANK = (90,91,92,92),14,9999,20261120,9500


def _counts(orders,sentinels,sample_mask,tikhonov_mask):
    # In both existing services the raw-valid mask, restricted to each
    # retained prefix, is exactly the decoder input availability mask.
    fixed = list(sentinels)
    if (len(fixed)!=15 or set(orders)!=set(ORDERS)
            or any(sorted(list(order)+fixed)!=list(range(146)) for order in orders.values())):
        raise ValueError("original 131 candidates and 15 fixed sentinels required")
    if (sample_mask.shape!=(8760,146) or sample_mask.dtype!=np.bool_ or tikhonov_mask.dtype!=np.bool_
            or not np.array_equal(sample_mask,tikhonov_mask)):
        raise ValueError("different hourly target or retained-input availability")
    common = np.column_stack([x.reshape(365,24,-1).sum(axis=(1,2),dtype=np.int64)
                              for x in (sample_mask,sample_mask[:,fixed])])
    if tuple(common.sum(axis=0))!=TOTALS:
        raise ValueError("original EEA denominators required")
    return common


def _cell(row,key,owner,prefix,common):
    if (row["coordinate_key"]!=key or row["owner_key"]!=owner or list(row["selected_rows"])!=prefix
            or tuple(row["views"])!=VIEWS or row["day_start_us"].dtype!=np.int64
            or not np.array_equal(row["day_start_us"],DAYS)
            or row["valid_count"].dtype!=np.int64 or not np.array_equal(row["valid_count"],common)):
        raise ValueError("misaligned prefix, owner, day or target count: "+key)
    pair = row["model_sse"],row["matched_reference_sse"]
    for x in pair:
        if (x.shape!=common.shape or x.dtype!=np.float64 or not np.isfinite(x).all()
                or np.any(x<0) or np.any(x[common==0]!=0)):
            raise ValueError("invalid daily SSE: "+key)
    return pair


def _panel(orders,common,sample,tikhonov):
    first,losses = {},{}
    coords = ((o,k) for o in ORDERS for k in BUDGETS)
    for (o,k),a,b in zip(coords,sample,tikhonov,strict=True):
        key = f"eea_l0/{o}/k{k}"
        prefix = list(orders[o][:k])
        identity = tuple(sorted(prefix))
        owner = first[identity][0] if identity in first else key
        s,sref = _cell(a,key,owner,prefix,common)
        t,tref = _cell(b,key,owner,prefix,common)
        if not np.allclose(sref,tref,rtol=1e-12,atol=1e-8):
            raise ValueError("different matched references within placement: "+key)
        if owner==key:
            first[identity] = (key,s,t,sref,tref)
        elif any(not np.array_equal(x,y) for x,y in zip((s,t,sref,tref),first[identity][1:])):
            raise ValueError("exact-set alias losses differ: "+key)
        losses[o,k] = (owner,s,t)
    return losses


def _equal_mean(values):
    # Count each nominal order once, not each unique owner. Preserve exact
    # constant coordinates rather than introducing a summation artifact.
    stack = np.stack(values)
    return np.where(np.all(stack==stack[0],axis=0),stack[0],stack.mean(axis=0))


def infer(orders,sentinel_rows,sample_mask,tikhonov_mask,sample,tikhonov,placement_math):
    """Return (96 records, common critical value); losses in (ug/m3)^2, RMSE in ug/m3."""
    common = _counts(orders,sentinel_rows,sample_mask,tikhonov_mask)
    losses = _panel(orders,common,sample,tikhonov)
    coords,columns = [],[]
    for control in CONTROLS:
        for k in BUDGETS:
            primary,sp,tp = losses[PRIMARY,k]
            if control==CONTROLS[-1]:
                owners,left,right = zip(*(losses[o,k] for o in RANDOM))
                identical = all(o==primary for o in owners)
                sc,tc = _equal_mean(left),_equal_mean(right)
            else:
                owner,sc,tc = losses[control,k]
                identical = owner==primary
            coords.extend((control,k,view,identical) for view in VIEWS)
            columns.append((sp,sc,tp,tc,common))
    sp,sc,tp,tc,count = (np.column_stack(parts) for parts in zip(*columns))
    weights = placement_math.common_draw_weights(quarter_days=QUARTERS,length=BLOCK,
                                                  replicates=REPLICATES,seed=SEED)
    # Existing simultaneous(left,right,...) uses right - left and one
    # resampled pooled count per draw/column, with ddof=1 and exact rank.
    point,sd,variable,critical = placement_math.simultaneous(tc-tp,sc-sp,count,weights,RANK)
    denom = count.sum(axis=0)
    mse = np.array([x.sum(axis=0)/denom for x in (sp,sc,tp,tc)])
    rows = []
    for j,(control,k,view,identical) in enumerate(coords):
        a,b,c,d = map(float,mse[:,j])
        ps,pt,value = b-a,d-c,float(point[j])
        # Compare both pooled identities to the daily signed contrast. This
        # bound covers rounding in the 365 nonnegative sums, not an SD floor.
        rounding = np.finfo(float).eps*(len(DAYS)+12)*(a+b+c+d)
        if (not isfinite(rounding) or abs(value-(ps-pt))>rounding or abs(value-((b-d)-(a-c)))>rounding):
            raise ValueError("four-cell identities disagree")
        scale = float(sd[j]) if variable[j] else 0.
        if identical:
            if variable[j] or value!=0:
                raise ValueError("identical source sets yielded nonzero loss contrast")
            lo = hi = 0.
            status,direction = "structural_zero","identical_retained_set"
        elif variable[j]:
            lo,hi = value-critical*scale,value+critical*scale
            if not isfinite(lo) or not isfinite(hi):
                raise ValueError("nonfinite simultaneous bounds")
            status = "estimated"
            direction = "positive" if lo>0 else "negative" if hi<0 else "includes_zero"
        else:
            lo = hi = None
            status,direction = "unavailable_zero_variance","unavailable"
        rows.append(dict(control=control,budget=k,view=view,source_set_identical=identical,
            sample_primary_mse=a,sample_control_mse=b,tikhonov_primary_mse=c,tikhonov_control_mse=d,
            sample_primary_rmse=sqrt(a),sample_control_rmse=sqrt(b),
            tikhonov_primary_rmse=sqrt(c),tikhonov_control_rmse=sqrt(d),
            placement_sample=ps,placement_tikhonov=pt,interaction=value,bootstrap_sd=scale,
            simultaneous_lower=lo,simultaneous_upper=hi,interval_status=status,classification=direction))
    return rows,critical
