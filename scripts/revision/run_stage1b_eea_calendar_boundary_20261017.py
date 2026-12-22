"""Scheduleurm-only EEA L0 training boundaries; no validation/future decoding."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


FORMAL_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
OUTPUT = FORMAL_ROOT / "data/stage1b_eea_germany_calendar_boundary_20261017_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 4 * 1024**3


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if not args.write:
        print(json.dumps(dict(output=str(OUTPUT), state="PREPARED_NOT_EXECUTED",
                              scientific_execution=False)))
        return
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7))
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit())
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")):
        raise RuntimeError("actual Scheduleurm CPU-node context required")
    if Path(sys.executable).resolve() != PYTHON.resolve():
        raise RuntimeError("original shared Python runtime required")
    if not OUTPUT.parent.is_dir():
        raise RuntimeError("formal data parent is absent")
    OUTPUT.mkdir()  # New output identity is consumed before any values are decoded.
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_epa_calendar_boundary_core_20261017 as core
    import stage1b_eea_calendar_boundary_adapter_20261017 as adapter
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("observed original Python/NumPy runtime differs")
    available_kib = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                         if line.startswith("MemAvailable:"))
    affinity_count = len(os.sched_getaffinity(0))
    if available_kib < MEMORY_BYTES // 1024 or affinity_count < 1:
        raise RuntimeError("EEA training boundary requires 4GiB available memory and one affinity CPU")
    values, dates, ids, coordinates, roles, source_facts = adapter.load_training_source()
    views = core.prepare_training_views(values, dates, ids, coordinates)
    summaries = {}
    for name, view in views.items():
        directory = OUTPUT / name
        directory.mkdir()
        for filename, array in view.arrays.items():
            with (directory / filename).open("xb") as stream:
                np.save(stream, array, allow_pickle=False)
        manifest = dict(schema=adapter.SCHEMA, scale_id="eea_hourly_pm25_germany_L0",
                        metadata=str(adapter.MANIFEST), source_unit=adapter.UNIT,
                        source_facts=source_facts, summary=view.summary,
                        artifacts={filename: {"shape": list(array.shape), "dtype": str(array.dtype)}
                                   for filename, array in view.arrays.items()},
                        whole_window_completeness_or_max_gap_used=False,
                        source_completeness_or_n_valid_members_read=False,
                        validation_or_future_values_decoded=False,
                        future_access_isolation_established=False)
        write_json(directory / "manifest.json", manifest)
        summaries[name] = view.summary
    result = dict(schema=adapter.SCHEMA, state="TRAINING_BOUNDARY_PUBLISHED_ONLY",
                  scale_id="eea_hourly_pm25_germany_L0", node=node,
                  scheduler_task_id=task, uid=1004, gid=1008,
                  metadata=str(adapter.MANIFEST), source_facts=source_facts,
                  calendar_roles=roles, views=summaries,
                  decoded_values_per_sampling_point=adapter.TRAINING_ROWS,
                  source_completeness_or_n_valid_members_read=False,
                  validation_or_future_values_decoded=False,
                  validation_or_future_payload_outputs=False,
                  future_access_isolation_established=False,
                  graph_fit=False, spectral_computation=False, deployment_selection=False,
                  source_files_modified=False, scientific_acceptance=False,
                  start_resources=dict(mem_available_kib=available_kib,
                      affinity_logical_cpu_count=affinity_count,
                      virtual_memory_limit_bytes=MEMORY_BYTES),
                  runtime=dict(python=sys.version.split()[0], numpy=np.__version__))
    write_json(OUTPUT / "complete.json", result)
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
