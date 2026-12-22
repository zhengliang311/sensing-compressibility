"""One joint family of EPA hourly RMSE and paired RMSE degradation upper bounds."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = "stage2_epa_service_bounds_20261213_r1"
STATE = "EPA_1496_SERVICE_BOUNDS_PUBLISHED_NOT_DEPLOYMENT"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME / "two_cases"
READER = "stage2_epa_joint792_inference_20261205_r1"
READER_PATH = ROOT / "code_snapshots" / READER / (READER + ".py")


def _reader():
    # The new snapshot uses the installed reader, not a second copy or its CLI.
    here = Path(__file__).resolve().parent
    path = Path(str(READER_PATH)) if here == Path(str(SNAPSHOT)) else here / (READER + ".py")
    spec = importlib.util.spec_from_file_location(READER, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


daily = _reader()
PYTHON, NODES, MATH_PATH = daily.PYTHON, daily.NODES, daily.MATH_PATH
require = daily.require
TASKS = dict(normal="t30919", l1_fault="t39084", l2_fault="t44730")
ENDPOINTS = ("rmse", "fault_minus_normal_rmse")


def definition():
    prior = daily.definition()
    common = {k: prior[k] for k in (
        "python", "inputs", "cases", "budgets", "methods", "views", "conditions", "calendar_days",
        "replicates", "global_replicate_ids", "seed", "quarter_days", "block_days",
        "critical_order_one_based", "one_sided_family_probability", "resources")}
    return dict(common, schema=NAME, root=str(ROOT), snapshot=str(SNAPSHOT), output=str(OUTPUT),
                accepted_inputs=str(SNAPSHOT / "accepted_inputs.json"), task_ids=TASKS,
                source_bindings=source_bindings_expected(), joint_coordinates=1496,
                rmse_coordinates=792, degradation_coordinates=704, frontier_rows=44,
                endpoints=list(ENDPOINTS), unit="ug/m3", bootstrap_sd_ddof=1,
                critical_statistic="max((point-replicate)/bootstrap_sd)",
                random_condition="sqrt(mean of 99 scenario MSEs using original nominal weights)",
                frontier="suffix maximum over current and larger budgets, both views and all named conditions",
                prediction_or_training=False, future_read=False, scenario_distribution=False,
                minimum_resilient_budget_selection=False, complete_json_limit=32768)


def specification():
    return dict(output=str(OUTPUT), complete=str(OUTPUT / "complete.json"),
                resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600),
                expected_complete=dict(schema=NAME, state=STATE, calendar_days=365,
                    joint_coordinates=1496, rmse_coordinates=792, degradation_coordinates=704,
                    normal_coordinates=88, frontier_rows=44, unit="ug/m3", replicates=9999,
                    seed=20261109, quarter_days=[90, 91, 92, 92], block_days=[28, 21, 21, 35],
                    critical_order_one_based=9500, one_sided_joint_upper_probability=0.95,
                    replicate_ids_complete_unique=True, future_read=False, prediction_or_training=False,
                    daily_statistics_recomputed=False, scenario_distribution=False,
                    minimum_resilient_budget_selected=False, final_deployment_selected=False))


def source_inputs():
    return dict(daily.source_inputs(), joint_reader=dict(path=str(READER_PATH), kind="source", max_bytes=65536))


def source_bindings_expected():
    return dict(joint_reader=str(READER_PATH), mathematical_core=str(MATH_PATH))


def modules(*, production=False):
    return dict(joint_reader=daily, **daily.modules(production=production))


def accepted_binding(record):
    sources = daily.accepted_binding(record)
    require({k: v["task_id"] for k, v in sources.items()} == TASKS, "accepted service inputs differ")
    return sources


def service_endpoints(weights, sse, counts, faults, normals):
    """Compute pooled RMSE before subtracting its paired same-arm normal."""
    numerator, denominator = weights @ sse, weights @ counts
    rmse = np.sqrt(np.divide(numerator, denominator, out=np.full_like(numerator, np.nan, dtype=float),
                             where=denominator > 0))
    return np.column_stack((rmse, rmse[:, faults] - rmse[:, normals]))


def upper_family(point, draws, rank):
    """One maximum over both endpoints; missing or constant draws get no bound."""
    require(draws.ndim == 2 and draws.shape[1] == len(point) and 1 <= rank <= len(draws),
            "wrong replicate or coordinate axis")
    finite = np.isfinite(point) & np.isfinite(draws).all(axis=0)
    varying = finite & (np.ptp(draws, axis=0) > 0)
    sd = np.full(len(point), np.nan)
    sd[varying] = draws[:, varying].std(axis=0, ddof=1)
    valid = varying & np.isfinite(sd) & (sd > 0)
    upper = np.full(len(point), np.nan)
    critical = None
    if valid.any():
        maxima = ((point[valid] - draws[:, valid]) / sd[valid]).max(axis=1)
        critical = float(np.partition(maxima, rank-1)[rank-1])
        upper[valid] = point[valid] + critical * sd[valid]
    rows = []
    for i, value in enumerate(point):
        reason = None
        if not finite[i]:
            reason = "undefined_point_or_replicate"
        elif not valid[i]:
            reason = "zero_or_nonfinite_bootstrap_sd"
        rows.append(dict(point=float(value) if np.isfinite(value) else None,
                         bootstrap_sd=float(sd[i]) if valid[i] else None,
                         simultaneous_upper=float(upper[i]) if valid[i] else None, undefined_reason=reason))
    return critical, rows


def endpoint_layout(columns, sse):
    """Normal references map through the accepted normal ledger, not column offsets."""
    normal_index = {c["normal_daily_column"]: j for j, c in enumerate(columns) if c["family"] == "normal"}
    faults = [j for j, c in enumerate(columns) if c["family"] != "normal"]
    normals = [normal_index[columns[j]["normal_daily_column"]] for j in faults]
    require(len(normal_index) == 88 and len(faults) == 704, "normal/fault widths differ")
    diff_index = {j: len(columns) + i for i, j in enumerate(faults)}
    endpoints = []
    for j in [*range(len(columns)), *faults]:
        c = columns[j]
        alias = c["same_count_condition_alias_of"]
        differential = len(endpoints) >= len(columns)
        if alias is not None:
            require(np.array_equal(sse[:, j], sse[:, alias]), "nominal aliases have different daily SSE")
            if differential:
                alias = diff_index[alias]
        endpoints.append(dict(c, service_coordinate=len(endpoints), endpoint=ENDPOINTS[int(differential)],
                              normal_coordinate=normal_index[c["normal_daily_column"]],
                              service_alias_of=alias))
    return endpoints, faults, normals


def infer(columns, arrays, core):
    require((core.REPLICATES, core.SEED, tuple(core.QUARTER_DAYS), tuple(core.BLOCK_DAYS)) ==
            (9999, 20261109, (90, 91, 92, 92), (28, 21, 21, 35)), "frozen common-day design differs")
    sse, counts = (np.asarray(arrays[k], dtype=float) for k in ("model_sse", "valid_count"))
    endpoints, faults, normals = endpoint_layout(columns, sse)
    require(len(endpoints) == 1496 and sum(e["service_alias_of"] is not None for e in endpoints) == 128,
            "joint endpoint count or aliases differ")
    point = service_endpoints(np.ones((1, 365)), sse, counts, faults, normals)[0]
    ids = np.arange(core.REPLICATES, dtype=np.int64)
    draws = np.empty((len(ids), len(endpoints)))
    for start in range(0, len(ids), 256):
        batch = ids[start:start+256]
        weights = np.array([np.bincount(core.day_indices(i), minlength=365) for i in batch], dtype=float)
        draws[batch] = service_endpoints(weights, sse, counts, faults, normals)
    critical, intervals = upper_family(point, draws, 9500)
    rows = [dict(e, **s) for e, s in zip(endpoints, intervals)]
    return ids, draws, critical, rows


def _maximum(values):
    # An undefined required condition prevents the whole suffix being certified.
    return None if any(x is None for x in values) else max(values)


def frontier(rows, budgets, methods):
    """Retain nonmonotone per-budget maxima alongside conservative suffix upper limits."""
    groups = {}
    for r in rows:
        groups.setdefault((r["case"], r["method"], r["original_budget"]), []).append(r)
    result = []
    for case, grid in budgets.items():
        for method in methods:
            reverse = []
            for b in reversed(grid):
                group = groups[(case, method, b)]
                record = dict(case=case, method=method, budget=b)
                for label, subset, expected in (
                    ("normal", [r for r in group if r["family"] == "normal"], 2),
                    ("rmse", [r for r in group if r["endpoint"] == ENDPOINTS[0]], 18),
                    ("degradation", [r for r in group if r["endpoint"] == ENDPOINTS[1]], 16)):
                    require(len(subset) == expected, "incomplete budget frontier")
                    point = _maximum([r["point"] for r in subset])
                    bound = _maximum([r["simultaneous_upper"] for r in subset])
                    suffix = label + "_suffix_upper"
                    record[label + "_point"] = point
                    record[label + "_upper"] = bound
                    record[label + "_limiting_coordinate"] = next(
                        (r["service_coordinate"] for r in subset if bound is not None and r["simultaneous_upper"] == bound), None)
                    record[suffix] = _maximum([bound, reverse[-1][suffix]]) if reverse else bound
                reverse.append(record)
            result.extend(reversed(reverse))
    return result


def run(binding, *, task, node, core, directory):
    import resource
    started = time.monotonic()
    accepted_binding(binding)
    columns, arrays = daily.assemble(*daily.read_inputs(binding))
    ids, draws, critical, rows = infer(columns, arrays, core)
    curves = frontier(rows, daily.BUDGETS, daily.METHODS)
    require(len(curves) == 44, "incomplete case/method/budget axis")
    directory.mkdir(parents=True, exist_ok=False)
    artifacts = {}
    for name, value in (("global_replicate_ids", ids), ("paired_service_estimates", draws)):
        with (directory / (name + ".npy")).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name + ".npy"] = dict(shape=list(value.shape), dtype=str(value.dtype))
    daily.write_json(directory / "intervals.json", dict(coordinates=rows, critical_value=critical,
        frontier=curves, unit="ug/m3", future_read=False))
    labels = list(curves[0])
    report = dict(specification()["expected_complete"], scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_inputs=binding, accepted_input_owner_alias_counts=dict(L1=2912, L2=1002),
        critical_value=critical, eligible_defined_coordinates=sum(r["undefined_reason"] is None for r in rows),
        nominal_endpoint_aliases=sum(r["service_alias_of"] is not None for r in rows),
        positive_degradation_points=sum(r["endpoint"] == ENDPOINTS[1] and r["point"] is not None
                                        and r["point"] > 0 for r in rows),
        frontier_columns=labels, frontier=[[r[k] for k in labels] for r in curves],
        artifacts=artifacts, runtime=dict(python=sys.version.split()[0], numpy=np.__version__,
            mathematical_core=core.__file__, joint_reader=daily.__file__, virtual_limit_bytes=daily.MEMORY_BYTES),
        worker_elapsed_seconds=time.monotonic()-started, worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        limitations=["Conditional 2022 time uncertainty; quarter-local blocks with Q4 cap, approximate coverage.",
                     "Worst among named conditions including mean of 99 random MSEs, not worst individual outage.",
                     "No event, spatial-tail, operational compliance or minimum-budget claim."])
    daily.write_json(directory / "complete.json", report, 32768)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(definition(), sort_keys=True))
        return 0
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    require(node in NODES and (os.getuid(), os.getgid()) == (1004, 1008) and re.fullmatch(r"t\d+", task)
            and Path.cwd() == Path(str(ROOT)) and Path(sys.executable).resolve() == Path(str(PYTHON)).resolve()
            and Path(__file__).resolve() == Path(str(SNAPSHOT / (NAME + ".py"))).resolve()
            and (sys.version.split()[0], np.__version__) == ("3.10.14", "2.1.3")
            and all(os.environ.get(k) == "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")),
            "new service bounds runtime differs")
    require(daily.read_json(SNAPSHOT / (NAME + ".json")) == definition(), "frozen service configuration differs")
    binding = daily.read_json(SNAPSHOT / "accepted_inputs.json")
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (daily.MEMORY_BYTES, hard))
    loaded = modules(production=True)
    require({k: str(Path(m.__file__).resolve()) for k, m in loaded.items()} == source_bindings_expected(),
            "installed source bindings differ")
    report = run(binding, task=task, node=node, core=loaded["mathematical_core"], directory=Path(str(OUTPUT)))
    print(json.dumps(dict(state=report["state"], complete=str(OUTPUT / "complete.json"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
