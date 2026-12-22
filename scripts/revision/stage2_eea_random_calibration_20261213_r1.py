"""Training-only EEA uniform_random_00 pilot. No I/O or scheduler entry.

The caller binds the accepted t46060 summary and deterministic join, imports
the installed t46070 adapter, and supplies its load_modules() result and the
original calibration.read_context(). Full curves remain on the compute node.
"""
from copy import copy

import numpy as np


NAME = "stage2_eea_random_calibration_20261213_r1"
CASE,SHARD,TASK = "eea_l0","random00_10","t46060"
ORDERS = tuple(f"uniform_random_{i:02d}" for i in range(11))
PILOT = ORDERS[0]
GRID = (3,7,15,22,29,44,52,73,77,102,103,129)
PILOT_PEAKS = [7,44,107,149,296,697,919,1398,1559,2617,2647,3433]
PILOT_COST,SHARD_COST = 288183,3154291
PROFILE = "stage2_eea_cross_pattern_worker_20261213_r1"
ADAPTER = "stage2_eea_controls_calibration_20261213_r1"


def source_inputs(adapter,original_calibration):
    """Retain the original training dependencies; replace the three profile roles."""
    if (adapter.NAME,adapter.PROFILE,adapter.GRID,original_calibration.NAME)!=(ADAPTER,PROFILE,GRID,adapter.CAL):
        raise ValueError("original EEA calibration adapter required")
    rows = adapter.source_inputs(original_calibration)
    path = adapter.ROOT/"code_snapshots"/"stage2_eea_controls_calibration_worker_20261213_r1"/(ADAPTER+".py")
    rows["control_adapter"] = dict(path=str(path),max_bytes=9072,existing_observed_size=9072)
    base = adapter.ROOT/"data"/PROFILE/CASE/SHARD
    rows["profile_complete"] = dict(path=str(base/"complete.json"),max_bytes=2712,existing_observed_size=2712)
    # The random group stores 528 annual cells and 132 costs, not 144 and 36.
    for role,limit in (("years",256*1024),("costs",64*1024)):
        rows[role] = dict(path=str(base/(role+".json")),max_bytes=limit)
    return rows


def bind_costs(patterns,profile,years,costs):
    """Check the entire t46060 ledger, returning only the 12 pilot charges."""
    fixed = dict(schema=PROFILE,state="EEA_CONTROL_MASK_PROFILE_ONLY",case=CASE,shard=SHARD,
        scheduler_task_id=TASK,node="node003",placement_task="t30979",orders=list(ORDERS),
        budgets=list(GRID),training_rows=35064,annual_counts=list(patterns.YEAR_COUNTS),pattern_limit=4096,
        placement_budgets=132,training_year_cells=528,within_mask_limits=132,blocked=0,
        eligible_seven_lambda_factorizations=SHARD_COST,primary_profiled=False,
        calibration_performed=False,validation_or_future_read=False)
    if (any(profile[k]!=v for k,v in fixed.items()) or len(years)!=528 or len(costs)!=132
            or [r["order"] for r in profile["by_order"]]!=list(ORDERS)):
        raise ValueError("original t46060 random00_10 profile required")
    pilot,total = {},0
    for i,order in enumerate(ORDERS):
        peaks,charge = [],0
        for j,k in enumerate(GRID):
            index = i*len(GRID)+j
            annual,nonempty,empty,peak = [],[],0,0
            for row,(label,a,b),n in zip(years[4*index:4*index+4],patterns.BLOCKS,patterns.YEAR_COUNTS,strict=True):
                num,none = row["availability_patterns"],row["empty_input_rows"]
                kept,count = row["selected_observed_count"],row["unretained_scored_count"]
                solves = num-int(none>0)
                if ((row["order_name"],row["budget"],row["year"],row["rows"])!=(order,k,label,b-a)
                        or row["pattern_limit"]!=4096 or row["within_pattern_limit"] is not True
                        or not 1<=num<=4096 or not 0<=none<=b-a
                        or row["nonempty_factorizations_per_lambda"]!=solves
                        or kept+count!=n or not 0<count<=(146-k)*(b-a) or not 0<kept<=k*(b-a-none)):
                    raise ValueError(f"annual profile differs: {order}/{k}/{label}")
                annual.append(count)
                nonempty.append(solves)
                peak = max(peak,num)
                empty += none
            cost = 7*sum(nonempty)
            wanted = dict(order_name=order,budget=k,within_all_year_limits=True,blocked_years=[],
                maximum_year_patterns=peak,total_empty_input_rows=empty,
                pooled_unretained_scored_count=sum(annual),seven_lambda_factorization_coordinates=cost)
            if any(costs[index][key]!=value for key,value in wanted.items()):
                raise ValueError(f"stored training cost differs: {order}/{k}")
            peaks.append(peak)
            charge += cost
            if order==PILOT:
                pilot[k] = dict(annual_counts=annual,annual_nonempty_patterns=nonempty,
                                maximum_year_patterns=peak,seven_lambda_factorization_coordinates=cost)
        summary = profile["by_order"][i]
        if (summary["maximum_patterns"]!=peaks or summary["blocked_budgets"] or summary["eligible_cost"]!=charge
                or order==PILOT and (charge!=PILOT_COST or peaks!=PILOT_PEAKS)):
            raise ValueError("order charge or peak differs: "+order)
        total += charge
    if total!=SHARD_COST:
        raise ValueError("t46060 cost differs")
    return pilot


def _calibrate(adapter,modules,context,ranking,charges):
    """One shared read-only training context, twelve independent parameter choices."""
    original = context.complete_ranking
    if (ranking.shape!=(146,) or ranking.dtype!=np.int64
            or not np.array_equal(np.sort(ranking[:131]),np.sort(original[:131]))
            or not np.array_equal(ranking[131:],original[131:])):
        raise ValueError("candidate permutation or original sentinel tail differs")
    fit = copy(context)
    fit.complete_ranking = ranking
    # All unretained originally observed sites, including the fixed sentinels.
    by_year = []
    for fold in fit.training_tuning_folds:
        observed = fit.training_observation_mask[fold.row_indices].sum(axis=0,dtype=np.int64)
        by_year.append(observed.sum()-np.cumsum(observed[ranking]))
    for k in GRID:
        if [int(n[k-1]) for n in by_year]!=charges[k]["annual_counts"]:
            raise ValueError(f"pilot unretained training counts differ at {k}")
    results = []
    for k in GRID:
        curve = modules.calibration.calibrate_budget(fit,k,core=modules.core)
        adapter.check_curve(curve,charges[k]["annual_counts"])
        prefix = ranking[:k]
        results.append(dict(**curve,coordinate_key=f"{CASE}/{PILOT}/k{k}",
                            selected_rows=prefix.tolist(),selected_physical_ids=fit.node_ids[prefix].tolist(),
                            training_profile=charges[k]))
    return results


def compute(adapter,modules,context,sentinels,placement_complete,placement_orders,profile,years,costs):
    """Derive the pilot prefix from accepted t30979 orders, never from a seed."""
    patterns = modules.patterns
    charges = bind_costs(patterns,profile,years,costs)
    if (tuple(context.lambda_grid)!=adapter.LAMBDAS or modules.calibration.BUDGETS!=GRID
            or context.training_observation_mask.shape!=(35064,146)
            or tuple(int(context.training_observation_mask[a:b].sum())
                     for _,a,b in patterns.BLOCKS)!=patterns.YEAR_COUNTS):
        raise ValueError("original EEA training axes or parameter grid differ")
    rankings = patterns.bind_rankings(modules.binder,context.complete_ranking,context.node_ids,
                                      sentinels,placement_complete,placement_orders)
    # bind_rankings checks all 103 orders for aliases before returning controls.
    rank = rankings[PILOT]
    results = _calibrate(adapter,modules,context,rank,charges)
    return dict(case=CASE,order_name=PILOT,profile_task=TASK,profile_shard=SHARD,placement_task="t30979",
                partition_task="t30932",graph_task="t7273",budgets=list(GRID),fixed_sentinel_rows=sentinels.tolist(),
                complete_ranking=rank.tolist(),seven_lambda_factorization_coordinates=PILOT_COST,
                lambda_coordinates=84,training_block_coordinates=336,results=results,
                graph_preprocessing_or_ranking_refit=False,validation_or_future_read=False,
                independent_generalization_evidence=False)
