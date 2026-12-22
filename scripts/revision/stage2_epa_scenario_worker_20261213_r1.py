"""Per-case EPA empirical outage distributions from accepted annual totals only."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

if __package__:
    from . import stage2_epa_scenario_distribution_20261213_r1 as dist
    from . import stage2_epa_scenario_records_20261213_r1 as records
else:
    import stage2_epa_scenario_distribution_20261213_r1 as dist
    import stage2_epa_scenario_records_20261213_r1 as records


NAME = "stage2_epa_scenario_worker_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
CODE = ROOT/"code_snapshots"
SNAPSHOT, OUTPUT = CODE/NAME, ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
JOINS = {dist.L1: "stage2_epa_l1_fault_join_20261126_r1", dist.L2: "stage2_epa_l2_fault_join_20261205_r1"}
INPUTS = CODE/"stage2_epa_joint792_inference_20261205_r1"/"accepted_inputs.json"
BATCHES = CODE/JOINS[dist.L2]/"accepted_batches.json"
STATE = "EPA_EMPIRICAL_RANDOM_LOSS_DISTRIBUTIONS_PENDING_CHECK"
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")


def modules(case):
    """Reuse L1's bounded JSON reader for both scales, never either original worker entry."""
    result = {}
    for scale in dict.fromkeys((dist.L1, case)):
        name = JOINS[scale]
        path = CODE/name/(name+".py")
        spec = importlib.util.spec_from_file_location(name, str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if mod.CASE != scale or mod.NAME != name or Path(mod.__file__).resolve().as_posix() != str(path):
            raise ValueError("wrong original join module")
        result[scale] = mod
    return result[case], result[dist.L1]


def source_files(join, binding, batches):
    """Derive stat-only admission inputs on the node, without sending hundreds of paths."""
    case = join.CASE
    base, parts = records.layout(join, binding, batches)
    paths = {INPUTS: 65536, base/"complete.json": 32768, base/"descriptive.json": 1048576,
             base/"nominal_owner_join.json": 16777216}
    if case == dist.L2:
        paths.update({BATCHES: 65536, base/"source_bindings.json": 262144})
    for row in parts:
        folder = PurePosixPath(row["source_directory"])
        paths[folder/"complete.json"] = 32768
        if row["task_id"] != records.PILOTS[case]:
            paths[folder/"owner_records.json"] = 8388608
    return paths


def expected(case, task, node):
    if node not in NODES or not re.fullmatch(r"t[0-9]+", task) or task in records.JOINS.values():
        raise ValueError("new task on an approved node required")
    return dict(schema=NAME, state=STATE, case=case, scheduler_task_id=task, node=node,
                uid=1004, gid=1008, runtime=RUNTIME, output=str(OUTPUT/case),
                join_task=records.JOINS[case], original_pilot=records.PILOTS[case],
                total_direct_owners=5888 if case == dist.L1 else 7798, nominal_random_coordinates=8712,
                source_count=11 if case == dist.L1 else 246, empirical_groups=176,
                replicates_per_group=99, valid_counts=list(dist.COUNTS[case]), unit="ug/m3",
                weight_denominator=99, detail_file="empirical.json", future_read=False,
                daily_arrays_read=False, prediction_recomputed=False, inference_or_selection=False,
                scientific_acceptance=False)


def publish(directory, report, rows):
    summary = records.compact(report["case"], rows, distribution=dist)
    report.update(summary)
    body = (json.dumps(rows, separators=(",", ":"), allow_nan=False)+"\n").encode()
    report["detail_bytes"] = len(body)
    small = (json.dumps(report, separators=(",", ":"), allow_nan=False)+"\n").encode()
    if len(body) > 1048576 or len(small) > 32768:
        raise ValueError("empirical output exceeds planned size")
    directory.mkdir(parents=True, exist_ok=False)
    with (directory/"empirical.json").open("xb") as f:
        f.write(body)
    with (directory/"complete.json").open("xb") as f:
        f.write(small)
    return len(small)


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=JOINS)
    parser.add_argument("--write", action="store_true", required=True)
    case = parser.parse_args().case
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    report = expected(case, task, socket.gethostname().split(".", 1)[0])
    directory = Path(report["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(), os.getgid()) != (1004, 1008)
            or Path.cwd() != Path(ROOT) or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or not sys.dont_write_bytecode or directory.exists()
            or any(Path(m.__file__).resolve() != Path(SNAPSHOT/(m.__name__+".py")) for m in (dist, records))
            or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py"))
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("wrong scenario execution context or occupied output")
    resource.setrlimit(resource.RLIMIT_AS, (4*1024**3,)*2)
    started = time.monotonic()
    join, io = modules(case)
    if dict(python=sys.version.split()[0], numpy=io.np.__version__, scipy=scipy.__version__) != RUNTIME:
        raise RuntimeError("unexpected EPA runtime")
    binding = io.read_json(INPUTS, 65536)
    batches = io.read_json(BATCHES, 65536) if case == dist.L2 else None
    rows = records.recover(join, binding, batches, io=io, distribution=dist)
    report.update(elapsed_seconds=time.monotonic()-started,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    size = publish(directory, report, rows)
    print(json.dumps(dict(task_id=task, case=case, complete_bytes=size, state=STATE)))


if __name__ == "__main__":
    main()
