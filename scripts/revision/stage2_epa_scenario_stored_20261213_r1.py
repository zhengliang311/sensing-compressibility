"""Check stored EPA draw identities against annual owner totals and the two original join summaries."""
import argparse
from importlib import import_module
import json
from math import fsum, isclose, sqrt
import os
from pathlib import Path, PurePosixPath
import socket
import sys
import time


NAME = "stage2_epa_scenario_stored_20261213_r1"
PRIOR = "stage2_epa_scenario_worker_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
CODE = ROOT/"code_snapshots"
SNAPSHOT, OUTPUT, PRIOR_SNAPSHOT = CODE/NAME, ROOT/"data"/NAME, CODE/PRIOR
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
STATE = "EPA_STORED_RANDOM_SCENARIOS_CHECKED_PENDING_ACCEPTANCE"


def load_worker():
    if __package__:
        return import_module("." + PRIOR, __package__)
    sys.path.insert(0, str(PRIOR_SNAPSHOT))
    worker = import_module(PRIOR)
    for mod in (worker, worker.dist, worker.records):
        if Path(mod.__file__).resolve() != Path(PRIOR_SNAPSHOT/(mod.__name__+".py")):
            raise RuntimeError("wrong original EPA snapshot")
    return worker


def verify(case, report, detail, nominal, joined, sources):
    """Use stored draw indices, not the order of the nominal rows or the order of unique owners."""
    worker = load_worker()
    d = worker.dist
    if (joined["case"] != case or joined["scheduler_task_id"] != worker.records.JOINS[case]
            or report["case"] != case or report["join_task"] != joined["scheduler_task_id"]
            or report["methods"] != joined["method_codes"] or report["methods"] != list(d.METHODS)
            or report["views"] != list(d.VIEWS) or joined["family_codes"] != ["random", "leverage"]
            or report["replicates_per_group"] != 99):
        raise ValueError("case or join codes differ")
    # Reuse the approved source bindings for both legacy pilot formats. Resolve
    # each stored slot independently via its full nominal coordinate string.
    _, direct = d._index(case, nominal)
    losses = d._losses(case, direct, sources)
    owners = {r["coordinate_key"]: r["owner_key"] for r in nominal["nominal_coordinates"] if r["family"] == "random"}
    baseline = {(r[0], r[1], r[3], v): (r[4], r[5+3*v]) for r in joined["descriptive_rows"]
                if r[2] == 0 for v in range(2)}
    small = {tuple(r[:4]): r for r in report["rows"]}
    if (len(owners) != 8712 or len(baseline) != 176 or len(small) != 176
            or len(detail) != 176 or len(report["rows"]) != 176):
        raise ValueError("incomplete or duplicate groups")
    tied = 0
    for row in detail:
        k, p, method, view = (row[x] for x in ("original_budget", "nominal_percent", "method", "view"))
        m, v = d.METHODS.index(method), d.VIEWS.index(view)
        key = (k, m, p, v)
        if key not in small or key not in baseline:
            raise ValueError("unmatched stored group")
        failed, reference = baseline.pop(key)
        keys = [owners[f"{case}/k{k:04d}/random{i:02d}/p{p}/{method}"] for i in range(99)]
        values = row["rmse_by_replicate"]
        if (row["case"] != case or row["valid_count"] != d.COUNTS[case][v]
                or failed != (k*p+99)//100 or row["failed_count"] != failed
                or row["realized_fraction"] != failed/k or row["unique_owners"] != len(set(keys))
                or values != [sqrt(losses[o, view]) for o in keys]):
            raise ValueError("stored nominal draw, owner count or denominator differs")
        high = max(values)
        worst = [i for i in range(99) if values[i] == high]
        mixture = sqrt(fsum(x*x for x in values)/99)
        if (row["worst_replicates"] != worst
                or small.pop(key) != [*key, failed, len(set(keys)), row["rmse_original"],
                                      min(values), high, worst[0], len(worst)]
                or not all(isclose(mixture, x, rel_tol=1e-11, abs_tol=1e-12)
                           for x in (row["rmse_original"], reference))):
            raise ValueError("extremes, ties or original random mixture differ")
        tied += len(worst) > 1
    return dict(groups=len(detail), nominal_view_values=99*len(detail), checked_owners=len(direct),
                tied_groups=tied, original_join_matches=True, all_draws_in_order=True, all_worst_ties_match=True)


def expected(case, task, node, source_task, summary_bytes, detail_bytes):
    w = load_worker()
    source = w.expected(case, source_task, node)
    if (not task.startswith("t") or not task[1:].isdigit()
            or task in (source_task, source["join_task"], source["original_pilot"])
            or not 0 < summary_bytes <= 32768 or not 0 < detail_bytes <= 1048576):
        raise ValueError("new stored check task and original first-copy sizes required")
    return dict(schema=NAME, state=STATE, case=case, scheduler_task_id=task, node=node,
                source_task=source_task, join_task=source["join_task"], summary_bytes=summary_bytes,
                detail_bytes=detail_bytes, output=str(OUTPUT/case), runtime=RUNTIME, uid=1004, gid=1008,
                valid_counts=source["valid_counts"], weight_denominator=99, groups=176,
                nominal_view_values=17424, checked_owners=source["total_direct_owners"],
                original_join_matches=True, all_draws_in_order=True, all_worst_ties_match=True,
                inference_or_selection=False, daily_arrays_read=False, future_read=False,
                scientific_acceptance=False)


def check_files(case, source_task, node, summary_bytes, detail_bytes, worker, join, io):
    read = io.read_json
    base = worker.OUTPUT/case
    summary = base/"complete.json"
    empirical = base/"empirical.json"
    if Path(summary).stat().st_size != summary_bytes or Path(empirical).stat().st_size != detail_bytes:
        raise ValueError("original distribution file sizes changed")
    report = read(summary, 32768)
    if (any(report[k] != v for k, v in worker.expected(case, source_task, node).items())
            or report["detail_bytes"] != detail_bytes):
        raise ValueError("stored distribution differs from original task")
    binding = read(worker.INPUTS, 65536)
    batches = read(worker.BATCHES, 65536) if case == worker.dist.L2 else None
    root, parts = worker.records.layout(join, binding, batches)
    if batches is not None:
        links = read(root/"source_bindings.json", 262144)
        if links["accepted_batches"] != batches or links["original_sources"] != parts:
            raise ValueError("original L2 owner source binding changed")
    return verify(case, report, read(empirical, 1048576), read(root/"nominal_owner_join.json", 16777216),
                  read(root/"complete.json", 32768), worker.records._sources(case, parts, read))


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--source-task", required=True)
    parser.add_argument("--summary-bytes", required=True, type=int)
    parser.add_argument("--detail-bytes", required=True, type=int)
    parser.add_argument("--node", required=True, choices=NODES)
    parser.add_argument("--write", required=True, action="store_true")
    args = parser.parse_args()
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    node = socket.gethostname().split(".", 1)[0]
    worker = load_worker()
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or node != args.node
            or (os.getuid(), os.getgid()) != (1004, 1008) or args.case not in worker.JOINS
            or Path.cwd() != Path(ROOT) or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or not sys.dont_write_bytecode or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py"))
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("wrong stored verification context")
    result = expected(args.case, task, node, args.source_task, args.summary_bytes, args.detail_bytes)
    target = Path(result["output"])
    if target.exists():
        raise FileExistsError(target)
    resource.setrlimit(resource.RLIMIT_AS, (4*1024**3,)*2)
    started = time.monotonic()
    join, io = worker.modules(args.case)
    if dict(python=sys.version.split()[0], numpy=io.np.__version__, scipy=scipy.__version__) != RUNTIME:
        raise RuntimeError("unexpected EPA runtime")
    facts = check_files(args.case, args.source_task, node, args.summary_bytes, args.detail_bytes, worker, join, io)
    if any(result[k] != v for k, v in facts.items() if k != "tied_groups"):
        raise ValueError("stored verification counts differ")
    result.update(facts, elapsed_seconds=time.monotonic()-started,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    target.mkdir(parents=True, exist_ok=False)
    with (target/"complete.json").open("x", encoding="utf-8") as out:
        json.dump(result, out, allow_nan=False, separators=(",", ":"))
        out.write("\n")
    print(json.dumps(dict(case=args.case, task_id=task, state=STATE)))


if __name__ == "__main__":
    main()
