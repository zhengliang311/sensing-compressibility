"""Offline acquisition, calendar and provenance regressions with synthetic inputs."""
import gzip
import hashlib
import io
import json
import subprocess
import tarfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts.v2 import acquire_phase2b_feederbw as feeder
from scripts.v2 import acquire_phase2b_usgs_l0 as usgs
from scripts.v2 import audit_phase2b_lamah_ce as lamah


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected network or curl call")

    monkeypatch.setattr(usgs, "urlopen", unexpected)
    monkeypatch.setattr(feeder, "urlopen", unexpected)
    monkeypatch.setattr(feeder, "subprocess", SimpleNamespace(
        run=unexpected, CalledProcessError=subprocess.CalledProcessError))


def _series(site, begin="2017-01-01", end="2018-01-01", **changes):
    return {"monitoring_location_id": site, "parameter_code": "00060", "statistic_id": "00003",
            "begin": begin, "end": end, **changes}


def test_cutoff_cohort_uses_both_inclusive_training_boundaries_only():
    locations = [{"id": k, "site_type_code": "ST" if k != "lake" else "LK"}
                 for k in ("last", "first", "lake", "future", "old", "wrong", "stage")]
    series = [
        _series("first"), _series("last", "2021-12-31T23:59:00Z", "2021-12-31"),
        _series("last", "2023-01-01", "2024-10-01"), _series("lake"),
        _series("future", "2022-01-01", "2025-10-01"), _series("old", end="2017-12-31"),
        _series("wrong", statistic_id="00001"), _series("stage", parameter_code="00065"),
    ]
    assert usgs.select_cutoff_cohort(locations, series, "2018-01-01", "2021-12-31") == [
        "first", "last"
    ]


@pytest.mark.parametrize("option", ["--val-end", "--end-date"])
def test_locked_end_refused_before_io(tmp_path, option):
    args = ["--out-dir", str(tmp_path), option, "2023-01-01"]
    with pytest.raises(ValueError, match="allow-unseal-locked"):
        usgs.main(args)
    assert usgs.parse_args(args + ["--allow-unseal-locked"]).val_end == "2023-01-01"
    assert not list(tmp_path.iterdir())


def test_immediate_downstream_is_independent_of_feature_order():
    reach = {"A": ["E", "D", "B", "A", "X"], "C": ["E", "B", "D"], "B": ["E", "D"],
             "D": ["E"], "E": []}
    records = {k: {"status": "ok", "downstream": v} for k, v in reach.items()}
    graph = usgs.extract_immediate_downstream_edges("ABCDEF", records)
    assert set(graph["edges"]) == {("A", "B"), ("C", "B"), ("B", "D"), ("D", "E")}
    assert graph["is_dag"] and graph["n_edges"] == 4 and graph["n_cycles_broken"] == 0
    assert graph["n_nldi_indexed"] == 5
    assert graph["n_components"] == 2 and graph["largest_weak_component"] == 5


@pytest.mark.parametrize(("areas", "edge"), [((50, 10), ("B", "A")), ((10, 10), ("A", "B"))])
def test_colocated_gauges_order_by_area_then_id(areas, edge):
    records = {site: {"downstream": ["A", "B"], "drainage_area": area}
               for site, area in zip("AB", areas)}
    graph = usgs.extract_immediate_downstream_edges("BA", records)
    assert graph["edges"] == [edge]
    assert graph["is_dag"] and graph["n_cycles_broken"] == 1


def _response(features, next_link=None):
    links = [{"rel": "next", "href": next_link}] if next_link else []
    return io.BytesIO(json.dumps({"features": features, "links": links}).encode())


def test_usgs_paginated_windows_fallback_resume_and_digests(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(usgs, "_ssl_context", object)
    sleeps = []
    monkeypatch.setattr(usgs, "time", SimpleNamespace(sleep=sleeps.append))

    def reading(day, value, flags, approval="Approved"):
        return {"properties": {"time": day, "value": value, "unit_of_measure": "ft^3/s",
                               "approval_status": approval, "qualifiers": flags}}

    def mock_open(request, timeout, context):
        url = urlsplit(request.full_url)
        query = parse_qs(url.query)
        calls.append(url.path)
        if "monitoring-locations" in url.path:
            assert query["site_type_code"] == ["ST"] and query["hydrologic_unit_code"] == ["05"]
            if calls.count(url.path) == 1:
                raise HTTPError(url.geturl(), 429, "busy", {}, None)
            return _response([{"id": "USGS-A", "properties": {"site_type_code": "ST",
                              "drainage_area": "42"}, "geometry": {"coordinates": [-81, 38]}}])
        if "time-series-metadata" in url.path:
            assert query["hydrologic_unit_code"] == ["05"]
            if "offset" not in query:
                return _response([], "?offset=1")
            return _response([{"properties": _series("USGS-A", end="2021-12-31")}])
        if "daily/items" in url.path:
            assert query["time"] == ["2021-12-30/2022-01-02"]
            assert query["monitoring_location_id"] == ["USGS-A"]
            assert query["parameter_code"] == ["00060"] and query["statistic_id"] == ["00003"]
            if "offset" not in query:
                return _response([reading("2021-12-30", "0", ["ICE"]),
                                  reading("2021-12-31", "-1.25", ["e"])], "?offset=2")
            return _response([reading("2022-01-01", None, [], "Provisional")])
        if url.path.endswith("/nwissite/USGS-A"):
            return _response([{"properties": {"comid": "123", "reachcode": "abc"}}])
        assert url.path.endswith("/USGS-A/navigation/DM/nwissite")
        if query["distance"] == ["1000"]:
            raise HTTPError(url.geturl(), 500, "reduce distance", {}, None)
        assert query["distance"] == ["500"]
        return _response([{"properties": {"identifier": "USGS-A"}}])

    monkeypatch.setattr(usgs, "urlopen", mock_open)
    args = ["--out-dir", str(tmp_path), "--train-start", "2021-12-30", "--val-end", "2022-01-02"]
    report = usgs.main(args)
    assert sleeps == [1]
    assert report["n_st_locations"] == report["n_cutoff_cohort"] == report["n_daily_downloaded"] == 1
    assert report["n_distance_fallbacks"] == report["n_nldi_indexed"] == 1
    assert report["drainage_area"]["available_fraction"] == 1
    train, val = report["train"], report["dev_val"]
    assert train["n_rows"] == 2 and train["coverage"][">=0.95"] == 1
    assert train["counts"]["ICE"] == train["counts"]["ESTIMATED"] == 1
    assert train["fractions"]["negative"] == train["fractions"]["zero"] == .5
    assert train["fractions"]["Approved"] == train["fractions"]["ft^3/s"] == 1
    assert val["n_rows"] == val["n_absent_site_days"] == 1
    assert val["counts"]["missing"] == val["counts"]["Provisional"] == 1
    assert report["ft3_s_to_m3_s"] == 0.028316846592
    for name in ("cutoff_cohort.json", "nldi_topology.json"):
        assert report["sha256"][name] == hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
    with gzip.open(tmp_path / "daily_by_site/USGS-A.json.gz") as stream:
        assert json.load(stream)["data"][0] == ["2021-12-30", "0", "ft^3/s", "Approved", ["ICE"]]
    calls.clear()
    assert usgs.main(args) == usgs.main(args + ["--audit-only"]) == report
    assert not calls and not list(tmp_path.rglob("*.part"))
    # An unreadable daily cache requires only its two pages to be fetched again.
    (tmp_path / "daily_by_site/USGS-A.json.gz").write_bytes(b"broken")
    assert usgs.main(args) == report
    assert len(calls) == 2 and all(path.endswith("/daily/items") for path in calls)
    # A different requested calendar cannot reuse an earlier short response.
    assert usgs.main(args[:-1] + ["2022-02-01", "--audit-only"])["n_daily_uncached"] == 1


def test_usgs_locked_next_page_and_missing_nldi(monkeypatch):
    calls = []

    def mock_open(request, **kwargs):
        calls.append(request.full_url)
        if "/nldi/" in request.full_url:
            raise HTTPError(request.full_url, 404, "missing", {}, None)
        return _response([], "?time=2018-01-01/2024-12-31")

    monkeypatch.setattr(usgs, "urlopen", mock_open)
    with pytest.raises(ValueError, match="time window"):
        list(usgs._features("daily", {"time": "2018-01-01/2022-12-31"}, None))
    assert len(calls) == 1
    assert usgs._navigation("USGS-B", 1000, None)["status"] == "not_found"


def test_failed_site_is_audited_and_only_it_is_retried(tmp_path, monkeypatch):
    locations = [{"id": site, "site_type_code": "ST", "drainage_area": None} for site in "AB"]
    monkeypatch.setattr(usgs, "_metadata", lambda *a: (locations, [_series(s) for s in "AB"]))
    monkeypatch.setattr(usgs, "_ssl_context", object)
    calls = []

    def daily(query, context):
        site = query["monitoring_location_id"]
        calls.append(site)
        if site == "B" and calls.count("B") == 1:
            raise TimeoutError("interrupted")
        return []

    monkeypatch.setattr(usgs, "_daily", daily)
    args = ["--out-dir", str(tmp_path), "--skip-nldi"]
    with pytest.raises(RuntimeError, match="Incomplete acquisition"):
        usgs.main(args)
    report = json.loads((tmp_path / "raw_provenance_audit.json").read_text())
    assert report["n_daily_downloaded"] == report["n_daily_failed"] == 1
    assert report["n_nldi_uncached"] == 2 and report["daily_errors"] == {"B": "interrupted"}
    assert usgs.main(args)["n_daily_downloaded"] == 2
    assert calls.count("A") == 1 and calls.count("B") == 2


def _entry(name, data):
    return {"key": name, "size": len(data), "checksum": "md5:" + hashlib.md5(data).hexdigest(),
            "links": {"self": f"https://example.invalid/{name}"}}


def test_feeder_resume_and_skip_only_exact_files(tmp_path, monkeypatch):
    payload = b"weather data"
    path = tmp_path / "weather_data.parquet"
    entry = _entry(path.name, payload)
    path.write_bytes(b"x" * len(payload))
    part = tmp_path / (path.name + ".part")
    part.write_bytes(payload[:3])
    assert not feeder.verify_file_md5(path, entry["checksum"])
    monkeypatch.setenv("SSL_CERT_FILE", "local-ca.pem")
    calls = []

    def curl(cmd, check):
        calls.append(cmd)
        assert check and cmd[:4] == ["curl", "-C", "-", "-L"]
        assert cmd[cmd.index("--cacert") + 1] == "local-ca.pem"
        assert Path(cmd[cmd.index("-o") + 1]) == part and cmd[-1] == entry["links"]["self"]
        assert part.read_bytes() == payload[:3]
        with part.open("ab") as stream:
            stream.write(payload[3:])

    monkeypatch.setattr(feeder.subprocess, "run", curl)
    assert feeder.download_file(tmp_path, entry)["status"] == "downloaded"
    assert not part.exists() and feeder.verify_file_md5(path, entry["checksum"][4:])
    assert feeder.download_file(tmp_path, entry)["status"] == "skipped"
    assert len(calls) == 1


def test_feeder_failed_verification_keeps_partial_and_records_failure(tmp_path, monkeypatch):
    entry = _entry("feeder_measurement_data_01.zip", b"correct")
    record = {"id": 17831177, "files": [entry]}
    monkeypatch.setattr(feeder, "urlopen", lambda *a, **kw: io.BytesIO(json.dumps(record).encode()))
    monkeypatch.setattr(feeder, "ssl", SimpleNamespace(create_default_context=lambda **kw: None))
    part = tmp_path / (entry["key"] + ".part")
    monkeypatch.setattr(feeder.subprocess, "run", lambda *a, **kw: part.write_bytes(b"invalid"))
    with pytest.raises(SystemExit, match="verification"):
        feeder.main(["--out-dir", str(tmp_path)])
    assert part.exists() and not (tmp_path / entry["key"]).exists()
    report = json.loads((tmp_path / "raw_provenance_audit.json").read_text())
    assert report["md5_ledger"][entry["key"]]["verified"] is False


def test_feeder_normalizes_utc_instants():
    cutoff = datetime(2024, 11, 1)
    for value in ("2024-11-01 00:00:00", "2024-11-01T00:00:00Z",
                  "2024-10-31T20:00:00-04:00", cutoff, cutoff.replace(tzinfo=timezone.utc)):
        assert feeder._naive_utc(value) == cutoff


@pytest.mark.parametrize("as_strings", [True, False])
def test_feeder_locked_mutations_do_not_change_sample(as_strings):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    cutoff = datetime(2024, 11, 1)
    dev = [cutoff - timedelta(minutes=15*i) for i in range(4, 0, -1)]

    def sample(seconds, power):
        timestamps = dev + [cutoff + timedelta(seconds=s) for s in seconds]
        if as_strings:
            timestamps = [t.isoformat(" " if i % 2 else "T") for i, t in enumerate(timestamps)]
        buf = io.BytesIO()
        pq.write_table(pa.table({"timestamp": timestamps, "P": [1., -1., 0., None] + power}), buf)
        return feeder._sample("A.parquet", buf)

    before = sample(range(5), [0.] * 5)
    after = sample(range(0, 50, 10), [-1e9, None, -1e9, None, -1e9])
    assert before == after
    assert after["n_rows_file_footer"] == 9 and after["n_rows"] == 4
    assert after["p_negative_fraction"] == after["p_zero_fraction"] == after["p_nan_fraction"] == .25
    assert after["max_timestamp"] == dev[-1].isoformat()
    assert after["step_seconds"] == 900 and after["n_intervals_for_step"] == 3


def test_feeder_zip_signed_power_utc_gaps_and_bounded_sample(tmp_path):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    metadata = tmp_path / "feeder_metadata.csv"
    metadata.write_bytes(b"feeder_id,substation_id,pv_kw,hp,ev,battery\nA,01,5,0,1,2\nB,01,,1,0,1\n")
    start = datetime(2021, 12, 31, 23, tzinfo=timezone.utc)
    times = [start + timedelta(minutes=15*i) for i in range(4)]
    table = pa.table({"timestamp": times + [datetime(2024, 11, 1, tzinfo=timezone.utc)],
                      "P": [4., -3., 0., float("nan"), -1e9], "Q": [1.] * 5,
                      "S": [2.] * 5, "U": [230.] * 5})
    buf = io.BytesIO()
    pq.write_table(table, buf, row_group_size=2)
    shard = tmp_path / "feeder_measurement_data_01.zip"
    with zipfile.ZipFile(shard, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in ("A", "B", "C"):
            archive.writestr(f"data/{name}.parquet", buf.getvalue())
        archive.writestr("D.parquet", b"must never be sampled")
        archive.writestr("E.csv", "P\n1")
    record = {"id": 17831177, "files": [_entry(p.name, p.read_bytes()) for p in (metadata, shard)]}
    (tmp_path / "zenodo_record.json").write_text(json.dumps(record))
    report = feeder.audit_feederbw_dir(tmp_path)
    assert all(row["verified"] for row in report["md5_ledger"].values())
    meta = report["metadata"]
    assert meta["n_rows"] == 2 and meta["non_null_rates"]["pv_kw"] == .5
    assert meta["grouping_columns"]["substation_id"]["n_shared_ids"] == 1
    assert meta["technology_stats"]["pv_kw"]["max"] == 5
    assert meta["sha256"] == hashlib.sha256(metadata.read_bytes()).hexdigest()
    info, = report["shards"]
    assert (info["n_feeders"], info["n_parquet"], info["n_csv"]) == (5, 4, 1)
    assert len(info["samples"]) == 3
    sample = info["samples"][0]
    assert report["dev_cutoff_exclusive_utc"] == sample["dev_cutoff_exclusive_utc"] == "2024-11-01T00:00:00"
    assert report["p_fraction_denominator"] == "development rows (< dev_cutoff_exclusive_utc) including missing P"
    assert sample["n_rows_file_footer"] == 5
    assert sample["columns"] == table.column_names and sample["n_rows"] == 4
    assert sample["p_column"] == "P" and sample["p_negative_fraction"] == .25
    assert sample["p_nan_fraction"] == sample["p_zero_fraction"] == .25
    assert sample["has_voltage"] and sample["has_reactive_power"] and sample["has_apparent_power"]
    assert sample["is_utc"] and sample["utc_offsets_seconds"] == [0]
    assert sample["step_seconds"] == 900 and sample["min_timestamp"] == start.isoformat()
    assert sample["max_timestamp"] == (start + timedelta(minutes=45)).isoformat()
    assert not list(tmp_path.rglob("*.parquet"))
    feeder.main(["--out-dir", str(tmp_path), "--audit-only"])
    assert json.loads((tmp_path / "raw_provenance_audit.json").read_text()) == report
    feeder.main(["--out-dir", str(tmp_path), "--audit-only", "--dev-cutoff-utc", times[1].isoformat()])
    earlier = json.loads((tmp_path / "raw_provenance_audit.json").read_text())
    first = earlier["shards"][0]["samples"][0]
    assert earlier["dev_cutoff_exclusive_utc"] == first["dev_cutoff_exclusive_utc"] == "2021-12-31T23:15:00"
    assert first["n_rows"] == 1 and first["p_negative_fraction"] == 0


def test_lamah_only_tail_dates_are_visible(tmp_path):
    path = tmp_path / "2_LamaH-CE_daily.tar.gz"
    header = b"YYYY;MM;DD;qobs;qc_flag\n"
    tables = {
        "1_attributes/Gauge_attributes.csv":
            b"ID;nextdown_id;area_calc;degimpact;lon;lat\n1;2;10;low;13;47\n2;0;30;high;12;48\n",
        "2_timeseries/daily/ID_001.csv": header + (
            b"2015;12;30;-999;gap\n2015;12;31;0;measured\n2016;01;01;-999;locked\n"
            b"2017;02;01;\xff;locked\n"),
        "2_timeseries/daily/ID_2.csv": header + b"2015;12;31;3.5;filled\n2016;01;01;99;locked\n",
    }
    with tarfile.open(path, "w:gz") as archive:
        for name, data in tables.items():
            member = tarfile.TarInfo("LamaH-CE/D_gauges/" + name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    report = lamah.audit_lamah_ce(path)
    assert report["n_gauges"] == report["area_calc"]["n"] == 2
    assert report["n_directed_edges"] == report["n_components"] == 1 and report["is_dag"]
    assert report["degimpact"] == {"low": 1, "high": 1} and report["coordinates"]["n_lon_lat"] == 2
    daily = report["daily"]
    assert daily["schemas"][0]["delimiter"] == ";"
    assert daily["min_date"] == "2015-12-30" and daily["max_date"] == "2017-02-01"
    assert daily["n_dev_rows"] == 3 and daily["n_valid"] == 2
    assert daily["n_missing"] == daily["n_minus_999"] == 1 and daily["missing_fraction"] == 1/3
    assert daily["quality_flags"]["qc_flag"] == {"gap": 1, "measured": 1, "filled": 1}
    assert daily["coverage_by_gauge"] == {"1": .5, "2": .5}
    lamah.main(["--archive", str(path), "--dev-cutoff-date", "2015-12-30"])
    earlier = json.loads((tmp_path / "raw_provenance_audit.json").read_text())["daily"]
    assert earlier["n_dev_rows"] == earlier["n_missing"] == 1 and earlier["n_valid"] == 0
    assert earlier["max_date"] == daily["max_date"]


def test_lamah_extracted_routing_and_missing_gauge(tmp_path):
    gauges = tmp_path / "D_gauges"
    daily = gauges / "2_timeseries/daily"
    daily.mkdir(parents=True)
    (gauges / "Gauge_attributes.csv").write_bytes(b"ID;typimpact\n1;dam\n2;none\n")
    (gauges / "Stream_dist.csv").write_bytes(b"ID;NEXTDOWNID\n1;2\n2;1\n")
    (tmp_path / "Catchment_attributes.csv").write_bytes(b"ID;area_calc\n1;10\n2;50\n")
    (daily / "ID_1.csv").write_bytes(b"YYYY;MM;DD;qobs;checked\n2015;12;31;-99;0\n")
    report = lamah.audit_lamah_ce(tmp_path)
    assert report["n_directed_edges"] == 2 and not report["is_dag"]
    assert report["n_gauges_without_daily"] == 1 and report["area_calc"]["median"] == 30
    assert report["daily"]["coverage_by_gauge"] == {"1": 0, "2": None}
    assert report["daily"]["negative_sentinel_counts"] == {"-99": 1}


def test_usgs_gzip_csv_batch_prefetch_and_qualifiers(tmp_path, monkeypatch):
    locations = [{"id": s, "site_type_code": "ST", "drainage_area": 100.0} for s in ("USGS-A", "USGS-B")]
    monkeypatch.setattr(usgs, "_metadata",
                        lambda *a: (locations, [_series(s, end="2022-01-01") for s in ("USGS-A", "USGS-B")]))
    monkeypatch.setattr(usgs, "_ssl_context", object)
    csv_body = (
        "monitoring_location_id,parameter_code,statistic_id,time,value,unit_of_measure,approval_status,qualifier\r\n"
        "USGS-A,00060,00003,2021-12-31,43.8,ft^3/s,Approved,\"['ESTIMATED', 'ICE']\"\r\n"
        "USGS-B,00060,00003,2022-01-01,12.0,ft^3/s,Provisional,\r\n"
    ).encode("utf-8")
    payload = gzip.compress(csv_body)
    seen = []

    def mock_open(request, **kwargs):
        seen.append((request.full_url, request.headers.get("Accept-encoding")))
        buf = io.BytesIO(payload)
        buf.headers = {"Content-Encoding": "gzip"}
        return buf

    monkeypatch.setattr(usgs, "urlopen", mock_open)
    report = usgs.main(["--out-dir", str(tmp_path), "--train-start", "2021-12-31", "--val-end", "2022-01-01",
                        "--batch-size", "2", "--skip-nldi"])
    assert len(seen) == 1 and "f=csv" in seen[0][0] and seen[0][1] == "gzip"
    assert report["n_daily_downloaded"] == 2 and report["n_daily_failed"] == 0
    assert report["train"]["counts"]["ICE"] == 1 and report["train"]["counts"]["ESTIMATED"] == 1
    assert report["dev_val"]["counts"]["Provisional"] == 1


def test_feeder_auto_resumes_on_curl_18_and_28(tmp_path, monkeypatch):
    payload = b"0123456789abcdef"
    entry = _entry("feeder_measurement_data_001-040.zip", payload)
    part = tmp_path / (entry["key"] + ".part")
    sleeps = []
    monkeypatch.setattr(feeder, "time", SimpleNamespace(sleep=sleeps.append))
    attempts = {"n": 0}

    def fake_curl(cmd, check):
        attempts["n"] += 1
        assert check and "--speed-limit" in cmd and "--speed-time" in cmd
        if attempts["n"] == 1:
            part.write_bytes(payload[:6])
            raise subprocess.CalledProcessError(18, cmd)
        if attempts["n"] == 2:
            with part.open("ab") as s:
                s.write(payload[6:12])
            raise subprocess.CalledProcessError(28, cmd)
        with part.open("ab") as s:
            s.write(payload[12:])

    monkeypatch.setattr(feeder.subprocess, "run", fake_curl)
    receipt = feeder.download_file(tmp_path, entry, max_resume_attempts=5)
    assert receipt["status"] == "downloaded" and receipt["verified"] is True
    assert attempts["n"] == 3 and sleeps == [5, 5]
    assert (tmp_path / entry["key"]).read_bytes() == payload


def test_usgs_fast_nldi_and_retry_after_header(tmp_path, monkeypatch):
    monkeypatch.setenv("API_USGS_PAT", "secret-token")
    sleeps = []
    monkeypatch.setattr(usgs, "time", SimpleNamespace(sleep=sleeps.append))
    urls, keys = [], []

    def mock_open(request, timeout, context):
        urls.append(request.full_url)
        keys.append(request.headers.get("X-api-key"))
        if len(urls) == 1:
            raise HTTPError(request.full_url, 429, "busy", {"Retry-After": "17"}, None)
        return _response([{"properties": {"identifier": "USGS-B"}}])

    monkeypatch.setattr(usgs, "urlopen", mock_open)
    rec = usgs._navigation("USGS-A", 1000, None, fast=True)
    assert rec["status"] == "ok" and rec["downstream"] == ["USGS-B"]
    assert len(urls) == 2 and all("/navigation/DM/nwissite" in u for u in urls)
    assert sleeps == [17.0] and keys == ["secret-token", "secret-token"]
