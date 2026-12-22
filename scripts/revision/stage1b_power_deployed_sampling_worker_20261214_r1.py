"""One fixed power deployment, original model coordinates and no signal values."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import stage1b_power_deployed_sampling_20261214_r1 as core
import stage1b_power_deployed_sampling_inputs_20261214_r1 as inputs
import stage1b_power_deployed_sampling_summary_20261214_r1 as summary

NAME = "stage1b_power_deployed_sampling_worker_20261214_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
NODES = tuple("node%03d" % n for n in range(1, 7))
MEMORY = 4 * 1024**3
RUNTIME = dict(python="3.10.14", numpy="2.1.3")


def original(name):
    path = Path(ROOT / "code_snapshots" / name / (name + ".py"))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expected(case, task, node):
    if case not in inputs.TASKS or node not in NODES or not re.fullmatch(r"t[0-9]+", task):
        raise ValueError("expected one power case on an approved compute node")
    spec = core.CASES[case]
    fixed, curve = inputs.TASKS[case]
    return dict(schema=NAME, state="POWER_DEPLOYED_SAMPLING_PUBLISHED_PENDING_ACCEPTANCE",
                case=case, scheduler_task_id=task, node=node, uid=1004, gid=1008,
                output=str(OUTPUT / case), N=spec["N"], K=spec["K"], rows=spec["validation_rows"],
                partition_task=fixed, service_task=curve, static_task="t11470" if case == inputs.TEXAS else "t28572",
                reconstruction_performed=False, signal_values_read=False, prediction_or_selection=False,
                future_read=False, scientific_acceptance=False, **RUNTIME)


def compute(data, *, np):
    report = core.profile(**data, np=np)
    first = np.flatnonzero(np.isin(data["original"], data["sentinels"]))[0]
    report.update(original_prefix_before_first_sentinel=int(first),
                  basis_frobenius_norm=float(np.linalg.norm(data["basis"], "fro")))
    if report["case"] != data["case"] or any(
            r["exact_metrics"] != data["points"][r["budget"]]
            for r in report["by_budget"] if r["origin"] == "static"):
        raise ValueError("sampling case or reused static point differs")
    summary.check(report, core.CASES[data["case"]])
    return report


def check_summary(report, wanted):
    """Local small-report check; original exit and copy identity remain separate."""
    if (any(type(report.get(k)) is not type(v) or report[k] != v for k, v in wanted.items())
            or not 0 < report["elapsed_before_publication"] <= 3600
            or not 0 <= report["cpu_before_publication"] <= 3600
            or not 0 < report["peak_rss_before_publication_kib"] <= MEMORY // 1024
            or report["memory_available_kib"] < MEMORY // 1024):
        raise ValueError("power sampling identity, runtime or resource mismatch")
    summary.check(report, core.CASES[wanted["case"]])


def publish(folder, report):
    body = json.dumps(report, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(body) > 32768:
        raise ValueError("power sampling summary exceeds 32 KiB")
    folder.mkdir(exist_ok=False)
    with (folder / "complete.json").open("xb") as stream:
        stream.write(body)


def run(case):
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    identity = expected(case, task, node)
    if ((os.getuid(), os.getgid()) != (1004, 1008) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("requires the single-thread Scheduleurm compute environment")
    folder = Path(OUTPUT / case)
    if folder.exists():
        raise FileExistsError(folder)
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines()
                     if s.startswith("MemAvailable:"))
    if available < MEMORY // 1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient available memory or CPU")
    start, cpu = time.monotonic(), time.process_time()
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    import numpy as np
    if dict(python=sys.version.split()[0], numpy=np.__version__) != RUNTIME:
        raise RuntimeError("original numerical runtime required")
    sampling, service = original(inputs.SAMPLING), original(inputs.SERVICES[case])
    report = compute(inputs.load_case(case, sampling, service, np=np), np=np)
    report.update(identity, memory_available_kib=available,
                  elapsed_before_publication=time.monotonic()-start, cpu_before_publication=time.process_time()-cpu,
                  peak_rss_before_publication_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(folder, report)
    return dict(case=case, scheduler_task_id=task, state=report["state"],
                budgets=len(report["by_budget"]), new_svd_count=report["new_svd_count"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(inputs.TASKS), required=True)
    parser.add_argument("--write", action="store_true", required=True)
    print(json.dumps(run(parser.parse_args().case)), flush=True)
