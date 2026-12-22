"""One scheduled TAMU original-load parse publishes three training boundary views."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
OUTPUT = ROOT / "data/stage1b_tamu_load_calendar_boundary_20261018_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 4 * 1024**3


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", output=str(OUTPUT), scientific_execution=False)))
        return
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("actual Scheduleurm CPU-node/original runtime context required")
    affinity = len(os.sched_getaffinity(0))
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if affinity < 1 or available < MEMORY_BYTES // 1024:
        raise RuntimeError("TAMU boundary requires one affinity CPU and4GiB available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_tamu_load_training_boundary_adapter_20261018 as adapter
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original shared Python/NumPy runtime differs")
    if not OUTPUT.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    OUTPUT.mkdir()
    values, buses, loads, source_scope = adapter.load_training_source()
    write_json(OUTPUT / "source_scope.json", source_scope)
    summaries = {}
    for name, view in adapter.prepare_training_views(values, buses, loads).items():
        directory = OUTPUT / name
        directory.mkdir()
        for filename, array in view.arrays.items():
            with (directory / filename).open("xb") as stream:
                np.save(stream, array, allow_pickle=False)
        manifest = dict(schema=adapter.SCHEMA, scale_id="tamu_load_N1125", source=str(adapter.SOURCE),
            source_unit=adapter.UNIT, summary=view.summary,
            artifacts={filename: dict(shape=list(array.shape), dtype=str(array.dtype)) for filename, array in view.arrays.items()},
            validation_or_future_numeric_cells_parsed=False, old_cache_or_full_window_eligibility_used=False)
        write_json(directory / "manifest.json", manifest)
        summaries[name] = view.summary
    report = dict(schema=adapter.SCHEMA, state="TRAINING_BOUNDARY_PUBLISHED_ONLY", scale_id="tamu_load_N1125",
        historical_registry_label_not_fixed_retained_count=True, source=str(adapter.SOURCE), source_unit=adapter.UNIT,
        model_signal=adapter.MODEL_SIGNAL, calendar_roles=adapter.calendar_roles(), views=summaries,
        source_scope=str(OUTPUT / "source_scope.json"), delivered_header=source_scope["delivered_header"],
        training_contribution_quality=source_scope["training_contribution_quality"],
        validation_or_future_numeric_cells_parsed=False, nontraining_cells_mechanically_tokenized=True,
        future_access_isolation_established=False, old_cache_or_full_window_eligibility_used=False,
        graph_fit=False, spectral_computation=False, deployment_selection=False,
        source_files_modified=False, scientific_acceptance=False,
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    write_json(OUTPUT / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
