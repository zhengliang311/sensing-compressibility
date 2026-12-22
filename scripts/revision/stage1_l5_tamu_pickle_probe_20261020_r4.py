"""Observe the original StringDtype reducer, without a compatibility shim."""
from __future__ import annotations

import argparse
import inspect
import json
import math
import os
from pathlib import Path, PurePosixPath
import pickle
import re
import socket
import sys

NAME = "stage1_l5_tamu_pickle_probe_20261020_r4"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
CASES = {
    "tamu_load": dict(path="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_full2016_N1125.pkl", bytes=174655419, N=1125, T=8784),
    "tamu_v2k": dict(path="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl", bytes=316739361, N=2000, T=8784),
}


def scalar_description(value):
    """Retain storage and missing-value semantics; never coerce an unknown."""
    import pandas
    kind = type(value)
    result = dict(type_module=kind.__module__, type_name=kind.__name__)
    if value is None or kind in (str, bool, int):
        result["value"] = value
    elif kind is float:
        result["value"] = "NaN" if math.isnan(value) else value if math.isfinite(value) else repr(value)
    elif value is pandas.NA:
        result["value"] = "pd.NA"
    else:
        result["value_not_interpreted"] = True
    return result


class ReducerObserved(Exception):
    def __init__(self, args, kwargs):
        self.arguments = [scalar_description(value) for value in args]
        self.keyword_arguments = {key: scalar_description(value) for key, value in kwargs.items()}


def stop_at_dtype(*args, **kwargs):
    # This is not a replacement dtype: it never returns an object to the cache.
    raise ReducerObserved(args, kwargs)


class DtypeProbe(pickle.Unpickler):
    def find_class(self, module, name):
        # Public/private pickle globals resolve to the same actual runtime type.
        # The failed r3 probe guessed a private GLOBAL and missed the public one.
        import pandas
        resolved = super().find_class(module, name)
        if resolved is pandas.StringDtype:
            self.dtype_global = dict(module=module, name=name)
            return stop_at_dtype
        return resolved


def probe_stream(stream):
    try:
        probe = DtypeProbe(stream)
        value = probe.load()
    except ReducerObserved as observed:
        return dict(state="ORIGINAL_STRING_DTYPE_REDUCER_OBSERVED_ONLY",
            arguments=observed.arguments, keyword_arguments=observed.keyword_arguments,
            resolved_constructor_global=probe.dtype_global,
            original_string_dtype_constructed=False, cache_load_completed=False)
    del value
    return dict(state="STRING_DTYPE_REDUCER_NOT_ENCOUNTERED_HOLD",
        original_string_dtype_constructed=False, cache_load_completed=True)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="TAMU_PICKLE_SOFTWARE_PROBE_NOT_EXECUTED")))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed one-CPU scheduled software-probe context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if len(os.sched_getaffinity(0)) < 1 or available < 4194304:
        raise RuntimeError("one allocated CPU and4GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (4096 * 1024**2, 4096 * 1024**2))
    import numpy
    import scipy
    import pandas
    runtime = dict(python=sys.version.split()[0], numpy=numpy.__version__, scipy=scipy.__version__, pandas=pandas.__version__)
    if runtime != dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1", pandas="2.2.3"):
        raise RuntimeError("recorded original L5 runtime changed")
    output = Path(OUTPUT)
    output.mkdir()
    observations = []
    for case, expected in CASES.items():
        path = Path(expected["path"])
        if path.stat().st_size != expected["bytes"]:
            raise RuntimeError("observed original static-cache size changed")
        with path.open("rb") as stream:
            result = probe_stream(stream)
        observations.append(dict(case=case, source_cache=str(path), observed_cache_bytes=expected["bytes"],
            N=expected["N"], T=expected["T"], **result))
    report = dict(schema=NAME, state="TAMU_PICKLE_SOFTWARE_PROBE_PUBLISHED_ONLY", scheduler_task_id=task,
        node=node, uid=1004, gid=1008, runtime=runtime, observations=observations,
        current_string_dtype_signature=str(inspect.signature(pandas.StringDtype)),
        producer_pandas_version="UNOBSERVED_NOT_INFERRED_FROM_REDUCER",
        compatibility_patch_applied=False, source_cache_modified=False, dtype_metadata_discarded=False,
        earlier_pickle_values_may_be_reconstructed_on_compute_node=True, arrays_published=False,
        eigensolve=False, graph_refit=False, projection=False, baseline_recomputed=False,
        new_hashes_computed=False, scientific_acceptance=False)
    body = json.dumps(report, sort_keys=True, allow_nan=False)
    if len(body.encode()) > 8192:
        raise RuntimeError("software-probe summary exceeds8KiB")
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        stream.write(body + "\n")
    print(body, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())

