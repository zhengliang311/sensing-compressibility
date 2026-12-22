"""Scheduleurm-only WebTRIS M25 six-week training and internal folds."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
OUTPUT = ROOT / "data/stage1b_webtris_m25_training_boundary_20261017_r1"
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
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", output=str(OUTPUT), scientific_execution=False)))
        return
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")):
        raise RuntimeError("actual Scheduleurm CPU-node context required")
    if Path(sys.executable).resolve() != PYTHON.resolve() or not OUTPUT.parent.is_dir():
        raise RuntimeError("original shared Python runtime and formal output parent required")
    OUTPUT.mkdir()
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import pandas as pd
    import stage1b_webtris_training_boundary_adapter_20261017 as adapter
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("observed original Python/NumPy runtime differs")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("WebTRIS boundary requires four GiB available memory and one affinity CPU")
    values, metadata, source_scope = adapter.load_training_source()
    write_json(OUTPUT / "source_input_scope.json", source_scope)
    views = adapter.prepare_training_views(values, metadata)
    summaries = {}
    for name, view in views.items():
        directory = OUTPUT / name
        directory.mkdir()
        for filename, array in view.arrays.items():
            with (directory / filename).open("xb") as stream:
                np.save(stream, array, allow_pickle=False)
        manifest = dict(schema=adapter.SCHEMA, scale_id="webtris_m25_L0", source=str(adapter.SOURCE),
            source_unit=adapter.UNIT, source_scope=str(OUTPUT / "source_input_scope.json"),
            summary=view.summary, artifacts={filename: dict(shape=list(array.shape), dtype=str(array.dtype))
                                           for filename, array in view.arrays.items()},
            old_full_window_completeness_or_interpolated_cache_used=False,
            validation_or_future_volume_cells_numerically_parsed=False,
            source_gzip_records_dates_mechanically_scanned=True, future_access_isolation_established=False)
        write_json(directory / "manifest.json", manifest)
        summaries[name] = view.summary
    result = dict(schema=adapter.SCHEMA, state="TRAINING_BOUNDARY_PUBLISHED_ONLY", scale_id="webtris_m25_L0",
        node=node, scheduler_task_id=task, uid=1004, gid=1008, source=str(adapter.SOURCE),
        source_unit=adapter.UNIT, calendar_roles=adapter.calendar_roles(), views=summaries,
        candidate_m25_stations_with_report=source_scope["candidates_with_original_report"],
        missing_original_report_count=len(source_scope["missing_original_report_site_ids"]),
        source_scope=str(OUTPUT / "source_input_scope.json"), parser_counts=source_scope["parser_counts"],
        old_full_window_completeness_or_interpolated_cache_used=False,
        validation_or_future_volume_cells_numerically_parsed=False,
        source_gzip_records_dates_mechanically_scanned=True, future_access_isolation_established=False,
        graph_fit=False, spectral_computation=False, deployment_selection=False,
        source_files_modified=False, scientific_acceptance=False,
        start_resources=dict(mem_available_kib=available, affinity_logical_cpu_count=affinity,
                             virtual_memory_limit_bytes=MEMORY_BYTES),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__))
    write_json(OUTPUT / "complete.json", result)
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
