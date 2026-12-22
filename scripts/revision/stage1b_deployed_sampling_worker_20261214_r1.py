"""Observe the fixed training subspace at deployed German and M25 sites."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import stage1b_deployed_sampling_20261214_r1 as core
import stage1b_deployed_sampling_inputs_20261214_r1 as inputs
import stage1b_deployed_sampling_summary_20261214_r1 as summary

NAME = "stage1b_deployed_sampling_worker_20261214_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
STUDY = "stage1b_two_actual_mask_sampling_stability_20261106_r1"
SERVICE = "stage2_three_mature_retained_service_20261112_r1"
MEMORY = 4 * 1024**3
NODES = tuple("node%03d" % n for n in range(1, 7))


def original(name):
    spec = importlib.util.spec_from_file_location(name, Path(ROOT / "code_snapshots" / name / (name + ".py")))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compute(data, *, np):
    n, k = data["basis"].shape
    grid = [r["budget"] for r in data["service_rows"]]
    rows, details = core.profile(**data, np=np)
    report = summary.summarize(rows, details, data["mask"], data["deployed"], k, np=np)
    if [r["budget"] for r in report["by_budget"]] != grid:
        raise ValueError("sampling grid differs from the accepted service budgets")
    report.update(K=k, N=n, rows=len(data["mask"]))
    return report, details


def publish(folder, report, details):
    """Keep exact row sets and times on the node. Publish the summary last."""
    folder.mkdir(exist_ok=False)
    keys = ("schema", "case", "scheduler_task_id")
    with (folder / "patterns.json").open("x", encoding="utf-8") as stream:
        json.dump(dict({k: report[k] for k in keys if k in report}, patterns=details), stream,
                  allow_nan=False, separators=(",", ":"))
    body = json.dumps(report, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(body) > 32768:
        raise ValueError("unexpected sampling summary size")
    with (folder / "complete.json").open("xb") as stream:
        stream.write(body)


def run(case):
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008)
            or not re.fullmatch(r"t\d+", task) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("requires the approved single-thread Scheduleurm compute environment")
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
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original numerical runtime required")
    study, service = original(STUDY), original(SERVICE)
    data = inputs.load_case(case, study, service, np=np)
    report, details = compute(data, np=np)
    prior_task, service_task, _ = inputs.TASKS[case]
    report.update(schema=NAME, state="DEPLOYED_SAMPLING_PUBLISHED_PENDING_ACCEPTANCE",
                  scheduler_task_id=task, node=node, uid=os.getuid(), gid=os.getgid(), case=case,
                  output=str(folder), observation_task=study.CASES[case]["input_task"],
                  graph_task=study.CASES[case]["graph_task"], ranking_task=study.CASES[case]["ranking_task"],
                  static_task=study.CASES[case]["sampling_task"], previous_mask_task=prior_task,
                  partition_task="t30932", service_task=service_task, server_only_details="patterns.json",
                  signal_values_read=False, prediction_or_selection=False, future_read=False, scientific_acceptance=False,
                  python=sys.version.split()[0], numpy=np.__version__, memory_available_kib=available,
                  elapsed_before_publication=time.monotonic()-start, cpu_before_publication=time.process_time()-cpu,
                  peak_rss_before_publication_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(folder, report, details)
    return dict(case=case, scheduler_task_id=task, state=report["state"], budgets=len(report["by_budget"]),
                unique_patterns=report["unique_patterns"], new_svd_count=report["new_svd_count"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(inputs.TASKS), required=True)
    parser.add_argument("--write", action="store_true", required=True)
    print(json.dumps(run(parser.parse_args().case)), flush=True)
