"""Prepared fixed-file CPU Tikhonov entry, without graph construction or tuning.

The eventual retained-only namespace must establish UID1004/GID1008, empty
supplementary groups and irreversible capability removal before this worker.
Nine inputs are fixed: coordinates, three training statistics, the original
published normalized CSR, the selected budget's original diagnostics, and three
retained files. Only its published training-only lambda is used. The unchanged
adapter supplies original-unit predictions before truth substitution.
Actual selected-budget/operator/source/runtime bindings, final isolated
release-to-decoder orchestration, original resource protection, administrator
bootstrap and one-shot scheduling remain required. This worker supplies no
isolation or authority. Default CLI invocation performs no action.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import socket
import sys
from contextlib import ExitStack
from typing import Any

COORDINATES_PATH = "/scope/decoder/coordinates.json"
TRAINING_PATHS = tuple(f"/scope/decoder/training/{name}.npy" for name in (
    "train_impute_log1p", "train_center_log1p", "train_scale_log1p",
))
GRAPH_PATH = "/scope/decoder/graph/normalized_laplacian.npz"
LAMBDA_PATH = "/scope/decoder/model/selected_budget.diagnostics.json"
RETAINED_PATHS = tuple(f"/scope/decoder/retained/{name}.npy" for name in (
    "selected_flow", "selected_observation_mask", "timestamps_us",
))
OUTPUT_DIRECTORY = "/scope/output/tikhonov"
FILE_DIAGNOSTICS_SCHEMA = "stage2_train_only_graph_signal_file_diagnostics_v1"
CORE_DIAGNOSTICS_SCHEMA = "stage2_train_only_graph_signal_budget_diagnostics_v1"
RUN_UID, RUN_GID = 1004, 1008


class TikhonovNamespaceError(ValueError):
    """The decoder identity or supplied original static assets differ."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TikhonovNamespaceError(message)


def assert_decoder_context() -> str:
    _require(sys.platform == "linux", "decoder namespace requires Linux")
    _require((os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getgroups())
             == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []), "exact decoder UID/GID/groups are required")
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    _require(re.fullmatch(r"node00[1-6]", node) is not None
             and socket.gethostname().split(".", 1)[0] == node, "decoder requires a matching Slurm CPU node")
    return node


def _runtime() -> tuple[Any, Any, Any, Any, Any, Any]:
    import numpy as np
    import scipy.sparse as sp
    from pathlib import Path
    from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
    from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as file_input
    from scripts.revision import stage2_pems_l1_frozen_tikhonov_20261008 as tikhonov

    return np, sp, Path, retained, file_input, tikhonov


def _coordinates(np: Any, raw: object, count: int) -> dict[str, Any]:
    names = ("node_ids", "complete_ranking", "selected_node_indices", "expected_timestamps_us")
    _require(type(raw) is dict and set(raw) == {*names, "k"}, "frozen coordinate JSON fields differ")
    _require(type(raw["k"]) is int, "frozen k must be a JSON integer")
    for name in names:
        _require(type(raw[name]) is list and all(type(value) is int for value in raw[name]), f"{name} must contain only JSON integers")
    values = {name: np.array(raw[name], dtype=np.int64) for name in names}
    nodes, ranking = values["node_ids"], values["complete_ranking"]
    prefix, expected = values["selected_node_indices"], values["expected_timestamps_us"]
    _require(nodes.shape == ranking.shape == (count,) and len(np.unique(nodes)) == count, "frozen detector axis must contain 935 unique ids")
    _require(np.array_equal(np.sort(ranking), np.arange(count, dtype=np.int64)), "frozen ranking must be a complete permutation")
    _require(0 < raw["k"] < count and prefix.shape == (raw["k"],)
             and np.array_equal(prefix, ranking[:raw["k"]]), "selected nodes differ from frozen prefix")
    _require(len(expected) > 0 and bool(np.all(expected[1:] > expected[:-1])), "sealed expected time axis differs")
    return {**values, "k": raw["k"]}


def _published_lambda(raw: object, k: int) -> float:
    _require(type(raw) is dict and raw.get("schema") == FILE_DIAGNOSTICS_SCHEMA
             and type(raw.get("k")) is int and raw["k"] == k, "original selected-budget file diagnostics differ")
    core = raw.get("core_diagnostics")
    _require(type(core) is dict and core.get("schema") == CORE_DIAGNOSTICS_SCHEMA
             and type(core.get("k")) is int and core["k"] == k
             and core.get("tikhonov_selection_partition") == "training_only", "original training-only selected-budget diagnostics differ")
    value = core.get("chosen_tikhonov_lambda")
    _require(type(value) in {int, float} and math.isfinite(value) and value > 0.0, "original published lambda must be finite and positive")
    return float(value)


def run_namespace_tikhonov() -> dict[str, Any]:
    """Read only the fixed closure and call the unchanged adapter once."""
    assert_decoder_context()
    np, sp, Path, retained, file_input, tikhonov = _runtime()
    coords = _coordinates(np, json.loads(Path(COORDINATES_PATH).read_bytes()), retained.NODE_COUNT)
    with ExitStack() as stack:
        streams = [stack.enter_context(Path(path).open("rb")) for path in TRAINING_PATHS]
        for stream, path in zip(streams, TRAINING_PATHS):
            file_input._check_header(np, stream, (retained.NODE_COUNT,), "<f8", path)
        stats = []
        for stream in streams:
            stream.seek(0)
            stats.append(np.load(stream, allow_pickle=False, max_header_size=file_input.MAX_HEADER_BYTES))
    _require(all(bool(np.all(np.isfinite(values))) for values in stats)
             and bool(np.all(stats[2] > 0.0)), "frozen training statistics must be finite with positive scale")
    graph = sp.load_npz(Path(GRAPH_PATH))
    _require(type(graph) is sp.csr_matrix and graph.dtype == np.dtype(np.float64)
             and graph.shape == (retained.NODE_COUNT, retained.NODE_COUNT)
             and bool(np.all(np.isfinite(graph.data))), "original normalized Laplacian must be finite float64 CSR[935,935]")
    lam = _published_lambda(json.loads(Path(LAMBDA_PATH).read_bytes()), coords["k"])
    preprocessing = retained.FrozenPreprocessing(coords["node_ids"], coords["complete_ranking"], *stats)
    inputs, timestamps = file_input.load_future_retained_input(preprocessing, file_input.FutureRetainedFiles(
        coords["k"], coords["selected_node_indices"], coords["expected_timestamps_us"], *RETAINED_PATHS,
    ))
    context = tikhonov.FrozenTikhonovContext(coords["node_ids"], coords["complete_ranking"], graph, stats[1], stats[2], "expm1")
    frozen_input = tikhonov.FrozenTikhonovInput(inputs.k, inputs.selected_node_indices,
                                             inputs.selected_model_input_z, inputs.selected_observation_mask, lam)
    prediction, diagnostics = tikhonov.predict_frozen_tikhonov(context, frozen_input)
    output = Path(OUTPUT_DIRECTORY)
    output.mkdir(parents=False, exist_ok=False)
    records = []
    for name, values in (("prediction_original.npy", prediction), ("timestamps_us.npy", timestamps)):
        path = output / name
        with path.open("xb") as stream: np.save(stream, values, allow_pickle=False)
        records.append({"path": name, "shape": [int(value) for value in values.shape],
                        "dtype": str(values.dtype), "bytes": int(path.stat().st_size)})
    inventory = {
        "status": "PREDICTIONS_PUBLISHED_NOT_REVIEWED", "decoder_id": "train_only_laplacian_tikhonov",
        "model_run_coordinate": 0, "k": coords["k"], "chosen_tikhonov_lambda": lam,
        "selected_node_indices": coords["selected_node_indices"].tolist(),
        "time_count": int(len(timestamps)), "node_count": retained.NODE_COUNT,
        "files": records, "diagnostics": diagnostics,
    }
    with (output / "inventory.json").open("xb") as stream:
        stream.write((json.dumps(inventory, sort_keys=True) + "\n").encode("utf-8"))
    return inventory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    if parser.parse_args(argv).run:
        print(json.dumps(run_namespace_tikhonov(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
