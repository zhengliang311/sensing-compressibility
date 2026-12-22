"""Matched EPA placement losses using accepted fits and explicit retained rows.

New placement orders are not substituted into the accepted primary metadata.
The old sample-LMMSE numerical kernel receives only a small selected-row context.
Predictions are transient; daily sufficient statistics and exact reuse aliases
remain on the server. This worker does not perform inference or selection.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = "stage2_epa_matched_placement_scoring_20261115_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
ACCEPTED_SNAPSHOT = ROOT / "code_snapshots/stage2_epa_88101_validation_service_20261109_r1"
PLACEMENT_NAME = "stage2_epa_training_placement_ids_20261114_r1"
PLACEMENT_OUTPUT = ROOT / "data" / PLACEMENT_NAME
PRIMARY_DAILY_NAME = "stage2_epa_88101_validation_daily_statistics_20261110_r2"
PRIMARY_DAILY_TASK = "t30919"
VIEWS = ("all_network", "fixed_sentinel")
PRIMARY = "multilayer_informed_primary"
DETERMINISTIC = (PRIMARY, "physical_degree", "spatial_coverage", "physical_only_QR")
ORDER_NAMES = DETERMINISTIC + tuple("uniform_random_%02d" % i for i in range(99))
SHARDS = ("deterministic",) + tuple("random_%02d_%02d" % (i, i + 10) for i in range(0, 99, 11))
CASES = {
    "L1__full_training": dict(N=76, K=63, sentinel_count=13, placement_task="t30955",
        placement_node="node004", physical_state="FIXED_K_PHYSICAL_ORDER_CREATED",
        budgets=[2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63]),
    "L2__full_training": dict(N=312, K=272, sentinel_count=40, placement_task="t30956",
        placement_node="node003", physical_state="HOLD_CANDIDATE_BASIS_RANK",
        budgets=[6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272]),
}
MODULE_NAMES = dict(files="stage2_epa_88101_service_file_binding_20261109_r1",
    kernel="stage2_train_only_sample_lmmse_validation", scoring="stage2_epa_guideline_scoring_20261109_r1")
NODES = tuple("node%03d" % i for i in range(1, 7))
DAY_US = 86400 * 1000000
START_US = int(np.datetime64("2022-01-01", "us").astype(np.int64))
DAY_START_US = START_US + np.arange(365, dtype=np.int64) * DAY_US
MEMORY_BYTES = 4 * 1024**3
STATE = "MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE"


def definition():
    return dict(schema=NAME, cases=CASES, order_names=list(ORDER_NAMES), shards=list(SHARDS),
        root=ROOT.as_posix(), python=PYTHON.as_posix(), snapshot=SNAPSHOT.as_posix(), output=OUTPUT.as_posix(),
        accepted_snapshot=ACCEPTED_SNAPSHOT.as_posix(), placement_source=PLACEMENT_OUTPUT.as_posix(),
        primary_daily_source=(ROOT / "data" / PRIMARY_DAILY_NAME / "two_cases").as_posix(),
        primary_daily_task=PRIMARY_DAILY_TASK, method="sample_lmmse", views=list(VIEWS),
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
        validation_rows=8760, calendar_days=365, fixed_time_block_rows=256,
        output_policy="daily_sufficient_statistics_and_point_totals_server_only_no_prediction_archive",
        alias_rule="same_case_and_budget_exact_sorted_row_set_first_in_frozen_order",
        row_statuses=["computed", "primary_reuse", "exact_set_alias", "unavailable"],
        old_primary_metadata_unchanged=True, retraining=False, future_read=False,
        inference_or_count_selection=False, deployment_acceptance=False)


def modules(*, production=False):
    if production:
        sys.path.insert(0, ACCEPTED_SNAPSHOT.as_posix())
    elif Path(__file__).parent.name == "revision":
        # The local controller imports this worker by filename, not as a package.
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    result = {role: importlib.import_module("scripts.revision." + name) for role, name in MODULE_NAMES.items()}
    if production:
        for role, module in result.items():
            expected = Path((ACCEPTED_SNAPSHOT / "scripts/revision" / (MODULE_NAMES[role] + ".py")).as_posix())
            if Path(module.__file__).resolve() != expected.resolve():
                raise RuntimeError("accepted numerical module path differs: " + role)
    return result


def source_inputs(case):
    if case not in CASES:
        raise ValueError("unknown EPA case")
    sources = modules()["files"].source_inputs(case)
    sources["placement_complete"] = dict(path=(PLACEMENT_OUTPUT / case / "complete.json").as_posix(), max_bytes=32768)
    sources["placement_orders"] = dict(path=(PLACEMENT_OUTPUT / case / "placement_orders.json").as_posix(), max_bytes=512*1024)
    return sources


def read_json(path, limit):
    with Path(path).open("rb") as stream:
        body = stream.read(limit + 1)
    if not 0 < len(body) <= limit:
        raise ValueError("small input JSON exceeds its declared bound")
    return json.loads(body)


def orders_in_shard(shard):
    if shard not in SHARDS:
        raise ValueError("unknown placement shard")
    if shard == "deterministic":
        return DETERMINISTIC
    _, first, last = shard.split("_")
    return tuple("uniform_random_%02d" % i for i in range(int(first), int(last) + 1))


def coordinate_key(case, order_name, budget):
    return "%s/%s/k%d" % (case, order_name, budget)


def bind_orders(case, complete, record, binding):
    """Bind new orders to the accepted original axis/partition, without ranking."""
    item = CASES[case]
    if (complete.get("schema"), complete.get("state"), complete.get("scheduler_task_id"),
            complete.get("node"), complete.get("case"), complete.get("uid"), complete.get("gid")) != (
            PLACEMENT_NAME, "TRAINING_PLACEMENT_IDS_CREATED_ONLY", item["placement_task"],
            item["placement_node"], case, 1004, 1008):
        raise ValueError("accepted placement original identity differs")
    if (record.get("schema"), record.get("case"), record.get("budgets")) != (PLACEMENT_NAME, case, item["budgets"]):
        raise ValueError("placement order schema or original budget grid differs")
    candidates = binding.complete_ranking[:item["K"]]
    sentinels = binding.sentinel_rows
    physical_ok = item["physical_state"] == "FIXED_K_PHYSICAL_ORDER_CREATED"
    expected_names = set(ORDER_NAMES) if physical_ok else set(ORDER_NAMES) - {"physical_only_QR"}
    if (complete.get("N") != item["N"] or complete.get("candidate_count") != item["K"]
            or complete.get("sentinel_count") != item["sentinel_count"] or complete.get("budgets") != item["budgets"]
            or complete.get("order_count") != len(expected_names) or complete.get("random_replicates") != 99
            or complete.get("five_arm_family_complete") is not physical_ok
            or complete.get("physical_only_QR", {}).get("state") != item["physical_state"]
            or record.get("physical_only_QR") != complete["physical_only_QR"]
            or record.get("physical_node_ids") != binding.physical_ids.tolist()
            or record.get("candidate_rows") != candidates.tolist()
            or record.get("fixed_sentinel_rows") != sentinels.tolist()
            or record.get("primary_order_recomputed") is not False
            or record.get("validation_or_future_read") is not False
            or set(record.get("orders", {})) != expected_names
            or record["orders"][PRIMARY] != candidates.tolist()):
        raise ValueError("placement axis, partition, arm state or reused primary order differs")
    for name, rows in record["orders"].items():
        if (len(rows) != item["K"] or any(type(x) is not int for x in rows)
                or sorted(rows) != sorted(candidates.tolist())):
            raise ValueError("placement is not one exact candidate permutation: " + name)
    return record["orders"]


def build_ledger(case, orders):
    """Every nominal coordinate survives; aliases point directly to one owner."""
    ledger, owners = [], {}
    for name in ORDER_NAMES:
        replicate = int(name.rsplit("_", 1)[1]) if name.startswith("uniform_random_") else None
        for budget in CASES[case]["budgets"]:
            key = coordinate_key(case, name, budget)
            row = dict(case=case, order_name=name, replicate_id=replicate, budget=budget,
                coordinate_key=key, daily_columns=None, owner_key=None, selected_rows=None)
            if name not in orders:
                row.update(status="unavailable", reason=CASES[case]["physical_state"])
            else:
                selected = orders[name][:budget]
                set_key = (budget, tuple(sorted(selected)))
                row["selected_rows"] = selected
                if name == PRIMARY:
                    owners[set_key] = key
                    row.update(status="primary_reuse", owner_key=key)
                elif set_key in owners:
                    row.update(status="exact_set_alias", owner_key=owners[set_key])
                else:
                    owners[set_key] = key
                    row.update(status="computed", owner_key=key)
            ledger.append(row)
    return ledger


@dataclass(frozen=True)
class SelectedRowsContext:
    """Numerical prefix protocol only; not the primary ranking or FormalWorkOrder."""
    selected_rows: np.ndarray
    training_center_transformed: np.ndarray
    training_scale_transformed: np.ndarray
    inverse_transform: str

    @property
    def complete_ranking(self):
        # The old private kernel indexes only [:k]. No source object is mutated.
        return self.selected_rows


def predict_selected(binding, selected_rows, model_input_z, raw_mask, kernel):
    rows = np.asarray(selected_rows, dtype=np.int64)
    n = len(binding.physical_ids)
    if (rows.ndim != 1 or len(rows) < 1 or len(np.unique(rows)) != len(rows)
            or np.any(rows < 0) or np.any(rows >= n)
            or np.intersect1d(rows, binding.sentinel_rows).size
            or model_input_z.dtype != np.float64 or raw_mask.dtype != np.bool_
            or model_input_z.shape != raw_mask.shape or model_input_z.shape[1] != n):
        raise ValueError("explicit retained input rows, mask or shape differs")
    rows = rows.copy(); rows.setflags(write=False)
    context = SelectedRowsContext(rows, binding.training_center_transformed,
        binding.training_scale_transformed, binding.inverse_transform)
    output = np.empty(model_input_z.shape, dtype=np.float64)
    max_backward = max_forward = 0.
    for start in range(0, len(output), 256):
        stop = min(start + 256, len(output))
        selected = np.ascontiguousarray(model_input_z[start:stop, rows])
        mask = np.ascontiguousarray(raw_mask[start:stop, rows])
        if not np.isfinite(selected[mask]).all():
            raise ValueError("retained observed model input is nonfinite")
        result = kernel._predict_budget(context, binding.fit,
            kernel.ValidationBudgetInput(len(rows), selected, mask))
        output[start:stop] = result.prediction_original
        diagnostics = result.diagnostics
        max_backward = max(max_backward, diagnostics["maximum_normalized_backward_error"])
        max_forward = max(max_forward, diagnostics["maximum_conservative_forward_error_bound"])
    if not np.isfinite(output).all():
        raise ValueError("new placement produced nonfinite original-unit predictions")
    return output, dict(maximum_normalized_backward_error=max_backward,
        maximum_conservative_forward_error_bound=max_forward, fixed_time_block_rows=256,
        original_fit_reused=True, original_primary_binding_mutated=False)


def daily_statistics(truth, prediction, raw_mask, center, selected_rows, sentinels, timestamps_us, scoring):
    """Hourly raw-valid losses grouped into GMT days, not daily-mean errors."""
    expected = START_US + np.arange(8760, dtype=np.int64) * 3600 * 1000000
    if (truth.shape != prediction.shape or truth.shape != raw_mask.shape or truth.shape[0] != 8760
            or truth.dtype != np.float64 or prediction.dtype != np.float64 or raw_mask.dtype != np.bool_
            or timestamps_us.dtype != np.int64 or not np.array_equal(timestamps_us, expected)
            or not np.isfinite(truth[raw_mask]).all() or not np.isfinite(prediction).all()):
        raise ValueError("matched validation truth, calendar or prediction differs")
    model, reference = scoring.matched_information_arrays(truth, prediction, raw_mask, center,
        np.asarray(selected_rows, dtype=np.int64))
    arrays = {name: np.empty((365, 2), dtype=np.int64 if name == "valid_count" else np.float64)
        for name in ("model_sse", "matched_reference_sse", "valid_count")}
    totals = {}
    for col, (view, nodes) in enumerate(zip(VIEWS, (np.arange(truth.shape[1]), np.asarray(sentinels, dtype=np.int64)))):
        mask = raw_mask[:, nodes]
        error = np.where(mask, model[:, nodes] - truth[:, nodes], 0.)
        ref_error = np.where(mask, reference[:, nodes] - truth[:, nodes], 0.)
        arrays["model_sse"][:, col] = np.sum(error.reshape(365, 24, -1)**2, axis=(1, 2))
        arrays["matched_reference_sse"][:, col] = np.sum(ref_error.reshape(365, 24, -1)**2, axis=(1, 2))
        arrays["valid_count"][:, col] = np.sum(mask.reshape(365, 24, -1), axis=(1, 2), dtype=np.int64)
        point = scoring.hourly_matched_score(truth, model, reference, raw_mask, nodes)
        count = point["target_observation_count"]
        totals[view] = dict(model_sse=point["sum_squared_error"] if count else 0.,
            matched_reference_sse=point["matched_reference_sum_squared_error"] if count else 0., valid_count=count)
        for name in arrays:
            if not np.isclose(arrays[name][:, col].sum(), totals[view][name], rtol=1e-12, atol=1e-8 if name != "valid_count" else 0.):
                raise ValueError("new daily statistic does not close to independent pooled point total")
    return arrays, totals


def _write_json(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)


def run_shard(case, shard, *, task, node, output, loaded, complete, record, kernel, scoring, truth_loader):
    orders = bind_orders(case, complete, record, loaded.binding)
    all_rows = build_ledger(case, orders)
    wanted = orders_in_shard(shard)
    rows = [row for row in all_rows if row["order_name"] in wanted]
    output = Path(output); output.mkdir(parents=True, exist_ok=False)
    computed = sum(row["status"] == "computed" for row in rows)
    arrays = {name: np.empty((365, 2*computed), dtype=np.int64 if name == "valid_count" else np.float64)
        for name in ("model_sse", "matched_reference_sse", "valid_count")}
    columns, point_totals, cursor, truth = [], [], 0, None
    for row in rows:
        if row["status"] != "computed":
            continue
        prediction, diagnostics = predict_selected(loaded.binding, row["selected_rows"],
            loaded.model_input_z, loaded.raw_mask, kernel)
        # Raw truth enters only the downstream scoring phase, after prediction.
        if truth is None:
            truth = truth_loader()
        daily, point = daily_statistics(truth, prediction, loaded.raw_mask,
            loaded.binding.training_center_transformed, row["selected_rows"], loaded.binding.sentinel_rows,
            loaded.timestamps_us, scoring)
        row["daily_columns"] = dict(zip(VIEWS, (cursor, cursor + 1)))
        for name in arrays:
            arrays[name][:, cursor:cursor+2] = daily[name]
        for view in VIEWS:
            columns.append(dict(coordinate_key=row["coordinate_key"], view=view))
            point_totals.append(dict(coordinate_key=row["coordinate_key"], view=view, **point[view]))
        row["numerical_diagnostics"] = diagnostics
        cursor += 2
        del prediction, daily
    for filename, values in [(name+".npy", value) for name, value in arrays.items()] + [("day_start_us.npy", DAY_START_US)]:
        with (output/filename).open("xb") as stream:
            np.save(stream, values, allow_pickle=False)
    for filename, value in (("ledger.json", rows), ("columns.json", columns), ("point_totals.json", point_totals)):
        _write_json(output/filename, value)
    counts = {status: sum(row["status"] == status for row in rows)
        for status in ("computed", "primary_reuse", "exact_set_alias", "unavailable")}
    artifacts = {name+".npy": dict(shape=list(value.shape), dtype=str(value.dtype)) for name, value in arrays.items()}
    artifacts["day_start_us.npy"] = dict(shape=[365], dtype="int64")
    report = dict(schema=NAME, state=STATE, case=case, shard=shard, scheduler_task_id=task,
        node=node, uid=1004, gid=1008, output=output.as_posix(), placement_task=CASES[case]["placement_task"],
        order_names=list(wanted), budgets=CASES[case]["budgets"], ledger_rows=len(rows), status_counts=counts,
        daily_columns=cursor, views=list(VIEWS), primary_daily_task=PRIMARY_DAILY_TASK,
        artifacts=artifacts, json_outputs=["ledger.json", "columns.json", "point_totals.json"],
        primary_metadata_unchanged=True, fitted_again=False, future_read=False,
        predictions_archived=False, inference_or_selection=False, scientific_acceptance=False)
    _write_json(output/"complete.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--shard", choices=SHARDS, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", case=args.case, shard=args.shard))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task)
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or sys.version.split()[0] != "3.10.14"):
        raise RuntimeError("bound Scheduleurm compute/runtime context required")
    if read_json(SNAPSHOT/(NAME+".json"), 65536) != definition():
        raise RuntimeError("new paired placement definition differs")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import scipy
    if (np.__version__, scipy.__version__) != ("2.1.3", "1.13.1"):
        raise RuntimeError("accepted numerical runtime differs")
    core = modules(production=True)
    files = core["files"]
    loaded = files.load_case(args.case)
    sources = source_inputs(args.case)
    complete, record = (read_json(sources[role]["path"], sources[role]["max_bytes"])
        for role in ("placement_complete", "placement_orders"))
    def truth_loader():
        return files._array(loaded.sources, "raw_truth", loaded.raw_truth_record,
            "validation_pm25.npy", (8760, CASES[args.case]["N"]), "float64")
    report = run_shard(args.case, args.shard, task=task, node=node,
        output=OUTPUT/args.case/args.shard, loaded=loaded, complete=complete, record=record,
        kernel=core["kernel"], scoring=core["scoring"], truth_loader=truth_loader)
    print(json.dumps(report, sort_keys=True)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
