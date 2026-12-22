"""EPA training-only dependence diagnostic; no prediction or validation reads.

Circular selector follows Andrew Patton's corrected author implementation:
https://public.econ.duke.edu/~ap172/opt_block_length_REV_dec07.txt
See Politis & White (2004), DOI10.1081/ETC-120028836, and the correction
by Patton, Politis & White (2009), DOI10.1080/07474930802459016.
The seasonal/proxy adaptation is the project's reviewed proposal, not a
coverage theorem of those papers. This module does not run a bootstrap.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = "stage2_epa_88101_training_block_length_20261110_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
IDENTITY_NAME = "stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1"
IDENTITY_PATH = ROOT / "code_snapshots" / IDENTITY_NAME / (IDENTITY_NAME + ".py")
CASES = ("L1__full_training", "L2__full_training")
CASE_FACTS = {"L1__full_training": (76, 63, "t26116", "epa_hourly_pm25_west_us_L1"),
    "L2__full_training": (312, 272, "t26120", "epa_hourly_pm25_us_L2")}
BOUNDARY_NAME = "stage1b_epa_88101_boundaries_20261101_r2"
ID_RECORD = ROOT / "data/stage2_epa_88101_baseline_sentinel_ids_20261107_r1/two_cases/complete.json"
VIEWS = ("all_network", "fixed_sentinel")
YEARS, QUARTERS = tuple(range(2018, 2022)), (1, 2, 3, 4)
TARGET_DAYS = {1: 90, 2: 91, 3: 92, 4: 92}
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
PROPOSAL = "logs/stage2_epa_88101_paired_simultaneous_inference_proposal_20261109_r1.json"
REVIEW = "logs/stage2_epa_88101_paired_simultaneous_inference_proposal_independent_review_20261109_r1.json"
SELECTOR_COLUMNS = ("case", "view", "year", "quarter", "proxy", "n_days", "status",
    "mhat", "M", "unclipped_cb_days", "cb_days", "author_Bmax_applied",
    "projected_2022_days", "zero_count_days", "raw_valid_hours")


def circular_block_length(series):
    """Author CIRCULAR branch on an actual90/91/92-day training quarter.

    Correlation and covariance each use a common trimmed lag matrix, with
    separate column means. This intentionally is not the full-series/n
    autocovariance variant used in some later implementations.
    """
    x = np.asarray(series, dtype=np.float64)
    if x.ndim != 1 or len(x) not in (90, 91, 92) or not np.isfinite(x).all():
        raise ValueError("selector requires one finite full-calendar quarter")
    n = len(x)
    result = dict(n_days=n, status="constant", mhat=None, M=None,
        unclipped_cb_days=None, cb_days=None, author_Bmax_applied=False)
    if np.all(x == x[0]):
        return result
    # For all supported quarter sizes the author's max(5,sqrt(log10(n))) is5.
    kn, mmax = 5, math.ceil(math.sqrt(n)) + 5
    bmax = math.ceil(min(3 * math.sqrt(n), n / 3))
    critical = 2 * math.sqrt(math.log10(n) / n)
    lagged = np.column_stack([x[mmax - lag:n - lag] for lag in range(mmax + 1)])
    centered = lagged - lagged.mean(axis=0)
    squares = np.sum(centered**2, axis=0)
    if np.any(squares == 0) or not np.isfinite(squares).all():
        return dict(result, status="undefined_trimmed_correlation")
    correlations = (centered[:, 1:].T @ centered[:, 0]) / np.sqrt(squares[1:] * squares[0])
    if not np.isfinite(correlations).all():
        return dict(result, status="undefined_trimmed_correlation")
    starts = [i + 1 for i in range(mmax - kn + 1)
        if np.all(np.abs(correlations[i:i + kn]) < critical)]
    significant = np.flatnonzero(np.abs(correlations) > critical) + 1
    if not starts and len(significant) == 0:
        return dict(result, status="undefined_mhat")
    mhat = starts[0] if starts else int(significant[-1])
    bandwidth = min(2 * mhat, mmax)
    lagged = np.column_stack([x[bandwidth - lag:n - lag] for lag in range(bandwidth + 1)])
    centered = lagged - lagged.mean(axis=0)
    covariance = (centered.T @ centered[:, 0]) / (n - bandwidth - 1)
    lags = np.arange(bandwidth + 1, dtype=np.float64)
    weights = np.where(lags / bandwidth < .5, 1., 2 * (1 - lags / bandwidth))
    g = float(2 * np.sum(weights[1:] * lags[1:] * covariance[1:]))
    long_run = float(covariance[0] + 2 * np.sum(weights[1:] * covariance[1:]))
    denominator = (4. / 3.) * long_run**2
    result.update(mhat=int(mhat), M=int(bandwidth))
    if denominator == 0 or not math.isfinite(denominator) or not math.isfinite(g):
        return dict(result, status="undefined_circular_denominator")
    length = float(np.cbrt(2 * g**2 / denominator) * np.cbrt(n))
    if not math.isfinite(length):
        return dict(result, status="undefined_circular_length")
    return dict(result, status="ok", unclipped_cb_days=length,
        cb_days=min(length, bmax), author_Bmax_applied=bool(length > bmax))


def daily_raw_statistics(raw, observed, center, timestamps_us, rows):
    """Full GMT days; observed raw concentration minus its saved training mean."""
    if (raw.ndim != 2 or raw.dtype != np.float64 or observed.dtype != np.bool_
            or observed.shape != raw.shape or center.dtype != np.float64
            or center.shape != (raw.shape[1],) or not np.isfinite(center).all()
            or timestamps_us.dtype != np.int64 or timestamps_us.shape != (len(raw),)
            or len(raw) == 0 or len(raw) % 24 or not np.array_equal(observed, np.isfinite(raw))):
        raise ValueError("raw truth, observed mask or saved original-unit mean differs")
    ticks = timestamps_us.astype("datetime64[us]")
    expected = ticks[0] + np.arange(len(ticks)) * np.timedelta64(1, "h")
    if ticks[0] != ticks[0].astype("datetime64[D]") or not np.array_equal(ticks, expected):
        raise ValueError("full consecutive GMT hours from midnight required")
    rows = np.asarray(rows, dtype=np.int64)
    if rows.ndim != 1 or not len(rows) or len(np.unique(rows)) != len(rows) or np.any(rows < 0) or np.any(rows >= raw.shape[1]):
        raise ValueError("fixed target rows differ")
    mask = observed[:, rows]
    residual = np.where(mask, raw[:, rows] - center[rows], 0.)
    sse = (residual**2).reshape(-1, 24, len(rows)).sum(axis=(1, 2))
    counts = mask.reshape(-1, 24, len(rows)).sum(axis=(1, 2), dtype=np.int64)
    if not np.isfinite(sse).all():
        raise ValueError("training daily original-unit error overflow")
    return ticks[::24].astype("datetime64[D]"), sse, counts


def diagnose_case(case, raw, observed, center, timestamps_us, sentinel_rows):
    """64 case/view/year/quarter cells across the two fixed cases; no fits."""
    if case not in CASES:
        raise ValueError("unknown fixed EPA case")
    ticks = np.arange(np.datetime64("2018-01-01T00", "h"), np.datetime64("2022-01-01T00", "h"),
        np.timedelta64(1, "h")).astype("datetime64[us]").astype(np.int64)
    if not np.array_equal(timestamps_us, ticks):
        raise ValueError("diagnostic reads exactly2018-2021, not validation or future")
    records = []
    for view, rows in (("all_network", np.arange(raw.shape[1])), ("fixed_sentinel", sentinel_rows)):
        days, sse, counts = daily_raw_statistics(raw, observed, center, timestamps_us, rows)
        for year in YEARS:
            for quarter in QUARTERS:
                start = np.datetime64("%04d-%02d-01" % (year, 3 * quarter - 2))
                stop = np.datetime64("%04d-%02d-01" % ((year + 1, 1) if quarter == 4 else (year, 3 * quarter + 1)))
                selected = (days >= start) & (days < stop)
                own_sse, own_count = sse[selected], counts[selected]
                count = int(own_count.sum())
                common = dict(case=case, view=view, year=year, quarter=quarter,
                    n_days=int(selected.sum()), zero_count_days=int(np.count_nonzero(own_count == 0)), raw_valid_hours=count)
                for kind in ("loss", "count"):
                    if count == 0:
                        estimate = dict(status="unavailable_zero_count", mhat=None, M=None,
                            unclipped_cb_days=None, cb_days=None, author_Bmax_applied=False)
                    else:
                        proxy = own_count.astype(np.float64) if kind == "count" else own_sse - (own_sse.sum() / count) * own_count
                        estimate = circular_block_length(proxy)
                    projected = (estimate["cb_days"] * (TARGET_DAYS[quarter] / common["n_days"])**(1 / 3)
                        if estimate["status"] == "ok" else None)
                    records.append({**common, **estimate, "proxy": kind, "projected_2022_days": projected})
    return records


def select_quarter_lengths(records):
    """Exact joint maximum and upward weekly rounding from the reviewed proposal."""
    expected = {(c, v, y, q, p) for c in CASES for v in VIEWS for y in YEARS for q in QUARTERS for p in ("loss", "count")}
    keys = [(r["case"], r["view"], r["year"], r["quarter"], r["proxy"]) for r in records]
    if len(keys) != len(expected) or set(keys) != expected:
        raise ValueError("training diagnostic requires128 unique proxy coordinates")
    output = []
    for quarter in QUARTERS:
        own = [r for r in records if r["quarter"] == quarter]
        valid = [r for r in own if r["status"] == "ok"]
        errors = [r for r in own if r["status"].startswith("undefined")]
        reason = "undefined_proxy_estimator" if errors else None
        if not any(r["proxy"] == "loss" for r in valid):
            reason = reason or "no_nonconstant_loss_proxy"
        maximum = max((r["projected_2022_days"] for r in valid), default=None)
        if maximum is not None and not math.isfinite(maximum):
            reason = reason or "nonfinite_projected_length"
        proposed = max(7, 7 * math.ceil(math.ceil(maximum) / 7)) if maximum is not None and math.isfinite(maximum) else None
        if proposed is not None and proposed >= TARGET_DAYS[quarter]:
            reason = reason or "selected_length_reaches_quarter"
        output.append(dict(quarter=quarter, target_days=TARGET_DAYS[quarter],
            maximum_projected_days=maximum, block_days=None if reason else proposed,
            status="unresolved" if reason else "training_diagnostic_resolved", reason=reason,
            nonconstant_loss_proxies=sum(r["proxy"] == "loss" for r in valid),
            constant_proxies=sum(r["status"] == "constant" for r in own),
            unavailable_proxies=sum(r["status"] == "unavailable_zero_count" for r in own),
            author_cap_count=sum(bool(r["author_Bmax_applied"]) for r in own)))
    return output


def load_identity():
    spec = importlib.util.spec_from_file_location("epa_training_identity_for_block_diagnostic", IDENTITY_PATH.as_posix())
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_math():
    """Admission import only; no array/metadata reads or calibration calls."""
    module = load_identity()
    return dict(identity_module=str(Path(module.__file__).resolve()))


def source_inputs(case):
    """Seven exact accepted assets per case plus one shared fixed-ID record."""
    n = CASE_FACTS[case][0]
    boundary = ROOT / "data" / (BOUNDARY_NAME + "__" + case)
    sources = {"boundary_manifest": dict(path=(boundary / "manifest.json").as_posix(), max_bytes=65536),
        "boundary_complete": dict(path=(boundary / "complete.json").as_posix(), max_bytes=65536),
        "accepted_ID_metadata": dict(path=ID_RECORD.as_posix(), max_bytes=32768)}
    for role, filename, size in (("raw", "train_pm25.npy", 35064 * n * 8),
            ("mask", "train_observed.npy", 35064 * n), ("timestamps", "train_timestamps_us.npy", 35064 * 8),
            ("physical_ids", "node_ids.npy", n * 44), ("center", "train_center_pm25.npy", n * 8)):
        sources[role] = dict(path=(boundary / filename).as_posix(), max_bytes=size + 65536)
    return sources


def read_training(case, identity):
    sources = source_inputs(case)
    def path(role):
        p = Path(sources[role]["path"])
        if not 0 < p.stat().st_size <= sources[role]["max_bytes"]:
            raise ValueError("training input exceeds its declared bound: " + role)
        return p
    def read(role):
        return json.loads(path(role).read_text(encoding="utf-8"))
    manifest, complete = read("boundary_manifest"), read("boundary_complete")
    n, capacity, boundary_task, scale_id = CASE_FACTS[case]
    summary = manifest.get("summary", {})
    if ((manifest.get("schema"), manifest.get("scale_id"), manifest.get("source_task_id")) != (BOUNDARY_NAME, scale_id, "t24652")
            or (summary.get("case"), summary.get("view"), summary.get("retained_stations"), summary.get("train_rows")) != (case, "full_training", n, 35064)
            or manifest.get("source_unit") != "Micrograms/cubic meter (LC)"
            or manifest.get("training_cohort_definition", {}).get("primary_parameter") != "88101"
            or any(manifest.get(k) is not False for k in ("validation_or_future_read", "fitting_center_or_scale_recomputed", "POC_selection_or_eligibility_recomputed"))
            or (complete.get("schema"), complete.get("scheduler_task_id"), complete.get("case"), complete.get("state")) !=
                (BOUNDARY_NAME, boundary_task, case, "OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY")
            or complete.get("summary") != summary or complete.get("validation_or_future_read") is not False):
        raise ValueError("accepted primary88101 training boundary binding differs")
    arrays = {}
    definitions = (("raw", "train_pm25.npy", (35064, n), "float64"),
        ("mask", "train_observed.npy", (35064, n), "bool"),
        ("timestamps", "train_timestamps_us.npy", (35064,), "int64"),
        ("physical_ids", "node_ids.npy", (n,), "U11"), ("center", "train_center_pm25.npy", (n,), "float64"))
    for role, filename, shape, dtype in definitions:
        value = np.load(path(role), mmap_mode="r", allow_pickle=False)
        if (value.shape != shape or value.dtype != np.dtype(dtype)
                or manifest["artifacts"].get(filename) != dict(shape=list(shape), dtype=str(np.dtype(dtype)))):
            raise ValueError("training array declaration differs: " + role)
        arrays[role] = value
    rank = identity.bind_IDs(case, read("accepted_ID_metadata"), arrays["physical_ids"], np=np)
    if int(arrays["mask"].sum()) != manifest["summary"]["training_observed_count"]:
        raise ValueError("training raw-valid count differs from accepted boundary")
    return arrays, rank[capacity:]


def binding_definition():
    return dict(schema=NAME, case="two_cases", cases=list(CASES),
        root=ROOT.as_posix(), python=PYTHON.as_posix(), snapshot=SNAPSHOT.as_posix(),
        output=(OUTPUT / "two_cases").as_posix(), identity_module=IDENTITY_PATH.as_posix(),
        proposal=PROPOSAL, proposal_review=REVIEW, training_GMT=["2018-01-01T00:00:00", "2022-01-01T00:00:00"],
        training_rows=35064, selector="Patton_corrected_author_CIRCULAR_common_trim_ddof1_Bmax",
        selector_columns=list(SELECTOR_COLUMNS), preexecution_block_days_by_quarter=None,
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=3600, blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        validation_or_future_read=False, refitting_or_prediction=False, bootstrap_or_count_selection=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=binding_definition())))
        return 0
    import resource
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task)
            or Path.cwd() != Path(ROOT.as_posix()) or Path(sys.executable).resolve() != Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve() != Path((SNAPSHOT / (NAME + ".py")).as_posix()).resolve()
            or (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("training diagnostic compute/task/source/runtime differs")
    if json.loads(Path((SNAPSHOT / (NAME + ".json")).as_posix()).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("training diagnostic fixed configuration differs")
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    directory = Path((OUTPUT / "two_cases").as_posix())
    directory.mkdir(parents=True, exist_ok=False)
    identity = load_identity()
    records = []
    for case in CASES:
        arrays, sentinel = read_training(case, identity)
        records.extend(diagnose_case(case, arrays["raw"], arrays["mask"], arrays["center"], arrays["timestamps"], sentinel))
        del arrays
    quarters = select_quarter_lengths(records)
    report = dict(schema=NAME, state="TRAINING_DEPENDENCE_DIAGNOSTIC_ONLY_NOT_INFERENCE",
        scheduler_task_id=task, node=node, uid=1004, gid=1008, binding=binding_definition(),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, identity_module=IDENTITY_PATH.as_posix()),
        quarters=quarters, all_quarters_resolved=all(q["status"] == "training_diagnostic_resolved" for q in quarters),
        selector_columns=list(SELECTOR_COLUMNS), selector_rows=[[r[k] for k in SELECTOR_COLUMNS] for r in records],
        validation_or_future_read=False, refitting_or_prediction=False, bootstrap_or_count_selection=False)
    body = json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    if len(body.encode("utf-8")) > 32768:
        raise RuntimeError("new scalar diagnostic exceeds32KiB small-result bound")
    with (directory / "complete.json").open("x", encoding="utf-8") as stream:
        stream.write(body)
    print(json.dumps(dict(state=report["state"], complete=(directory / "complete.json").as_posix(),
        all_quarters_resolved=report["all_quarters_resolved"])), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
