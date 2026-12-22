"""One forward M25 fold per Scheduleurm task. Publish weekly sufficient totals only."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_webtris_excursion_assets_20261214_r1 as assets
import stage2_webtris_excursion_fold_20261214_r1 as fold
import stage2_webtris_excursion_predict_20261214_r1 as prediction
import stage2_webtris_training_excursion_20261214_r1 as metrics

NAME = "stage2_webtris_excursion_worker_20261214_r1"
STATE = "M25_TRAINING_EXCURSIONS_PUBLISHED_PENDING_ACCEPTANCE"
ROOT = assets.ROOT
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
NEW = (assets, fold, assets.prefixes, prediction, metrics)
ORDER = "stage1b_full_training_complete_ranking_20261020_r1"
COV = "stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1"
SOURCES = dict(
    ordering=ROOT / "code_snapshots" / ORDER / (ORDER + ".py"),
    ranking_core=ROOT / "code_snapshots" / ORDER / "stage2_stage1_guided_complete_ranking.py",
    shrinkage=ROOT / "code_snapshots" / COV / (COV + ".py"),
    decoder=ROOT / "code_snapshots/stage2_epa_88101_validation_service_20261109_r1/scripts/revision/stage2_train_only_sample_lmmse_validation.py",
)


def load_modules():
    result = {}
    for role, path in SOURCES.items():
        spec = importlib.util.spec_from_file_location(path.stem, str(path))
        module = importlib.util.module_from_spec(spec)
        sys.modules[path.stem] = module
        spec.loader.exec_module(module)
        result[role] = module
    if (result["ordering"].CORE_NAME != SOURCES["ranking_core"].stem
            or result["shrinkage"].POLICY != result["decoder"].SHRINKAGE_POLICY
            or result["shrinkage"].RCOND_MIN != result["decoder"].COVARIANCE_RCOND_LOWER_BOUND_MIN):
        raise ValueError("different ordering or covariance convention")
    return result


def expected(view, task, node):
    length, n, k = assets.prefixes.FOLDS[view]
    if node not in NODES or not re.fullmatch(r"t\d+", task):
        raise ValueError("expected an allocated CPU node and task")
    return dict(schema=NAME, state=STATE, view=view, scheduler_task_id=task, node=node,
                uid=1004, gid=1008, output=str(OUTPUT / view), runtime=RUNTIME,
                boundary_task="t7278", graph_task=assets.GRAPHS[view], N=n, K_op=k,
                fitted_rows=length, held_rows=1344, fixed_sites=75, candidates=n-75,
                source_unit=assets.UNIT, seed=list(assets.prefixes.SEED),
                scoring="observed_unretained_only", validation_or_future_read=False,
                scientific_acceptance=False)


def check_summary(report, wanted):
    if any(report[key] != value for key, value in wanted.items()):
        raise ValueError("different M25 source or task")
    grid = assets.prefixes.budgets(wanted["view"])
    if ([row["budget"] for row in report["budgets"]] != list(grid)
            or not 0 <= report["shrinkage_alpha"] <= 1
            or not 1e-10 <= report["covariance_rcond_lower_bound"] <= 1):
        raise ValueError("missing budget, repeated prefix or different fit")
    previous = [wanted["N"] * metrics.WEEK] * 2
    for row in report["budgets"]:
        b = row["budget"]
        if ([tuple(pair) for pair in row["sources"]] != grid[b]
                or [w["week"] for w in row["weeks"]] != [1, 2]):
            raise ValueError("wrong aliases or week order")
        for i, w in enumerate(row["weeks"]):
            n, a, u = w["valid_count"], w["flagged_valid"], w["unflagged_valid"]
            total, flagged = w["unretained_count"], w["flagged_count"]
            s, f, rest = w["sse"], w["flagged_sse"], w["unflagged_sse"]
            largest = w["max_unflagged_abs_error"]
            if (total != (wanted["N"] - b) * metrics.WEEK or a+u != n or n > previous[i]
                    or not 0 <= a <= flagged <= total or not 0 <= u <= total-flagged
                    or not all(math.isfinite(x) and x >= 0 for x in (s, f, rest))
                    or not math.isclose(s, f+rest, rel_tol=1e-12)
                    or (not a and f != 0) or (not u and rest != 0)
                    or w["p"] != (a/n if n else None) or w["q"] != (f/s if s else None)
                    or (largest is None) != (u == 0)
                    or (u and (largest < 0 or not rest/u*(1-1e-12) <= largest*largest <= rest*(1+1e-12)))):
                raise ValueError("weekly coverage, squared errors or alert fractions disagree")
            previous[i] = n


def compute(view, modules):
    paths = assets.paths(view)
    def metadata(role):
        path = Path(paths[role])
        if not 0 < path.stat().st_size <= 65536:
            raise ValueError("unexpected metadata size: "+role)
        return json.loads(path.read_bytes())

    declarations = assets.bind(view, metadata("boundary_complete"), metadata("manifest"),
                               metadata("graph_complete"))

    def array(role):
        a = np.load(paths[role], mmap_mode="r", allow_pickle=False)
        if dict(shape=list(a.shape), dtype=str(a.dtype)) != declarations[role]:
            raise ValueError("different array: "+role)
        return a

    inputs = {role: array(role) for role in declarations if role != "held_volume"}
    return fold.evaluate(view, inputs, lambda: array("held_volume"), **modules)


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--view", choices=assets.GRAPHS, required=True)
    parser.add_argument("--write", action="store_true", required=True)
    view = parser.parse_args().view
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    node = socket.gethostname().split(".", 1)[0]
    wanted = expected(view, task, node)
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(), os.getgid()) != (1004,1008)
            or Path.cwd().resolve() != Path(ROOT) or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME+".py"))
            or any(Path(m.__file__).resolve() != Path(SNAPSHOT / (m.__name__+".py")) for m in NEW)
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__) != RUNTIME
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("different execution context")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines()
                     if s.startswith("MemAvailable:"))
    if available < 4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS, (4096*1024**2,)*2)
    directory = Path(wanted["output"])
    directory.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    report = dict(wanted, worker_pid=os.getpid(), started_epoch=time.time())
    report.update(compute(view, load_modules()))
    check_summary(report, wanted)
    report.update(elapsed_seconds=time.monotonic()-start, peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report, separators=(",",":"), allow_nan=False)+"\n").encode()
    if len(body) > 32768:
        raise ValueError("summary too large")
    with (directory / "complete.json").open("xb") as f:
        f.write(body)
    print(json.dumps(dict(task_id=task, worker_pid=os.getpid(), view=view, state=STATE, complete_bytes=len(body))), flush=True)


if __name__ == "__main__":
    main()
