"""One common EPA paired inference from accepted daily statistics, not prediction."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = "stage2_epa_88101_paired_inference_20261110_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
MATH_NAME = "stage2_epa_88101_paired_inference_math_20261110_r1"
MATH_PATH = SNAPSHOT / (MATH_NAME + ".py")
DAILY_NAME = "stage2_epa_88101_validation_daily_statistics_20261110_r2"
DAILY_OUTPUT = ROOT / "data" / DAILY_NAME / "two_cases"
DAILY_TASK = "t30919"  # Actual r2 original accepted by the main and independent reviewers.
DAILY_ACCEPTANCE = "logs/stage2_epa_88101_validation_daily_statistics_terminal_acceptance_20261110_r2.json"
DAILY_ORIGINAL = "logs/" + DAILY_NAME + "_originals/complete.json"
METHOD_REVIEW = "logs/stage2_epa_88101_paired_simultaneous_actual_design_independent_review_20261110_r1.json"
MATH_REVIEW = "logs/" + MATH_NAME + "_source_independent_review.json"
MATH_TESTS = "logs/" + MATH_NAME + "_first_tests.json"
CASES = ("L1__full_training", "L2__full_training")
METHODS = ("sample_lmmse", "tikhonov", "strict_bandlimited")
VIEWS = ("all_network", "fixed_sentinel")
BUDGETS = {CASES[0]: [2,4,8,11,15,23,32,38,47,53,63], CASES[1]: [6,16,31,47,62,94,136,156,204,218,272]}
DAILY_COLUMNS = ("case", "method", "budget", "view", "status", "daily_column", "source_task", "unavailable_reasons", "hours_below_K_op")
INTERVAL_COLUMNS = ("case", "method", "budget", "view", "status", "daily_column", "observed_gain", "skill", "bootstrap_sd",
    "simultaneous_lower", "positive_gain", "undefined_reason", "source_unavailable_reasons", "hours_below_K_op")
NODES = tuple("node%03d" % i for i in range(1,7))
MEMORY_BYTES = 4 * 1024**3


def binding_definition():
    return dict(schema=NAME, case="two_cases", root=ROOT.as_posix(), python=PYTHON.as_posix(),
        snapshot=SNAPSHOT.as_posix(), output=(OUTPUT / "two_cases").as_posix(), mathematical_core=MATH_PATH.as_posix(),
        daily_source=DAILY_OUTPUT.as_posix(), daily_task=DAILY_TASK, daily_acceptance=DAILY_ACCEPTANCE,
        method_review=METHOD_REVIEW, cases=list(CASES), methods=list(METHODS), budgets=BUDGETS, primary_views=list(VIEWS),
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], calendar_days=365,
        reserved_primary_coordinates=132, available_daily_columns=88, explicit_unavailable_coordinates=44,
        replicates=9999, global_replicate_ids=[0,9999], seed=20261109, quarter_day_counts=[90,91,92,92], block_days=[28,21,21,35],
        alpha_one_sided_family=.05, critical_order_one_based=9500,
        estimand="matched_reference_minus_model_hourly_MSE", joint_family="all_inferentially_defined_eligible_primary_coordinates",
        selection="each_case_method_smallest_tested_k_with_positive_both_views_at_k_and_all_larger_feasible_budgets",
        quantity_name="minimum_tested_reconstruction_gain_budget_not_business_sufficient_count",
        positions_rule="unchanged_training_prefix; fixed13_or40_sentinel_sites_never_candidates",
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=3600,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        prediction_or_training=False, future_read=False, daily_statistics_recomputed=False,
        output_policy="replicate_arrays_server_only; complete_intervals_and_selection_json_max32768B")


def load_core():
    spec = importlib.util.spec_from_file_location("epa_production_common_inference_math", MATH_PATH.as_posix())
    module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
    if (module.REPLICATES, module.SEED, module.QUARTER_DAYS, module.BLOCK_DAYS, module.VIEWS) != (
            9999,20261109,(90,91,92,92),(28,21,21,35),VIEWS):
        raise ValueError("installed reviewed common inference constants differ")
    return module


def load_math():
    return dict(mathematical_core=str(Path(load_core().__file__).resolve()))


def source_inputs():
    return {name: dict(path=(DAILY_OUTPUT / filename).as_posix(), max_bytes=size) for name, filename, size in (
        ("daily_complete", "complete.json",32768), ("day_start_us", "day_start_us.npy",365*8+512),
        ("model_sse", "model_sse.npy",365*88*8+512),
        ("matched_reference_sse", "matched_reference_sse.npy",365*88*8+512),
        ("valid_count", "valid_count.npy",365*88*8+512))}


def validate_daily_record(report):
    if not isinstance(DAILY_TASK,str) or not re.fullmatch(r"t\d+", DAILY_TASK):
        raise RuntimeError("actual accepted daily task is not bound; no inference")
    own = report.get("binding", {})
    if ((report.get("schema"),report.get("state"),report.get("scheduler_task_id"),report.get("uid"),report.get("gid")) !=
            (DAILY_NAME,"DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE",DAILY_TASK,1004,1008)
            or report.get("node") not in NODES
            or own.get("schema") != DAILY_NAME or own.get("output") != DAILY_OUTPUT.as_posix()
            or own.get("budgets") != BUDGETS or own.get("methods") != list(METHODS) or own.get("views") != list(VIEWS)
            or own.get("validation_GMT") != ["2022-01-01T00:00:00", "2023-01-01T00:00:00"]
            or own.get("accepted_quarter_block_days") != [28,21,21,35]
            or any(report.get(k) is not False for k in ("prediction_or_training","bootstrap_or_count_selection","future_read"))
            or (report.get("calendar_days"),report.get("primary_coordinates"),report.get("available_primary_coordinates"),report.get("unavailable_primary_coordinates")) != (365,132,88,44)
            or report.get("totals_closure",{}).get("coordinates") != 88 or report.get("totals_closure",{}).get("exact_valid_counts") is not True
            or report.get("ledger_columns") != list(DAILY_COLUMNS)):
        raise ValueError("accepted daily publication/source/binding differs")
    ledger = report.get("ledger_rows", [])
    expected = [(c,m,k,v) for c in CASES for m in METHODS for k in BUDGETS[c] for v in VIEWS]
    if len(ledger) != 132 or any(len(r) != len(DAILY_COLUMNS) for r in ledger) or [tuple(r[:4]) for r in ledger] != expected:
        raise ValueError("daily ledger has a missing/duplicate/reordered family coordinate")
    column = 0
    for row in ledger:
        if row[1] == "strict_bandlimited":
            if row[4] != "unavailable" or row[5] is not None or not row[7]:
                raise ValueError("explicit unavailable daily outcome changed")
        else:
            if row[4] != "available" or type(row[5]) is not int or row[5] != column:
                raise ValueError("daily coordinate-to-column mapping differs")
            column += 1
    return ledger


def read_daily():
    sources = source_inputs()
    def path(role):
        p = Path(sources[role]["path"])
        if not 0 < p.stat().st_size <= sources[role]["max_bytes"]: raise ValueError("daily input absent/oversized: " + role)
        return p
    report = json.loads(path("daily_complete").read_text(encoding="utf-8"))
    ledger = validate_daily_record(report); arrays = {}
    for name in ("day_start_us","model_sse","matched_reference_sse","valid_count"):
        shape = (365,) if name == "day_start_us" else (365,88)
        dtype = "int64" if name in ("day_start_us","valid_count") else "float64"
        value = np.load(path(name), mmap_mode="r", allow_pickle=False)
        if value.shape != shape or value.dtype != np.dtype(dtype) or report.get("artifacts",{}).get(name + ".npy") != dict(shape=list(shape),dtype=dtype):
            raise ValueError("daily inference input declaration differs: " + name)
        arrays[name] = value
    expected_days = np.arange(np.datetime64("2022-01-01"),np.datetime64("2023-01-01")).astype("datetime64[us]").astype(np.int64)
    if not np.array_equal(arrays["day_start_us"], expected_days): raise ValueError("complete365-day GMT calendar differs")
    return ledger, arrays


def join_intervals(ledger, inference, core):
    """Reattach every reserved coordinate; select on the complete feasible grids."""
    if len(inference["coordinates"]) != 88: raise ValueError("joint inference coordinate count differs")
    rows, outcomes = [], {(c,m): {k: {} for k in BUDGETS[c]} for c in CASES for m in METHODS}
    for original in ledger:
        case, method, k, view, status, column = original[:6]
        result = (dict(observed_gain=None,skill=None,bootstrap_sd=None,simultaneous_lower=None,
            positive_gain=False,undefined_reason="accepted_method_budget_unavailable") if status == "unavailable" else inference["coordinates"][column])
        state = "unavailable" if status == "unavailable" else "defined" if result["undefined_reason"] is None else "inferentially_undefined"
        rows.append([case,method,k,view,state,column,*[result[key] for key in (
            "observed_gain","skill","bootstrap_sd","simultaneous_lower","positive_gain","undefined_reason")],original[7],original[8]])
        outcomes[case,method][k][view] = result["simultaneous_lower"]
    selections = [dict(case=c,method=m,feasible_budgets=BUDGETS[c],
        **core.minimum_sustained_budget(BUDGETS[c],outcomes[c,m])) for c in CASES for m in METHODS]
    return rows, selections


def run(*, task, node):
    ledger, arrays = read_daily(); core = load_core()
    directory = Path((OUTPUT / "two_cases").as_posix()); directory.mkdir(parents=True, exist_ok=False)
    ids, estimates = core.paired_estimates(arrays["model_sse"],arrays["matched_reference_sse"],arrays["valid_count"],range(9999))
    inference = core.summarize(arrays["model_sse"],arrays["matched_reference_sse"],arrays["valid_count"],[(ids,estimates)])
    rows, selections = join_intervals(ledger,inference,core)
    artifacts = {}
    for name, value in (("global_replicate_ids",ids),("paired_gain_estimates",estimates)):
        with (directory / (name + ".npy")).open("xb") as stream: np.save(stream,value,allow_pickle=False)
        artifacts[name + ".npy"] = dict(shape=list(value.shape),dtype=str(value.dtype))
    report = dict(schema=NAME,state="PAIRED_FIXED_NETWORK_INFERENCE_PUBLISHED_NOT_FINAL_DEPLOYMENT",
        scheduler_task_id=task,node=node,uid=1004,gid=1008,binding=binding_definition(),
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__,mathematical_core=MATH_PATH.as_posix()),
        daily_source_task=DAILY_TASK,daily_source_complete=(DAILY_OUTPUT / "complete.json").as_posix(),
        replicate_ids_complete_unique=True,replicates=9999,seed=20261109,one_common_draw_per_replicate=True,
        joint_family_reserved=132,available_daily_columns=88,explicit_unavailable_coordinates=44,
        eligible_defined_coordinates=inference["eligible_defined_coordinates"],critical_value=inference["critical_value"],
        interval_estimand=inference["interval_estimand"],interval_columns=list(INTERVAL_COLUMNS),interval_rows=rows,
        quantity_name="minimum_tested_reconstruction_gain_budget",quantity_by_case_method=selections,artifacts=artifacts,
        limitations=["Conditional fixed networks and one validation year; quarterly circular blocks omit cross-quarter dependence.",
            "Q4 count proxy159.1658297115581 hit author29-day cap before joint35-day rounding; nominal approximate95% coverage is not empirically guaranteed.",
            "First12 validation point estimates preceded design; no retrospective complete preregistration claim.",
            "Matched-reference reconstruction gain is not cross-decoder superiority, business sufficiency, fault robustness or final deployment approval."],
        prediction_or_training=False,future_read=False,daily_statistics_recomputed=False,final_deployment_selected=False)
    body = (json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768: raise RuntimeError("paired interval summary exceeds32768B")
    with (directory / "complete.json").open("xb") as stream: stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--write",action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",binding=binding_definition()))); return 0
    import resource
    if not isinstance(DAILY_TASK,str) or not re.fullmatch(r"t\d+",DAILY_TASK): raise RuntimeError("accepted daily task unbound")
    node,task=socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r"t\d+",task)
            or Path.cwd()!=Path(ROOT.as_posix()) or Path(sys.executable).resolve()!=Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve()!=Path((SNAPSHOT/(NAME+".py")).as_posix()).resolve()
            or (sys.version.split()[0],np.__version__)!=("3.10.14","2.1.3")
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("paired inference compute/task/source/runtime differs")
    if json.loads(Path((SNAPSHOT/(NAME+".json")).as_posix()).read_text(encoding="utf-8"))!=binding_definition():
        raise RuntimeError("paired inference fixed configuration differs")
    _,hard=resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    report=run(task=task,node=node)
    print(json.dumps(dict(state=report["state"],complete=(OUTPUT/"two_cases/complete.json").as_posix())),flush=True)
    return 0


if __name__=="__main__": raise SystemExit(main())
