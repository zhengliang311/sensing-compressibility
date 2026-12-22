"""Scheduleurm-only EPA training preparation; validation/future scoring excluded."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import pickle
import socket
import sys


SOURCE_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
SERIES = SOURCE_ROOT / "data/epa/hourly_pm25_2018_2024/series"
SOURCE = SERIES / "california_L0_2018_2024_gmt_site_hourly_arrays.pkl"
METADATA = SERIES / "california_L0_2018_2024_gmt_site_metadata.csv"
FORMAL_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
OUTPUT = FORMAL_ROOT / "data/stage1b_epa_california_calendar_boundary_20261017_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 4 * 1024**3


def validate_resource_facts(mem_available_kib, affinity_count):
    if mem_available_kib < MEMORY_BYTES // 1024 or affinity_count < 1:
        raise RuntimeError("EPA boundary requires at least 4GiB available memory and one affinity CPU")
    return dict(mem_available_kib=mem_available_kib,
                affinity_logical_cpu_count=affinity_count,
                virtual_memory_limit_bytes=MEMORY_BYTES)


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def load_training_source(core, np):
    # The existing pickle format mechanically deserializes all dates/arrays.
    # Only training slices below are inspected or used in numeric operations.
    with SOURCE.open("rb") as stream:
        payload = pickle.load(stream)
    if not isinstance(payload, dict) or set(payload) != {"dates", "arrays"}:
        raise ValueError("original EPA un-interpolated series structure differs")
    roles = core.calendar_roles(np.asarray(payload["dates"]))
    train_rows = roles["training"]["count"]
    if not isinstance(payload["arrays"], dict):
        raise ValueError("original EPA station arrays are not a dictionary")
    with METADATA.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    metadata = {row["node_id"]: row for row in rows}
    if len(metadata) != len(rows) or set(metadata) != set(payload["arrays"]):
        raise ValueError("EPA source station metadata and source arrays do not correspond one-to-one")
    ids = sorted(payload["arrays"])
    arrays, coordinates, units = [], [], []
    for node in ids:
        item = payload["arrays"][node]
        if not isinstance(item, np.ndarray) or item.shape != (len(payload["dates"]),):
            raise ValueError("original EPA station payload does not have the expected hourly vector")
        arrays.append(np.asarray(item[:train_rows], dtype=np.float64))
        row = metadata[node]
        coordinates.append([float(row["latitude"]), float(row["longitude"])])
        units.append(row["unit"])
    values = np.column_stack(arrays)
    dates = np.asarray(payload["dates"])[:train_rows]
    return values, dates, np.asarray(ids, dtype="U"), np.asarray(coordinates), units, roles


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if not args.write:
        print(json.dumps(dict(source=str(SOURCE), metadata=str(METADATA), output=str(OUTPUT),
                              state="PREPARED_NOT_EXECUTED", scientific_execution=False)))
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
    OUTPUT.mkdir()  # Sole new output identity is consumed before any source payload read.
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import pandas  # Required to decode the original documented DatetimeIndex pickle.
    import stage1b_epa_calendar_boundary_core_20261017 as core
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("observed original Python/NumPy runtime differs")
    memory_kib = {line.split(":", 1)[0]: int(line.split()[1])
                  for line in Path("/proc/meminfo").read_text().splitlines()
                  if line.startswith("MemAvailable:")}
    resource_facts = validate_resource_facts(memory_kib["MemAvailable"], len(os.sched_getaffinity(0)))
    values, dates, ids, coordinates, units, roles = load_training_source(core, np)
    views = core.prepare_training_views(values, dates, ids, coordinates)
    summaries = {}
    for name, view in views.items():
        directory = OUTPUT / name
        directory.mkdir()
        selected = list(map(str, view.arrays["node_ids.npy"]))
        source_unit = {node: unit for node, unit in zip(map(str, ids), units)}
        view_units = sorted({source_unit[node] for node in selected})
        if len(view_units) != 1 or not view_units[0]:
            raise ValueError("retained EPA stations do not have one declared common concentration unit")
        for filename, array in view.arrays.items():
            with (directory / filename).open("xb") as stream:
                np.save(stream, array, allow_pickle=False)
        manifest = dict(schema=core.SCHEMA, scale_id="epa_hourly_pm25_california_L0",
                        source=str(SOURCE), metadata=str(METADATA), source_unit=view_units[0],
                        summary=view.summary,
                        artifacts={filename: {"shape": list(array.shape), "dtype": str(array.dtype)}
                                   for filename, array in view.arrays.items()},
                        old_full_window_completeness_or_max_gap_used=False,
                        validation_or_future_numeric_operations=False,
                        future_access_isolation_established=False)
        write_json(directory / "manifest.json", manifest)
        summaries[name] = view.summary
    result = dict(schema=core.SCHEMA, state="TRAINING_BOUNDARY_PUBLISHED_ONLY", node=node,
                  scheduler_task_id=task, uid=1004, gid=1008, source=str(SOURCE),
                  metadata=str(METADATA), calendar_roles=roles, views=summaries,
                  source_format_requires_whole_object_deserialization=True,
                  validation_future_objects_mechanically_deserialized=True,
                  validation_or_future_numeric_operations=False,
                  validation_or_future_payload_outputs=False,
                  future_access_isolation_established=False,
                  graph_fit=False, spectral_computation=False, deployment_selection=False,
                  source_files_modified=False, scientific_acceptance=False,
                  start_resources=resource_facts,
                  runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pandas.__version__))
    write_json(OUTPUT / "complete.json", result)
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
