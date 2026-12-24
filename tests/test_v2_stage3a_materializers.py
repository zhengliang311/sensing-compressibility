"""Offline Stage 3A regressions using synthetic producer files and paginated replies."""
import builtins
from functools import partial
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import pickle
import socket
import sys
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPSHandler
from urllib.response import addinfourl
import zipfile
import zlib

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix

from scripts.v2 import acquire_stage3a_hydrology as hydro
from scripts.v2 import materialize_stage3a_hpc as hpc
from scripts.v2.audit_hpc_aliases_and_exposure import CACHE_SPECS


def _trace_raw_reads(monkeypatch, path):
    """Measure reads and the furthest offset on the actual unbuffered descriptor."""
    trace = SimpleNamespace(bytes_read=0, end=0)
    original = Path.open

    def opened(p, *args, **kwargs):
        stream = original(p, *args, **kwargs)
        if p == path:
            assert isinstance(stream, io.FileIO)
            read, readinto = stream.read, stream.readinto

            def record(n):
                trace.bytes_read += n
                trace.end = max(trace.end, stream.tell())

            def traced_read(n=-1):
                data = read(n)
                record(len(data))
                return data

            def traced_readinto(buf):
                n = readinto(buf)
                record(n)
                return n

            stream.read, stream.readinto = traced_read, traced_readinto
        return stream

    monkeypatch.setattr(Path, "open", opened)
    return trace


def _trace_inflation(monkeypatch):
    """Collect actual zlib output below gzip and ZipExtFile buffering."""
    inflated = bytearray()

    class TracedInflater:
        def __init__(self, inflater):
            self.inflater = inflater

        def __getattr__(self, name):
            return getattr(self.inflater, name)

        def decompress(self, *args, **kwargs):
            data = self.inflater.decompress(*args, **kwargs)
            inflated.extend(data)
            return data

        def flush(self):
            data = self.inflater.flush()
            inflated.extend(data)
            return data

    # gzip on Python 3.13 uses _ZlibDecompressor, ZIP uses decompressobj.
    for name in ("decompressobj", "_ZlibDecompressor"):
        factory = getattr(zlib, name, None)
        if factory is not None:
            monkeypatch.setattr(zlib, name, lambda *a, _f=factory, **kw: TracedInflater(_f(*a, **kw)))
    return inflated


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected)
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
    assert ids == ["pems::1011", "pems::1012"] and graph[0, 1] > 0 and graph[1, 0] == 0
    train = _window(folder, "train", "2026-04-13", "2026-04-27", "5min")
    val = _window(folder, "val", "2026-04-27", "2026-05-04", "5min")
    assert np.isfinite(train).sum(0).tolist() == [required, 4032]
    assert np.isnan(val[:, 0]).all()


original_frame: pd.DataFrame  # Module-level input in the captured graph regression.


def test_training_invariance_covers_fitted_artifacts_and_detects_graph_change(monkeypatch):
    dates = pd.date_range("2020-01-01", periods=8, freq="D")
    frame = pd.DataFrame({"A": [1., 1., 4., 8., 2., 3., 4., 5.],
                          "B": [5., 5., 5., 5., 5., 5., 9., 1.],
                          "C": [2., 3., np.nan, 5., 6., 7., 8., 9.]}, index=dates)

    def graph(raw_train, keep):
        assert len(raw_train) == 6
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
    # Capturing the untouched frame would produce the same leaking graph twice.
    with pytest.raises(AssertionError, match="W_phys"):
        verify(frame, lambda train, idx: frame.iloc[-1, 0] * graph(train, idx))
    monkeypatch.setitem(globals(), "original_frame", frame)
    with pytest.raises(AssertionError, match="W_phys"):
        verify(frame, lambda train, idx: np.eye(len(idx)) * original_frame.iloc[-1, 0])
    with pytest.raises(AssertionError, match="W_phys"):
        hpc.verify_panel_builder_invariance(
            frame, dates[5], list(frame), lambda train, idx, scale: next(scale) * np.eye(len(idx)),
            coverage=.8, graph_args=(iter([1., 2.]),))

    # The training boundary value would depend on validation if extraction
    # interpolated across the split before selecting the cohort.
    frame.iloc[5, 0] = np.nan
    with pytest.raises(AssertionError, match="Y_train"):
        hpc.verify_panel_builder_invariance(
            frame, dates[5], list(frame), graph, coverage=.8,
            extract=lambda raw, cutoff: raw.interpolate(limit_direction="both").loc[:cutoff])


def test_invariance_fits_the_phase2a_observed_scale(monkeypatch):
    dates = pd.date_range("2020-01-01", periods=8)
    raw = pd.DataFrame({"A": [2., 3., np.nan, 5., 6., 7., 8., 9.]}, index=dates)
    y = raw.iloc[:6].to_numpy()
    expected = hpc.phase2a._prefix(SimpleNamespace(y=y, mask=np.isfinite(y), nonnegative=True), 6)
    monkeypatch.setattr(hpc.exposure_ledger, "verify_future_row_invariance",
                        lambda build, frame, cutoff: build(frame, cutoff))
    built = hpc.verify_panel_builder_invariance(raw, dates[5], ["A"], lambda train, idx: np.eye(1),
                                                coverage=.8)
    assert built["mu"][0] == pytest.approx(4.600000)
    assert built["sd"][0] == pytest.approx(1.854724, abs=5e-7)
    for name, value in (("mu", expected.mu), ("sd", expected.sd), ("Y_train", expected.z)):
        np.testing.assert_array_equal(built[name], value)


def _mixed_cache(monkeypatch, path, dates, raw, coords, meta, stop, protocol):
    """Fail on a byte read, even if the caller discards locked rows afterwards."""
    centered = raw - raw.mean(axis=0)
    cache = dict(X=centered, X_raw=raw, coords=coords, dates=dates, meta=meta,
                 W_road=csr_matrix(np.triu(np.ones((raw.shape[1],)*2), 1)))
    payload = pickle.dumps(cache, protocol=protocol)
    path.write_bytes(payload)
    spans = [(payload.index(centered.tobytes(order="A")), centered.nbytes)]
    cutoff = dates.get_loc(pd.Timestamp(stop))
    _guard_array_reads(monkeypatch, path, payload, raw, cutoff, spans)


def _guard_array_reads(monkeypatch, path, payload, raw, cutoff, spans):
    offset = payload.index(raw.tobytes(order="A"))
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
    coords = pd.DataFrame(dict(site_id=["webtris::11", "webtris:22", "33", "44"], route="M25", direction="CW",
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
    # Even the first interpolated cache row is forbidden.
    _mixed_cache(monkeypatch, path, dates, np.log1p(raw), sites.iloc[:2], meta, "2024-01-01", 5)
    root = path.parents[1] / "webtris"
    mixed = root / "raw/m25_L0/20240101_20240324/site_11_20240101_20240324.csv.gz"
    mixed.parent.mkdir(parents=True)
    mixed.touch()
    _never_open(monkeypatch, [mixed])
    panel = "webtris_m25_L0"
    with pytest.raises(ValueError, match="20240101_20240303.*zero-touch.*--fetch-webtris-dev"):
        hpc.webtris(panel, path, tmp_path / "out", True, None)

    reports = root / "raw/m25_L0/20240101_20240303"
    reports.mkdir()
    sites.to_csv(root / "webtris_sites.csv", index=False)
    days = dates[:6048].strftime("%Y-%m-%d")
    for site in sites.site_id:
        with (reports / f"site_{site}_20240101_20240303.csv").open("w") as stream:
            stream.write("x,Report Date,x,Time Interval,x,Total Volume,site_id\n")
            for i, day in enumerate(days):
                if site == 22 and i < 404:
                    continue
                stream.write(f"x,{day},x,{i%96},x,{site + i%23},{site}\n")
    hpc.webtris(panel, path, tmp_path / "out", True, None)
    folder = tmp_path / "out" / panel
    assert _graphs(folder)[0] == ["webtris::11", "webtris::33"]
    assert _window(folder, "train", "2024-01-01", "2024-02-12", "15min")[0].tolist() == [11, 33]


@pytest.mark.parametrize("day", [b"2024-03-04", b"2023-12-31"])
def test_webtris_refuses_mispartitioned_row_before_payload(tmp_path, monkeypatch, day):
    path = tmp_path / "20240101_20240303/site_11_20240101_20240303.csv"
    path.parent.mkdir()
    prefix = b"x,Report Date,x,Time Interval,x,Total Volume,site_id\nx," + day
    path.write_bytes(prefix + b",x,0,x,123456789,11\nx,2024-01-01,x,0,x,99,11\n")
    trace = _trace_raw_reads(monkeypatch, path)
    with pytest.raises(ValueError, match="outside"):
        hpc._webtris_window({"11": path}, ["11"], hpc._calendar("webtris")[0])
    assert trace.bytes_read == trace.end == len(prefix) == 65


def test_webtris_rejects_uncertified_and_tampered_gzip_before_inflation(tmp_path, monkeypatch):
    path = tmp_path / "20240101_20240303/site_1_20240101_20240303.csv.gz"
    path.parent.mkdir()
    manifest = path.parent / "partition_manifest.json"
    payload = (b"x,Report Date,x,Time Interval,x,Total Volume,site_id\n"
               b"x,2024-03-04,x,0,x,123456789,1\r\nx,2024-01-01,x,0,x,99,1\r\n")
    path.write_bytes(gzip.compress(payload))
    dates = hpc._calendar("webtris")[0]
    entry = dict(sha256=sha256(path.read_bytes()).hexdigest(), date_start="2024-01-01",
                 date_end="2024-03-03", sealed_windows_excluded=True)
    inflated = _trace_inflation(monkeypatch)
    opened = []
    original = gzip.open

    def traced_open(name, *args, **kwargs):
        opened.append(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(gzip, "open", traced_open)
    with pytest.raises(ValueError, match="partition_manifest"):
        hpc._webtris_window({"1": path}, ["1"], dates)
    for files in ({"other.csv.gz": entry}, {path.name: dict(entry, date_start="2023-12-31")},
                  {path.name: dict(entry, date_end="2024-03-04")},
                  {path.name: dict(entry, sealed_windows_excluded=1)},
                  {path.name: dict(entry, sha256=sha256(gzip.compress(b"other")).hexdigest())}):
        manifest.write_text(json.dumps({"files": files}), encoding="utf-8")
        with pytest.raises(ValueError, match="Uncertified|SHA-256 mismatch"):
            hpc._webtris_window({"1": path}, ["1"], dates)
    assert opened == []
    assert len(inflated) == 0

    # A deliberately false producer declaration exercises the line check
    # and demonstrates that the counter detects the entire 110-byte block.
    manifest.write_text(json.dumps({"files": {path.name: entry}}), encoding="utf-8")
    with pytest.raises(ValueError, match="outside"):
        hpc._webtris_window({"1": path}, ["1"], dates)
    assert opened == [path] and inflated == payload and len(inflated) == 110


def test_webtris_fetch_opt_in_preserves_bounds_and_recovers_uncached_sites(tmp_path, monkeypatch):
    path = _cache(tmp_path, "F2_webtris_L0")
    dates = pd.date_range("2024-01-01", periods=8064, freq="15min")
    sites = pd.DataFrame(dict(site_id=[11, 22, 33, 44], route=["M25", "M25", "M6", "M25"],
                              status=["Active"] * 3 + ["Inactive"], direction="CW",
                              chain_pos=range(4), latitude=51., longitude=[.1, .11, .12, .13]))
    _mixed_cache(monkeypatch, path, dates, np.arange(1., len(dates) + 1.)[:, None], sites.iloc[:1],
                 dict(min_completeness=.7, log1p=True), "2024-01-01", 5)
    root = path.parents[1] / "webtris"
    root.mkdir()
    sites.to_csv(root / "webtris_sites.csv", index=False)
    monkeypatch.setattr(hpc, "CACHE_SPECS", [s for s in CACHE_SPECS if s[0] == "F2_webtris_L0"])
    calls = []
    days = dates[:4032].strftime("%Y-%m-%d")

    def get(url, *, params, timeout, allow_redirects):
        assert url == "https://webtris.nationalhighways.co.uk/api/v1.0/reports/daily"
        assert allow_redirects is False
        site, page = params["sites"], params["page"]
        assert params == dict(sites=site, page=page, page_size=10000, start_date="01012024",
                              end_date="03032024")
        calls.append((site, page))
        if page == 1:
            rows = [{"Report Date": "2024-03-03", "Time Interval": 95, "Total Volume": 99}]
            links = [{"rel": "nextPage", "href": "?page=2&end_date=03032024"}]
        else:
            rows = [{"Report Date": day, "Time Interval": i % 96, "Total Volume": i % 23}
                    for i, day in enumerate(days)]
            links = []
        return SimpleNamespace(is_redirect=False, raise_for_status=lambda: None,
                               json=lambda: {"Header": {"links": links}, "Rows": rows})

    monkeypatch.setattr(hpc.requests, "get", get)
    out = tmp_path / "out"
    args = ["--family", "webtris", "--work-root", str(tmp_path), "--out-root", str(out)]
    with pytest.raises(ValueError, match="--fetch-webtris-dev"):
        hpc.main(args)
    assert calls == []
    hpc.main(args + ["--fetch-webtris-dev"])
    assert calls == [("11", 1), ("11", 2), ("22", 1), ("22", 2)]
    reports = root / "raw/m25_L0/20240101_20240303"
    entries = json.loads((reports / "partition_manifest.json").read_text(encoding="utf-8"))["files"]
    assert set(entries) == {f"site_{s}_20240101_20240303.csv.gz" for s in ("11", "22")}
    for name, entry in entries.items():
        assert entry == dict(sha256=sha256((reports / name).read_bytes()).hexdigest(),
                             date_start="2024-01-01", date_end="2024-03-03", sealed_windows_excluded=True)
    hpc.main(args)  # Reuse the certified reports without fetching.
    assert len(calls) == 4
    folder = out / "webtris_m25_L0"
    assert _graphs(folder)[0] == ["webtris::11", "webtris::22"]
    assert _window(folder, "val", "2024-02-12", "2024-03-04", "15min")[-1].tolist() == [99, 99]


@pytest.mark.parametrize("fault", ["date", "pagination", "redirect"])
def test_webtris_fetch_rejects_unsafe_pages_before_writing(tmp_path, monkeypatch, fault):
    target = tmp_path / "site_11_20240101_20240303.csv.gz"
    row = {"Report Date": "2024-03-04" if fault == "date" else "2024-01-01",
           "Time Interval": 0, "Total Volume": 123456789}
    link = {"rel": "nextPage", "href": "?page=2&end_date=24032024"}
    reply = SimpleNamespace(is_redirect=fault == "redirect", raise_for_status=lambda: None,
                            json=lambda: {"Header": {"links": [link]}, "Rows": [row]})
    monkeypatch.setattr(hpc.requests, "get", lambda *args, **kwargs: reply)
    with pytest.raises(ValueError, match=fault):
        hpc._fetch_webtris_report("11", target)
    assert not target.exists()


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
    producer = dict(signal=signal, unit=unit)
    if simbench:
        registry = dict(pre_filter_n_buses=2) if panel == "simbench_L2" else dict(pre_filter_dropped_buses=0)
        producer.update(failed_powerflows=0, pre_filter_nonfinite_cells=0, **registry)
        if panel != "simbench_L2":
            coords["in_service"] = True
    _mixed_cache(monkeypatch, path, dates, values, coords, producer,
                 "2016-10-01", 5 if simbench else 4)
    monkeypatch.setitem(hpc.POWER_SIZES, panel, 2)
    meta = hpc.power(panel, path, tmp_path, verify=False)
    assert (meta["unit"], meta["ladder_id"]) == (unit, ladder)
    folder = tmp_path / panel
    ids, _ = _graphs(folder)
    assert ids == [f"{panel}::bus_17", f"{panel}::bus_24"]
    assert meta["source"] == panel
    if simbench:
        assert meta["parent_group"] == "simbench_synthetic_eu"
        assert meta["upstream_zero_interpolation_proof"] == dict(
            failed_powerflows=0, pre_filter_nonfinite_cells=0, **registry,
            all_retained_in_service=True if "in_service" in coords else None,
            q1_q3_all_finite=True)
    train = _window(folder, "train", "2016-01-01", "2016-07-01", freq)
    val = _window(folder, "val", "2016-07-01", "2016-10-01", freq)
    np.testing.assert_array_equal(np.vstack((train, val)), values[:len(train)+len(val)])


@pytest.mark.parametrize("failure,service,missing,reason", [
    (None, True, False, "failed_powerflows"),
    (1, True, False, "failed_powerflows"),
    (False, True, False, "failed_powerflows"),
    (0., True, False, "failed_powerflows"),
    (0, False, False, "in_service"),
    (0, True, True, "finite Q1-Q3"),
])
def test_simbench_rejects_unproven_pickle(tmp_path, monkeypatch, failure, service, missing, reason):
    path = _cache(tmp_path, "F6_simbench_L0")
    dates = pd.date_range("2016-01-01", periods=35136, freq="15min")
    raw = np.arange(len(dates)*2, dtype=float).reshape(-1, 2)
    if missing:
        raw[26303, 1] = np.nan
    coords = pd.DataFrame(dict(bus_id=[17, 24], in_service=[True, service]))
    meta = dict(signal="voltage_vm_pu", pre_filter_nonfinite_cells=0, pre_filter_dropped_buses=0)
    if failure is not None:
        meta["failed_powerflows"] = failure
    _mixed_cache(monkeypatch, path, dates, raw, coords, meta, "2016-10-01", 5)
    monkeypatch.setitem(hpc.POWER_SIZES, "simbench_L0", 2)
    with pytest.raises(ValueError, match=reason):
        hpc.power("simbench_L0", path, tmp_path, verify=False)
    assert not (tmp_path / "simbench_L0").exists()


@pytest.mark.parametrize("counts,reason", [
    (dict(pre_filter_dropped_buses=0), "pre_filter_nonfinite_cells"),
    (dict(pre_filter_nonfinite_cells=1, pre_filter_dropped_buses=0), "pre_filter_nonfinite_cells"),
    (dict(pre_filter_nonfinite_cells=False, pre_filter_dropped_buses=0), "pre_filter_nonfinite_cells"),
    (dict(pre_filter_nonfinite_cells=0., pre_filter_dropped_buses=0), "pre_filter_nonfinite_cells"),
    (dict(pre_filter_nonfinite_cells=0), "pre_filter_dropped_buses"),
    (dict(pre_filter_nonfinite_cells=0, pre_filter_dropped_buses=1), "pre_filter_dropped_buses"),
    (dict(pre_filter_nonfinite_cells=0, pre_filter_dropped_buses=False), "pre_filter_dropped_buses"),
    (dict(pre_filter_nonfinite_cells=0, pre_filter_n_buses=3), "pre_filter_n_buses"),
    (dict(pre_filter_nonfinite_cells=0, pre_filter_n_buses=2, pre_filter_dropped_buses=1),
     "pre_filter_dropped_buses"),
])
def test_simbench_requires_explicit_prefilter_proof_before_reading_pickle(
        tmp_path, monkeypatch, counts, reason):
    path = _cache(tmp_path, "F6_simbench_L0")
    dates = pd.date_range("2016-01-01", periods=35136, freq="15min")
    raw = np.arange(len(dates)*2, dtype=float).reshape(-1, 2)
    coords = pd.DataFrame(dict(bus_id=[17, 24], in_service=True))
    meta = dict(signal="voltage_vm_pu", failed_powerflows=0, **counts)
    _mixed_cache(monkeypatch, path, dates, raw, coords, meta, "2016-01-01", 5)
    with pytest.raises(ValueError, match=reason):
        hpc.power("simbench_L0", path, tmp_path)


def test_simbench_annual_interpolation_rejected_and_checkpoint_invariant(tmp_path, monkeypatch):
    from scripts.revision.simbench_power_cache import finite_filter

    dates = pd.date_range("2016-01-01", periods=35136, freq="15min")
    buses = list(range(8))
    coords = pd.DataFrame(dict(bus_id=buses, in_service=True))
    monkeypatch.setitem(hpc.POWER_SIZES, "simbench_L0", len(buses))
    meta = dict(signal="voltage_vm_pu", failed_powerflows=0, min_completeness=.95)
    july, october = 17472, 26304
    raw = 1. + (np.arange(len(dates)*8).reshape(-1, 8) % 5000) * 1e-6
    raw[july-2:july+1, 0] = [1.000929, np.nan, 1.000931]
    raw[october-2:october+1, 0] = [1.004611, np.nan, 1.004613]
    for change in (0., .02):
        root = tmp_path / str(change)
        path = _cache(root, "F6_simbench_L0")
        raw[[july, october], 0] += change
        filtered, kept, _ = finite_filter(raw, buses, .95)
        assert kept == buses and np.isfinite(filtered).all()
        np.testing.assert_allclose(filtered[[july-1, october-1], 0],
                                   np.array([1.000930, 1.004612]) + change/2, rtol=0, atol=1e-15)
        # Every cached observation is off limits, including the interpolated prefix.
        _mixed_cache(monkeypatch, path, dates, filtered, coords, meta, "2016-01-01", 5)
        with pytest.raises(ValueError, match="pre_filter_nonfinite_cells"):
            hpc.power("simbench_L0", path, root)

        checkpoint = path.with_name(path.stem + "_powerflow_X.npy")
        np.save(checkpoint, raw)
        size = checkpoint.stat().st_size
        header = size - raw.nbytes
        trace = _trace_raw_reads(monkeypatch, checkpoint)
        result = hpc.power("simbench_L0", path, root)
        assert trace.bytes_read == trace.end == header + 1_683_456
        assert size - trace.end == 565_248
        folder = root / "simbench_L0"
        train = _window(folder, "train", "2016-01-01", "2016-07-01", "15min")
        val = _window(folder, "val", "2016-07-01", "2016-10-01", "15min")
        np.testing.assert_array_equal(np.vstack((train, val)), raw[:october])
        assert np.isnan(train[-1, 0]) and np.isnan(val[-1, 0])
        if change == 0:
            baseline = result["future_row_invariance"]
            original_val = val
        else:
            assert result["future_row_invariance"] == baseline
            np.testing.assert_array_equal(val[1:], original_val[1:])


@pytest.mark.parametrize("order,producer_layout", [("C", True), ("F", False)])
def test_simbench_unfilled_checkpoint_training_cohort_and_byte_boundary(
        tmp_path, monkeypatch, order, producer_layout):
    path = _cache(tmp_path, "F6_simbench_L0")
    dates = pd.date_range("2016-01-01", periods=35136, freq="15min")
    coords = pd.DataFrame(dict(bus_id=[17, 21, 24], in_service=True))
    scale, tag = "simbench_power_L0", "1-HVMV-mixed-all-0-sw_Tfull"
    meta = dict(signal="voltage_vm_pu", failed_powerflows=2, min_completeness=.95,
                scale_id=scale, checkpoint_tag=tag)
    raw = np.array(1. + np.arange(len(dates)*3).reshape(-1, 3) * 1e-6, order=order)
    # Forbid every cached observation. Only the registry and topology are usable.
    _mixed_cache(monkeypatch, path, dates, raw + 100, coords, meta, "2016-01-01", 5)
    raw[17471, 0] = raw[26303, 0] = np.nan
    raw[:1000, 1] = np.nan  # Fails Q1-Q2 coverage, passes full-year coverage.
    raw[17472:, 2] = np.nan  # Missing validation cannot exclude a training bus.
    if producer_layout:
        directory = path.parents[1] / "simbench/checkpoints" / scale / tag
        directory.mkdir(parents=True)
        checkpoint = directory / f"{scale}_{tag}_powerflow_X.npy"
    else:
        checkpoint = path.with_name(path.stem + "_powerflow_X.npy")
    np.save(checkpoint, raw)
    _guard_array_reads(monkeypatch, checkpoint, checkpoint.read_bytes(), raw, 26304, [])
    monkeypatch.setitem(hpc.POWER_SIZES, "simbench_L0", 3)
    result = hpc.power("simbench_L0", path, tmp_path)
    assert result["input_source"] == checkpoint.name
    assert result["future_row_invariance"] and "upstream_zero_interpolation_proof" not in result
    folder = tmp_path / "simbench_L0"
    ids, graph = _graphs(folder)
    assert ids == ["simbench_L0::bus_17", "simbench_L0::bus_24"]
    np.testing.assert_array_equal(graph, [[0., 1.], [0., 0.]])
    train = _window(folder, "train", "2016-01-01", "2016-07-01", "15min")
    val = _window(folder, "val", "2016-07-01", "2016-10-01", "15min")
    np.testing.assert_array_equal(np.vstack((train, val)), raw[:26304, [0, 2]])


def test_simbench_checkpoint_requires_complete_bus_registry(tmp_path, monkeypatch):
    path = _cache(tmp_path, "F6_simbench_L0")
    dates = pd.date_range("2016-01-01", periods=35136, freq="15min")
    raw = np.arange(len(dates)*3, dtype=float).reshape(-1, 3)
    meta = dict(signal="voltage_vm_pu", failed_powerflows=0, scale_id="simbench_power_L0")
    _mixed_cache(monkeypatch, path, dates, raw[:, :2].copy(), pd.DataFrame(dict(bus_id=[17, 24])),
                 meta, "2016-01-01", 5)
    np.save(path.with_name("simbench_power_L0_run_Tfull_powerflow_X.npy"), raw)
    with pytest.raises(ValueError, match="bus registry"):
        hpc.power("simbench_L0", path, tmp_path)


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


def _epa_certificate(path, year):
    return dict(date_gmt_start=f"{year}-01-01", date_gmt_end=f"{year}-12-31",
                sealed_windows_excluded=True, sha256=hpc.receipts.digest(path))


def test_epa_88101_site_mean_coverage_gap_and_exposure(tmp_path, monkeypatch):
    raw = tmp_path / "sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw"
    raw.mkdir(parents=True)
    forbidden = [raw / f"hourly_88101_{year}.zip" for year in (2023, 2024)]
    forbidden.append(raw / "hourly_88502_2018.zip")
    for path in forbidden:
        path.touch()
    files = {}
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
        path = raw / f"hourly_88101_{year}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            if year == 2020:
                snake_rows = [
                    "state_code,county_code,site_num,date_gmt,time_gmt,parameter_code,"
                    "sample_measurement,latitude,longitude,poc\n",
                    *rows[1:],
                ]
                archive.writestr(f"hourly_88101_{year}/", "")
                archive.writestr(f"hourly_88101_{year}/hourly_88101_{year}.csv", "".join(snake_rows))
            else:
                archive.writestr(f"hourly_88101_{year}.csv", "".join(rows))
        files[path.name] = _epa_certificate(path, year)
    hpc.receipts.write(raw / "epa_dev_manifest.json", {"files": files})
    _never_open(monkeypatch, forbidden)
    panels = _run_hpc(tmp_path, "epa")
    for panel in ("epa_ca_L0", "epa_west_us_L1", "epa_us_L2"):
        assert panels[panel]["exposure_status"] == "DEV_EXPOSED"
        assert panels[panel]["n_sites"] == 2
    folder = tmp_path / "splits/epa_us_L2"
    assert _graphs(folder)[0] == ["epa::06-001-0001", "epa::06-001-0003"]
    train = _window(folder, "train", "2018-01-01", "2022-01-01", "h")
    val = _window(folder, "val", "2022-01-01", "2023-01-01", "h")
    assert train[0, 0] == 5 and np.isnan(val[:, 0]).all()
    assert np.isfinite(train[:, 0]).mean() == .5
    assert np.isnan(train[:720, 1]).all() and np.isfinite(train[720, 1])


@pytest.fixture
def epa_csv(tmp_path):
    raw = tmp_path / "hourly_pm25_2018_2024/raw"
    raw.mkdir(parents=True)
    header = (b"State Code,County Code,Site Num,Label,date_gmt,time_gmt,Parameter Code,"
              b"sample_measurement,Latitude,Longitude\n")
    for year in range(2018, 2023):
        path = raw / f"hourly_88101_{year}.csv"
        path.write_bytes(header + f'06,001,1,"A,B","{year}-12-31","23:00",88101,7,37,-121\n'.encode())
    return path


@pytest.mark.parametrize("defect", ["no_manifest", "sha256", "missing_exclusion", "early", "late", "hidden_tail"])
def test_epa_zip_certification_before_inflation(tmp_path, monkeypatch, epa_csv, defect):
    path = epa_csv.with_suffix(".zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(epa_csv.name, epa_csv.read_bytes() +
                         b"06,001,1,A,2023-01-01,00:00,88101,9999,37,-121\n")
    epa_csv.unlink()
    entry = _epa_certificate(path, 2022)
    if defect == "sha256":
        entry["sha256"] = "0" * 64
    elif defect == "missing_exclusion":
        del entry["sealed_windows_excluded"]
    elif defect == "early":
        entry["date_gmt_start"] = "2017-12-31"
    elif defect == "late":
        entry["date_gmt_end"] = "2023-01-01"
    if defect != "no_manifest":
        hpc.receipts.write(path.parent / "epa_dev_manifest.json", {"files": {path.name: entry}})

    if defect == "hidden_tail":
        with pytest.raises(ValueError, match="outside development GMT calendar"):
            hpc._epa(tmp_path)
        return

    def forbidden(*args, **kwargs):
        pytest.fail("Opened or inflated an uncertified EPA archive")

    monkeypatch.setattr(zipfile.ZipFile, "__init__", forbidden)
    monkeypatch.setattr(zipfile.ZipFile, "open", forbidden)
    monkeypatch.setattr(zlib, "decompressobj", forbidden)
    with pytest.raises(ValueError, match="SHA-256 mismatch" if defect == "sha256" else "Uncertified EPA"):
        hpc._epa(tmp_path)


def test_epa_plain_csv_includes_last_permitted_hour(tmp_path, epa_csv):
    sites, series = hpc._epa(tmp_path)
    assert sites["06-001-0001"] == ("06", 37., -121.)
    sums, counts = series["06-001-0001"]
    assert counts.sum() == 5 and counts[-1] == 1 and sums[-1] == 7


@pytest.mark.parametrize("day", [b"2017-12-31", b"2023-01-01"])
def test_epa_plain_csv_stops_at_excluded_gmt_date(tmp_path, monkeypatch, epa_csv, day):
    boundary = epa_csv.read_bytes() + b"06,001,1,A," + day
    epa_csv.write_bytes(boundary + b",00:00,88101,9999,37,-121\n06,001,1,A,2022-12-31,22:00,88101,8,37,-121\n")
    trace = _trace_raw_reads(monkeypatch, epa_csv)
    with pytest.raises(ValueError, match="outside development GMT calendar"):
        hpc._epa(tmp_path)
    assert trace.bytes_read == trace.end == len(boundary)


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
                            UnitOfAirpollutionLevel=["ug/m3", "µg/m3", " UG.M-3 ", "ug/m3", "ug/m3"][i],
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
    assert _graphs(folder)[0] == ["eea::a", "eea::b"]
    train = _window(folder, "train", "2018-01-01", "2022-01-01", "h")
    val = _window(folder, "val", "2022-01-01", "2023-01-01", "h")
    np.testing.assert_array_equal(np.vstack((train, val))[:, 0], np.arange(43824) % 7 + 1.)


@pytest.mark.parametrize("unit", ["mg/m3", ""])
def test_eea_requires_micrograms_before_opening_series(tmp_path, unit):
    metadata = tmp_path / "data/eea/metadata"
    metadata.mkdir(parents=True)
    record = dict(CountryCode="DE", AirPollutantCode="6001", AirQualityStationEoICode="a",
                  Latitude=51., Longitude=6., series_status="built", series_path="unread.npz",
                  UnitOfAirpollutionLevel=unit)
    pd.DataFrame([record]).to_csv(
        metadata / "eea_hourly_pm25_europe_L2_2018_2022_series_manifest.csv", index=False)
    with pytest.raises(ValueError, match="UnitOfAirpollutionLevel"):
        hpc._eea(metadata.parent)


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
        if url.endswith("/navigation/DM/nwissite"):
            assert params == {"f": "json", "distance": 1000}
            return {"features": [{"properties": {"identifier": "USGS-002"}}]}
        common = dict(startDT="2018-01-01", endDT="2022-12-31", parameterCd="00060")
        if url.endswith("/site/"):
            assert params == dict(common, format="rdb", huc=params["huc"], siteType="ST",
                                  siteOutput="expanded", hasDataTypeCd="dv", agencyCd="USGS")
            hucs.append(params["huc"])
            header = "site_no\tdec_lat_va\tdec_long_va\thuc_cd\n15s\t16n\t16n\t16s\n"
            if params["huc"] != "05":
                return header
            return header + "001\t36\t-80\t05010000\n002\t37\t-81\t05010000\n"
        assert url.endswith("/dv/")
        expected = dict(common, format="json", sites="001,002", statCd="00003")
        assert params == (dict(expected, cursor="2") if cursors else expected)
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
    assert meta["source"] == "usgs"
    with np.load(folder / "meta.npz") as data:
        assert json.loads(data["metadata_json"].item())["source"] == "usgs"
    assert meta["has_routing"] and meta["directed_controls_eligible"]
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
        if url.endswith("/referentiel/stations"):
            assert hub and params == {"size": 2000}
            return {"data": [{"code_station": "a"}]}
        if url.endswith("/id/measures"):
            assert not hub and params == dict(parameter="flow", period=86400, valueType="mean", _limit=1000)
            return {"items": [{"@id": hydro.EA + "/id/measures/123", "stationReference": "a",
                               "unitName": "m3/s", "parameter": "flow", "period": 86400, "valueType": "mean"}]}
        expected = {first: "2012-01-01", last: "2015-12-31"}
        if hub:
            expected.update(grandeur_hydro_elab="QmnJ", code_entite="a", size=2000)
        else:
            expected.update(_limit=2000)
        assert params == (dict(expected, cursor="2") if calls else expected)
        calls.append(params.get("cursor"))
        if "cursor" in params:
            days = ["2015-01-01", "2015-12-31"]
            page = {}
        else:
            days = pd.date_range("2012-01-01", "2014-12-31").strftime("%Y-%m-%d")
            page = {"next": "?cursor=2"}
        if hub:
            assert url.endswith("/obs_elab")
            page["data"] = [dict(code_station="a", grandeur_hydro_elab="QmnJ", date_obs_elab=d,
                                 resultat_obs_elab=2500+i, unite_obs_elab="L/s") for i, d in enumerate(days)]
        else:
            assert url.endswith("/id/measures/123/readings")
            page["items"] = [dict(date=d, value=2.5+i) for i, d in enumerate(days)]
        return page

    monkeypatch.setattr(hydro, "_read", read)
    folder, meta = _acquire(tmp_path, source, "--max-sites", "1")
    assert calls == [None, "2"] and meta["date_ceiling"] == "2015-12-31"
    assert meta["source_unit"] == ("L/s" if hub else "m^3/s")
    assert meta["conversion_factor"] == (.001 if hub else 1.)
    with np.load(folder / "meta.npz") as data:
        assert data["site_ids"].tolist() == [f"{source}::a"]
        fields = json.loads(data["metadata_json"].item())
    for record in (meta, fields):
        assert record["routing"] == "absent" and record["has_routing"] is False
        assert record["is_dag"] is None and record["directed_controls_eligible"] is False
        assert record["has_drainage_area"] is False and "drainage_area_km2" not in record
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
        "C,X,51,6,50,up\nD,X,51.0001,6,51,other\n", encoding="utf-8")
    with (root / "discharge.csv").open("w", encoding="utf-8") as stream:
        stream.write("date,basin_id,discharge,unit\n")
        for site in "ABCD":
            for i, day in enumerate(pd.date_range("2012-01-01", "2015-12-31")):
                stream.write(f"{day:%Y-%m-%d},{site},{1+i%11},m^3/s\n")
    forbidden = root / "discharge_2017.csv"
    forbidden.touch()
    lama = tmp_path / "splits/lamah_ce_L0_q"
    lama.mkdir(parents=True)
    np.savez(lama / "meta.npz", site_ids=["1"], coords=[[52., 6.]],
             metadata_json=json.dumps(dict(drainage_area_km2=[100.])))
    _never_open(monkeypatch, [forbidden])
    folder, meta = _acquire(tmp_path, "estreams")
    assert meta["is_dag"] and meta["date_ceiling"] == "2015-12-31"
    assert meta["has_routing"] and meta["directed_controls_eligible"]
    assert meta["lamah_registry_available"] and meta["lamah_overlap_count"] == 1
    with np.load(folder / "meta.npz") as data:
        fields = json.loads(data["metadata_json"].item())
        assert fields["has_drainage_area"] and fields["drainage_area_km2"] == [50, 100, 51]
        crosswalk = fields["crosswalk"]
        assert crosswalk["lamah_overlap_ids"] == ["estreams::B"]
        assert crosswalk["aliases"] == {"estreams::C": "estreams::A"}
        assert {"estreams::A", "estreams::D"} <= set(crosswalk["proximity_candidates"])
    ids, graph = _graphs(folder)
    assert ids == ["estreams::A", "estreams::B", "estreams::D"]
    np.testing.assert_array_equal(graph, [[0, 1, 0], [0, 0, 0], [0, 1, 0]])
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


@pytest.mark.parametrize("long_format,permitted", [(True, 84), (False, 62)])
def test_estreams_stops_at_first_post_2015_separator(tmp_path, monkeypatch, long_format, permitted):
    if long_format:
        header = b"date,basin_id,discharge,unit\n"
        row = b"2015-12-30,A,7,m^3/s\n"
    else:
        header = b"date,A,B,C\n"
        row = b"2015-12-30,7,8,9\n"
    allowed = header + b"2011-12-31,old,old,old\n" + row + b"2016-01-01,"
    path = tmp_path / "discharge.csv"
    path.write_bytes(allowed + b"A,invalid,invalid\n")
    trace = _trace_raw_reads(monkeypatch, path)
    rows = hydro._estreams_rows(tmp_path, {"A"})
    assert next(rows) == ("A", "2015-12-30", "7", [])
    if long_format:
        message = "Refusing mixed-year long-format EStreams file containing post-2015 observations"
        with pytest.raises(ValueError, match=message):
            next(rows)
    else:
        assert list(rows) == []
    assert trace.bytes_read == trace.end == len(allowed) == permitted


@pytest.mark.parametrize("zenodo", [False, True])
def test_estreams_deflated_members_qualified_before_open(tmp_path, monkeypatch, zenodo):
    blob = io.BytesIO()
    qualified = "discharge_2012_2015.csv"
    development = b"date,A,B\n2012-01-01,1,2\n2015-12-31,3,4\n"
    mixed = development + b"2016-01-01,invalid,invalid\n"
    with zipfile.ZipFile(blob, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("discharge.csv", "2016/discharge.csv", "discharge_2012_2016.csv"):
            archive.writestr(name, mixed)
        archive.writestr(qualified, development)
    opened = []
    original = zipfile.ZipFile.open

    def traced_open(archive, name, *args, **kwargs):
        opened.append(name)
        return original(archive, name, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, "open", traced_open)
    inflated = _trace_inflation(monkeypatch)
    if zenodo:
        file = {"key": "EStreams.zip", "size": blob.tell(), "links": {"self": "https://zenodo.org/archive"}}
        monkeypatch.setattr(hydro, "_ZenodoZip", lambda *_: blob)
        hydro._stage_zenodo(SimpleNamespace(root=tmp_path, resume=False, fetch=lambda *_: [file]))
    else:
        (tmp_path / "EStreams.zip").write_bytes(blob.getvalue())
    assert list(hydro._estreams_rows(tmp_path, {"A"})) == [
        ("A", "2012-01-01", "1", []), ("A", "2015-12-31", "3", [])]
    assert opened == [qualified]
    assert inflated == development  # Zero bytes from any of the three excluded members.


def test_estreams_checks_dates_through_end_of_qualified_zip_member(tmp_path):
    with zipfile.ZipFile(tmp_path / "EStreams.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("2015/discharge.csv", b"date,A\n2015-12-31,7\n2016-01-01,invalid\n")
    with pytest.raises(ValueError, match="post-2015"):
        list(hydro._estreams_rows(tmp_path, {"A"}))


def _response(status, body=b"", **headers):
    response = hydro.requests.Response()
    response.status_code = status
    response.headers.update(headers)
    response.raw = io.BytesIO(body)
    return response


@pytest.mark.parametrize("url,params", [
    (hydro.NWIS + "/dv/", hydro.US_DATES),
    (hydro.HUB + "/obs_elab", hydro.FR_DATES),
    (hydro.EA + "/id/measures/123/readings", hydro.UK_DATES),
    (hydro.ZENODO, {}),
])
def test_observation_redirects_and_zenodo_http_downgrade_refused(monkeypatch, url, params):
    def redirect(endpoint, **kwargs):
        assert endpoint == url and kwargs["allow_redirects"] is False
        target = "http://zenodo.org/record" if url == hydro.ZENODO else "https://example.invalid/no-filters"
        return _response(302, Location=target)

    monkeypatch.setattr(hydro.requests, "get", redirect)
    with pytest.raises(ValueError, match="redirect|HTTPS"):
        hydro._read(url, params)


@pytest.mark.parametrize("fmt", ["json", "csv"])
@pytest.mark.parametrize("changed_time", [None, "2018-01-01/2023-12-31"])
@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
def test_ogc_observation_redirect_never_sent(monkeypatch, fmt, changed_time, code):
    requests, received = [], bytearray()
    interval = "2018-01-01/2022-12-31"

    def transport(handler, request):
        requests.append(request.full_url)
        url = urlsplit(request.full_url)
        if len(requests) == 1:
            query = parse_qs(url.query)
            assert query.pop("time") == [interval] and query["f"] == [fmt]
            if changed_time:
                query["time"] = [changed_time]
            target = url._replace(query=urlencode(query, doseq=True, safe="/")).geturl()
            response = addinfourl(io.BytesIO(), {"location": target}, request.full_url, code)
            response.msg = "Redirect"
        else:
            received.extend(b"2023-01-01,9999\n")
            response = addinfourl(io.BytesIO(received), {}, request.full_url, 200)
            response.msg = "OK"
        return response

    # Replace only the transport. urllib still dispatches the HTTP status to the real handler.
    monkeypatch.setattr(HTTPSHandler, "https_open", transport)
    with pytest.raises(ValueError, match="Refusing OGC redirect that alters host or requested observation filters"):
        if fmt == "json":
            query = dict(f=fmt, monitoring_location_id="USGS-A", time=interval, **hydro.nwis.DISCHARGE)
            hydro.nwis._daily(query, None)
        else:
            hydro.nwis._daily_batch_csv(["USGS-A"], hydro.US[0], hydro.US[2], None)
    assert len(requests) == 1 and len(received) == 0


@pytest.fixture
def ogc_args(tmp_path, monkeypatch):
    location = dict(id="USGS-A", site_type_code="ST", drainage_area=20.)
    series = dict(monitoring_location_id="USGS-A", begin="2018-01-01", end="2022-12-31",
                  **hydro.nwis.DISCHARGE)
    monkeypatch.setattr(hydro.nwis, "_ssl_context", object)
    monkeypatch.setattr(hydro.nwis, "_metadata", lambda *_: ([location], [series]))
    return SimpleNamespace(source="usgs-l1", data_root=tmp_path, max_sites=1, workers=1, resume=True)


@pytest.mark.parametrize("day,unit,reason", [
    ("2019-12-31", "ft^3/s", "time window"), ("2020-01-04", "ft^3/s", "time window"),
    ("2020-01-01", None, "unit"), ("2020-01-02", "", "unit"), ("2020-01-03", "m^3/s", "unit"),
    ("2020-01-02", "ft^3/s", None),
])
def test_phase2b_l0_audit_validates_cached_observations(ogc_args, day, unit, reason):
    root = ogc_args.data_root
    request = dict(f="json", limit=2500, monitoring_location_id="USGS-A",
                   time="2020-01-01/2020-01-03", **hydro.nwis.DISCHARGE)
    records = [["2020-01-01", "1", "ft^3/s", None, []], [day, "2", unit, None, []],
               ["2020-01-03", "3", "ft^3/s", None, []]]
    hydro.nwis._write_json(root / "daily_by_site/USGS-A.json.gz", dict(request=request, data=records))
    args = ["--out-dir", str(root), "--audit-only", "--train-start", "2020-01-01",
            "--train-end", "2020-01-02", "--val-end", "2020-01-03"]
    if reason:
        with pytest.raises(RuntimeError, match="Incomplete acquisition"):
            hydro.nwis.main(args)
        audit = json.loads((root / "raw_provenance_audit.json").read_text())
        assert reason in audit["daily_errors"]["USGS-A"]
        assert audit["train"]["n_valid_site_days"] == audit["dev_val"]["n_valid_site_days"] == 0
    else:
        audit = hydro.nwis.main(args)
        assert audit["train"]["n_valid_site_days"] == 2
        assert audit["dev_val"]["n_valid_site_days"] == 1


def test_ogc_csv_redirect_stops_acquisition_without_json_retry(ogc_args, monkeypatch):
    calls = []

    def redirect(request, timeout, context):
        calls.append(request.full_url)
        response = io.BytesIO()
        response.status = 302
        response.headers = {"location": "https://example.invalid/no-filters"}
        return response

    monkeypatch.setattr(hydro.nwis, "urlopen", redirect)
    downloads = hydro.Downloads(ogc_args)
    with pytest.raises(hydro.nwis._ObservationContractError, match="Refusing OGC redirect"):
        hydro._usgs_ogc_acquire(ogc_args, downloads)
    assert len(calls) == 1 and "f=csv" in calls[0]
    assert downloads.audit["pages"] == 1


def _single_row_csv(monkeypatch):
    batch = hydro.nwis._daily_batch_csv
    monkeypatch.setattr(hydro.nwis, "_daily_batch_csv", partial(batch, limit=1))


@pytest.mark.parametrize("source", ["csv", "json", "cache"])
@pytest.mark.parametrize("field,invalid", [
    ("time", "2023-01-01"), ("time", "2017-12-31"), ("time", "2018-02-30"),
    ("monitoring_location_id", "USGS-B"), ("parameter_code", "00065"), ("statistic_id", "00001"),
    ("unit_of_measure", None), ("unit_of_measure", ""), ("unit_of_measure", "m^3/s"),
])
def test_ogc_rejects_invalid_observations(ogc_args, monkeypatch, source, field, invalid):
    downloads = hydro.Downloads(ogc_args)
    valid = dict(monitoring_location_id="USGS-A", time="2018-02-03", value="7",
                 unit_of_measure="ft^3/s", **hydro.nwis.DISCHARGE)
    bad = dict(valid, value="987654321")
    if invalid is None:
        del bad[field]
    else:
        bad[field] = invalid
    cache = downloads.root / "daily_by_site/USGS-A.json.gz"
    if source == "cache":
        request = dict(f="json", limit=2000, time="2018-01-01/2022-12-31",
                       monitoring_location_id=bad["monitoring_location_id"],
                       parameter_code=bad["parameter_code"], statistic_id=bad["statistic_id"])
        records = [["2018-01-01", "1", "cfs", None, []],
                   [bad["time"], bad["value"], bad.get("unit_of_measure"), None, []]]
        hydro.nwis._write_json(cache, dict(request=request, data=records))
    elif source == "json":
        _single_row_csv(monkeypatch)
    calls = []

    def fetch(url, context, **kwargs):
        fmt = parse_qs(urlsplit(url).query)["f"][0]
        calls.append(fmt)
        row = bad if fmt == source else valid
        if fmt == "csv":
            return (",".join(row) + "\n" + ",".join(row.values()) + "\n").encode()
        return json.dumps({"features": [{"properties": row}]}).encode()

    monkeypatch.setattr(hydro.nwis, "_get_bytes", fetch)
    with pytest.raises(hydro.nwis._ObservationContractError) as exc:
        hydro._usgs_ogc_acquire(ogc_args, downloads)
    assert calls == {"csv": ["csv"], "json": ["csv", "json"], "cache": []}[source]
    assert downloads.audit["pages"] == len(calls)
    assert bad["value"] not in str(exc.value) and bad["value"] not in str(downloads.audit)
    assert cache.exists() == (source == "cache")


@pytest.mark.parametrize("body", [
    b"monitoring_location_id,time,value,unit_of_measure\nUSGS-A,2023-01-01,987654321,cfs\n",
    b"monitoring_location_id,time,value,unit_of_measure\nUSGS-A,2018-02-03,7,cfs\nUSGS-B,2018-02-03,987654321,cfs\n",
    b"monitoring_location_id,time,unit_of_measure\n",
])
def test_ogc_validates_csv_before_page_limit(monkeypatch, body):
    monkeypatch.setattr(hydro.nwis, "_get_bytes", lambda *a, **kw: body)
    audit = {}
    with pytest.raises(hydro.nwis._ObservationContractError) as exc:
        hydro.nwis._daily_batch_csv(["USGS-A"], hydro.US[0], hydro.US[2], None, limit=1, audit=audit)
    assert audit["pages"] == audit["responses"] == 1
    assert "987654321" not in str(exc.value) and "987654321" not in str(audit)


@pytest.mark.parametrize("body", [
    b'{"features":[{}]}', b'{"features":', b'{}',
    b'{"features":[],"links":[{"rel":"next"}]}',
    b'{"features":[],"links":[{"rel":"next","href":"?statistic_id=00001"}]}',
])
def test_ogc_counts_json_before_schema_validation(monkeypatch, body):
    query = dict(f="json", monitoring_location_id="USGS-A", time="2018-01-01/2022-12-31",
                 **hydro.nwis.DISCHARGE)
    monkeypatch.setattr(hydro.nwis, "_get_bytes", lambda *a, **kw: body)
    audit = {}
    with pytest.raises(hydro.nwis._ObservationContractError):
        hydro.nwis._daily(query, None, audit=audit)
    assert audit["pages"] == audit["responses"] == 1


def test_ogc_counts_retried_responses_separately_from_connection_attempts(monkeypatch):
    class InterruptedBody(io.BytesIO):
        def read(self):
            raise TimeoutError("body read timed out")

    replies = iter([URLError("no connection"), InterruptedBody(),
                    HTTPError("", 429, "busy", {}, None),
                    io.BytesIO(b"monitoring_location_id,time,value,unit_of_measure\n")])

    def transport(*args, **kwargs):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(hydro.nwis, "urlopen", transport)
    monkeypatch.setattr(hydro.nwis, "time", SimpleNamespace(sleep=lambda _: None))
    audit = {}
    result = hydro.nwis._daily_batch_csv(["USGS-A"], hydro.US[0], hydro.US[2], None, audit=audit)
    assert result == {"USGS-A": []}
    assert audit == {"attempts": 4, "pages": 3, "responses": 3}


@pytest.mark.parametrize("failure", [HTTPError("", 404, "missing", {}, None), ValueError("parse failed")])
def test_ogc_unapproved_csv_failure_propagates(ogc_args, monkeypatch, failure):
    def fetch(url, context, **kwargs):
        assert "f=csv" in url
        raise failure

    monkeypatch.setattr(hydro.nwis, "_get_bytes", fetch)
    with pytest.raises(type(failure)):
        hydro._usgs_ogc_acquire(ogc_args, hydro.Downloads(ogc_args))


@pytest.mark.parametrize("fallback,pages", [
    (None, 1), ("full", 2), ("paginated", 3), ("http500", 2), ("offline", 1),
])
def test_ogc_fresh_and_resumed_pages(ogc_args, monkeypatch, fallback, pages):
    calls = []
    day = "2018-02-03" if fallback == "full" else "2022-12-31"

    def fetch(url, context, **kwargs):
        query = parse_qs(urlsplit(url).query)
        fmt = query["f"][0]
        calls.append(fmt)
        if fmt == "csv":
            if fallback == "http500":
                raise HTTPError(url, 500, "unavailable", {}, None)
            if fallback == "offline":
                raise URLError("connection failed")
            return f"monitoring_location_id,time,value,unit_of_measure\nUSGS-A,{day},7, CFS \n".encode()
        if fallback == "paginated" and "offset" not in query:
            return b'{"features":[],"links":[{"rel":"next","href":"?offset=1"}]}'
        row = dict(monitoring_location_id="USGS-A", time=day, value=7,
                   unit_of_measure="ft^3/s", **hydro.nwis.DISCHARGE)
        return json.dumps({"features": [{"properties": row}]}).encode()

    monkeypatch.setattr(hydro.nwis, "_get_bytes", fetch)
    monkeypatch.setattr(hydro.nwis, "time", SimpleNamespace(sleep=lambda _: None))
    if fallback in ("full", "paginated"):
        _single_row_csv(monkeypatch)
    fresh = hydro.Downloads(ogc_args)
    _, rows = hydro._usgs_ogc_acquire(ogc_args, fresh)
    assert rows == [["A", day, "7", []]]
    if fallback == "offline":
        assert calls[0] == "csv" and calls[-1] == "json"
    else:
        assert calls == ["csv"] + ["json"] * (pages - 1)
    assert fresh.audit == dict(batches=1, resumed_batches=0, pages=pages, attempts=len(calls))
    calls.clear()
    resumed = hydro.Downloads(ogc_args)
    assert hydro._usgs_ogc_acquire(ogc_args, resumed)[1] == rows
    assert resumed.audit == dict(batches=1, resumed_batches=1, pages=0, attempts=0)
    assert not calls


def test_ogc_receipt_retains_attempts_after_transport_retry(ogc_args, monkeypatch):
    days = pd.date_range(hydro.US[0], "2021-12-31").strftime("%Y-%m-%d")
    body = "monitoring_location_id,time,value,unit_of_measure\n" + "".join(
        f"USGS-A,{day},{i % 11 + 3},ft^3/s\n" for i, day in enumerate(days))
    replies = iter([URLError("no connection"), body.encode()])

    def fetch(url, context):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(hydro.nwis, "_get_bytes", fetch)
    monkeypatch.setattr(hydro.nwis, "time", SimpleNamespace(sleep=lambda _: None))
    monkeypatch.setattr(hydro.nwis, "_navigation", lambda *a, **kw: dict(status="ok", downstream=[]))
    _, meta = _acquire(ogc_args.data_root, ogc_args.source, "--usgs-backend", "ogc", "--max-sites", "1")
    assert meta["pagination_audit"]["attempts"] == 2
    assert meta["pagination_audit"]["pages"] == 1


def test_zenodo_preserves_year_partitions_and_only_requests_development_ranges(tmp_path, monkeypatch):
    data = io.BytesIO()
    years = range(2012, 2016)
    hierarchy = "estreams_catchments_hierarchy.csv"
    locked = b"date,A,B\n2016-01-01,forbidden,forbidden\n"
    with zipfile.ZipFile(data, "w", zipfile.ZIP_STORED) as archive:
        for year in years:
            days = pd.date_range(f"{year}-01-01", f"{year}-12-31")
            archive.writestr(f"{year}/discharge.csv", "date,A,B\n" + "".join(
                f"{day:%Y-%m-%d},{i%17},{i%13}\n" for i, day in enumerate(days)))
        archive.writestr("discharge_2016.csv", locked)
    blob = data.getvalue()
    start = blob.index(locked)
    link = "https://zenodo.org/EStreams.zip"
    csv_link = "https://zenodo.org/" + hierarchy
    catalogue = {"files": [
        {"key": "EStreams.zip", "size": len(blob), "links": {"self": link}},
        {"key": hierarchy, "links": {"content": csv_link}}]}
    redirects = {hydro.ZENODO: "https://zenodo.org/api/records/current",
                 link: "https://storage.invalid/archive", csv_link: "https://storage.invalid/static"}

    def get(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        if url in redirects:
            return _response(302, Location=redirects[url])
        if url == redirects[hydro.ZENODO]:
            return _response(200, json.dumps(catalogue).encode())
        if url == redirects[csv_link]:
            return _response(200, b"basin_id,downstream_id\nA,B\nB,\n")
        assert url == redirects[link]
        headers = kwargs["headers"]
        lo, hi = map(int, headers["Range"].removeprefix("bytes=").split("-"))
        assert hi < start or lo >= start + len(locked)
        return _response(206, blob[lo:hi+1])

    monkeypatch.setattr(hydro.requests, "get", get)
    folder, meta = _acquire(tmp_path, "estreams")
    root = tmp_path / "data/estreams"
    assert meta["n_sites"] == 2 and not (root / "discharge_2016.csv").exists()
    members = json.loads((root / "zenodo_members.json").read_text(encoding="utf-8"))
    assert sorted(members) == [f"{year}/discharge.csv" for year in years] + [hierarchy]
    for year in years:
        assert (root / str(year) / "discharge.csv").read_bytes().startswith(f"date,A,B\n{year}-01-01,".encode())
    assert np.isfinite(_window(folder, "train", "2012-01-01", "2015-01-01", "D")).all()
    assert np.isfinite(_window(folder, "val", "2015-01-01", "2016-01-01", "D")).all()
    monkeypatch.setattr(hydro.requests, "get", lambda *a, **kw: pytest.fail("Repeated ZIP request"))
    _, resumed = _acquire(tmp_path, "estreams", "--resume")
    assert resumed["sha256"] == meta["sha256"]


@pytest.mark.parametrize("member", ["/2012/discharge.csv", "../2012/discharge.csv"])
def test_zenodo_rejects_non_relative_members(tmp_path, monkeypatch, member):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr(member, "date,A\n2012-01-01,1\n")
    file = {"key": "EStreams.zip", "size": data.tell(), "links": {"self": "https://zenodo.org/archive"}}
    monkeypatch.setattr(hydro, "_ZenodoZip", lambda *_: data)
    downloads = SimpleNamespace(root=tmp_path, resume=False, fetch=lambda *_: [file])
    with pytest.raises(ValueError, match="Unsafe Zenodo member path"):
        hydro._stage_zenodo(downloads)
    assert not (tmp_path / "zenodo_members.json").exists()


def _webtris_dev_args(root, *, levels="L1,L2", workers=1, max_requests=20, max_wall_seconds=600):
    inventory = root / "webtris_sites.csv"
    pd.DataFrame(dict(site_id=[11, 22, 33, 44, 55, 66], route=["M25", "M6", "A1", "A2", "A3", "M1"],
                      status=["Active"] * 5 + ["Inactive"], direction="N", chain_pos=range(6),
                      latitude=51., longitude=np.arange(6) / 100)).to_csv(inventory, index=False)
    return ["--sites-csv", str(inventory), "--cache-dir", str(root / "cache"),
            "--out-root", str(root / "out"), "--levels", levels, "--workers", str(workers),
            "--max-requests", str(max_requests), "--max-wall-seconds", str(max_wall_seconds)]


def _webtris_reply(rows=None, *, status=200, links=()):
    response = hpc.requests.Response()
    response.status_code = status
    response._content = b"" if rows is None else json.dumps(
        {"Header": {"links": links}, "Rows": rows}).encode()
    return response


def _webtris_training_rows(site):
    dates, cut = hpc._calendar("webtris")
    return [{"Site ID": int(site), "Report Date": day, "Time Interval": i % 96,
             "Total Volume": i % 23 + int(site)}
            for i, day in enumerate(dates[:cut].strftime("%Y-%m-%d"))]


def test_webtris_dev_shared_partition_resume_and_stage3b(tmp_path, monkeypatch):
    from scripts.v2 import acquire_stage3a_webtris_dev as crawler
    from scripts.v2 import build_stage3b_roster_and_crosswalk as builder

    args = _webtris_dev_args(tmp_path, workers=2)
    cache, out = tmp_path / "cache" / hpc.WEBTRIS_DEV, tmp_path / "out"
    partition = cache / "partition_manifest.json"
    calls, published = [], []
    replace = Path.replace

    def trace_replace(source, target):
        if Path(target).parent == cache:
            assert source.parent == cache and source != target
            published.append(Path(target))
        return replace(source, target)

    def get(url, *, params, allow_redirects, timeout):
        assert url == "https://webtris.nationalhighways.co.uk/api/v1.0/reports/daily"
        assert allow_redirects is False and timeout > 0
        site, page = params["sites"], params["page"]
        assert params == dict(sites=site, start_date="01012024", end_date="03032024",
                              page=page, page_size=10000)
        calls.append((site, page))
        if site == "22":
            return _webtris_reply(status=204)
        if site in ("44", "55"):
            return _webtris_reply(None if site == "44" else [])
        if page == 1:
            link = {"rel": "nextPage", "href": "?" + urlencode(dict(params, page=2))}
            return _webtris_reply([{"Site ID": site, "Report Date": "2024-03-03",
                                    "Time Interval": 95, "Total Volume": 91}], links=[link])
        return _webtris_reply(_webtris_training_rows(site))

    monkeypatch.setattr(Path, "replace", trace_replace)
    monkeypatch.setattr(crawler.requests, "get", get)
    monkeypatch.setattr(hpc, "read_cache", lambda *a, **kw: pytest.fail("Mixed cache access"))
    _never_open(monkeypatch, [tmp_path / "cache/20240101_20240324/site_11_20240101_20240324.csv.gz"])
    assert crawler.main(args) == 0
    assert sorted(calls[:3]) == [("11", 1), ("11", 2), ("22", 1)]
    assert sorted(calls[3:]) == [("33", 1), ("33", 2), ("44", 1), ("55", 1)]
    entries = hpc.receipts.load(partition)["files"]
    assert partition in published and len(entries) == 5
    for site in ("11", "22", "33", "44", "55"):
        path = cache / f"site_{site}_{hpc.WEBTRIS_DEV}.csv.gz"
        assert published.count(path) == 1
        entry = entries[path.name]
        assert entry["sha256"] == sha256(path.read_bytes()).hexdigest()
        if site in ("22", "44", "55"):
            assert entry["empty_site"] is True
            with gzip.open(path, "rt") as stream:
                assert stream.readlines() == [
                    "Site ID,Report Date,Time Period Ending,Time Interval,Avg Speed,Total Volume,site_id\n"]

    receipt = hpc.receipts.load(out / "webtris_crawl_receipt.json")
    assert receipt["completed_levels"] == ["L1", "L2"] and receipt["deferred_levels"] == []
    assert receipt["ceiling_reached_reason"] is None and receipt["requests_made"] == 7
    assert (receipt["certified_sites"], receipt["empty_sites"], receipt["failed_sites"]) == (5, 3, 0)
    assert (receipt["date_start"], receipt["date_end"]) == ("2024-01-01", "2024-03-03")
    assert (receipt["max_requests"], receipt["max_wall_seconds"], receipt["workers"]) == (20, 600, 2)
    for panel, ids in [("webtris_major_motorways_L1", ["webtris::11"]),
                       ("webtris_all_active_L2", ["webtris::33", "webtris::11"])]:
        folder = out / panel
        for path in (out / "stage3a_hpc_manifest.json", out / "manifest.json", folder / "manifest.json"):
            manifests = builder.load_manifests([path])
            train, meta, hashes = builder.load_panel(panel, [out], manifests)
            assert train.site_ids.tolist() == ids and train.y.shape == (4032, len(ids))
            assert meta["level"] == panel[-2:] and meta["is_l2_derived_thinning"] is False
            assert meta["exposure_status"] == "DEV_ONLY" and meta["restored_from_log1p"] is False
            for name in ("meta.npz", "train.npz", "val.npz"):
                assert hashes[f"{panel}/{name}"] == sha256((folder / name).read_bytes()).hexdigest()
        assert hpc.receipts.load(folder / "manifest.json")["crawl_audit"]
        assert (_window(folder, "val", "2024-02-12", "2024-03-04", "15min")[-1] == 91).all()

    monkeypatch.setattr(crawler.requests, "get", lambda *a, **kw: pytest.fail("Repeated request"))
    assert crawler.main(args + ["--resume", "--cache-dir", str(cache)]) == 0
    replay = hpc.receipts.load(out / "webtris_crawl_receipt.json")
    assert replay["requests_made"] == 0 and replay["completed_levels"] == ["L1", "L2"]
    assert replay["certified_sites"] == 5 and replay["empty_sites"] == 3


@pytest.mark.parametrize("fault", ["redirect", "date", "site", "sites", "start_date", "end_date", "page"])
def test_webtris_dev_contract_violation_never_certified(tmp_path, monkeypatch, fault):
    from scripts.v2 import acquire_stage3a_webtris_dev as crawler

    def get(url, *, params, allow_redirects, timeout):
        assert not allow_redirects and params["page"] == 1
        if fault == "redirect":
            return _webtris_reply(status=302)  # No Location header, so is_redirect is false.
        row = {"Site ID": "99" if fault == "site" else "11", "Time Interval": 0,
               "Report Date": "2024-03-04" if fault == "date" else "2024-03-03", "Total Volume": 1}
        changed = {"sites": "99", "start_date": "31122023", "end_date": "04032024", "page": 3}
        query = dict(params, page=2)
        if fault in changed:
            query[fault] = changed[fault]
        return _webtris_reply([row], links=[{"rel": "nextPage", "href": "?" + urlencode(query)}])

    monkeypatch.setattr(crawler.requests, "get", get)
    assert crawler.main(_webtris_dev_args(tmp_path, levels="L0") + ["--allow-ceiling-stop"]) != 0
    receipt = hpc.receipts.load(tmp_path / "out/webtris_crawl_receipt.json")
    assert receipt["requests_made"] == receipt["failed_sites"] == 1
    assert receipt["completed_levels"] == [] and receipt["certified_sites"] == 0
    cache = tmp_path / "cache" / hpc.WEBTRIS_DEV
    assert not hpc._webtris_manifest(cache) and not list(cache.glob("*.csv.gz"))
    assert not (tmp_path / "out/webtris_m25_L0").exists()


@pytest.mark.parametrize("reason", ["max_requests", "max_wall_seconds"])
def test_webtris_dev_ceiling_keeps_only_complete_levels(tmp_path, monkeypatch, reason):
    from scripts.v2 import acquire_stage3a_webtris_dev as crawler

    now, calls = [0.], []

    def get(url, *, params, allow_redirects, timeout):
        site = params["sites"]
        calls.append(site)
        if site == "33" and reason == "max_wall_seconds":
            now[0] = 10.
        return _webtris_reply(_webtris_training_rows(site))

    monkeypatch.setattr(crawler, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(crawler.requests, "get", get)
    args = _webtris_dev_args(tmp_path, max_requests=3 if reason == "max_requests" else 20,
                             max_wall_seconds=10)
    assert crawler.main(args) == 0
    assert calls == ["11", "22", "33"]
    out = tmp_path / "out"
    receipt = hpc.receipts.load(out / "webtris_crawl_receipt.json")
    assert receipt["completed_levels"] == ["L1"] and receipt["deferred_levels"] == ["L2"]
    assert receipt["ceiling_reached_reason"] == reason and receipt["requests_made"] == 3
    assert receipt["failed_sites"] == 0 and receipt["elapsed_wall_seconds"] == now[0]
    manifest = hpc.receipts.load(out / "stage3a_hpc_manifest.json")
    assert list(manifest["panels"]) == ["webtris_major_motorways_L1"]
    assert not (out / "webtris_all_active_L2").exists()


@pytest.mark.parametrize("last_status", [200, 504])
def test_webtris_dev_retries_count_against_shared_budget(tmp_path, monkeypatch, last_status):
    from scripts.v2 import acquire_stage3a_webtris_dev as crawler

    delays, calls = [], []
    replies = iter([429, crawler.requests.ConnectionError(), crawler.requests.Timeout(),
                    503, last_status])

    def get(url, *, params, timeout, allow_redirects):
        assert not allow_redirects
        calls.append(params.copy())
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return _webtris_reply(_webtris_training_rows("11") if reply == 200 else None, status=reply)

    monkeypatch.setattr(crawler, "time", SimpleNamespace(monotonic=lambda: 0., sleep=delays.append))
    monkeypatch.setattr(crawler.requests, "get", get)
    args = _webtris_dev_args(tmp_path, levels="L0", max_requests=5)
    assert crawler.main(args + ["--allow-ceiling-stop"]) == (0 if last_status == 200 else 1)
    receipt = hpc.receipts.load(tmp_path / "out/webtris_crawl_receipt.json")
    assert receipt["requests_made"] == len(calls) == 5 and calls == [calls[0]] * 5
    assert delays == [1, 2, 4, 8] and receipt["ceiling_reached_reason"] is None
    assert receipt["failed_sites"] == int(last_status != 200)
    assert receipt["completed_levels"] == (["L0"] if last_status == 200 else [])


@pytest.mark.parametrize("reason", ["max_requests", "max_wall_seconds"])
def test_webtris_dev_ceiling_before_page_retry_discards_partial_site(tmp_path, monkeypatch, reason):
    from scripts.v2 import acquire_stage3a_webtris_dev as crawler

    now, pages = [0.], []

    def sleep(delay):
        now[0] += delay

    def get(url, *, params, timeout, allow_redirects):
        pages.append(params["page"])
        if params["page"] == 1:
            row = {"Site ID": 11, "Report Date": "2024-01-01", "Time Interval": 0, "Total Volume": 1}
            return _webtris_reply([row], links=[{"rel": "nextPage", "href": "?page=2"}])
        return _webtris_reply(status=502)

    monkeypatch.setattr(crawler, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=sleep))
    monkeypatch.setattr(crawler.requests, "get", get)
    args = _webtris_dev_args(tmp_path, levels="L0", max_requests=2 if reason == "max_requests" else 5,
                             max_wall_seconds=1)
    if reason == "max_wall_seconds":
        args.append("--allow-ceiling-stop")
    assert crawler.main(args) == (0 if reason == "max_wall_seconds" else 1)
    receipt = hpc.receipts.load(tmp_path / "out/webtris_crawl_receipt.json")
    assert pages == [1, 2] and receipt["requests_made"] == 2
    assert receipt["ceiling_reached_reason"] == reason and receipt["deferred_levels"] == ["L0"]
    assert receipt["certified_sites"] == receipt["failed_sites"] == 0
    cache = tmp_path / "cache" / hpc.WEBTRIS_DEV
    assert not hpc._webtris_manifest(cache) and not list(cache.glob("site_*"))


def test_webtris_dev_workers_checkpoint_and_stop_at_shared_limit(tmp_path, monkeypatch):
    from scripts.v2 import acquire_stage3a_webtris_dev as crawler

    args = _webtris_dev_args(tmp_path, levels="L0", workers=4, max_requests=101)
    pd.DataFrame(dict(site_id=range(103), route="M25", status="Active", direction="N",
                      chain_pos=range(103), latitude=51., longitude=0.)).to_csv(
        tmp_path / "webtris_sites.csv", index=False)
    checkpoints, calls = [], []
    replace = Path.replace

    def publish(source, target):
        if target.name == "partition_manifest.json":
            checkpoints.append(len(hpc.receipts.load(source)["files"]))
        return replace(source, target)

    def get(url, *, params, timeout, allow_redirects):
        calls.append(params["sites"])
        return _webtris_reply(status=204)

    monkeypatch.setattr(Path, "replace", publish)
    monkeypatch.setattr(crawler.requests, "get", get)
    assert crawler.main(args + ["--allow-ceiling-stop"]) == 0
    assert len(calls) == len(set(calls)) == 101 and checkpoints == [100, 101]
    receipt = hpc.receipts.load(tmp_path / "out/webtris_crawl_receipt.json")
    assert receipt["requests_made"] == receipt["certified_sites"] == receipt["empty_sites"] == 101
    assert receipt["completed_levels"] == [] and receipt["ceiling_reached_reason"] == "max_requests"
