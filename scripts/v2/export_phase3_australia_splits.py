"""Export the unsealed Tier 1A/1C Australian GHCNh observations as Stage 3A panels."""

import argparse
import json
import sys
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.materialize_dev_splits import write_meta
from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import receipts
from sensingcompress.v2.phase2d_runner import _STATION_YEAR, _cube, _extract, _read_json

PANELS = {
    "sea_level_pressure": "australia_ghcnh_slp",
    "air_temperature": "australia_ghcnh_temp",
    "sustained_wind_speed": "australia_ghcnh_wind",
}


@dataclass
class _ManifestDirectory:
    """Expose only listed files to _extract's exact directory check and station workers."""

    root: Path
    names: set[str]

    def iterdir(self):
        return (p for p in self.root.iterdir() if p.name in self.names)

    def __truediv__(self, name):
        return self.root / name


def _observations(directory, role, manifest, catalog, allow_extra_files):
    if manifest.get("role", role) != role:
        raise ValueError(f"Expected a {role} manifest")
    aliases, _ = e1._station_index(catalog)
    start, end = ((e1.TRAIN_START, e1.TRAIN_END) if role == "train"
                  else (e1.EVAL_START, e1.EVAL_END))
    indexed = {}
    for entry in manifest["files"]:
        name = entry["filename"]
        match = _STATION_YEAR.fullmatch(name)
        if not match:
            raise ValueError(f"Invalid GHCNh station-year filename: {name}")
        station, year = match[1], int(match[2])
        if station not in aliases or not start.year <= year <= end.year or (station, year) in indexed:
            raise ValueError(f"Unregistered or duplicate {role} station-year: {name}")
        indexed[station, year] = entry

    if allow_extra_files:
        directory = _ManifestDirectory(directory, {e["filename"] for e in indexed.values()})
    # _extract -> _reports checks source_sha256 on the same bytes it decodes.
    observations, _ = _extract(directory, role, catalog, indexed)
    return observations


def _check_sites(sites, path):
    expected = _read_json(path)
    if isinstance(expected, dict):
        design = expected.get("design", expected)
        roster = design.get("physical_sites", design.get("eligible_sites"))
        if roster is None and "eligible_sites_sha256" in expected:
            # Tier 1A compact diagnostics used default json.dumps separators, including spaces.
            digest = sha256(json.dumps(sites).encode("utf-8")).hexdigest()
            if len(sites) == expected["eligible_count"] and digest == expected["eligible_sites_sha256"]:
                return
        expected = roster
    if sites != expected:
        raise ValueError(f"Ordered physical sites differ from {path}")


def _dates_ns(start, ticks):
    # The frozen endpoints are UTC. NumPy datetime64 has no timezone.
    first = np.datetime64(start.replace(tzinfo=None), "ns")
    return (first + np.arange(ticks) * np.timedelta64(e1.CADENCE)).view(np.int64)


def _write_panels(out, sites, coords, graph, support, train, val):
    train_ns = _dates_ns(e1.TRAIN_START, e1.TRAIN_TICKS)
    val_ns = _dates_ns(e1.EVAL_START, e1.EVAL_TICKS)
    manifest = dict(n_sites=len(sites), train_ticks=len(train), eval_ticks=len(val),
                    graph_support_ok=support["support_matches_intended_mask"], panels={}, sha256={})
    for j, variable in enumerate(e1.VARIABLES):
        panel = PANELS[variable]
        rule = e1.SPEC["variables"][variable]
        metadata = dict(panel_id=panel, dataset="australia_ghcnh", variable=variable,
                        ladder_id=panel, parent_group="noaa", unit=rule["unit"], n_sites=len(sites),
                        train_date_range=[t[:10] for t in e1.SPEC["train"]],
                        val_date_range=[t[:10] for t in e1.SPEC["eval"]],
                        sampling=f"{e1.SPEC['cadence_hours_utc']}h",
                        exposure_status="UNSEALED_POST_TIER1C")
        folder = out / panel
        folder.mkdir(parents=True, exist_ok=True)
        write_meta(folder / "meta.npz", graph, sites, domain="meteorology", unit=rule["unit"],
                   nonnegative=rule["nonnegative"], n_test_locked=0, metadata=metadata, coords=coords)
        y_train, y_val = train[:, :, j], val[:, :, j]
        train_mask, val_mask = np.isfinite(y_train), np.isfinite(y_val)
        np.savez(folder / "train.npz", Y_train_raw=y_train, mask_train=train_mask,
                 dates_train_ns=train_ns)
        np.savez(folder / "val.npz", Y_val_raw=y_val, mask_val=val_mask, dates_val_ns=val_ns)
        manifest["panels"][panel] = dict(metadata, train_valid_fraction=train_mask.mean(),
                                         eval_valid_fraction=val_mask.mean())
        for name in ("train.npz", "val.npz", "meta.npz"):
            manifest["sha256"][f"{panel}/{name}"] = receipts.digest(folder / name)
    path = out / "manifest.json"
    receipts.write(path, manifest)
    path.with_suffix(".sha256").write_text(receipts.digest(path) + "\n", encoding="ascii")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("train-dir", "train-manifest", "eval-dir", "eval-manifest", "out-root"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--allow-extra-files", action=argparse.BooleanOptionalAction, default=True,
                        help="Ignore unlisted files in raw archives (default enabled)")
    parser.add_argument("--expected-sites-json", "--expected-freeze-diagnostics-json", type=Path,
                        help="Ordered site list, frozen design or compact Tier 1A diagnostics")
    args = parser.parse_args(argv)

    inputs = _read_json(args.train_manifest)
    catalog = inputs["catalog"]
    training = _observations(args.train_dir, "train", inputs, catalog, args.allow_extra_files)
    design = e1.training_design(catalog, training)
    if design["status"] != "eligible":
        raise ValueError(f"{design['status']}: {design['eligible_count']} eligible sites")
    sites = design["physical_sites"]
    if args.expected_sites_json:
        _check_sites(sites, args.expected_sites_json)
    train = _cube(design, training, e1.TRAIN_TICKS)
    del training

    # As in phase2d_runner._freeze, recover longitude first from the training epochs.
    _, locations = e1._station_index(catalog)
    lon_lat = np.array([locations[s] for s in sites])
    lon, lat = lon_lat.T
    if not ((-45 <= lat) & (lat <= -10) & (110 <= lon) & (lon <= 156)).all():
        raise ValueError("Expected Australian coordinates in longitude, latitude order")
    graph = e1.build_8nn_geodesic_graph(sites, lon_lat)
    support = e1.verify_graph_numerical_support(sites, lon_lat, graph)

    eligible = set(sites)
    roster = [row for row in catalog if row["physical_site_id"] in eligible]
    evaluation = _observations(args.eval_dir, "eval", _read_json(args.eval_manifest), roster,
                               args.allow_extra_files)
    val = _cube(design, evaluation, e1.EVAL_TICKS)
    # Phase 3 geographic outage distances consume (latitude, longitude).
    _write_panels(args.out_root, sites, lon_lat[:, ::-1], csr_matrix(graph), support, train, val)


if __name__ == "__main__":
    main()
