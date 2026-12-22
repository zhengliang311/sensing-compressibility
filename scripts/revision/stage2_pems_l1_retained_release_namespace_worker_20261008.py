"""Preparation-only fixed-path worker for a future retained-input release phase.

The eventual release-only namespace must establish UID1004/GID1008, empty
supplementary groups and irreversible capability removal before this worker.
Only frozen coordinates and four original future NPY files are visible here.
The root-required predecessor remains unchanged and is not called or adapted.
This worker does not create isolation or authorize execution: actual frozen
selection/model/file/runtime bindings and administrator-confirmed allocation
bootstrap are still required. The later decoder must use a distinct retained-
only namespace after this process exits, never inherit full-node arrays or FDs.
Default CLI invocation performs no action; --run is only its fixed future entry.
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

from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as npy_input
from scripts.revision import stage2_pems_l1_retained_release_arrays_20261008 as release
from scripts.revision import stage2_pems_l1_retained_release_file_publisher_20261008 as publisher

COORDINATES_PATH = "/scope/release/coordinates.json"
PARTITION_PATHS = (
    "/scope/release/future/detector_ids.npy",
    "/scope/release/future/future_timestamps_us.npy",
    "/scope/release/future/future_target_flow.npy",
    "/scope/release/future/future_observation_mask.npy",
)
OUTPUT_DIRECTORY = "/scope/output/retained"
RUN_UID, RUN_GID = 1004, 1008


class NamespaceRetainedReleaseError(ValueError):
    """The required release identity or frozen input axes differ."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise NamespaceRetainedReleaseError(message)


def assert_release_context() -> str:
    _require(sys.platform == "linux", "retained namespace worker requires Linux")
    _require((os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getgroups())
             == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []), "exact release UID/GID/groups are required")
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    _require(re.fullmatch(r"node00[1-6]", node) is not None
             and socket.gethostname().split(".", 1)[0] == node, "release requires a matching Slurm CPU node")
    return node


def _runtime() -> tuple[Any, Any]:
    import numpy as np
    from pathlib import Path

    return np, Path


def _coordinates(np: Any, raw: object) -> release.FrozenReleaseCoordinates:
    names = ("node_ids", "complete_ranking", "selected_node_indices", "expected_timestamps_us")
    _require(type(raw) is dict and set(raw) == {*names, "k"}, "frozen coordinate JSON fields differ")
    _require(type(raw["k"]) is int, "frozen k must be a JSON integer")
    for name in names:
        _require(type(raw[name]) is list and all(type(value) is int for value in raw[name]), f"{name} must contain only JSON integers")
    nodes, ranking, prefix, expected = (np.array(raw[name], dtype=np.int64) for name in names)
    count = release.retained.NODE_COUNT
    _require(nodes.shape == ranking.shape == (count,) and len(np.unique(nodes)) == count, "frozen detector axis must contain 935 unique ids")
    _require(np.array_equal(np.sort(ranking), np.arange(count, dtype=np.int64)), "frozen ranking must be a complete permutation")
    _require(0 < raw["k"] < count and prefix.shape == (raw["k"],)
             and np.array_equal(prefix, ranking[: raw["k"]]), "selected nodes differ from the frozen prefix")
    _require(len(expected) > 0 and bool(np.all(expected[1:] > expected[:-1])), "sealed expected time axis differs")
    return release.FrozenReleaseCoordinates(nodes, ranking, raw["k"], prefix, expected)


def run_namespace_release() -> dict[str, Any]:
    """Read the fixed release closure and call the unchanged publisher once."""

    assert_release_context()
    np, Path = _runtime()
    coordinates = _coordinates(np, json.loads(Path(COORDINATES_PATH).read_bytes()))
    count, time_count = release.retained.NODE_COUNT, len(coordinates.expected_timestamps_us)
    with ExitStack() as stack:
        detectors, ticks, flow, mask = [stack.enter_context(Path(value).open("rb")) for value in PARTITION_PATHS]
        for stream, shape, dtype, label in (
            (detectors, (count,), "<i8", "detector ids"),
            (ticks, (time_count,), "<i8", "future timestamps"),
            (flow, (time_count, count), "<f8", "future target flow"),
            (mask, (time_count, count), "|b1", "future observation mask"),
        ):
            npy_input._check_header(np, stream, shape, dtype, label)
        detectors.seek(0)
        detector_ids = np.load(detectors, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
        ticks.seek(0)
        timestamps = np.load(ticks, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
        _require(np.array_equal(detector_ids, coordinates.node_ids)
                 and np.array_equal(timestamps, coordinates.expected_timestamps_us), "original detector/time axes differ from frozen coordinates")
        flow.seek(0)
        raw = np.load(flow, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
        mask.seek(0)
        observed = np.load(mask, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
    partition = release.FullFuturePartition(detector_ids, timestamps, raw, observed)
    return publisher.publish_retained_files(coordinates, partition, OUTPUT_DIRECTORY)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    if parser.parse_args(argv).run:
        print(json.dumps(run_namespace_release(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
