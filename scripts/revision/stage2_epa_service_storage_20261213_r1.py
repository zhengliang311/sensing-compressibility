"""Scheduleurm worker: check the stored t46039 family, leaving its publication intact."""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import sys
import time

if __package__:
    from . import verify_stage2_epa_service_bounds_20261213_r1 as stored
else:
    import verify_stage2_epa_service_bounds_20261213_r1 as stored

NAME = "stage2_epa_service_storage_20261213_r1"
ROOT = PurePosixPath(stored.ROOT.as_posix())
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT = ROOT / "code_snapshots" / NAME
ORIGINAL = ROOT / "data" / stored.NAME / "two_cases"
OUTPUT = ROOT / "data" / NAME / "two_cases"
NODE = "node001"
TASK = "t46039"
MEMORY = 4096 * 1024**2
require = stored.require


def original_request(receipt, first_copy, body, accepted_inputs):
    """Local handoff from the continuation collector, not the rejected first submission."""
    require((receipt["task_id"], receipt["node"], receipt["output"], receipt["signature"],
             receipt["state"]) == (TASK, NODE, str(ORIGINAL), "sensing-compressibility/" + stored.NAME,
                                    "SCHEDULEURM_SUBMITTED_NOT_ACCEPTED"), "service receipt differs")
    require(first_copy["state"] == "FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE"
            and first_copy["original"] == f"logs/{stored.NAME}_originals/complete.json"
            and 0 < len(body) == first_copy["original_bytes"] <= 32768, "wrong original small copy")
    request = {k: first_copy[k] for k in ("task_id", "node", "original_exit_code",
                                          "original_exit_token_matches", "first_copy_bytes_compared")}
    summary = json.loads(body)
    request["expected"] = summary
    require((request["task_id"], request["node"]) == (TASK, NODE)
            and summary["accepted_inputs"] == accepted_inputs, "task, node or accepted inputs differ")
    stored.check_original(request, summary)
    return request


def specification():
    return dict(output=str(OUTPUT), complete=str(OUTPUT / "complete.json"),
                resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600),
                expected_complete=dict(schema=NAME, state="EPA_1496_STORED_VERIFIED_PENDING_ACCEPTANCE",
                    task_id=TASK, joint_coordinates=1496, replicates=9999, nominal_endpoint_aliases=128,
                    frontier_rows=44, source_daily_inputs_read=False, resampled=False,
                    future_read=False, scientific_acceptance=False))


def definition():
    return dict(specification(), original_node=NODE, original_directory=str(ORIGINAL),
                verification_input=str(SNAPSHOT / "original.json"), python=str(PYTHON))


def required_inputs():
    inputs = dict(runtime=dict(path=str(PYTHON), kind="runtime"),
                  request=dict(path=str(SNAPSHOT / "original.json"), kind="json", max_bytes=36864),
                  complete=dict(path=str(ORIGINAL / "complete.json"), kind="json", max_bytes=32768),
                  intervals=dict(path=str(ORIGINAL / "intervals.json"), kind="json", max_bytes=2 * 1024**2))
    for name, item in stored.ARTIFACTS.items():
        inputs[name] = dict(path=str(ORIGINAL / name), kind="array",
                            max_bytes=8 * math.prod(item["shape"]) + 512)
    return inputs


def modules(*, production):
    return dict(verifier=stored)


def source_bindings_expected():
    return dict(verifier=str(SNAPSHOT / ("verify_" + stored.NAME + ".py")))


def publish(request, task, directory):
    import resource
    require(re.fullmatch(r"t\d+", task) and task != TASK and request["node"] == NODE
            and request["task_id"] == TASK, "original and verification identities differ")
    started = time.monotonic()
    facts = stored.verify_stored(request)
    report = dict(facts, schema=NAME, scheduler_task_id=task, worker_elapsed_seconds=time.monotonic() - started,
                  worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    require(all(report[k] == v for k, v in specification()["expected_complete"].items()),
            "stored verification summary differs")
    body = (json.dumps(report, allow_nan=False, sort_keys=True) + "\n").encode()
    require(len(body) <= 32768, "storage verification report too large")
    directory.mkdir(parents=True, exist_ok=False)
    with (directory / "complete.json").open("xb") as stream:
        stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", required=True)
    parser.parse_args(argv)
    import resource
    require(Path.cwd() == Path(ROOT) and Path(__file__).resolve() == Path(SNAPSHOT / (NAME + ".py"))
            and str(Path(stored.__file__).resolve()) == source_bindings_expected()["verifier"]
            and all(os.environ.get(k) == "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")),
            "storage worker runtime differs")
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, resource.getrlimit(resource.RLIMIT_AS)[1]))
    require(json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) == definition(),
            "installed storage definition differs")
    request = json.loads(Path(SNAPSHOT / "original.json").read_text(encoding="utf-8"))
    report = publish(request, os.environ.get("SCHEDULEURM_TASK_ID", ""), Path(OUTPUT))
    print(json.dumps(dict(state=report["state"], complete=str(OUTPUT / "complete.json"))))


if __name__ == "__main__":
    main()
