"""The five disjoint two-budget TAMU panels. No I/O, fit or prediction here."""
from copy import copy
import math

import numpy as np


GROUPS = {"k0056_k0113": (56,113), "k0169_k0225": (169,225), "k0338_k0476": (338,476),
          "k0563_k0713": (563,713), "k0788_k0951": (788,951)}


def bind(pilot, modules, meta, loaded, receipt, group):
    """Link the accepted pilot's four exact prefixes to the complete training ledger."""
    budgets = GROUPS[group]
    plan = pilot.owners.bind_owners(modules.placement, modules.service, **vars(meta),
                                    task="t46114", node="node001")
    b = loaded.binding
    ticks = np.arange(np.datetime64(pilot.START, "us"), np.datetime64(pilot.STOP, "us"),
                      np.timedelta64(60,"m")).astype(np.int64)
    if (plan["held"] or plan["available_control_coordinates"] != 33
            or plan["design"]["budgets"] != [23]+[k for pair in GROUPS.values() for k in pair]
            or b.case != pilot.CASE or b.spec != modules.service.specification(pilot.CASE)
            or not np.array_equal(b.physical_ids, meta.axes["node_ids"])
            or not np.array_equal(b.complete_ranking, meta.axes["constrained_ranking_rows"])
            or not np.array_equal(b.sentinel_rows, meta.axes["fixed_sentinel_row_positions"])
            or loaded.timestamps.dtype != np.int64 or not np.array_equal(loaded.timestamps, ticks)
            or loaded.mask.shape != pilot.SHAPE or loaded.mask.dtype != np.bool_ or not loaded.mask.all()):
        raise ValueError("TAMU fixed service, calendar, mask, population or order family differs")
    wanted = pilot.expected("t46115", "node005")
    if any(receipt[k] != v for k,v in wanted.items()):
        raise ValueError("original t46115 pilot required")
    pilot.check_counts(receipt)
    for entry, original in zip((r for r in plan["ledger"] if r["budget"]==23), receipt["results"], strict=True):
        matching = dict(entry)
        if entry["status"] == "new_owner_required":
            matching["status"] = "new_prediction"
        if any(original[k] != v for k,v in matching.items()):
            raise ValueError("pilot and training prefixes differ")

    # Each control has one complete ranking for both budgets; never mutate the
    # primary or substitute sorted sentinel storage for its original tail.
    panels = {pilot.owners.PRIMARY: loaded}
    for name in pilot.ARMS[1:]:
        control = copy(loaded)
        control.binding = copy(b)
        control.binding.complete_ranking = np.r_[np.asarray(meta.record["orders"][name], dtype=np.int64),
                                                b.complete_ranking[1012:]]
        control.binding.spec = dict(b.spec, placement=name)
        del control.binding.spec["output"], control.binding.spec["complete"]
        panels[name] = control
    ledger = [r for r in plan["ledger"] if r["budget"] in budgets]
    for r in ledger:
        rows = panels[r["order_name"]].binding.complete_ranking[:r["budget"]]
        if rows.tolist()!=r["selected_rows"] or b.physical_ids[rows].tolist()!=r["selected_physical_ids"]:
            raise ValueError("TAMU service and training ledger differ")
    return ledger, panels


def daily_arrays(pilot, daily, loaded, k, prediction, truth, score):
    """Only the budget-specific selection and score identity vary from the pilot."""
    b = loaded.binding
    selected = b.complete_ranking[:k]
    if ((score["case"],score["budget"],score["unit"]) != (pilot.CASE,k,"MW")
            or score["selected_physical_ids"] != b.physical_ids[selected].tolist()
            or score["fixed_sentinel_physical_ids"] != b.physical_ids[b.sentinel_rows].tolist()
            or [s["physical_id"] for s in score["sites"]] != b.physical_ids.tolist()
            or any(s["observed_count"] != pilot.SHAPE[0] for s in score["sites"])):
        raise ValueError("different TAMU owner, physical axis or site counts")
    series = []
    for i, nodes in enumerate((np.arange(pilot.SHAPE[1]), b.sentinel_rows)):
        point = score["views"][pilot.VIEWS[i]]
        row = daily.daily_statistics(truth,prediction,loaded.mask,b.training_mean_original,selected,nodes)
        if (row[2].shape != (pilot.DAYS,) or not np.all(row[2] == pilot.DAY_N[i])
                or point["prediction_coverage_given_observed_truth"] != 1.):
            raise ValueError("TAMU raw daily counts or prediction coverage differ")
        daily.close_totals(row,point)
        series.append(row)
    return {role:np.column_stack(columns) for role,columns in
            zip(("model_sse","matched_reference_sse","valid_count"),zip(*series,strict=True),strict=True)}


def compact_rows(pilot, ledger, daily, diagnostics):
    """All nominal slots survive. Full ordered prefixes belong in the node ledger only."""
    results, primary = [], {}
    for entry in ledger:
        k, name, owner = entry["budget"], entry["order_name"], entry["owner_key"]
        row = {key:entry[key] for key in ("order_name","budget","coordinate_key","owner_key","status")}
        if row["status"]=="new_owner_required":
            row["status"] = "new_prediction"
        row.update(last_row=entry["selected_rows"][-1], last_bus_id=entry["selected_physical_ids"][-1],
                   numerical_diagnostics=diagnostics.get(entry["coordinate_key"]), points=pilot._points(daily[owner]))
        if name == pilot.owners.PRIMARY:
            primary[k] = daily[owner]
        else:
            row["contrasts"] = pilot.compare(primary[k], daily[owner])
        results.append(row)
    return results


def check_results(pilot, report):
    budgets, results = GROUPS[report["group"]], report["results"]
    if (report["budgets"]!=list(budgets)
            or [(r["budget"],r["order_name"]) for r in results]!=[(k,a) for k in budgets for a in pilot.ARMS]):
        raise ValueError("incomplete TAMU budget pair")
    aliases, direct, primary = {}, {}, {}
    for row in results:
        k, name = row["budget"], row["order_name"]
        key = f"{pilot.CASE}/{name}/k{k}"
        owner = row["owner_key"]
        if (row["coordinate_key"]!=key or not 0<=row["last_row"]<1125 or set(row["points"])!=set(pilot.VIEWS)):
            raise ValueError("TAMU coordinate or views differ")
        if owner==key:
            pilot._diagnostics(row["numerical_diagnostics"])
            if row["status"]!=("primary_reuse" if name==pilot.owners.PRIMARY else "new_prediction"):
                raise ValueError("wrong TAMU direct status")
            direct[key] = row
        else:
            if (owner not in direct or direct[owner]["budget"]!=k or row["status"]!="exact_set_alias"
                    or row["numerical_diagnostics"] is not None or row["points"]!=direct[owner]["points"]):
                raise ValueError("TAMU alias crosses an owner or budget")
            aliases[key] = owner
        if name==pilot.owners.PRIMARY:
            primary[k] = row["points"]
        for i,view in enumerate(pilot.VIEWS):
            point = row["points"][view]
            if (point["n"]!=pilot.DAYS*pilot.DAY_N[i] or not 0<=point["model_sse"]<math.inf
                    or not 0<=point["matched_reference_sse"]<math.inf
                    or not math.isclose(point["rmse_mw"], math.sqrt(point["model_sse"]/point["n"]),rel_tol=1e-12)):
                raise ValueError("TAMU pooled loss or count differs")
            if name==pilot.owners.PRIMARY:
                continue
            ref, c = primary[k][view], row["contrasts"][view]
            gain, values = c["gain_mw2"], c["omit_gain_mw2"]
            if (not math.isclose(gain*point["n"],point["model_sse"]-ref["model_sse"],rel_tol=1e-12,abs_tol=1e-8)
                    or len(values)!=14 or not all(map(math.isfinite,values)) or c["pooled_tie"]!=(gain==0)
                    or c["zero_ties"]!=[j for j,x in enumerate(values) if x==0]
                    or c["sign_flips"]!=[j for j,x in enumerate(values) if x<0<gain or x>0>gain]):
                raise ValueError("TAMU paired difference or omission differs")
    if report["new_predictions"]!=len(direct)-2 or report["aliases"]!=aliases:
        raise ValueError("TAMU numerical owner counts differ")
