"""Offline round trips from synthetic legacy sources to the temporal runner."""
import gzip
import io
import json
import pickle
import zipfile
from hashlib import sha256

import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from threadpoolctl import threadpool_limits

from scripts.v2 import materialize_phase3_robustness_windows as windows
from scripts.v2 import materialize_stage3a_hpc as stage
from scripts.v2 import run_phase3_robustness_temporal as runner
from scripts.v2.materialize_dev_splits import write_meta


POWER = "tamu_and_simbench_q4_2016"
PEMS = "pems_d4_2026_05_04_to_2026_05_10"
WEBTRIS = "webtris_uk_2024_03_04_to_2024_03_24"
EPA = "epa_us_2023_2024"
EEA = "eea_europe_2023_2024"
PRODUCTS = {
    "webtris": (WEBTRIS, "traffic", "vehicle_count", "veh/15min"),
    "pems": (PEMS, "traffic", "total_flow", "veh/5min"),
    "epa": (EPA, "air", "pm25_concentration", "ug/m3"),
    "eea": (EEA, "air", "pm25_concentration", "ug/m3"),
    "tamu_load": (POWER, "power", "load_mw", "MW"),
    "tamu_voltage": (POWER, "power", "voltage_pu", "pu"),
    "simbench": (POWER, "power", "voltage_vm_pu", "pu"),
}


def _dev(root, panel, ids):
    family = panel.split("_")[0]
    product = panel.rsplit("_", 1)[0] if family == "tamu" else family
    entry, domain, variable, unit = PRODUCTS[product]
    start, split, stop, step, locked = stage.CALENDARS[family]
    dates = pd.date_range(start, split, freq=step, inclusive="left")
    folder = root / panel
    folder.mkdir()
    n = len(ids)
    y = np.random.default_rng(n).normal(20, 1, (len(dates), n))
    np.savez(folder / "train.npz", Y_train_raw=y, mask_train=np.isfinite(y),
             dates_train_ns=dates.to_numpy("datetime64[ns]").view("i8"))
    info = dict(panel_id=panel, dataset=family, variable=variable, synthetic=True,
                train_date_range=[start, str(dates[-1].date())],
                val_date_range=[split, str((pd.Timestamp(stop) - pd.Timedelta(days=1)).date())])
    graph = sparse.diags([np.ones(n-1)] * 2, [-1, 1], shape=(n, n))
    xy = np.column_stack((np.full(n, 51.), np.arange(n) * .4))
    write_meta(folder / "meta.npz", graph, ids, metadata=info, domain=domain, unit=unit,
               nonnegative=True, n_test_locked=locked, coords=None if domain == "power" else xy)
    quantity = f"{family}_{variable}" if domain == "power" else variable
    return dict(panel_id=panel, registry_entry_id=entry, quantity=quantity, unit=unit)


@pytest.mark.parametrize("entry", [
    "webtris_uk_2024_04_01_to_2024_06_30", "pems_d4_2026_05_11_to_2026_05_31",
    "noaa_ghcnh_australia_e1_2022_2024", "usgs_conus_L2_q_2023_2024",
    "feederbw_2024_11_to_2025_03", "epa_us_2022",
])
def test_registry_precedes_all_data_access(tmp_path, entry):
    panel = "pems_d4_fwy101_L0" if entry.startswith("pems") else "webtris_m25_L0"
    with pytest.raises(ValueError, match="robustness_only"):
        windows.materialize(tmp_path, panel, entry, tmp_path, source_pkl=tmp_path / "missing.pkl")


def test_wrong_provider_precedes_data_access(tmp_path):
    with pytest.raises(ValueError):
        windows.materialize(tmp_path, "epa_us_L2", PEMS, tmp_path, source_dir=tmp_path)


@pytest.mark.parametrize("order", ["C", "F"])
@pytest.mark.parametrize("protocol", [4, 5])
def test_only_requested_raw_bytes_are_read(protocol, order):
    y = np.arange(30, dtype="f4").reshape(10, 3).copy(order=order)
    stream = io.BytesIO(pickle.dumps(dict(X_raw=y), protocol=protocol))
    reader = windows._StaticCache(stream)
    signal = reader.load()["X_raw"]
    offset = stream.getvalue().index(y.tobytes(order=order))
    reads = []
    read, readinto = stream.read, stream.readinto

    def record(n):
        end = stream.tell() - offset
        reads.extend(range(end - n, end))

    def traced_read(n=-1):
        data = read(n)
        record(len(data))
        return data

    def traced_readinto(block):
        n = readinto(block)
        record(n)
        return n

    stream.read, stream.readinto = traced_read, traced_readinto
    np.testing.assert_array_equal(windows._slice_raw(reader, signal, y.shape, 3, 7), y[3:7])
    permitted = np.zeros(y.shape, bool)
    permitted[3:7] = True
    assert sorted(reads) == np.flatnonzero(permitted.ravel(order).repeat(y.itemsize)).tolist()


@pytest.mark.parametrize("panel", [p for group in runner.PANELS.values() for p in group])
def test_all_stage3a_caches(tmp_path, panel):
    family, level = panel.split("_")[0], panel.split("_")[-1]
    start, _, first, step, slots = stage.CALENDARS[family]
    # Full legacy axes include the development prefix and the extra PeMS UTC tail.
    prefix = len(pd.date_range(start, first, freq=step, inclusive="left"))
    dates = pd.date_range(start, periods=prefix + slots, freq=step)
    end = len(dates) - (96 if family == "pems" else 0)
    raw = np.arange(len(dates)*3, dtype=float).reshape(-1, 3) % 109
    raw[:prefix] = raw[end:] = np.inf
    if family != "simbench":
        raw[prefix+3, 2] = np.nan
    expected = raw[prefix:end, [2, 0]].copy()
    local, meta, axes = [11, 22, 33], {}, {}
    if family == "epa":
        local = ["06-001-0011", "06-001-0022", "06-001-0033"]
        if level == "L0":
            coords = pd.DataFrame(dict(state_code=6, county_code=1, site_num=[11, 22, 33]))
        else:
            coords = pd.DataFrame({"station_id": local} if level == "L1" else {"site_id": local})
    elif family == "eea":
        local = ["DE11", "DE22", "DE33"]
        coords = pd.DataFrame(index=pd.Index(local, name="node_id"))
    elif family == "webtris":
        coords = pd.DataFrame(dict(site_id=local))
        meta = dict(log1p=level != "L0", metric="total_volume", sampling="15min")
    elif family == "pems":
        coords = pd.DataFrame(index=pd.Index(local, name="ID"))
        meta = dict(log1p=level == "L2", metric="total_flow", sampling="5min")
    else:
        coords = pd.DataFrame(index=pd.Index(local, name="BUS_I"))
        if family == "simbench":
            coords = pd.DataFrame(dict(bus_id=local))
            meta = dict(failed_powerflows=0, pre_filter_nonfinite_cells=0, pre_filter_n_buses=3)
        if level in ("L2", "N10000"):
            axes["bus_ids"] = np.asarray(local)
    power = family in ("tamu", "simbench")
    ids = [f"{panel}::bus_{x}" if power else f"{family}::{x}" for x in local[::-2]]
    identity = _dev(tmp_path, panel, ids)
    if power:
        meta.update(signal=identity["quantity"].removeprefix(family + "_"), unit=identity["unit"])
    if meta.get("log1p"):
        raw = np.log1p(raw)
    fortran = level in ("L1", "N1125")
    cache = tmp_path / "legacy.pkl"
    data = dict(X=np.full_like(raw, -999.), X_raw=raw.copy(order="F" if fortran else "C"),
                coords=coords, dates=dates, meta=meta, **axes)
    cache.write_bytes(pickle.dumps(data, protocol=4 if fortran else 5))
    entry = identity["registry_entry_id"]
    path = windows.materialize(tmp_path, panel, entry, tmp_path / "out", source_pkl=cache)
    assert path.name == f"eval_{panel}_{entry}.npz"
    manifest = json.loads(path.with_suffix(".manifest.json").read_bytes())
    assert manifest["matched_sites"] == ids
    assert manifest["absent_sites"] == []
    assert manifest["source_files_checked"] == [str(cache)]
    assert manifest["observed_site_counts"] == dict(zip(ids, np.isfinite(expected).sum(axis=0)))
    stamps = dates[prefix:end].to_numpy("datetime64[ns]")
    if family == "pems":
        assert len(stamps) == 1920 and stamps[-1] == np.datetime64("2026-05-10T15:55")
    y = runner._read_eval(path, stamps.view("i8"), ids, identity)
    np.testing.assert_allclose(y, expected, equal_nan=True)
    with np.load(path) as src:
        assert src["Y_eval_raw"].dtype == np.float64
        assert {k: src[k].item() for k in identity} == identity
        np.testing.assert_array_equal(src["mask_eval"], np.isfinite(expected))


def test_simbench_prefers_unfilled_checkpoint(tmp_path):
    panel = "simbench_L0"
    _dev(tmp_path, panel, [f"{panel}::bus_9", f"{panel}::bus_2"])
    path = tmp_path / "sim.pkl"
    dates = pd.date_range("2016-01-01", periods=366*96, freq="15min")
    y = np.ones((len(dates), 2))
    path.write_bytes(pickle.dumps(dict(X_raw=y, dates=dates, coords=pd.DataFrame({"bus_id": [2, 9]}),
                                      meta=dict(signal="voltage_vm_pu", unit="pu"))))
    y[:-8832] = np.inf
    y[-8832] = [1.1, np.nan]
    np.save(tmp_path / "sim_powerflow_X.npy", np.asfortranarray(y))
    output = windows.materialize(tmp_path, panel, POWER, tmp_path, source_pkl=path)
    manifest = json.loads(output.with_suffix(".manifest.json").read_bytes())
    assert manifest["source_files_checked"] == [str(path), str(tmp_path / "sim_powerflow_X.npy")]
    with np.load(output) as src:
        np.testing.assert_array_equal(src["Y_eval_raw"], y[-8832:, ::-1])

    # Another network can have the same local bus numbers.
    path.write_bytes(pickle.dumps(dict(X_raw=y, dates=dates, coords=pd.DataFrame({"bus_id": [2, 9]}),
                                      meta=dict(scale_id="simbench_power_L1"))))
    with pytest.raises(ValueError, match="network"):
        windows.materialize(tmp_path, panel, POWER, tmp_path / "bad", source_pkl=path)


WEB_HEADER = "Site ID,Report Date,Time Interval,Total Volume\n"
WEB_DATES = pd.date_range("2000-01-01", periods=192, freq="15min")


@pytest.mark.parametrize("day,slot", [("2000-01-01", 96), ("2000-01-02", -1)])
def test_webtris_rejects_spill_between_days(tmp_path, day, slot):
    (tmp_path / "site_11_mock.csv").write_text(WEB_HEADER + f"11,{day},{slot},8\n")
    with pytest.raises(ValueError, match="interval"):
        windows._webtris_raw(tmp_path, WEB_DATES, ["webtris::11"])


@pytest.mark.parametrize("wrong_window", [False, True])
def test_webtris_missing_report_requires_explicit_absence(tmp_path, wrong_window):
    ids = ["webtris::11", "webtris::22"]
    (tmp_path / "site_11.csv").write_text(WEB_HEADER + "11,2000-01-01,0,8\n")
    if wrong_window:
        (tmp_path / "site_22_dev.csv").write_text(WEB_HEADER + "22,1999-12-31,4,1\n")
    rejected = {}
    with pytest.raises(ValueError, match="webtris::22"):
        windows._webtris_raw(tmp_path, WEB_DATES, ids, provenance=rejected)
    assert rejected["absent_sites"] == ids[1:]
    info = {}
    y = windows._webtris_raw(tmp_path, WEB_DATES, ids, allow_absent_sites={ids[1]},
                             provenance=info)
    assert y[0, 0] == 8 and np.isnan(y[:, 1]).all()
    assert info["matched_sites"] == ids[:1] and info["absent_sites"] == ids[1:]
    assert info["per_site"][ids[1]]["source_file"] is None


def test_webtris_blank_volume_is_observed_source_coverage(tmp_path):
    report = tmp_path / "site_11.csv.gz"
    with gzip.open(report, "wt") as stream:
        stream.write(WEB_HEADER + "11,2000-01-01,95,\n")
    info = {}
    y = windows._webtris_raw(tmp_path, WEB_DATES, ["webtris::11"], provenance=info)
    assert np.isnan(y).all()
    assert info["matched_sites"] == ["webtris::11"] and info["absent_sites"] == []
    assert info["per_site"]["webtris::11"] == dict(
        source_file=str(report), in_window_rows=1, valid_observations=0, missing_observations=1)


def test_webtris_selects_by_site_and_date_and_rejects_ambiguity(tmp_path):
    dev, target = tmp_path / "site_11_dev.csv.gz", tmp_path / "site_11_target.csv"
    with gzip.open(dev, "wt") as stream:
        stream.write(WEB_HEADER + "11,1999-12-31,4,1\n")
    ids = ["webtris::11"]
    target.write_text(WEB_HEADER + "22,2000-01-01,4,2\n")
    with pytest.raises(ValueError, match="site mismatch"):
        windows._webtris_raw(tmp_path, WEB_DATES, ids)
    target.write_text(WEB_HEADER + "11,2000-01-02,4,2\n")
    info = {}
    y = windows._webtris_raw(tmp_path, WEB_DATES, ids, provenance=info)
    assert y[100, 0] == 2 and np.isfinite(y).sum() == 1
    assert info["per_site"][ids[0]]["source_file"] == str(target)
    assert info["source_files_checked"] == [str(dev), str(target)]
    with gzip.open(dev, "wt") as stream:
        stream.write(WEB_HEADER + "11,2000-01-01,4,\n")
    with pytest.raises(ValueError, match="Ambiguous"):
        windows._webtris_raw(tmp_path, WEB_DATES, ids)


@pytest.mark.parametrize("first,second", [("Site ID", "site_id"), ("site_id", "Site ID")])
@pytest.mark.parametrize("bad_field,bad_value", [("Site ID", "22"), ("site_id", "22"),
                                                  ("Site ID", ""), ("site_id", "")])
def test_webtris_requires_all_site_identifiers_to_agree(tmp_path, first, second, bad_field, bad_value):
    def write(site, fields):
        (tmp_path / f"site_{site}.csv").write_text(
            f"{first},Report Date,Time Interval,Total Volume,{second}\n"
            f"{fields[first]},2000-01-01,4,17,{fields[second]}\n", encoding="utf-8")

    ids = ["webtris::11", "webtris::22"]
    fields = {"Site ID": "11", "site_id": "11"}
    write("11", fields)
    write("22", {"Site ID": "22", "site_id": "22"})
    y = windows._webtris_raw(tmp_path, WEB_DATES, ids)
    np.testing.assert_array_equal(y[4], [17., 17.])
    fields[bad_field] = bad_value
    write("11", fields)
    with pytest.raises(ValueError, match="site mismatch"):
        windows._webtris_raw(tmp_path, WEB_DATES, ids)


def test_webtris_manifest_distinguishes_rows_from_output_slots(tmp_path):
    panel = "webtris_m25_L0"
    ids = ["webtris::11"]
    _dev(tmp_path, panel, ids)
    report = tmp_path / "site_11.csv"
    report.write_text("site_id,Report Date,Time Interval,Total Volume\n"
                      "11,2024-03-04,0,2\n11,2024-03-04,0,3\n11,2024-03-04,1,\n")
    path = windows.materialize(tmp_path, panel, WEBTRIS, tmp_path, source_dir=tmp_path)
    with np.load(path) as src:
        assert src["Y_eval_raw"][0, 0] == 5
    manifest = json.loads(path.with_suffix(".manifest.json").read_bytes())
    assert manifest["observed_site_counts"] == {ids[0]: 1}
    assert manifest["per_site"][ids[0]] == dict(
        source_file=str(report), in_window_rows=3, valid_observations=2, missing_observations=1)


def test_epa_requires_every_year_before_reading_any_archive(tmp_path):
    (tmp_path / "hourly_88101_2023.zip").write_bytes(b"not an archive")
    dates = pd.date_range("2023-12-31 23:00", periods=2, freq="h")
    with pytest.raises(FileNotFoundError, match="2024"):
        windows._epa(tmp_path, dates, ["epa::06-001-0011"], require_complete_roster=False)


def test_epa_complete_roster_and_inactive_site_provenance(tmp_path):
    panel = "epa_ca_L0"
    ids = ["epa::06-001-0011", "epa::06-001-0022", "epa::06-001-0033"]
    _dev(tmp_path, panel, ids)
    paths = [tmp_path / f"hourly_88101_{year}.zip" for year in (2023, 2024)]
    header = "State Code,County Code,Site Num,Parameter Code,Date GMT,Time GMT,Sample Measurement\n"
    for path, year in zip(paths, (2023, 2024)):
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("hourly.csv", header + f"6,1,11,88101,{year}-01-01,00:00,8\n"
                             f"6,1,22,88502,{year}-01-01,00:00,9\n6,1,33,88101,{year}-01-01,00:00,\n")
    dates = pd.date_range("2023-01-01", periods=17544, freq="h")
    with pytest.raises(ValueError, match=ids[1]):
        windows._epa(tmp_path, dates, ids)
    info = {}
    y = windows._epa(tmp_path, dates, ids, require_complete_roster=False, provenance=info)
    assert np.isnan(y[:, 1:]).all()
    assert info["matched_sites"] == [ids[0], ids[2]] and info["absent_sites"] == [ids[1]]
    assert info["source_files_checked"] == list(map(str, paths))
    path = windows.main(["--dev-root", str(tmp_path), "--out-dir", str(tmp_path),
                         "--panel", panel, "--registry-entry-id", EPA, "--source-dir", str(tmp_path),
                         "--allow-inactive-epa-sites"])
    manifest = json.loads(path.with_suffix(".manifest.json").read_bytes())
    assert manifest["require_complete_roster"] is False
    assert all(manifest[key] == value for key, value in info.items())
    assert manifest["observed_site_counts"] == {ids[0]: 2, ids[1]: 0, ids[2]: 0}


def test_epa_zip_and_csv_raw_means(tmp_path):
    panel = "epa_ca_L0"
    _dev(tmp_path, panel, ["epa::06-001-0022", "epa::06-001-0011"])
    header = "State Code,County Code,Site Num,Parameter Code,Date GMT,Time GMT,Sample Measurement\n"
    with zipfile.ZipFile(tmp_path / "hourly_88101_2023.zip", "w") as archive:
        archive.writestr("hourly.csv", header + "6,1,11,88101,2023-01-01,00:00,6\n"
                         "6,1,11,88101,2023-01-01,00:00,2\n6,1,11,88502,2023-01-01,00:00,100\n")
    (tmp_path / "hourly_88101_2024.csv").write_text(
        header + "06,001,0022,88101,2024-12-31,23:00,7\n", encoding="utf-8")
    path = windows.materialize(tmp_path, panel, EPA, tmp_path, source_dir=tmp_path)
    with np.load(path) as src:
        y = src["Y_eval_raw"]
        assert y.shape == (17544, 2) and y[0, 1] == 4 and y[-1, 0] == 7
        assert src["mask_eval"].sum() == 2


def test_epa_zip_stops_on_excluded_gmt_date(tmp_path, monkeypatch):
    panel = "epa_ca_L0"
    _dev(tmp_path, panel, ["epa::06-001-0011"])
    header = "State Code,County Code,Site Num,Parameter Code,Date GMT,Time GMT,Sample Measurement\n"
    with zipfile.ZipFile(tmp_path / "hourly_88101_2023.zip", "w") as archive:
        archive.writestr("hourly.csv", header)
    with zipfile.ZipFile(tmp_path / "hourly_88101_2024.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("hourly.csv", header + "6,1,11,88101,2024-12-31,23:00,1\n"
                         "6,1,11,88101,2025-01-01,00:00,forbidden\n")
    monkeypatch.setattr(pd, "read_csv", lambda *a, **kw: pytest.fail("Unfiltered EPA chunk"))
    with pytest.raises(ValueError, match="2025-01-01"):
        windows.materialize(tmp_path, panel, EPA, tmp_path, source_dir=tmp_path)


def test_eea_sampling_point_means_and_roster(tmp_path):
    panel = "eea_germany_L0"
    _dev(tmp_path, panel, ["eea::DE20", "eea::DE10", "eea::SP3"])
    root = tmp_path / "data/eea"
    (root / "metadata").mkdir(parents=True)
    manifest = root / "metadata/eea_hourly_pm25_europe_L2_2018_2024_series_manifest.csv"
    rows = []
    for i, value in enumerate((2., 8., np.nan, 1.)):
        series = root / f"SP{i}.npz"
        values = np.full(61368, np.inf, dtype="f4")
        values[43824:] = value
        values[-1] = np.nan if i == 0 else value
        np.savez_compressed(series, values=values)
        rows.append(dict(SamplingPoint=f"SP{i}", AirQualityStationEoICode="DE10" if i < 2 else "",
                         AirQualityStation="DE20" if i == 2 else "", AirPollutantCode="6001",
                         CountryCode="DE", Latitude=51., Longitude=7., series_status="built",
                         UnitOfAirpollutionLevel="µg/m3", series_path=series.relative_to(tmp_path).as_posix()))
    rows.extend([rows[0], dict(rows[0], AirPollutantCode="8", series_path="absent.npz")])
    pd.DataFrame(rows).to_csv(manifest, index=False)
    path = windows.materialize(tmp_path, panel, EEA, tmp_path, source_dir=root)
    with np.load(path) as src:
        y = src["Y_eval_raw"]
        assert y.shape == (17544, 3) and np.isnan(y[:, 0]).all()
        assert (y[:-1, 1] == 5).all() and y[-1, 1] == 8 and (y[:, 2] == 1).all()
    rows[2]["AirQualityStation"] = "other"
    pd.DataFrame(rows).to_csv(manifest, index=False)
    with pytest.raises(ValueError, match="(?i)missing"):
        windows.materialize(tmp_path, panel, EEA, tmp_path / "bad", source_dir=root)


@pytest.mark.parametrize("panel", runner.PANELS["pems"])
def test_raw_pems_intersection(tmp_path, panel):
    districts = [7, 6, 5, 4] if panel == runner.PEMS_L2 else [4]
    _dev(tmp_path, panel, [f"pems::{d}01" for d in districts])
    plain = panel == "pems_d4_all_mainline_L1"
    if plain:
        pd.DataFrame(dict(ID=[401], Type="ML", Fwy=101, Dir="N", Abs_PM=1, Latitude=37.,
                          Longitude=-122.)).to_csv(tmp_path / "d04_text_meta_2026_04_08.txt",
                                                   sep="\t", index=False)
    for d in districts:
        for day in range(4, 11):
            name = f"d0{d}_text_station_5min_2026_05_{day:02d}.txt"
            path = tmp_path / (name if plain else name + ".gz")
            with (open if plain else gzip.open)(path, "wt") as stream:
                prefix = f"2026-05-{day:02d}" if plain else f"05/{day:02d}/2026"
                stream.write(f"{prefix} 00:00:00,{d}01,{d},101,N,ML,0,1,100,{day+d}\n")
                if day == 10:
                    stream.write(f"{prefix} 15:55:00,{d}01,{d},101,N,ML,0,1,100,{d}\n")
                    stream.write(f"{prefix} 16:00:00,{d}01,{d},101,N,ML,0,1,100,forbidden\n")
    (tmp_path / "d04_text_station_5min_2026_05_11.txt.gz").write_bytes(b"never open")
    path = windows.materialize(tmp_path, panel, PEMS, tmp_path, source_dir=tmp_path)
    with np.load(path) as src:
        dates = src["dates_eval_ns"].view("datetime64[ns]")
        assert len(dates) == 1920 and dates[-1] == np.datetime64("2026-05-10T15:55")
        assert src["mask_eval"].sum() == 8 * len(districts)
        np.testing.assert_array_equal(src["Y_eval_raw"][-1], districts)
        np.testing.assert_array_equal(src["Y_eval_raw"][::288],
                                      np.arange(4, 11)[:, None] + districts)


@pytest.mark.parametrize("defect", ["missing_site", "no_raw", "calendar", "negative", "infinite",
                                   "read_eval"])
def test_rejection_without_receipt(tmp_path, monkeypatch, defect):
    panel = "pems_d4_fwy101_L0"
    _dev(tmp_path, panel, ["pems::11", "pems::22"])
    cache = tmp_path / "source.pkl"
    y = np.ones((2016, 2))
    dates = pd.date_range("2026-05-04", periods=len(y), freq="5min")
    data = dict(X=y.copy(), X_raw=y, dates=dates, coords=pd.DataFrame({"ID": [11, 22]}),
                meta=dict(metric="total_flow", log1p=False))
    if defect == "missing_site":
        data["coords"]["ID"] = [11, 33]
    elif defect == "no_raw":
        del data["X_raw"]
    elif defect == "calendar":
        data["dates"] = dates + pd.Timedelta(minutes=1)
    elif defect == "read_eval":
        def reject(path, *args):
            assert path.is_file()
            raise ValueError("injected rejection")

        monkeypatch.setattr(windows, "_read_eval", reject)
    else:
        y[0, 1] = -1. if defect == "negative" else np.inf
    cache.write_bytes(pickle.dumps(data))
    with pytest.raises(ValueError, match="injected rejection" if defect == "read_eval" else None):
        windows.materialize(tmp_path, panel, PEMS, tmp_path, source_pkl=cache)
    assert not list(tmp_path.glob("*.sha256"))
    assert not list(tmp_path.glob("*.manifest.json"))


def test_cli_receipt_and_temporal_handoff(tmp_path, capsys):
    panel = "tamu_load_N1125"
    buses = list(range(1, 7))
    _dev(tmp_path, panel, [f"{panel}::bus_{i}" for i in buses])
    cache = tmp_path / "tamu.pkl"
    dates = pd.date_range("2016-01-01", periods=8784, freq="h")
    y = np.random.default_rng(3).normal(20, 1, (len(dates), len(buses)))
    cache.write_bytes(pickle.dumps(dict(X_raw=y, dates=dates, meta=dict(signal="load_mw", unit="MW"),
                                       coords=pd.DataFrame({"bus_id": buses}))))
    path = windows.main(["--dev-root", str(tmp_path), "--out-dir", str(tmp_path / "eval"),
                         "--panel", panel, "--registry-entry-id", POWER, "--source-pkl", str(cache)])
    summary = json.loads(capsys.readouterr().out)
    digest = sha256(path.read_bytes()).hexdigest()
    assert path.with_suffix(".sha256").read_text().strip() == digest
    assert summary == dict(panel=panel, registry_entry_id=POWER, n_slots=2208, n_sites=6,
                           observed_fraction=1., eval_npz_sha256=digest)
    with threadpool_limits(limits=1):
        result = runner.run(tmp_path, panel, POWER, path, tmp_path / "scores")
    scores = json.loads(result.read_bytes())
    assert scores["strict_confirmation_eligible"] is False
    assert scores["evidence_tier"] == "robustness_only_legacy_v1_overlap"
    assert scores["decoders"]
    for points in scores["decoders"].values():
        assert points
        for point in points:
            full = point["full"]
            assert full["cells"] > 0 and np.isfinite(full["physical"])
            assert np.isfinite(full["equal_site_standardized"])
