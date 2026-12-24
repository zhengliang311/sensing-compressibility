"""Offline Stage 3A regressions using synthetic producer files and paginated replies."""
import builtins
from contextlib import nullcontext
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import pickle
import socket
import sys
from types import SimpleNamespace
import zipfile

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix

from scripts.v2 import acquire_stage3a_hydrology as hydro
from scripts.v2 import materialize_stage3a_hpc as hpc
from scripts.v2.audit_hpc_aliases_and_exposure import CACHE_SPECS


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected)
    monkeypatch.setattr(hydro, "_read", unexpected)
    monkeypatch.setattr(hydro.requests, "get", unexpected)


def _never_open(monkeypatch, paths):
    """Guard both pathlib/io and builtins (including gzip and ZipFile)."""
    blocked = set(paths)
    for module in (builtins, io):
        original = module.open

        def checked(path, *args, _open=original, **kwargs):
            if isinstance(path, (str, Path)) and Path(path) in blocked:
                pytest.fail(f"Opened excluded input {path}")
            return _open(path, *args, **kwargs)

        monkeypatch.setattr(module, "open", checked)


def _window(folder, part, start, stop, freq):
    with np.load(folder / f"{part}.npz", allow_pickle=False) as data:
        values = data[f"Y_{part}_raw"]
        np.testing.assert_array_equal(data[f"mask_{part}"], np.isfinite(values))
        dates = pd.date_range(start, stop, inclusive="left", freq=freq)
        np.testing.assert_array_equal(data[f"dates_{part}_ns"].view("datetime64[ns]"),
                                      dates.to_numpy(dtype="datetime64[ns]"))
        assert len(values) == len(dates)
        return values


def _graphs(folder):
    with np.load(folder / "meta.npz", allow_pickle=False) as data:
        def matrix(key):
            return csr_matrix(tuple(data[key + "_" + f] for f in ("data", "indices", "indptr")),
                              shape=tuple(data[key + "_shape"])).toarray()

        directed = matrix("W_phys_directed")
        np.testing.assert_array_equal(matrix("W_phys_sym"), np.maximum(directed, directed.T))
        return data["site_ids"].tolist(), directed


def _manifest(path):
    assert path.with_suffix(".sha256").read_text().split()[0] == sha256(path.read_bytes()).hexdigest()
    return json.loads(path.read_text(encoding="utf-8"))


def _run_hpc(root, family):
    out = root / "splits"
    hpc.main(["--family", family, "--work-root", str(root), "--out-root", str(out)])
    return _manifest(out / "stage3a_hpc_manifest.json")["panels"]


def _cache(root, panel):
    path = root / next(rel for name, *_, rel in CACHE_SPECS if name == panel)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def test_pems_only_development_filenames_and_training_cohort(tmp_path, monkeypatch):
    raw = tmp_path / "sensing-compressibility-v2/data/pems"
    raw.mkdir(parents=True)
    pd.DataFrame(dict(ID=[1011, 1012, 801, 1013, 1014], Fwy=[101, 101, 80, 101, 101],
                      Type="ML", Dir="N", Abs_PM=[1, 2, 3, 4, 5], Latitude=37.,
                      Longitude=[-122., -122.01, -122.02, -122.03, -122.04])).to_csv(
        raw / "d04_text_meta_2026_04_08.txt", sep="\t", index=False)
    forbidden = [raw / f"d04_text_station_5min_2026_{day}.txt.gz" for day in ("04_12", "05_04")]
    forbidden.append(_cache(tmp_path, "F1_pems_L2"))
    for path in forbidden:
        path.touch()
    required = int(np.ceil(.90 * 4032))
    for d, day in enumerate(pd.date_range("2026-04-13", "2026-05-03")):
        with gzip.open(raw / f"d04_text_station_5min_{day:%Y_%m_%d}.txt.gz", "wt") as stream:
            for i, stamp in enumerate(pd.date_range(day, periods=288, freq="5min"), 288*d):
                for station in (1011, 1012, 801, 1013, 1014):
                    if station == 1011 and i >= required or station == 1013 and required-1 <= i < 4032:
                        continue
                    flow = 5 if station == 1014 and i < 4032 else i % 17
                    stream.write(f"{stamp:%m/%d/%Y %H:%M:%S},{station},4,101,N,ML,0,1,100,{flow}\n")
    _never_open(monkeypatch, forbidden)
    panels = _run_hpc(tmp_path, "pems")
    assert panels["pems_04050607_mainline_L2"]["status"] == "missing_raw_districts_d5_d6_d7"
    assert panels["pems_d4_all_mainline_L1"]["n_sites"] == 3
    panel = "pems_d4_fwy101_L0"
    assert panels[panel]["sealed_windows_untouched"] and panels[panel]["future_row_invariance"]
    folder = tmp_path / "splits" / panel
    ids, graph = _graphs(folder)
    assert len(ids) == 2 and graph[0, 1] > 0 and graph[1, 0] == 0
    train = _window(folder, "train", "2026-04-13", "2026-04-27", "5min")
    val = _window(folder, "val", "2026-04-27", "2026-05-04", "5min")
    assert np.isfinite(train).sum(0).tolist() == [required, 4032]
    assert np.isnan(val[:, 0]).all()


def test_training_invariance_covers_fitted_artifacts_and_detects_graph_change():
    dates = pd.date_range("2020-01-01", periods=8, freq="D")
    frame = pd.DataFrame({"A": [1., 1., 4., 8., 2., 3., 4., 5.],
                          "B": [5., 5., 5., 5., 5., 5., 9., 1.],
                          "C": [2., 3., np.nan, 5., 6., 7., 8., 9.]}, index=dates)

    def graph(keep):
        np.testing.assert_array_equal(keep, [0, 2])
        return csr_matrix([[0., 1.], [0., 0.]])

    def verify(data, build=graph):
        return hpc.verify_panel_builder_invariance(data, dates[5], list(data), build, coverage=.8)

    original = verify(frame)
    assert {"eligible_sites", "train_means", "mask_train", "dates_train_ns", "Y_train", "mu", "sd",
            "W_phys", "W_phys_directed"} <= original.keys()
    changed = frame.copy()
    changed.iloc[6:] = np.nan
    assert verify(changed) == original
    changed.iloc[0, 0] = 900.
    refit = verify(changed)
    assert all(original[key] != refit[key] for key in ("mu", "sd", "Y_train"))
    scales = iter([1., 2.])
    with pytest.raises(AssertionError, match="W_phys"):
        verify(frame, lambda indices: next(scales) * graph(indices))


def _mixed_cache(monkeypatch, path, dates, raw, coords, meta, stop, protocol):
    """Fail on a byte read, even if the caller discards locked rows afterwards."""
    centered = raw - raw.mean(axis=0)
    cache = dict(X=centered, X_raw=raw, coords=coords, dates=dates, meta=meta,
                 W_road=csr_matrix(np.triu(np.ones((raw.shape[1],)*2), 1)))
    payload = pickle.dumps(cache, protocol=protocol)
    path.write_bytes(payload)
    offset = payload.index(raw.tobytes(order="A"))
    spans = [(payload.index(centered.tobytes(order="A")), centered.nbytes)]
    cutoff = dates.get_loc(pd.Timestamp(stop))
    columns = raw.shape[1] if raw.flags.f_contiguous else 1
    stride = raw.nbytes // (len(raw) * columns)
    for i in range(columns):
        spans.append((offset + (len(raw)*i + cutoff)*stride, (len(raw)-cutoff)*stride))

    class Guard(io.BytesIO):
        def read(self, n=-1):
            start = self.tell()
            end = len(payload) if n < 0 else start + n
            if any(start < left+length and end > left for left, length in spans):
                pytest.fail("Read full-period centered values or a locked measurement")
            return super().read(n)

        def readinto(self, buf):
            buf = memoryview(buf).cast("B")
            data = self.read(min(65536, len(buf)))  # Force short reads like a large HPC prefix.
            buf[:len(data)] = data
            return len(data)

    original = Path.open

    def guarded(p, *args, **kwargs):
        if p == path:
            return Guard(payload)
        return original(p, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded)


@pytest.mark.parametrize("logged,protocol,order", [(True, 5, "F"), (False, 4, "C")])
def test_webtris_physical_volume_and_selective_cache_reads(tmp_path, monkeypatch, logged, protocol, order):
    dates = pd.date_range("2024-01-01", periods=8064, freq="15min")
    volume = np.full((len(dates), 4), 2.) + np.arange(len(dates))[:, None] % 23
    volume[:4032, 2] = 3.  # Validation varies, training is constant.
    volume[:404, 3] = np.nan
    volume[6048:] = 9000.
    raw = np.array(np.log1p(volume) if logged else volume, order=order)
    coords = pd.DataFrame(dict(site_id=[11, 22, 33, 44], route="M25", direction="CW",
                               chain_pos=range(4), latitude=51., longitude=[.1, .11, .12, .13]))
    meta = dict(signal="log1p(total_volume)" if logged else "total_volume", log1p=logged,
                sampling="15min")
    for i in range(3):
        _mixed_cache(monkeypatch, _cache(tmp_path, f"F2_webtris_L{i}"), dates, raw,
                     coords, meta, "2024-03-04", protocol)
    panels = _run_hpc(tmp_path, "webtris")
    panel = "webtris_m25_L0"
    assert panels[panel]["restored_from_log1p"] is logged
    assert panels[panel]["unit"] == "veh/15min"
    folder = tmp_path / "splits" / panel
    ids, graph = _graphs(folder)
    assert ids == ["webtris::11", "webtris::22"] and graph.any()
    train = _window(folder, "train", "2024-01-01", "2024-02-12", "15min")
    val = _window(folder, "val", "2024-02-12", "2024-03-04", "15min")
    np.testing.assert_allclose(np.vstack((train, val)), volume[:6048, :2])


def test_webtris_interpolated_legacy_roster_rebuilt_from_raw_reports(tmp_path, monkeypatch):
    path = _cache(tmp_path, "F2_webtris_L0")
    dates = pd.date_range("2024-01-01", periods=8064, freq="15min")
    raw = np.arange(len(dates))[:, None] % 23 + np.array([11., 22.])
    sites = pd.DataFrame(dict(site_id=[11, 22, 33], route="M25", direction="CW",
                              chain_pos=[0, 1, 2], latitude=51., longitude=[.1, .11, .12]))
    meta = dict(signal="log1p(total_volume)", sampling="15min", min_completeness=.7)
    _mixed_cache(monkeypatch, path, dates, np.log1p(raw), sites.iloc[:2], meta, "2024-03-04", 5)
    root = path.parents[1] / "webtris"
    reports = root / "raw/m25_L0/20240101_20240324"
    reports.mkdir(parents=True)
    sites.to_csv(root / "webtris_sites.csv", index=False)
    days = dates[:6048].strftime("%Y-%m-%d")
    for site in sites.site_id:
        with gzip.open(reports / f"site_{site}_20240101_20240324.csv.gz", "wt") as stream:
            stream.write("x,Report Date,x,Time Interval,x,Total Volume,site_id\n")
            stream.write("x,2024-03-04,unparseable locked row\n")
            for i, day in enumerate(days):
                if site == 22 and i < 404:
                    continue
                stream.write(f"x,{day},x,{i%96},x,{site + i%23},{site}\n")
    panel = "webtris_m25_L0"
    hpc.webtris(panel, path, tmp_path / "out", True, None)
    folder = tmp_path / "out" / panel
    assert _graphs(folder)[0] == ["webtris::11", "webtris::33"]
    assert _window(folder, "train", "2024-01-01", "2024-02-12", "15min")[0].tolist() == [11, 33]


def test_webtris_unknown_scale_and_invalid_volume():
    sample = np.array([[2.], [50.]])
    restored, logged = hpc.restore_volume(np.log1p(sample), {})
    assert logged
    np.testing.assert_allclose(restored, sample)
    assert not hpc.restore_volume(sample, {})[1]
    with pytest.raises(ValueError):
        hpc.restore_volume(sample, {"signal": "log1p(total_volume)"})
    with pytest.raises(ValueError):
        hpc.restore_volume(np.array([[-1.]]), {"signal": "total_volume", "sampling": "15min"})


@pytest.mark.parametrize("panel,source,unit,ladder", [
    ("tamu_load_N1125", "F5_tamu_L0", "MW", "F5_tamu_load_MW"),
    ("tamu_voltage_N2000", "F5_tamu_L1", "pu", "F5_tamu_voltage_pu"),
    ("tamu_voltage_N10000", "F5_tamu_L2", "pu", "F5_tamu_voltage_pu"),
    *((f"simbench_L{i}", f"F6_simbench_L{i}", "pu", "F6_simbench_voltage_pu") for i in range(3)),
])
def test_power_quantity_ladders_and_unread_q4(tmp_path, monkeypatch, panel, source, unit, ladder):
    simbench = panel.startswith("simbench")
    freq = "15min" if simbench else "h"
    dates = pd.date_range("2016-01-01", "2017-01-01", inclusive="left", freq=freq)
    values = np.asfortranarray(1. + (np.arange(len(dates)*2).reshape(-1, 2) % 17)*.001)
    coords = pd.DataFrame(dict(latitude=[51., 52.], longitude=[6., 7.]),
                          index=pd.Index([17, 24], name="bus_id" if simbench else "BUS_I"))
    signal = "voltage_vm_pu" if simbench else ("load_mw" if unit == "MW" else "voltage_pu")
    path = _cache(tmp_path, source)
    _mixed_cache(monkeypatch, path, dates, values, coords, dict(signal=signal, unit=unit),
                 "2016-10-01", 5 if simbench else 4)
    monkeypatch.setitem(hpc.POWER_SIZES, panel, 2)
    meta = hpc.power(panel, path, tmp_path, verify=False)
    assert (meta["unit"], meta["ladder_id"]) == (unit, ladder)
    folder = tmp_path / panel
    ids, _ = _graphs(folder)
    if simbench:
        assert meta["parent_group"] == "simbench_synthetic_eu"
        assert ids == [f"{panel}::bus_17", f"{panel}::bus_24"]
    train = _window(folder, "train", "2016-01-01", "2016-07-01", freq)
    val = _window(folder, "val", "2016-07-01", "2016-10-01", freq)
    np.testing.assert_array_equal(np.vstack((train, val)), values[:len(train)+len(val)])


def test_tamu_static_axis_subprocess_after_string_dtype_error(tmp_path, monkeypatch):
    path = _cache(tmp_path, "F5_tamu_L0")
    dates = pd.date_range("2016-01-01", periods=8784, freq="h")
    coords = pd.DataFrame(dict(ZONE=[12, 13]), index=pd.Index([17, 24], name="BUS_I"))
    raw = np.arange(len(dates)*2, dtype=float).reshape(-1, 2)
    _mixed_cache(monkeypatch, path, dates, raw, coords, dict(signal="load_mw"), "2016-10-01", 5)
    resolve = hpc._StaticCache._resolve

    def incompatible(self, value):
        if getattr(value, "args", ()) and value.args[0] is pd.DataFrame:
            raise TypeError("StringDtype.__init__()")
        return resolve(self, value)

    monkeypatch.setattr(hpc._StaticCache, "_resolve", incompatible)
    with pytest.raises(TypeError, match="StringDtype"):
        hpc.read_cache(path, "tamu")
    y, times, sites, graph, _ = hpc.read_cache(path, "tamu", sys.executable)
    assert sites.index.tolist() == [17, 24] and graph[0, 1] == 1
    assert times[-1] == pd.Timestamp("2016-09-30 23:00")
    np.testing.assert_array_equal(y, raw[:6576])


def test_tamu_load_never_accepted_as_voltage(tmp_path, monkeypatch):
    panel = "tamu_voltage_N2000"
    dates = pd.date_range("2016-01-01", periods=8784, freq="h")
    path = _cache(tmp_path, "F5_tamu_L1")
    coords = pd.DataFrame(index=pd.Index([17, 24], name="BUS_I"))
    raw = np.arange(len(dates)*2, dtype=float).reshape(-1, 2)
    _mixed_cache(monkeypatch, path, dates, raw, coords, dict(signal="load_mw", unit="MW"),
                 "2016-10-01", 4)
    monkeypatch.setitem(hpc.POWER_SIZES, panel, 2)
    with pytest.raises(ValueError, match="voltage_pu"):
        hpc.power(panel, path, tmp_path)
    assert not (tmp_path / panel).exists()


def test_epa_88101_site_mean_coverage_gap_and_exposure(tmp_path, monkeypatch):
    raw = tmp_path / "sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw"
    raw.mkdir(parents=True)
    forbidden = [raw / f"hourly_88101_{year}.zip" for year in (2023, 2024)]
    forbidden.append(raw / "hourly_88502_2018.zip")
    for path in forbidden:
        path.touch()
    for year in range(2018, 2023):
        dates = pd.date_range(f"{year}-01-01", f"{year+1}-01-01", freq="h", inclusive="left")
        # Site 1 is exactly 50% observed despite empty validation. Site 2 misses one
        # more hour. Sites 3 and 4 have initial gaps of 720 and 721 hours respectively.
        ticks = dates.strftime("%Y-%m-%d,%H:%M")
        rows = ["State Code,County Code,Site Num,Date GMT,Time GMT,Parameter Code,"
                "Sample Measurement,Latitude,Longitude,POC\n"]
        for i, tick in enumerate(ticks):
            if year < 2022 and i % 2 == 0:
                rows.append(f"06,001,1,{tick},88101,{2+i%13},37,-121,1\n")
            if (year, i) == (2018, 0):
                rows.extend([f"06,001,1,{tick},88101,8,37,-121,2\n",
                             f"06,001,1,{tick},88502,900,37,-121,3\n"])
            if year == 2022 or i % 2 == 0 and (year, i) != (2018, 0):
                rows.append(f"06,001,2,{tick},88101,{3+i%11},37,-119,1\n")
            for site, gap in [(3, 720), (4, 721)]:
                if year != 2018 or i >= gap:
                    rows.append(f"06,001,{site},{tick},88101,{4+i%7},37,{-119+site},1\n")
        with zipfile.ZipFile(raw / f"hourly_88101_{year}.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(f"hourly_88101_{year}.csv", "".join(rows))
    _never_open(monkeypatch, forbidden)
    panels = _run_hpc(tmp_path, "epa")
    for panel in ("epa_ca_L0", "epa_west_us_L1", "epa_us_L2"):
        assert panels[panel]["exposure_status"] == "DEV_EXPOSED"
        assert panels[panel]["n_sites"] == 2
    folder = tmp_path / "splits/epa_us_L2"
    train = _window(folder, "train", "2018-01-01", "2022-01-01", "h")
    val = _window(folder, "val", "2022-01-01", "2023-01-01", "h")
    assert train[0, 0] == 5 and np.isnan(val[:, 0]).all()
    assert np.isfinite(train[:, 0]).mean() == .5
    assert np.isnan(train[:720, 1]).all() and np.isfinite(train[720, 1])


def test_eea_development_prefix_and_station_mean(tmp_path, monkeypatch):
    root = tmp_path / "sensing-compressibility-webtris"
    meta = root / "data/eea/metadata"
    series = root / "data/eea/series/pm25_hourly_2018_2024/europe_L2"
    meta.mkdir(parents=True)
    (series / "2018_2024").mkdir(parents=True)
    years = "eea_hourly_pm25_europe_L2_{}_{}_series_manifest.csv"
    forbidden = []
    for year in (2023, 2024):
        forbidden.extend([meta / years.format(year, year), series / f"series_{year}.npz"])
    for path in forbidden:
        path.touch()
    records = []
    for i, (country, station) in enumerate([("DE", "a"), ("DE", "a"), ("DE", "b"),
                                            ("FR", "c"), ("IT", "d")]):
        path = series / f"2018_2024/sample{i}.npz"
        values = (np.arange(61368) % 7).astype("f4") + 2*i
        values[43824:] = 9900.
        np.savez_compressed(path, values=values)
        records.append(dict(CountryCode=country, AirPollutantCode=6001, SamplingPoint=f"sample{i}",
                            AirQualityStationEoICode=station, Latitude=50., Longitude=float(ord(station)-90),
                            series_status="built", series_path=path.relative_to(root).as_posix()))
    for filename in forbidden:
        if filename.suffix == ".npz":
            records.append(dict(records[-1], series_path=filename.relative_to(root).as_posix()))
    pd.DataFrame(records).to_csv(meta / years.format(2018, 2024), index=False)
    _never_open(monkeypatch, forbidden)
    # In legacy NPZ archives the allowed prefix is shorter than the values.npy member.
    read = zipfile.ZipExtFile.read
    with zipfile.ZipFile(path) as archive:
        header = archive.getinfo("values.npy").file_size - values.nbytes

    def bounded(stream, n=-1):
        if stream.name == "values.npy":
            assert 0 <= n <= header + 43824*values.itemsize - stream.tell()
        return read(stream, n)

    monkeypatch.setattr(zipfile.ZipExtFile, "read", bounded)
    panels = _run_hpc(tmp_path, "eea")
    for name, count in [("eea_germany_L0", 2), ("eea_west_central_eu_L1", 3), ("eea_europe_L2", 4)]:
        assert panels[name]["n_sites"] == count
    folder = tmp_path / "splits/eea_germany_L0"
    train = _window(folder, "train", "2018-01-01", "2022-01-01", "h")
    val = _window(folder, "val", "2022-01-01", "2023-01-01", "h")
    np.testing.assert_array_equal(np.vstack((train, val))[:, 0], np.arange(43824) % 7 + 1.)


def _acquire(root, source, *extra):
    hydro.main(["--source", source, "--data-root", str(root / "data"),
                "--splits-root", str(root / "splits"), *extra])
    panel = root / "splits" / hydro.PANELS[source]
    meta = _manifest(panel / "manifest.json")
    assert meta["sealed_payload_untouched"] and meta["converted_unit"] == "m^3/s"
    return panel, meta


@pytest.mark.parametrize("source", ["usgs-l1", "usgs-l2"])
def test_usgs_hucs_pagination_duplicates_quality_and_resume(tmp_path, monkeypatch, source):
    regions = ["05", "06", "07", "08", "10", "11"] if source == "usgs-l1" else [
        f"{i:02d}" for i in range(1, 19)]
    hucs, cursors = [], []
    days = pd.date_range("2018-01-01", "2021-12-31").strftime("%Y-%m-%d")

    def read(url, params):
        assert params["startDT"] == "2018-01-01" and params["endDT"] == "2022-12-31"
        if "/navigation/DM/" in url:
            return {"features": [{"properties": {"identifier": "USGS-002"}}]}
        assert params["parameterCd"] == "00060"
        if url.endswith("/site/"):
            hucs.append(params["huc"])
            header = "site_no\tdec_lat_va\tdec_long_va\thuc_cd\n15s\t16n\t16n\t16s\n"
            if params["huc"] != "05":
                return header
            return header + "001\t36\t-80\t05010000\n002\t37\t-81\t05010000\n"
        assert url.endswith("/dv/") and params["statCd"] == "00003"
        cursors.append(params.get("cursor"))
        payload = {"value": {"timeSeries": []}}
        if "cursor" not in params:
            payload["next"] = "?cursor=2"
        for site in ("001", "002"):
            if "cursor" not in params:
                rows = [(day, i % 11 + 3, ["A"]) for i, day in enumerate(days)]
                rows += [("2022-01-01", 900, ["P"]), ("2022-01-01", 8, ["A"])]
            else:
                rows = [("2022-01-01", 12, ["A"]), ("2022-01-01", 600, ["A", "Ice"]),
                        ("2022-12-31", 2, ["P"])]
            values = [dict(dateTime=day + "T00:00:00.000-05:00", value=str(v), qualifiers=flags)
                      for day, v, flags in rows]
            payload["value"]["timeSeries"].append(dict(
                sourceInfo={"siteCode": [{"value": site}]},
                variable=dict(variableCode=[{"value": "00060"}], unit={"unitCode": "ft3/s"},
                              options={"option": [{"name": "Statistic", "optionCode": "00003"}]}),
                values=[{"value": values}]))
        return payload

    monkeypatch.setattr(hydro, "_read", read)
    folder, meta = _acquire(tmp_path, source)
    assert hucs == regions and cursors == [None, "2"]
    assert meta["date_ceiling"] == "2022-12-31" and meta["conversion_factor"] == .028316846592
    ids, graph = _graphs(folder)
    assert ids == ["usgs::001", "usgs::002"] and graph[0, 1] > 0 and graph[1, 0] == 0
    _window(folder, "train", "2018-01-01", "2022-01-01", "D")
    val = _window(folder, "val", "2022-01-01", "2023-01-01", "D")
    np.testing.assert_allclose(val[[0, -1], 0], np.array([10., 2.]) * .028316846592)
    with np.load(folder / "val.npz") as flags:
        assert flags["quality_flags"][[0, -1], 0].tolist() == ["A", "P"]
        assert flags["approved_clean_mask"][[0, -1], 0].tolist() == [True, False]
    monkeypatch.setattr(hydro, "_read", lambda *_: pytest.fail("Re-fetched completed batch"))
    _, resumed = _acquire(tmp_path, source, "--resume")
    assert resumed["sha256"] == meta["sha256"]
    audit = resumed["pagination_audit"]
    assert audit["resumed_batches"] == audit["batches"] > 0


@pytest.mark.parametrize("source", ["hubeau", "ukea"])
def test_eu_daily_mean_conversion_and_pagination(tmp_path, monkeypatch, source):
    hub = source == "hubeau"
    first, last = ("date_debut_obs_elab", "date_fin_obs_elab") if hub else ("mineq-date", "maxeq-date")
    calls = []

    def read(url, params):
        assert (params[first], params[last]) == ("2012-01-01", "2015-12-31")
        if url.endswith("/referentiel/stations"):
            return {"data": [{"code_station": "a"}]}
        if url.endswith("/id/measures"):
            return {"items": [{"@id": hydro.EA + "/id/measures/123", "stationReference": "a",
                               "unitName": "m3/s", "parameter": "flow", "period": 86400, "valueType": "mean"}]}
        calls.append(params.get("cursor"))
        if "cursor" in params:
            days = ["2015-01-01", "2015-12-31"]
            page = {}
        else:
            days = pd.date_range("2012-01-01", "2014-12-31").strftime("%Y-%m-%d")
            page = {"next": "?cursor=2"}
        if hub:
            assert url.endswith("/obs_elab") and params["grandeur_hydro_elab"] == "QmnJ"
            page["data"] = [dict(code_station="a", grandeur_hydro_elab="QmnJ", date_obs_elab=d,
                                 resultat_obs_elab=2500+i, unite_obs_elab="L/s") for i, d in enumerate(days)]
        else:
            assert url.endswith("/readings")
            page["items"] = [dict(date=d, value=2.5+i) for i, d in enumerate(days)]
        return page

    monkeypatch.setattr(hydro, "_read", read)
    folder, meta = _acquire(tmp_path, source, "--max-sites", "1")
    assert calls == [None, "2"] and meta["date_ceiling"] == "2015-12-31"
    assert meta["source_unit"] == ("L/s" if hub else "m^3/s")
    assert meta["conversion_factor"] == (.001 if hub else 1.)
    train = _window(folder, "train", "2012-01-01", "2015-01-01", "D")
    val = _window(folder, "val", "2015-01-01", "2016-01-01", "D")
    assert train[0, 0] == val[0, 0] == 2.5
    assert val[-1, 0] == pytest.approx(2.501 if hub else 3.5)


@pytest.mark.parametrize("source,leak", [
    ("usgs-l1", "2023-01-01"), ("hubeau", "2016-01-01"), ("ukea", "2016-01-01"),
])
def test_leaked_second_page_never_checkpointed(tmp_path, monkeypatch, source, leak):
    def read(url, params):
        if url.endswith("/site/"):
            return "site_no\thuc_cd\n15s\t16s\n001\t05000000\n"
        if url.endswith("/referentiel/stations"):
            return {"data": [{"code_station": "a"}]}
        if url.endswith("/id/measures"):
            return {"items": [{"@id": "123", "stationReference": "a", "unitName": "m3/s",
                               "parameter": "flow", "period": 86400, "valueType": "mean"}]}
        us = source == "usgs-l1"
        day = leak if "cursor" in params else ("2022-12-31" if us else "2015-12-31")
        page = {} if "cursor" in params else {"next": "?cursor=2"}
        if us:
            row = dict(dateTime=day, value="4", qualifiers=["A"])
            page["value"] = {"timeSeries": [dict(sourceInfo={"siteCode": [{"value": "001"}]},
                variable=dict(variableCode=[{"value": "00060"}], unit={"unitCode": "ft3/s"}),
                values=[{"value": [row]}])]}
        elif source == "hubeau":
            page["data"] = [dict(code_station="a", grandeur_hydro_elab="QmnJ", date_obs_elab=day,
                                 resultat_obs_elab=123)]
        else:
            page["items"] = [dict(date=day, value=1.)]
        return page

    monkeypatch.setattr(hydro, "_read", read)
    with pytest.raises(ValueError, match=leak):
        _acquire(tmp_path, source, "--max-sites", "1")
    assert not list(tmp_path.rglob("daily_*"))
    assert not list(tmp_path.rglob("*.npz"))


@pytest.mark.parametrize("key,end", [("endDT", "2022-12-31"), ("date_fin_obs_elab", "2015-12-31"),
                                     ("maxeq-date", "2015-12-31")])
def test_next_link_cannot_relax_ceiling(monkeypatch, key, end):
    def read(url, params):
        assert params == {key: end}
        return {"next": f"?cursor=2&{key}=2024-01-01"}

    monkeypatch.setattr(hydro, "_read", read)
    with pytest.raises(ValueError, match=key):
        list(hydro.pages("https://example.invalid/observations", {key: end}))


def test_uk_daily_mean_rejects_wrong_unit():
    with pytest.raises(ValueError, match="m\\^3/s"):
        list(hydro._ea_measures({"items": [dict(parameter="flow", period=86400,
                                               valueType="mean", unitName="L/s")]}))


def test_estreams_cutoff_routing_aliases_and_lamah_overlap(tmp_path, monkeypatch):
    root = tmp_path / "data/estreams"
    root.mkdir(parents=True)
    (root / "estreams_catchments_hierarchy.csv").write_text(
        "basin_id,downstream_id,lat,lon,area,reach_id\n"
        "A,X,51,6,50,up\nX,B,51.5,6,90,mid\nB,,52,6,100,down\n"
        "C,X,51,6,50,up\nD,X,51.0001,6,51,\n", encoding="utf-8")
    with (root / "discharge.csv").open("w", encoding="utf-8") as stream:
        stream.write("date,basin_id,discharge,unit\n")
        for site in "ABCD":
            for i, day in enumerate(pd.date_range("2012-01-01", "2015-12-31")):
                stream.write(f"{day:%Y-%m-%d},{site},{1+i%11},m^3/s\n")
            stream.write(f"2016-01-01,{site},invalid,invalid\n")
    forbidden = root / "discharge_2017.csv"
    forbidden.touch()
    lama = tmp_path / "splits/lamah_ce_L0_q"
    lama.mkdir(parents=True)
    np.savez(lama / "meta.npz", site_ids=["1"], coords=[[52., 6.]],
             metadata_json=json.dumps(dict(drainage_area_km2=[100.])))
    _never_open(monkeypatch, [forbidden])
    folder, meta = _acquire(tmp_path, "estreams")
    assert meta["is_dag"] and meta["date_ceiling"] == "2015-12-31"
    assert meta["lamah_registry_available"] and meta["lamah_overlap_count"] == 1
    with np.load(folder / "meta.npz") as data:
        crosswalk = json.loads(data["metadata_json"].item())["crosswalk"]
        assert crosswalk["lamah_overlap_ids"] == ["estreams::B"]
        for alias in ("estreams::C", "estreams::D"):
            assert crosswalk["aliases"][alias] == "estreams::A"
    ids, graph = _graphs(folder)
    assert ids == ["estreams::A", "estreams::B"]
    np.testing.assert_array_equal(graph, [[0, 1], [0, 0]])
    val = _window(folder, "val", "2015-01-01", "2016-01-01", "D")
    assert np.isfinite(val).all()


def test_estreams_reconciles_prior_provider_ids_without_collapsing_neighbours(tmp_path):
    folder = tmp_path / hydro.PANELS["hubeau"]
    folder.mkdir()
    np.savez(folder / "meta.npz", site_ids=["hubeau::Q123"], coords=[[48., 3.]],
             metadata_json=json.dumps({}))
    args = SimpleNamespace(source="estreams", splits_root=tmp_path)
    sites = {"FR1": dict(alias="hubeau::Q123", lat=48., lon=3.),
             "FR2": dict(lat=48.0001, lon=3.)}
    retained, crosswalk = hydro._deduplicate(args, sites, list(sites))
    assert retained == ["FR2"]
    assert crosswalk["aliases"] == {"estreams::FR1": "hubeau::Q123"}


def test_zenodo_only_requests_development_members_by_range(tmp_path, monkeypatch):
    data = io.BytesIO()
    days = pd.date_range("2012-01-01", "2015-12-31")
    locked = b"date,A,B\n2016-01-01,forbidden,forbidden\n"
    with zipfile.ZipFile(data, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("estreams_catchments_hierarchy.csv", "basin_id,downstream_id\nA,B\nB,\n")
        archive.writestr("discharge_2012_2015.csv", "date,A,B\n" + "".join(
            f"{day:%Y-%m-%d},{i%17},{i%13}\n" for i, day in enumerate(days)))
        archive.writestr("discharge_2016.csv", locked)
    blob = data.getvalue()
    start = blob.index(locked)
    link = "https://example.invalid/EStreams.zip"

    def catalogue(url, params):
        assert url.endswith("/15756335")
        return {"links": {"self": url}, "files": [
            {"key": "EStreams.zip", "size": len(blob), "links": {"self": link}}]}

    def get(url, *, headers, **kwargs):
        assert url == link
        lo, hi = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        assert hi < start or lo >= start + len(locked)
        return nullcontext(SimpleNamespace(status_code=206, content=blob[lo:hi+1]))

    monkeypatch.setattr(hydro, "_read", catalogue)
    monkeypatch.setattr(hydro.requests, "get", get)
    folder, meta = _acquire(tmp_path, "estreams")
    assert meta["n_sites"] == 2 and not (tmp_path / "data/estreams/discharge_2016.csv").exists()
    assert np.isfinite(_window(folder, "val", "2015-01-01", "2016-01-01", "D")).all()
    monkeypatch.setattr(hydro.requests, "get", lambda *a, **kw: pytest.fail("Repeated ZIP request"))
    _, resumed = _acquire(tmp_path, "estreams", "--resume")
    assert resumed["sha256"] == meta["sha256"]
