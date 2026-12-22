"""Preparation-only fixed retained-file entry for CPU sample-LMMSE prediction.

The eventual independent decoder namespace must establish UID1004/GID1008,
empty supplementary groups and irreversible capability removal before entry.
Only the frozen coordinate JSON, training statistics, existing fitted-state
bytes and three physically retained input files belong in this namespace.
No fitting, clipping, truth substitution or future metric is performed here.
Actual fitted state, source/runtime/model/selection/dependency bindings,
allocation-local bootstrap, original resource preflight, memory protection and
the one-shot scheduler remain missing. This worker does not supply isolation
or execution authority. Default CLI invocation performs no action.
"""

from __future__ import annotations

import argparse
import json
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
FIT_PATHS = ("/scope/decoder/model/fitted_state.json", "/scope/decoder/model/fitted_state.npz")
RETAINED_PATHS = tuple(f"/scope/decoder/retained/{name}.npy" for name in (
    "selected_flow", "selected_observation_mask", "timestamps_us",
))
OUTPUT_DIRECTORY = "/scope/output/lmmse"
RUN_UID, RUN_GID = 1004, 1008


class LmmseNamespaceError(ValueError):
    """The required decoder identity or frozen coordinates differ."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise LmmseNamespaceError(message)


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
    from pathlib import Path
    from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
    from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as file_input
    from scripts.revision import stage2_sample_lmmse_fitted_state_20261008 as fitted_state
    from scripts.revision import stage2_pems_l1_frozen_lmmse_20261008 as lmmse

    return np, Path, retained, file_input, fitted_state, lmmse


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


def run_namespace_lmmse() -> dict[str, Any]:
    """Read fixed retained inputs and publish the original prediction once."""
    assert_decoder_context()
    np, Path, retained, file_input, state, lmmse = _runtime()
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
    preprocessing = retained.FrozenPreprocessing(coords["node_ids"], coords["complete_ranking"], *stats)
    fit = state.restore_fitted_state(state.FittedStateBytes(*(Path(path).read_bytes() for path in FIT_PATHS)))
    _require(fit.mean_z.shape == (retained.NODE_COUNT,), "restored fitted state node axis differs")
    inputs, timestamps = file_input.load_future_retained_input(preprocessing, file_input.FutureRetainedFiles(
        coords["k"], coords["selected_node_indices"], coords["expected_timestamps_us"], *RETAINED_PATHS,
    ))
    context = lmmse.FrozenLmmseContext(coords["node_ids"], coords["complete_ranking"], stats[1], stats[2], "expm1")
    prediction, diagnostics = lmmse.predict_frozen_lmmse(context, fit, inputs)
    output = Path(OUTPUT_DIRECTORY)
    output.mkdir(parents=False, exist_ok=False)
    records = []
    for name, values in (("prediction_original.npy", prediction), ("timestamps_us.npy", timestamps)):
        path = output / name
        with path.open("xb") as stream:
            np.save(stream, values, allow_pickle=False)
        records.append({"path": name, "shape": [int(value) for value in values.shape],
                        "dtype": str(values.dtype), "bytes": int(path.stat().st_size)})
    inventory = {
        "status": "PREDICTIONS_PUBLISHED_NOT_REVIEWED",
        "decoder_id": "train_only_sample_lmmse",
        "model_run_coordinate": 0,
        "k": coords["k"], "selected_node_indices": coords["selected_node_indices"].tolist(),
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
        print(json.dumps(run_namespace_lmmse(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
