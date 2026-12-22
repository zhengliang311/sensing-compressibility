"""Compute-node EPA distribution inputs. Use the original join declarations, not directory discovery."""
from pathlib import PurePosixPath


JOINS = {"L1__full_training": "t39084", "L2__full_training": "t44730"}
PILOTS = {"L1__full_training": "t38209", "L2__full_training": "t38232"}


def layout(join, accepted_inputs, accepted_batches):
    """Original declarations supply the only input paths. No data access here."""
    case = join.CASE
    row = accepted_inputs["inputs"][case[:2].lower()+"_fault"]
    base = join.specification()["output"]
    if (accepted_inputs["schema"] != "stage2_epa_joint792_inference_20261205_r1_inputs"
            or (row["task_id"], row["source_directory"]) != (JOINS[case], base)):
        raise ValueError("not the accepted EPA case join")
    if case == "L1__full_training":
        parts = [dict(batch=r["block"], task_id=r["task_id"], source_directory=r["output"],
                      owners=r["expected"]["computed_owner_coordinates"])
                 for r in join.input_layout()["targets"]]
    else:
        bound = join.bind_acceptance(accepted_batches)
        parts = [dict(batch=b, task_id=bound[b]["task_id"], source_directory=str(join.BATCH_ROOT/b), owners=n)
                 for b, _, n in join.BATCH_ROWS]
    parts.append(dict(batch="accepted_"+case[:2].lower()+"_pilot", task_id=PILOTS[case],
                      source_directory=str(join.PILOT), owners=16))
    if (len(parts), sum(p["owners"] for p in parts)) != ((11, 5888) if case.startswith("L1") else (246, 7798)):
        raise ValueError("incomplete original sources")
    return PurePosixPath(base), parts


def _sources(case, parts, read):
    for item in parts:
        root, task = PurePosixPath(item["source_directory"]), item["task_id"]
        report = read(root/"complete.json", 32768)
        pilot = task == PILOTS[case]
        label = "block" if case.startswith("L1") else "batch"
        if ((report["scheduler_task_id"], report["case"], report["daily_columns"]) != (task, case, 2*item["owners"])
                or report["future_read"] is not False
                or (not pilot and report[label] != item["batch"])):
            raise ValueError("unmatched original source")
        records = report["records"] if pilot else read(root/"owner_records.json", 8388608)
        if len(records) != item["owners"]:
            raise ValueError("owner record count differs")
        yield str(root), task, records


def recover(join, accepted_inputs, accepted_batches, *, io, distribution):
    """The worker binds original modules and approvals; each owner file is opened once."""
    case = join.CASE
    base, parts = layout(join, accepted_inputs, accepted_batches)
    read = io.read_json
    report = read(base/"complete.json", 32768)
    if (any(report[key] != val for key, val in join.specification()["expected_complete"].items())
            or report["scheduler_task_id"] != JOINS[case]
            or report["original_random_weights_preserved"] is not True or report["stored_daily_counts_exact"] is not True):
        raise ValueError("original daily summary differs")
    if case == "L2__full_training":
        sources = read(base/"source_bindings.json", 262144)
        if sources["accepted_batches"] != accepted_batches or sources["original_sources"] != parts:
            raise ValueError("original L2 acceptance or source assignments differ")
    return distribution.restore(case, read(base/"nominal_owner_join.json", 16777216),
                                read(base/"descriptive.json", 1048576), _sources(case, parts, read))


def compact(case, rows, *, distribution):
    """Small, lossless extrema and mixture summaries. Retain the full empirical vectors on the node."""
    expected = {(k, m, p, v) for k in distribution.BUDGETS[case] for m in distribution.METHODS
                for p in distribution.RATES for v in distribution.VIEWS}
    values = []
    for row in rows:
        k, method, p, view = (row[s] for s in ("original_budget", "method", "nominal_percent", "view"))
        group = k, method, p, view
        if row["case"] != case or group not in expected:
            raise ValueError("missing or duplicate empirical group")
        expected.remove(group)
        panel, worst = row["rmse_by_replicate"], row["worst_replicates"]
        values.append([k, distribution.METHODS.index(method), p, distribution.VIEWS.index(view),
                       row["failed_count"], row["unique_owners"], row["rmse_original"],
                       min(panel), max(panel), worst[0], len(worst)])
    if expected:
        raise ValueError("incomplete scenario summary")
    return dict(case=case, join_task=JOINS[case], methods=list(distribution.METHODS), views=list(distribution.VIEWS),
                columns=["k", "method", "percent", "view", "failed", "unique_owners", "mixture_rmse",
                         "min_rmse", "max_rmse", "first_worst_id", "worst_ties"],
                rows=values, replicates_per_group=99, unit="ug/m3", inference_or_selection=False, future_read=False)
