"""Preparation-only exclusive publication of a retained PeMS L1 input closure.

The existing extractor supplies only fixed retained columns. Three ordinary
NPY files are closed before their byte counts are collected; a small inventory
is published last. Errors propagate and partial files remain untouched.
This primitive does not load full-node files or provide a CLI, namespace,
launcher or execution authority. Production selection/model/file/runtime
bindings, same-namespace isolation and allocation-local authority remain
requirements of the later independently reviewed release execution bundle.
"""

from __future__ import annotations

import json
from typing import Any

from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained
from scripts.revision import stage2_pems_l1_retained_release_arrays_20261008 as release


def _runtime() -> tuple[Any, Any]:
    import numpy as np
    from pathlib import Path

    return np, Path


def publish_retained_files(
    coordinates: release.FrozenReleaseCoordinates,
    partition: release.FullFuturePartition,
    output_directory: object,
) -> dict[str, Any]:
    """Publish one unique retained closure without overwriting or retrying."""

    node = retained.assert_compute_context()
    if node not in {f"node{i:03d}" for i in range(1, 7)}:
        raise retained.FrozenRetainedInputError("retained publication requires CPU node001-node006")
    np, Path = _runtime()
    arrays = release.extract_retained_arrays(coordinates, partition)
    directory = Path(output_directory)
    directory.mkdir(parents=False, exist_ok=False)
    members = (
        ("selected_flow.npy", arrays.selected_flow),
        ("selected_observation_mask.npy", arrays.selected_observation_mask),
        ("timestamps_us.npy", arrays.timestamps_us),
    )
    for name, values in members:
        with (directory / name).open("xb") as stream:
            np.save(stream, values, allow_pickle=False)
    files = [
        {
            "path": name,
            "shape": [int(length) for length in values.shape],
            "dtype": values.dtype.str,
            "bytes": int((directory / name).stat().st_size),
        }
        for name, values in members
    ]
    inventory = {
        "status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED",
        "k": int(arrays.k),
        "selected_node_indices": [int(value) for value in arrays.selected_node_indices],
        "time_count": int(arrays.timestamps_us.shape[0]),
        "files": files,
        "inventory_published_last": True,
    }
    with (directory / "inventory.json").open("xb") as stream:
        stream.write((json.dumps(inventory, sort_keys=True, indent=2) + "\n").encode("utf-8"))
    return inventory


__all__ = ["publish_retained_files"]
