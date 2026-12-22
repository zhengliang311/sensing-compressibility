"""SimBench: decompose the saved degree-minus-multilayer voltage validation points.

No prediction, voltage, fitting, resampling or file access. Positions below
are original row numbers, not bus IDs. All signs refer to SSE_degree - SSE_M.
"""
from math import fsum, isclose, isfinite, sqrt


N, FIXED, ROWS = 1942,195,3514
BUDGETS = [39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359]
ARMS = ("multilayer_informed_primary","physical_degree")
VIEWS = ("all_network","fixed_sentinel")
GROUPS = ("retained_both","retained_multilayer_only","retained_degree_only",
          "unretained_both_non_sentinel","fixed_sentinels")
METRIC = "physical_degree_minus_multilayer_MSE_pu_squared"


def _axis(partition,placement):
    ids = placement["physical_node_ids"]
    fixed,candidates = placement["fixed_sentinel_rows"],placement["candidate_rows"]
    orders,p = placement["orders"],partition["summary"]
    if (len(ids)!=N or ids!=sorted(set(ids)) or len(fixed)!=FIXED
            or sorted(fixed+candidates)!=list(range(N)) or fixed!=p["fixed_sentinel_row_positions"]
            or [ids[i] for i in fixed]!=p["fixed_sentinel_physical_ids"]
            or placement["budgets"]!=BUDGETS or orders[ARMS[0]]!=candidates
            or sorted(orders[ARMS[1]])!=sorted(candidates)):
        raise ValueError("wrong original physical axis, candidates or sentinels")
    return ids,fixed,orders


def _sse(score,parent,k,ids,fixed,selected):
    sites = score["sites"]
    if ((score["case"],score["budget"],score["unit"])!=("simbench_l0",k,"voltage_pu")
            or parent["budget"]!=k or score["selected_physical_ids"]!=[ids[i] for i in selected]
            or score["fixed_sentinel_physical_ids"]!=[ids[i] for i in fixed]
            or [site["physical_id"] for site in sites]!=ids
            or any(site["observed_count"]!=ROWS for site in sites)):
        raise ValueError("budget, physical sites, retained prefix or site coverage differs")
    sse = [site["sum_squared_error"] for site in sites]
    if any(not isfinite(x) or x<0 for x in sse) or any(sse[i]!=0 for i in selected):
        raise ValueError("invalid site loss or nonzero retained-bus error")
    for view,group in zip(VIEWS,(range(N),fixed)):
        saved,original = score["views"][view],parent["views"][view]
        if (saved["target_observation_count"]!=original["target_observation_count"]
                or original["target_observation_count"]!=ROWS*len(group)
                or saved["sum_squared_error"]!=original["sum_squared_error"]
                or not isclose(fsum(sse[i] for i in group),original["sum_squared_error"],rel_tol=1e-12)):
            raise ValueError("per-bus sums or counts differ from original "+view)
    return sse


def _influence(delta):
    """Same omitted bus for both placements; never rerank or change the stored scores."""
    width = len(delta)
    n,omit_n = ROWS*width,ROWS*(width-1)
    total = fsum(delta)
    positive = [d for d in delta if d>0]
    negative = [d for d in delta if d<0]
    maximum = max(map(abs,delta))
    # If one term rounds to the full sum, retain the sign of the small remainder.
    remainder = [(total-d if total!=d else fsum(delta[:i]+delta[i+1:]))/omit_n
                 for i,d in enumerate(delta)]
    sign = lambda x: (x>0)-(x<0)
    return dict(n=n,omit_n=omit_n,position_gain_mse=total/n,
                multilayer_lower=len(positive),degree_lower=len(negative),equal=width-len(positive)-len(negative),
                positive_sse=fsum(positive),negative_sse=fsum(negative),
                largest_absolute_mse=maximum/n,largest_ties=sum(abs(d)==maximum for d in delta),
                omit_min_mse=min(remainder),omit_max_mse=max(remainder),
                omit_sign_changes=sum(sign(v)!=sign(total) for v in remainder),
                strict_reversals=sum(sign(v)*sign(total)<0 for v in remainder))


def analyze(partition,placement,primary,degree,points,records):
    """records yields one (primary score, degree score) pair per original budget."""
    ids,fixed,orders = _axis(partition,placement)
    pooled = points["primary_views"]
    if (points["metric"]!=METRIC or [(r["budget"],r["view"]) for r in pooled]!=
            [(k,v) for k in BUDGETS for v in VIEWS]):
        raise ValueError("original 32 same-budget points required")
    result = []
    for k,m,d,scores in zip(BUDGETS,primary["results"],degree["results"],records,strict=True):
        a,b = (orders[arm][:k] for arm in ARMS)
        left,right = set(a),set(b)
        if left==right or (d["owner"],d["status"])!=(ARMS[1],"new_degree"):
            raise ValueError("expected both original non-alias owners")
        groups = (left&right,left-right,right-left,set(range(N))-left-right-set(fixed),fixed)
        ms,ds = scores
        x,y = _sse(ms,m,k,ids,fixed,a),_sse(ds,d,k,ids,fixed,b)
        delta = [v-u for u,v in zip(x,y)]
        parts = [fsum(delta[i] for i in g)/(ROWS*N) for g in groups]
        views = {}
        for j,(view,values) in enumerate(zip(VIEWS,(delta,[delta[i] for i in fixed]))):
            stats = _influence(values)
            original = pooled[2*len(result)+j]
            n = stats["n"]
            u,v = (r["views"][view]["sum_squared_error"] for r in (m,d))
            reconstructed = fsum(parts) if j==0 else parts[-1]*N/FIXED
            # Bound cancellation by the two original nonnegative totals, not by their difference.
            tolerance = 1e-12*(u+v)/n
            if (original["common_retained"]!=len(groups[0]) or original["n"]!=n
                    or original["exact_set_alias"] is not False or original["position_gain_mse"]!=(v-u)/n
                    or original["primary_rmse"]!=sqrt(u/n) or original["degree_rmse"]!=sqrt(v/n)
                    or any(abs(q-original["position_gain_mse"])>tolerance
                           for q in (reconstructed,stats["position_gain_mse"]))):
                raise ValueError("group or site contrast does not recover t46076")
            views[view] = stats
        result.append(dict(budget=k,group_buses=list(map(len,groups)),group_contribution_mse=parts,
                           direct_retention_mse=fsum(parts[1:3]),shared_unretained_mse=fsum(parts[3:]),
                           views=views))
    return dict(metric=METRIC,group_order=list(GROUPS),group_denominator=ROWS*N,contrasts=result)
