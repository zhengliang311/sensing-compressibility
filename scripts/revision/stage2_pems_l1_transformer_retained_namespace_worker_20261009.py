"""Prepared retained-only node007 file entry for five frozen neural seeds.

The eventual namespace supplies the fixed selected coordinates, original
training statistics/settings/structure, five accepted checkpoints and three
physically retained files. The existing kernel checks serialized spectral and
graph structure against each checkpoint. Predictions remain separate original-
unit seed results; no training, selection, truth substitution or averaging is
performed. Actual file/runtime/model binding, resource protection, namespace
isolation, administrator authority and one-shot scheduling remain required.
This worker provides none of those authorities. Default CLI does nothing.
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
MODEL_PATH = "/scope/decoder/model/inference.json"
TRAINING_PATHS = tuple(f"/scope/decoder/training/{name}.npy" for name in (
    "train_impute_log1p", "train_center_log1p", "train_scale_log1p",
))
SPECTRAL_PATH = "/scope/decoder/graph/spectral_node_features.npy"
GRAPH_PATH = "/scope/decoder/graph/graph_support.npz"
CHECKPOINT_PATHS = tuple(f"/scope/decoder/model/seed{seed}.checkpoint.pt" for seed in range(5))
RETAINED_PATHS = tuple(f"/scope/decoder/retained/{name}.npy" for name in (
    "selected_flow", "selected_observation_mask", "timestamps_us",
))
OUTPUT_DIRECTORY = "/scope/output/transformer"
DECODER_IDS = ("true_none", "spectral_only", "train_only_graph_support")
SETTINGS_FIELDS = frozenset((
    "history_steps", "train_stride", "d_model", "n_heads", "n_layers",
    "dim_feedforward", "dropout", "batch_size", "max_epochs",
    "early_stopping_patience", "learning_rate", "weight_decay",
    "gradient_clip_norm", "artificial_mask_fraction", "spectral_dim",
))
RUN_UID, RUN_GID = 1004, 1008


class TransformerNamespaceError(ValueError):
    """The selected neural coordinate or fixed file closure differs."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TransformerNamespaceError(message)


def assert_decoder_context() -> str:
    _require(sys.platform == "linux", "decoder namespace requires Linux")
    _require((os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getgroups())
             == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []), "exact decoder UID/GID/groups are required")
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    _require(node == "node007" and socket.gethostname().split(".", 1)[0] == node,
             "decoder requires matching Slurm node007")
    return node


def _runtime() -> tuple[Any, Any, Any, Any, Any, Any]:
    import numpy as np
    import scipy.sparse as sp
    from pathlib import Path
    from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
    from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as file_input
    from scripts.revision import stage2_pems_l1_frozen_transformer_20261008 as transformer

    return np, sp, Path, retained, file_input, transformer


def _coordinates(np: Any, raw: object, count: int) -> dict[str, Any]:
    names = ("node_ids", "complete_ranking", "selected_node_indices", "expected_timestamps_us")
    _require(type(raw) is dict and set(raw) == {*names, "k"}, "frozen coordinate JSON fields differ")
    _require(type(raw["k"]) is int, "frozen k must be a JSON integer")
    for name in names:
        _require(type(raw[name]) is list and all(type(value) is int for value in raw[name]),
                 f"{name} must contain only JSON integers")
    values = {name: np.array(raw[name], dtype=np.int64) for name in names}
    nodes, ranking = values["node_ids"], values["complete_ranking"]
    prefix, expected = values["selected_node_indices"], values["expected_timestamps_us"]
    _require(nodes.shape == ranking.shape == (count,) and len(np.unique(nodes)) == count,
             "frozen detector axis must contain 935 unique ids")
    _require(np.array_equal(np.sort(ranking), np.arange(count, dtype=np.int64)),
             "frozen ranking must be a complete permutation")
    _require(0 < raw["k"] < count and prefix.shape == (raw["k"],)
             and np.array_equal(prefix, ranking[:raw["k"]]), "selected nodes differ from frozen prefix")
    _require(len(expected) > 0 and bool(np.all(expected[1:] > expected[:-1])),
             "sealed expected time axis differs")
    return {**values, "k": raw["k"]}


def _model_contract(raw: object) -> dict[str, Any]:
    _require(type(raw) is dict and set(raw) == {
        "decoder_id", "settings", "nominal_step_us", "graph_operator_sha256",
    }, "frozen inference JSON fields differ")
    _require(raw["decoder_id"] in DECODER_IDS, "frozen neural decoder differs")
    _require(type(raw["settings"]) is dict and set(raw["settings"]) == SETTINGS_FIELDS,
             "complete original settings mapping is required")
    _require(type(raw["settings"]["spectral_dim"]) is int and raw["settings"]["spectral_dim"] > 0,
             "frozen spectral dimension differs")
    _require(type(raw["nominal_step_us"]) is int and raw["nominal_step_us"] > 0,
             "frozen nominal time step differs")
    identity = raw["graph_operator_sha256"]
    if raw["decoder_id"] == "train_only_graph_support":
        _require(type(identity) is str and re.fullmatch(r"[0-9a-f]{64}", identity) is not None,
                 "existing graph operator identity is required")
    else:
        _require(identity is None, "graph-free decoder must remain graph-free")
    return raw


def run_namespace_transformer() -> dict[str, Any]:
    """Load the fixed retained closure and call the unchanged five-seed kernel once."""
    assert_decoder_context()
    np, sp, Path, retained, file_input, transformer = _runtime()
    coords = _coordinates(np, json.loads(Path(COORDINATES_PATH).read_bytes()), retained.NODE_COUNT)
    model = _model_contract(json.loads(Path(MODEL_PATH).read_bytes()))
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
    with Path(SPECTRAL_PATH).open("rb") as stream:
        spectral = np.load(stream, allow_pickle=False, max_header_size=file_input.MAX_HEADER_BYTES)
    _require(type(spectral) is np.ndarray and spectral.dtype == np.dtype(np.float32)
             and spectral.ndim == 2 and spectral.shape[0] == retained.NODE_COUNT
             and bool(np.all(np.isfinite(spectral))), "frozen spectral node values differ")
    width = spectral.shape[1]
    _require(width == 0 if model["decoder_id"] == "true_none"
             else 0 < width <= model["settings"]["spectral_dim"], "frozen spectral width differs")
    graph = None
    if model["decoder_id"] == "train_only_graph_support":
        graph = sp.load_npz(Path(GRAPH_PATH))
        _require(type(graph) is sp.csr_matrix and graph.dtype == np.dtype(np.float32)
                 and graph.shape == (retained.NODE_COUNT, retained.NODE_COUNT)
                 and bool(np.all(np.isfinite(graph.data))), "frozen graph support must remain finite float32 CSR[935,935]")
    checkpoints = {seed: Path(path).read_bytes() for seed, path in enumerate(CHECKPOINT_PATHS)}
    _require(all(type(body) is bytes and body for body in checkpoints.values()), "five original checkpoints are required")
    preprocessing = retained.FrozenPreprocessing(coords["node_ids"], coords["complete_ranking"], *stats)
    inputs, timestamps = file_input.load_future_retained_input(preprocessing, file_input.FutureRetainedFiles(
        coords["k"], coords["selected_node_indices"], coords["expected_timestamps_us"], *RETAINED_PATHS,
    ))
    assets = transformer.FrozenTransformerAssets(
        coords["node_ids"], coords["complete_ranking"], stats[1], stats[2], spectral,
        graph, model["graph_operator_sha256"], model["nominal_step_us"], model["settings"], model["decoder_id"],
    )
    frozen_input = transformer.FrozenTransformerInput(
        inputs.k, inputs.selected_node_indices, inputs.selected_model_input_z,
        inputs.selected_observation_mask, timestamps,
    )
    predictions = transformer.predict_frozen_transformer(assets, frozen_input, checkpoints)
    _require(type(predictions) is dict and set(predictions) == set(range(5))
             and all(type(seed) is int for seed in predictions), "original five seed outputs differ")
    _require(all(type(values) is np.ndarray and values.dtype == np.dtype(np.float64)
                 and values.shape == (len(timestamps), retained.NODE_COUNT)
                 and bool(np.all(np.isfinite(values))) for values in predictions.values()),
             "original-unit prediction dtype/axes/finite values differ")
    output = Path(OUTPUT_DIRECTORY)
    output.mkdir(parents=False, exist_ok=False)
    records = []
    for seed in range(5):
        values, name = predictions[seed], f"prediction_seed{seed}_original.npy"
        path = output / name
        with path.open("xb") as stream: np.save(stream, values, allow_pickle=False)
        records.append({"path": name, "model_seed": seed, "shape": [int(value) for value in values.shape],
                        "dtype": str(values.dtype), "bytes": int(path.stat().st_size)})
    path = output / "timestamps_us.npy"
    with path.open("xb") as stream: np.save(stream, timestamps, allow_pickle=False)
    records.append({"path": "timestamps_us.npy", "shape": [int(value) for value in timestamps.shape],
                    "dtype": str(timestamps.dtype), "bytes": int(path.stat().st_size)})
    inventory = {
        "status": "PREDICTIONS_PUBLISHED_NOT_REVIEWED", "decoder_id": model["decoder_id"],
        "model_seeds": list(range(5)), "k": coords["k"],
        "selected_node_indices": coords["selected_node_indices"].tolist(),
        "time_count": int(len(timestamps)), "node_count": retained.NODE_COUNT,
        "settings": model["settings"], "nominal_step_us": model["nominal_step_us"],
        "graph_operator_sha256": model["graph_operator_sha256"], "files": records,
    }
    with (output / "inventory.json").open("xb") as stream:
        stream.write((json.dumps(inventory, sort_keys=True) + "\n").encode("utf-8"))
    return inventory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    if parser.parse_args(argv).run:
        print(json.dumps(run_namespace_transformer(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
