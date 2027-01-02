"""Synthetic GHCNh station-years through the frozen alignment and both Phase 3 CLIs."""

import json
import subprocess
import sys
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix

from scripts.v2 import export_phase3_australia_splits as export
from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import receipts

SCRIPTS = Path(export.__file__).parent
N = 12  # Six design centres and six evaluation centres in the outage runner.
FIELDS = {
    "australia_ghcnh_slp": ("sea_level_pressure", "hPa", True, 1000.0),
    "australia_ghcnh_temp": ("air_temperature", "degC", False, -8.0),
    "australia_ghcnh_wind": ("sustained_wind_speed", "m/s", True, 3.0),
}


def _station(i):
    return dict(station_id=f"AS{i:09d}", physical_site_id=f"site-{i:02d}",
                longitude=124.5 + 4 * (i % 4), latitude=-30.5 + 2 * (i // 4),
                country="AU", mobile=False, offshore=False, platform="land")


def _station_year(folder, station, year, dates, i):
    sid = station["station_id"]
    n = len(dates)
    t = np.arange(n)
    noise = np.random.default_rng([i, year]).normal(size=(3, n))
    values = dict(sea_level_pressure=1010 + 4 * np.sin(t / 23) + noise[0],
                  temperature=5 + 9 * np.sin(t / 7) + noise[1],
                  wind_speed=np.abs(4 + np.cos(t / 8) + noise[2]))
    columns = dict(Station_ID=sid, DATE=dates, Latitude=station["latitude"],
                   Longitude=station["longitude"])
    for name, initial in zip(values, (1000., -8., 3.), strict=True):
        values[name][0] = initial + i / 4
        columns[name] = values[name]
        columns[name + "_Measurement_Code"] = ""
        columns[name + "_Quality_Code"] = "0"
        columns[name + "_Report_Type"] = ""
        columns[name + "_Source_Code"] = "401"
        columns[name + "_Source_Station_ID"] = sid
    frame = pd.DataFrame(columns)
    if i == 0 and year == 2018:
        frame.loc[1, "wind_speed_Quality_Code"] = "3"
    base = folder / f"GHCNh_{sid}_{year}"
    if find_spec("pyarrow") is not None:
        path = base.with_suffix(".parquet")
        frame.to_parquet(path, engine="pyarrow", index=False)
    else:
        path = base.with_suffix(".jsonl")
        frame.to_json(path, orient="records", lines=True)
    return dict(filename=path.name, source_sha256=receipts.digest(path),
                min_ts=dates[0], max_ts=dates[-1])


@pytest.fixture(scope="module")
def splits(tmp_path_factory):
    root = tmp_path_factory.mktemp("australia")
    out = root / "splits"
    catalog = [_station(i) for i in range(N)]
    locations = {s["physical_site_id"]: (s["longitude"], s["latitude"]) for s in catalog}
    sites = e1._spatial_order(locations)
    receipts.write(root / "sites.json", sites)
    args = ["--out-root", str(out), "--expected-sites-json", str(root / "sites.json")]
    for role, years in (("train", range(2018, 2022)), ("eval", range(2022, 2025))):
        folder = root / f"raw_{years[0]}_{years[-1]}"
        folder.mkdir()
        manifest = dict(role=role, files=[])
        if role == "train":
            manifest["catalog"] = catalog
            (folder / "GHCNh_AS999999999_2018.parquet").write_bytes(b"unlisted")
        for year in years:
            times = pd.date_range(f"{year}-01-01", f"{year+1}-01-01", freq="3h", inclusive="left")
            if role == "eval":
                # Sparse reports exercise the full calendar without generating redundant rows.
                times = times[:24].append(times[-1:])
            dates = times.strftime("%Y-%m-%dT%H:%M:%SZ").tolist()
            for i, station in enumerate(catalog):
                if role == "eval" and (i == 11 or (i == 10 and year == 2023)):
                    continue  # Upstream 404s are absent from the Tier 1C file list.
                manifest["files"].append(_station_year(folder, station, year, dates, i))
        path = root / f"{role}.json"
        receipts.write(path, manifest)
        args.extend([f"--{role}-dir", str(folder), f"--{role}-manifest", str(path)])

    # Keep all per-year eligibility, QC, alignment and graph rules on the full time axes.
    with patch.dict(e1.SPEC["eligibility"], minimum_sites=N):
        export.main(args)
    return out, sites, np.array([locations[s] for s in sites])


def test_manifest_and_receipt(splits):
    out, _, _ = splits
    receipts.verify(out / "manifest.json", receipts.read(out / "manifest.sha256").strip())
    manifest = receipts.load(out / "manifest.json")
    assert manifest["n_sites"] == N and manifest["graph_support_ok"] is True
    assert (manifest["train_ticks"], manifest["eval_ticks"]) == (11688, 8768)
    assert set(manifest["panels"]) == set(FIELDS)
    assert set(manifest["sha256"]) == {
        f"{panel}/{part}.npz" for panel in FIELDS for part in ("meta", "train", "val")
    }
    receipts.verify_splits(out, FIELDS, ("meta", "train", "val"))


@pytest.mark.parametrize("panel", FIELDS)
def test_panel(splits, panel):
    out, sites, lon_lat = splits
    variable, unit, nonnegative, initial = FIELDS[panel]
    folder = out / panel
    expected_graph = e1.build_8nn_geodesic_graph(sites, lon_lat)
    with np.load(folder / "meta.npz") as meta:
        assert meta["site_ids"].tolist() == sites
        np.testing.assert_array_equal(meta["coords"], lon_lat[:, ::-1])
        for key in ("W_phys", "W_phys_sym", "W_phys_directed"):
            graph = csr_matrix((meta[key + "_data"], meta[key + "_indices"], meta[key + "_indptr"]),
                               shape=tuple(meta[key + "_shape"]))
            np.testing.assert_array_equal(graph.toarray(), expected_graph)
        assert meta["domain"].item() == "meteorology" and meta["unit"].item() == unit
        assert meta["nonnegative"].item() is nonnegative and meta["n_test_locked"].item() == 0
        assert json.loads(meta["metadata_json"].item()) == dict(
            panel_id=panel, dataset="australia_ghcnh", variable=variable, unit=unit,
            ladder_id=panel, parent_group="noaa", n_sites=N, sampling="3h",
            train_date_range=["2018-01-01", "2021-12-31"], val_date_range=["2022-01-01", "2024-12-31"],
            exposure_status="UNSEALED_POST_TIER1C")

    summary = receipts.load(out / "manifest.json")["panels"][panel]
    for part, role, start, end in (("train", "train", "2018", "2022"), ("val", "eval", "2022", "2025")):
        with np.load(folder / f"{part}.npz") as data:
            y, mask, dates = data[f"Y_{part}_raw"], data[f"mask_{part}"], data[f"dates_{part}_ns"]
        ticks = np.arange(np.datetime64(start, "ns"), np.datetime64(end, "ns"), np.timedelta64(3, "h"))
        assert dates.dtype == np.int64 and mask.dtype == bool and y.shape == (len(ticks), N)
        np.testing.assert_array_equal(dates, ticks.view(np.int64))
        np.testing.assert_array_equal(mask, np.isfinite(y))
        assert summary[f"{role}_valid_fraction"] == mask.mean()
        for i in range(N if part == "train" else N - 1):
            assert y[0, sites.index(f"site-{i:02d}")] == initial + i / 4
        if part == "train":
            assert mask[1, sites.index("site-00")] == (variable != "sustained_wind_speed")
        else:
            assert np.isnan(y[:, sites.index("site-11")]).all()
            missing = (ticks >= np.datetime64("2023")) & (ticks < np.datetime64("2024"))
            assert np.isnan(y[missing, sites.index("site-10")]).all()
            assert mask[-1, sites.index("site-10")]


def test_source_integrity_and_extra_files(tmp_path):
    station = _station(0)
    entry = _station_year(tmp_path, station, 2018, ["2018-01-01T00:00:00Z"], 0)
    manifest = dict(files=[entry], catalog=[station])
    (tmp_path / "extra.parquet").write_bytes(b"extra")
    with pytest.raises(ValueError, match="exactly the granted"):
        export._observations(tmp_path, "train", manifest, [station], False)
    (tmp_path / entry["filename"]).write_bytes(b"tampered")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        export._observations(tmp_path, "train", manifest, [station], True)


def test_ordered_freeze_diagnostics(tmp_path):
    path = tmp_path / "diagnostics.json"
    sites = ["site-01", "site-00"]
    receipts.write(path, dict(eligible_count=2,
                              eligible_sites_sha256=sha256(json.dumps(sites).encode()).hexdigest()))
    export._check_sites(sites, path)
    with pytest.raises(ValueError, match="Ordered physical sites"):
        export._check_sites(sites[::-1], path)


@pytest.mark.parametrize("runner", ["run_phase3_fault_robustness", "run_phase3_decoders_d4"])
def test_downstream_clis(splits, tmp_path, runner):
    root, _, _ = splits
    panels = ["australia_ghcnh_temp", "australia_ghcnh_slp"]
    fault = runner == "run_phase3_fault_robustness"
    options = (["--outage-seeds", "1", "--fractions", "0.25"] if fault else
               ["--epochs", "1", "--seeds", "1", "--device", "cpu", "--variants", "D4_full",
                "--linear-baselines", "", "--budget-fracs", "0.25", "--batch-size", "256"])
    subprocess.run([sys.executable, "-B", str(SCRIPTS / f"{runner}.py"), "--splits-root", str(root),
                    "--panels", ",".join(panels), "--threads", "1", "--out-dir", str(tmp_path),
                    *options], cwd=tmp_path, check=True)
    for panel in panels:
        path = tmp_path / (f"q5_{panel}.json" if fault else f"phase3_d4_{panel}_r0.json")
        result = receipts.load(path)
        assert result["panel"] == panel and result["validation_rows"] == e1.EVAL_TICKS
        if fault:
            assert result["hazards"]["radius_type"] == "km"
            blocks = [r for r in result["curves"] if r["regime"] == "block_eval" and r["b"] > 0]
            assert blocks and all(np.isfinite(r["physical_rmse"]) for r in blocks)
        else:
            assert result["n_fits"] == 1
            row, = result["per_seed"]
            assert row["model"] == "D4_full" and row["epochs"] == 1
            assert row["n_cells"] > 0 and np.isfinite(row["rmse"])
