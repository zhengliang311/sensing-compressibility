"""SimBench same-budget comparison from two original pooled summaries and the position ledger.

For the compute node only: bind both accepted curves before calling. There is
no access to predictions, observations, or to a selected deployment here.
"""
from math import sqrt


def compare(worker, primary, control, placement, ledger):
    """Check the two physical prefixes, re-use owners and paired denominators."""
    d = worker.degree
    points = d.bind_primary(primary)
    if any(control[k] != v for k,v in worker.expected("t46071","node005").items()):
        raise ValueError("wrong degree curve")
    worker.check_counts(control)
    identity = dict(schema=d.PLACEMENT,case=d.CASE,scheduler_task_id="t46059",node="node001",
                    partition_task="t30949",budgets=d.BUDGETS,primary_order_recomputed=False,
                    validation_or_future_read=False)
    if (any(placement[k] != v for k,v in identity.items())
            or [r["budget"] for r in ledger] != d.BUDGETS):
        raise ValueError("wrong placement provenance or ledger")
    ids = placement["physical_node_ids"]
    candidate = placement["candidate_rows"]
    fixed = placement["fixed_sentinel_rows"]
    orders = placement["orders"]
    if (len(ids) != d.N or len(set(ids)) != d.N or len(candidate) != d.CANDIDATES
            or len(fixed) != d.TEST or sorted(candidate + fixed) != list(range(d.N))
            or orders[d.PRIMARY] != candidate or sorted(orders[d.DEGREE]) != sorted(candidate)):
        raise ValueError("wrong network, test partition or position order")
    paired, secondary = [], []
    for entry,row in zip(ledger,control["results"],strict=True):
        k = row["budget"]
        selected = orders[d.DEGREE][:k]
        overlap = len(set(selected).intersection(candidate[:k]))
        alias = overlap == k
        owner, status = (d.PRIMARY,"exact_set_alias") if alias else (d.DEGREE,"new_degree")
        if (entry["selected_rows"] != selected or entry["selected_physical_ids"] != [ids[i] for i in selected]
                or any((item["owner"],item["status"]) != (owner,status) for item in (entry,row))):
            raise ValueError(f"wrong physical set or owner at {k}")
        m,c = points[k],row["views"]
        if alias and m != c:
            raise ValueError(f"alias does not carry original totals at {k}")
        for view in d.VIEWS:
            a,b = m[view],c[view]
            n = a["target_observation_count"]
            if n != b["target_observation_count"] or n != (d.N if view=="all_network" else d.TEST)*d.ROWS:
                raise ValueError("different paired scoring coordinates")
            sse_m,sse_c = a["sum_squared_error"],b["sum_squared_error"]
            paired.append(dict(budget=k,view=view,n=n,common_retained=overlap,exact_set_alias=alias,
                               primary_rmse=sqrt(sse_m/n),degree_rmse=sqrt(sse_c/n),
                               position_gain_mse=(sse_c-sse_m)/n))
        # The two changing sets outside the prefixes are not the same targets.
        n = (d.N-k)*d.ROWS
        secondary.append(dict(budget=k,n_each=n,**{name:sqrt(scores["dynamic_unretained"]["sum_squared_error"]/n)
                         for name,scores in (("primary_rmse",m),("degree_rmse",c))}))
    return dict(metric="physical_degree_minus_multilayer_MSE_pu_squared",rmse_unit="p.u.",
                primary_views=paired,dynamic_unretained_descriptive_only=secondary,
                paired_uncertainty_estimated=False,budget_selected=False)
