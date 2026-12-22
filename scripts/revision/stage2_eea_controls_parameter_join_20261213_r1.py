"""Join 36 EEA training-only control fits by placement and budget, not by arrival.

The caller supplies the original cal.read_inputs() outputs on the compute node,
the collected reports by shard and their separately accepted (task, node) pairs.
The 12 primary fits are owned by the original analysis and never recalibrated here.
"""


def controls(worker, context, rankings, costs, reports, owners):
    pilot = worker.pilot
    cal = worker.cal
    expected = {pilot.SHARD, *worker.GROUPS}
    if set(reports)!=expected or set(owners)!=expected or len({t for t,_ in owners.values()})!=36:
        raise ValueError("need one distinct accepted owner for each of the 36 controls")
    worker.plan.residual_plan(cal,costs,reports[pilot.SHARD])
    sentinel = sorted(context.complete_ranking[131:].tolist())
    result = []
    for arm,total in zip(cal.CONTROL,cal.ARM_COSTS,strict=True):
        arm_cost = 0
        for k in cal.GRID:
            group = f"{arm}_k{k:04d}"
            report = reports[group]
            owner = (report["scheduler_task_id"],report["node"])
            if (report["shard"]!=group or owners[group]!=owner or
                    (group==pilot.SHARD and owner!=("t46070","node005"))):
                raise ValueError("training group and accepted owner differ")
            (pilot if group==pilot.SHARD else worker).check_counts(report)
            prefix = rankings[arm][:k]
            if (report["selected_rows"]!=prefix.tolist() or
                    report["selected_physical_ids"]!=context.node_ids[prefix].tolist() or
                    report["fixed_sentinel_rows"]!=sentinel):
                raise ValueError("original placement prefix, physical IDs or sentinel panel differ")
            charge = costs[arm,k]
            if report["training_profile"]!=charge:
                raise ValueError("annual denominators or costs differ from training profile")
            arm_cost += charge["seven_lambda_factorization_coordinates"]
            result.append(dict(order_name=arm,budget=k,task_id=owner[0],selected_lambda=report["selected_lambda"],
                               annual_unretained_count=charge["annual_counts"],
                               pooled_training_mse=min(row[3] for row in report["curve_rows"])))
        if arm_cost!=total:
            raise ValueError("factorization count per order differs")
    return result
