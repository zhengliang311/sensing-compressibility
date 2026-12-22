"""One shared14-day parse produces independent full/early US101 fitting boundaries."""
import argparse
import datetime
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
OUTPUT = ROOT / "data/stage1b_pems_d4_us101_training_boundary_20261018_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
CORE = ROOT / "scripts/revision/stage2_pems_l1_raw_boundary_materializer.py"
MEMORY_BYTES = 4 * 1024**3
VIEWS = {"full_training": (4032, 4032), "train1w_hold1w": (2016, 4032)}


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_scope(path):
    scope = json.loads(path.read_text(encoding="utf-8"))
    expected = [(str(datetime.date(2026, 4, 13) + datetime.timedelta(days=i)),
        str(ROOT / ("data/pems/d04_text_station_5min_" +
            (datetime.date(2026, 4, 13) + datetime.timedelta(days=i)).strftime("%Y_%m_%d") + ".txt.gz"))) for i in range(14)]
    if (scope.get("schema") != "stage1b_pems_l0_training_source_scope_20261018_r1" or scope.get("year") != 2026
            or scope.get("metadata_path") != str(ROOT / "data/pems/d04_text_meta_2026_04_08.txt")
            or scope.get("static_candidate_count") != 673 or len(scope.get("static_candidate_ids", [])) != 673
            or [(item["date"], item["path"]) for item in scope.get("training_sources", [])] != expected
            or any(item.get("role") != "training" for item in scope["training_sources"])):
        raise RuntimeError("new US101 training-only source specification differs")
    return scope


def load_training_inputs(scope, core, adapter):
    metadata = adapter.select_us101_metadata(Path(scope["metadata_path"]).read_bytes(), core)
    if metadata.detector_ids.tolist() != scope["static_candidate_ids"]:
        raise RuntimeError("new L0 static candidate axis differs from its first source observation")
    daily = []
    for item in scope["training_sources"]:
        payload = Path(item["path"]).read_bytes()
        if len(payload) != item["bytes"]:
            raise RuntimeError("necessary training parse read a different recorded source byte count")
        daily.append(core.parse_daily_raw(payload, day=item["date"], detector_ids=metadata.detector_ids))
    return metadata, core.concatenate_daily_blocks(daily, "new_L0_original14trainingdays")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-scope", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", source_scope=str(args.source_scope), output=str(OUTPUT), views=VIEWS)))
        return
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("new L0 boundary requires actual Scheduleurm compute-node/original-runtime context")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_pems_l0_training_boundary_adapter_20261018 as adapter
    import stage2_pems_l1_raw_boundary_materializer as core
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3") or Path(core.__file__).resolve() != CORE.resolve():
        raise RuntimeError("new L0 boundary original runtime/pure parser source differs")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("new L0 boundary requires4GiB available and one affinity CPU")
    scope = read_scope(args.source_scope)
    if not OUTPUT.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    OUTPUT.mkdir()
    metadata, raw = load_training_inputs(scope, core, adapter)
    if raw.target_flow.shape != (4032, 673):
        raise RuntimeError("new L0 original training calendar/static axis differs")
    source_scope = dict(schema=adapter.SCHEMA, scale_id=adapter.SCALE_ID, source_unit=adapter.UNIT,
        original_source_manifest=scope["original_source_manifest"], source_metadata=scope["metadata_path"],
        training_sources=scope["training_sources"], static_candidate_count=673, source_member_hash_repeated=False,
        inherited_L1_935_station_filter=False, validation_or_future_values_read=False)
    write_json(OUTPUT / "source_input_scope.json", source_scope)
    summaries = {}
    for view, (fitting_rows, held_stop) in VIEWS.items():
        arrays, summary = adapter.prepare_view(metadata, raw, fitting_rows=fitting_rows, held_stop=held_stop, core=core)
        summary["name"] = view
        folder = OUTPUT / view
        folder.mkdir()
        artifacts = {}
        for name, value in arrays.items():
            with (folder / name).open("xb") as stream:
                np.save(stream, value, allow_pickle=False)
            artifacts[name] = dict(shape=list(value.shape), dtype=str(value.dtype))
        manifest = dict(schema=adapter.SCHEMA, scale_id=adapter.SCALE_ID, source_unit=adapter.UNIT,
            source_scope=str(OUTPUT / "source_input_scope.json"), preprocessing=adapter.PREPROCESSING,
            summary=summary, artifacts=artifacts, validation_or_future_values_read=False,
            old_full_window_cache_used=False, original_pure_parser_source=str(CORE))
        write_json(folder / "manifest.json", manifest)
        summaries[view] = summary
        del arrays
    report = dict(schema=adapter.SCHEMA, state="TRAINING_BOUNDARY_PUBLISHED_ONLY", scale_id=adapter.SCALE_ID,
        source_unit=adapter.UNIT, scheduler_task_id=task, node=node, uid=1004, gid=1008, source_candidate_count=673,
        source_scope=str(OUTPUT / "source_input_scope.json"), views=summaries, preprocessing=adapter.PREPROCESSING,
        split=dict(training=["2026-04-13", "2026-04-26"], validation=["2026-04-27", "2026-05-03"],
                   future=["2026-05-04", "2026-05-10"], sampling_seconds=300),
        original_pure_parser_source=str(CORE), runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=core.pd.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        validation_or_future_values_read=False, old_full_window_cache_used=False, inherited_L1_935_station_filter=False,
        graph_fit=False, spectral_computation=False, deployment_selection=False, scientific_acceptance=False)
    write_json(OUTPUT / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
