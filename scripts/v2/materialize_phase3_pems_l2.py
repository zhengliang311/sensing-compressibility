"""Build the four-district PeMS L2 panel from the 21 development days only."""
import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.materialize_stage3a_hpc import (
    _panel,
    _pems_district,
    _pems_files,
    pems_graph,
)
from sensingcompress.v2 import receipts

PANEL = "pems_04050607_mainline_L2"
DISTRICTS = (4, 5, 6, 7)
PHASE3_METADATA = {
    "phase3_role": "post_stage3b_l2_extension",
    "alters_frozen_stage3b_5l2_score": False,
    "historical_5l2_freeze_sha256": "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde",
}


def _inventory(root):
    """Reject future partitions before opening even the static station tables."""
    date_pattern = re.compile(r"(?<!\d)(\d{4})[-_]?(\d{2})[-_]?(\d{2})(?!\d)")
    for path in root.rglob("*"):
        if path.is_file():
            for parts in date_pattern.findall(path.name):
                if "-".join(parts) >= "2026-05-04":
                    raise ValueError(f"PeMS file dated on or after 2026-05-04: {path}")

    days = pd.date_range("2026-04-13", "2026-05-03")
    files = {d: _pems_files(root, d) for d in DISTRICTS}
    for d, paths in files.items():
        missing = days.difference(list(paths))
        if len(missing):
            raise FileNotFoundError(f"PeMS d{d:02d} missing {missing[0]:%Y-%m-%d}")
    return files


def _graph(train, indices, sites):
    return pems_graph(sites.iloc[indices])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pems-dev-dir", type=Path, required=True,
                        help="Directory of PeMS station metadata and daily .txt or .txt.gz files")
    parser.add_argument("--out-root", type=Path, required=True)
    args = parser.parse_args(argv)
    root, out = args.pems_dev_dir, args.out_root
    files = _inventory(root)
    parts = [_pems_district(root, d, files[d], pandas3_python=None) for d in DISTRICTS]
    sites = pd.concat([s for s, _ in parts], ignore_index=True)
    values = np.hstack([v for _, v in parts])
    del parts

    # verify=True runs verify_panel_builder_invariance before _panel writes the splits.
    info = _panel(
        out, PANEL, "pems", values, sites.ID, sites[["Latitude", "Longitude"]].to_numpy(float),
        _graph, graph_args=(sites,), verify=True, domain="traffic", unit="veh/5min",
        ladder_id="F1_pems_flow", parent_group="pems", variable="total_flow",
        input_source="PeMS published 5-minute mainline flow", **PHASE3_METADATA,
    )
    paths = [f"{PANEL}/{name}.npz" for name in ("meta", "train", "val")]
    receipts.write(out / "pems_l2_manifest.json", {
        **PHASE3_METADATA,
        "panels": {PANEL: info},
        "sha256": {key: receipts.digest(out / key) for key in paths},
        "sealed_windows_untouched": info["sealed_windows_untouched"],
    })


if __name__ == "__main__":
    main()
