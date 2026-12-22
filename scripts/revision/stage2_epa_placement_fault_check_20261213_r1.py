"""Scheduleurm worker: check one original EPA placement/outage pilot on its own node."""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_stage2_epa_placement_fault_pilots_20261213_r1 as verify


NAME = "stage2_epa_placement_fault_check_20261213_r1"
VERIFIER = "verify_" + verify.NAME
ROOT = PurePosixPath(verify.ROOT.as_posix())
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
CASES = verify.CASES
STATE = "PLACEMENT_FAULT_PILOT_STORED_VERIFIED_PENDING_ACCEPTANCE"


def original_request(case, task_id, node, copied, summary):
    """Use the pilot receipt's case, ID and node, its first-copy metadata and its parsed complete.json."""
    if (copied["task_id"], copied["node"]) != (task_id, node):
        raise ValueError("copy and pilot receipt differ")
    request = dict(case=case, task_id=task_id, node=node, expected=summary, original_bytes=copied["original_bytes"],
                   original_exit_code=copied["original_exit_code"],
                   original_exit_token_matches=copied["original_exit_token_matches"],
                   first_copy_bytes_compared=copied["first_copy_bytes_compared"])
    specification(request)
    return request


def specification(request):
    saved = request["expected"]
    verify.check_original(request, saved)
    case = request["case"]
    budget, n, counts = (23,24,[628980,110248]) if case == CASES[0] else (94,16,[2561885,328882])
    owners = saved["computed_owner_coordinates"]
    if (not 0 < request["original_bytes"] <= 32768 or saved["runtime"] != RUNTIME
            or (saved["method"], saved["original_budget"], saved["views"], saved["valid_counts"],
                saved["nominal_conditions"], saved["paired_columns"], saved["calendar_days"])
            != ("sample_lmmse", budget, list(verify.VIEWS), counts, n, 2*n, 365)
            or not 0 < owners <= n or saved["daily_columns"] != 2*owners or saved["aliases"] != n-owners
            or any(not math.isfinite(saved[k]) or saved[k] <= 0 for k in ("elapsed_seconds","worker_peak_rss_KiB"))):
        raise ValueError("pilot summary coverage or resource report differs")
    output = OUTPUT / case
    expected = dict(schema=NAME, state=STATE, case=case, task_id=request["task_id"], node=request["node"],
                    uid=1004, gid=1008, output=str(output), runtime=RUNTIME, original_bytes=request["original_bytes"],
                    budget=budget, computed_owner_coordinates=owners, nominal_conditions=n, aliases=n-owners,
                    paired_columns=2*n, calendar_days=365, valid_counts=counts, prediction_recomputed=False,
                    future_read=False, inference_or_selection=False, scientific_acceptance=False)
    return dict(case=case, node=request["node"], output=str(output), complete=str(output/"complete.json"),
                expected_complete=expected)


def check_saved(request, node, task):
    """The verifying task has a new ID, never a new input directory or node."""
    spec = specification(request)
    if node != spec["node"] or not re.fullmatch(r"t\d+",task) or task == request["task_id"]:
        raise ValueError("verification requires a distinct task on the original node")
    original = ROOT / "data" / verify.NAME / spec["case"] / "complete.json"
    if Path(original).stat().st_size != request["original_bytes"]:
        raise ValueError("pilot summary size differs from first copy")
    result = verify.verify_stored(request)
    expected = spec["expected_complete"]
    if any(result[key] != value for key,value in expected.items()
           if key not in {"schema","output","runtime","original_bytes","inference_or_selection"}):
        raise ValueError("stored verification differs from original pilot")
    return dict(expected, scheduler_task_id=task, diagnostic_maxima=result["diagnostic_maxima"],
                nominal_point_directions=result["nominal_point_directions"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--request", type=json.loads, required=True)
    parser.add_argument("--write", action="store_true", required=True)
    args = parser.parse_args(argv)
    node = socket.gethostname().split(".",1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID","")
    if (args.case != args.request["case"] or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or (os.getuid(),os.getgid()) != (1004,1008) or Path.cwd().resolve() != Path(ROOT)
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME+".py"))
            or Path(verify.__file__).resolve() != Path(SNAPSHOT / (VERIFIER+".py"))
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm verification context required")
    import resource
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS, (4*1024**3,4*1024**3))
    import scipy
    if dict(python=sys.version.split()[0], numpy=verify.np.__version__, scipy=scipy.__version__) != RUNTIME:
        raise RuntimeError("verification runtime differs")
    report = check_saved(args.request, node, task)
    report.update(elapsed_seconds=time.monotonic()-started,
                  worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body) > 32768:
        raise ValueError("verification summary exceeds 32 KiB")
    directory = Path(report["output"])
    directory.mkdir(parents=True,exist_ok=False)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(state=STATE, case=args.case, scheduler_task_id=task, pilot_task_id=report["task_id"])))


if __name__ == "__main__":
    main()
