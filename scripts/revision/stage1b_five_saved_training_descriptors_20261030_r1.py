"""Read original training spectra; derive only original-K tail, gap and coherence."""
from __future__ import annotations
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_five_saved_training_descriptors_20261030_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
GUIDANCE_NAME = "stage1b_source_bound_train_only_guidance_20261020_r2"
GUIDANCE_SOURCE = ROOT / "code_snapshots" / GUIDANCE_NAME / (GUIDANCE_NAME + ".py")
SNAPSHOT = ROOT / "code_snapshots" / NAME
CASES = ("pems_l0", "epa_l0", "eea_l0", "webtris_l0", "tamu_load")
NODES = ("node002", "node003", "node006")
MEMORY_BYTES = 4 * 1024**3
ARRAYS = ("eigenvalues.npy", "node_basis.npy", "training_tail_energy.npy")


def source_bindings():
    spec = importlib.util.spec_from_file_location(GUIDANCE_NAME, GUIDANCE_SOURCE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[GUIDANCE_NAME] = module
    spec.loader.exec_module(module)
    return module


def input_paths(case, bindings):
    graph = bindings.locations(case)["graph"]
    return [str(graph / "complete.json"), str(graph / bindings.CASES[case]["axis"]),
            *[str(graph / filename) for filename in ARRAYS]]


def output_path(case):
    return ROOT / "data" / (NAME + "__" + case)


def descriptors(eigenvalues, basis, tail, total, k, certified_ends, *, np):
    """No eigensolve, residual/Gram validation, projection or budget selection."""
    n = len(eigenvalues)
    if (basis.shape != (n, n) or tail.shape != (n,) or not 1 <= k <= n
            or not math.isfinite(float(total)) or total <= 0):
        raise ValueError("original spectrum/energy shapes or original K differ")
    tail_energy = float(tail[k - 1])
    gap = None if k == n else float(eigenvalues[k] - eigenvalues[k - 1])
    certified = k in certified_ends
    # Coherence of an unidentifiable cut is not reported as a subspace quantity.
    coherence = None
    if certified:
        low = basis[:, :k]
        coherence = float((n / k) * np.max(np.einsum("ij,ij->i", low, low)))
    scalars = [tail_energy, tail_energy / total, *([] if gap is None else [gap]),
               *([] if coherence is None else [coherence])]
    if any(not math.isfinite(value) for value in scalars):
        raise ValueError("new saved-array descriptors are not finite")
    return dict(N=n, K_op=k, training_energy_total=float(total),
        original_K_tail_energy=tail_energy, original_K_tail_fraction=tail_energy / total,
        original_K_external_eigengap=gap,
        gap_status="FULL_NODE_SPACE_NO_EXTERNAL_GAP" if k == n else "SAVED_NEIGHBOR_DIFFERENCE",
        original_K_coherence=coherence, original_K_certified_block_end=certified,
        block_status="RETAINED_CERTIFIED_BLOCK_END" if certified else "NOT_IDENTIFIED_AT_ORIGINAL_K")


def calculate(case, bindings, *, np):
    item = bindings.CASES[case]
    graph = Path(bindings.locations(case)["graph"])
    record = json.loads((graph / "complete.json").read_text(encoding="utf-8"))
    summary = record["summary"]
    expected = dict(schema=item["graph_schema"], state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
        scheduler_task_id=item["graph_task"], view="full_training", scale_id=item["scale_id"],
        held_block_read=False, validation_or_future_read=False)
    if (any(record.get(key) != value for key, value in expected.items())
            or (summary.get("physical_node_count"), summary.get("K_op")) != (item["N"], item["K"])
            or summary.get("complete_spectrum") is not True or summary.get("resolved") is not True):
        raise RuntimeError("this descriptor must consume its own accepted full-training graph")
    arrays = {name: np.load(graph / name, mmap_mode="r", allow_pickle=False) for name in ARRAYS}
    axis = np.load(graph / item["axis"], allow_pickle=False)
    if axis.shape != (item["N"],) or str(axis.dtype) != item["dtype"]:
        raise RuntimeError("original physical-node axis differs")
    for filename, array in arrays.items():
        shape = (item["N"], item["N"]) if filename == "node_basis.npy" else (item["N"],)
        if (array.shape != shape or array.dtype != np.float64
                or record["artifacts"][filename] != dict(shape=list(shape), dtype="float64")):
            raise RuntimeError("saved spectrum/basis/tail artifact binding differs")
    result = descriptors(arrays[ARRAYS[0]], arrays[ARRAYS[1]], arrays[ARRAYS[2]],
        summary["training_energy_total"], item["K"], summary["certified_eigenspace_block_ends"], np=np)
    return dict(case=case, scale_id=item["scale_id"], view="full_training", original_graph_task=item["graph_task"],
        physical_axis=str(graph / item["axis"]), physical_axis_dtype=item["dtype"],
        original_graph_complete=str(graph / "complete.json"), input_files=input_paths(case, bindings),
        descriptors=result, block_status_source="original accepted summary; not recertified",
        original_center_and_denominator_unchanged=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="SAVED_TRAINING_DESCRIPTOR_NOT_EXECUTED", case=args.case)))
        return 0
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(ROOT).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/snapshot/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                  if line.startswith("MemAvailable:"))
    if memory < MEMORY_BYTES // 1024 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("one CPU and4GiB actual memory required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original numerical runtime differs")
    output = Path(output_path(args.case))
    output.mkdir()
    report = calculate(args.case, source_bindings(), np=np)
    report.update(schema=NAME, state="ORIGINAL_K_TRAINING_DESCRIPTORS_PUBLISHED_ONLY",
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        graph_refit=False, eigensolve_run=False, ranking_rebuilt=False, original_K_reselected=False,
        observation_held_future_arrays_read=False, original_residual_or_gram_validation_repeated=False,
        scientific_acceptance=False,
        limitations="Training-only descriptors, not subspace drift, fault robustness, service accuracy or detector quantity. Existing PeMS coverage and TAMU high-K limitations remain.")
    body = json.dumps(report, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    if len(body.encode("utf-8")) > 16384:
        raise RuntimeError("small descriptor summary exceeds16KiB")
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        stream.write(body)
    print(body, end="", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
