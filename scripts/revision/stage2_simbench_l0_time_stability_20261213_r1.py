"""Descriptive validation segments for accepted SimBench voltage contrasts.

Pure compute-node arithmetic. The caller binds the original files and admissions.
No refit, prediction, inference, selection or future observations.
"""
from math import fsum, isclose

import numpy as np


BUDGETS = [39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359]
ARMS = ("multilayer_informed_primary","physical_degree")
VIEWS = ("all_network","fixed_sentinel")
N, FIXED, ROWS = 1942, 195, 3514
FIRST, LAST, STEP = 1470580200000000, 1473741900000000, 900_000_000
BLOCKS = ((0,672),(672,1344),(1344,2016),(2016,2688),(2688,3360),(3360,3514))
METRIC = "physical_degree_minus_multilayer_MSE_pu_squared"


def _axes(timestamps, truth, ids, partition, placement):
    if (timestamps.dtype!=np.int64 or not np.array_equal(timestamps,np.arange(FIRST,LAST+1,STEP))
            or truth.shape!=(ROWS,N) or truth.dtype!=np.float64 or not np.isfinite(truth).all()):
        raise ValueError("original all-finite validation calendar and voltage required")
    fixed = placement["fixed_sentinel_rows"]
    candidate = placement["candidate_rows"]
    orders = placement["orders"]
    p = partition["summary"]
    if (ids.shape!=(N,) or ids.dtype!=np.int64 or not np.all(ids[1:]>ids[:-1])
            or ids.tolist()!=placement["physical_node_ids"] or len(fixed)!=FIXED
            or sorted(candidate+fixed)!=list(range(N)) or fixed!=p["fixed_sentinel_row_positions"]
            or ids[fixed].tolist()!=p["fixed_sentinel_physical_ids"]
            or orders[ARMS[0]]!=candidate or sorted(orders[ARMS[1]])!=sorted(candidate)):
        raise ValueError("physical axis, fixed sentinels or candidate orders differ")
    return fixed, orders


def _block_sse(truth, prediction, selected, fixed):
    if prediction.shape!=truth.shape or prediction.dtype!=np.float64:
        raise ValueError("stored voltage prediction differs")
    result = np.empty((len(BLOCKS),2),dtype=np.float64)
    for j,(start,stop) in enumerate(BLOCKS):
        block = prediction[start:stop]
        if not np.isfinite(block).all():
            raise ValueError("incomplete prediction before matched scoring")
        # matched_information_arrays copies observed retained truth into the
        # model before scoring. This original all-true mask makes its error zero.
        squared = block-truth[start:stop]
        squared[:,selected] = 0.
        np.square(squared,out=squared)
        result[j] = squared.sum(),squared[:,fixed].sum()
    return result


def _arm(truth, ids, fixed, selected, score, prediction, parent):
    k = parent["budget"]
    if ((score["case"],score["budget"],score["unit"])!=("simbench_l0",k,"voltage_pu")
            or score["selected_physical_ids"]!=ids[selected].tolist()
            or score["fixed_sentinel_physical_ids"]!=ids[fixed].tolist()
            or [s["physical_id"] for s in score["sites"]]!=ids.tolist()
            or any(s["observed_count"]!=ROWS for s in score["sites"])):
        raise ValueError("saved score axis or retained physical IDs differ")
    result = _block_sse(truth,prediction,selected,fixed)
    for i,(view,width) in enumerate(zip(VIEWS,(N,FIXED))):
        original = parent["views"][view]
        saved = score["views"][view]
        if (saved["target_observation_count"]!=original["target_observation_count"]
                or original["target_observation_count"]!=ROWS*width
                or saved["sum_squared_error"]!=original["sum_squared_error"]
                or not isclose(fsum(result[:,i]),original["sum_squared_error"],rel_tol=1e-12)):
            raise ValueError(f"segment SSE or count differs from original {k}/{view}")
    return result


def _contrasts(primary, degree, width):
    counts = [(b-a)*width for a,b in BLOCKS]
    gains = [(d-m)/n for m,d,n in zip(primary,degree,counts,strict=True)]
    omitted = []
    for i,n in enumerate(counts):
        m = fsum(x for j,x in enumerate(primary) if i!=j)
        d = fsum(x for j,x in enumerate(degree) if i!=j)
        omitted.append((d-m)/(sum(counts)-n))
    return dict(weeks=gains[:5],remainder=gains[5],omit=omitted)


def analyze(timestamps, truth, physical_ids, partition, placement, primary, degree, points, records):
    """Use t30949 complete, t46059 placement_orders and the three curve summaries.

    records yields (primary score, primary prediction, degree score, degree
    prediction) for each original budget, in order. Arrays stay read-only.
    omit[i] drops segment i; index 5 drops only the 154-row remainder.
    """
    for report,task in zip((partition,placement,primary,degree,points),
                           ("t30949","t46059","t30954","t46071","t46076")):
        if (report["case"],report["scheduler_task_id"])!=("simbench_l0",task):
            raise ValueError("unexpected original identity")
    if (points["metric"]!=METRIC or placement["budgets"]!=BUDGETS
            or [(r["budget"],r["view"]) for r in points["primary_views"]]!=
               [(k,v) for k in BUDGETS for v in VIEWS]):
        raise ValueError("original degree-minus-multilayer grid required")
    fixed,orders = _axes(timestamps,truth,physical_ids,partition,placement)
    result = []
    for k,m,d,record in zip(BUDGETS,primary["results"],degree["results"],records,strict=True):
        ms,mp,ds,dp = record
        a,b = (orders[arm][:k] for arm in ARMS)
        common = len(set(a).intersection(b))
        if (m["budget"]!=k or d["budget"]!=k or common==k or d["owner"]!=ARMS[1]
                or d["status"]!="new_degree"):
            raise ValueError("original two non-alias prediction owners required")
        left = _arm(truth,physical_ids,fixed,a,ms,mp,m)
        right = _arm(truth,physical_ids,fixed,b,ds,dp,d)
        for i,(view,width) in enumerate(zip(VIEWS,(N,FIXED))):
            p = points["primary_views"][len(result)]
            gain = (d["views"][view]["sum_squared_error"]-m["views"][view]["sum_squared_error"])/(ROWS*width)
            if (p["n"]!=ROWS*width or p["common_retained"]!=common
                    or p["exact_set_alias"] is not False or p["position_gain_mse"]!=gain):
                raise ValueError("signed pooled point differs from t46076")
            result.append(dict(budget=k,view=view,**_contrasts(left[:,i],right[:,i],width)))
    return dict(metric=METRIC,segment_rows=[b-a for a,b in BLOCKS],contrasts=result)
