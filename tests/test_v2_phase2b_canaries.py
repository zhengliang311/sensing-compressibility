"""Offline cutoff, domain diagnostics and sealed-restart regressions."""
import gzip
import io
import json
import pickle
import tarfile
from pathlib import Path
from types import SimpleNamespace
import zipfile

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from scripts.v2 import materialize_phase2b_canaries as prep
from scripts.v2 import run_phase2b_canaries as run
from sensingcompress.v2 import data_loading as dl, phase2a, phase2b, receipts as rc
from sensingcompress.v2 import representation as rep

USGS, LAMAH, POWER, APPARENT = dl.PHASE2B


def test_contract_directed_graph_drops_intermediate_and_preserves_dag():
    raw = [("A", "B"), ("B", "C"), ("C", "D"), ("A", "E"), ("D", "E"), ("F", "B")]
    edges, stats = prep.contract_directed_graph("ABCDEFG", raw, "ADEFG")
    assert set(edges) == {("A", "D"), ("F", "D"), ("D", "E")}
    assert stats["is_dag"] and (stats["n_raw_edges"], stats["n_contracted_edges"]) == (6, 3)
    with pytest.raises(ValueError, match="DAG"):
        prep.contract_directed_graph("ABC", [("A", "B"), ("B", "A")], "AC")
    # A lower calendar threshold still requires three active training blocks.
    y = np.arange(100., dtype=float)
    np.testing.assert_array_equal(prep.eligible(np.c_[y, np.where(y < 20, y, np.nan)], .1),
                                  [True, False])


def _materialize(root, *panels):
    return ["--data-root", str(root), "--splits-root", str(root / "splits"),
            "--panels", ",".join(panels)]


def _gzip_json(path, obj):
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(obj, stream, sort_keys=True, separators=(",", ":"))


def _verify_inventory(splits, panels):
    hashes = rc.load(splits / "manifest_phase2b.json")["sha256"]
    assert hashes == {f"{panel}/{p.name}": rc.digest(p)
                      for panel in panels for p in (splits / panel).glob("*.npz")}


def test_materialize_usgs_huc05_cutoff_and_units_and_sealed_tail(tmp_path):
    args = _materialize(tmp_path, USGS) + ["--usgs-train-start", "2021-12-22",
                                           "--usgs-val-end", "2022-01-04"]
    splits = tmp_path / "splits"
    for protected in ("manifest.json", "manifest_phase2a.json"):
        with pytest.raises(SystemExit):
            prep.main(args + ["--manifest-path", str(splits / protected)])
    with pytest.raises(SystemExit):
        prep.main(args + ["--usgs-val-end", "2023-01-01"])
    assert not splits.exists()

    root = tmp_path / "usgs_huc05_l0"
    daily = root / "daily_by_site"
    daily.mkdir(parents=True)
    audit = root / "raw_provenance_audit.json"
    rc.write(audit, {"dev_val": {"end": "2024-12-31"}})
    with pytest.raises(ValueError, match="locked"):
        prep.main(args)
    rc.write(audit, {"dev_val": {"end": "2022-01-04"}})
    ids = ["USGS-" + c for c in "ABCDE"]
    rc.write(root / "cutoff_cohort.json", ids)
    locations = [dict(id=site, lat=38., lon=-81. + i, drainage_area="10",
                      hydrologic_unit_code="05010001", state_name="Ohio")
                 for i, site in enumerate(ids)]
    _gzip_json(root / "monitoring_locations.json.gz", {"data": locations})
    rc.write(root / "nldi_topology.json", {"edges": [[ids[0], ids[1]], [ids[1], ids[2]]]})
    dates = pd.date_range("2021-12-22", periods=14)
    for i, site in enumerate(ids):
        rows = []
        for t, day in enumerate(dates):
            if (i == 3 and t < 10) or (i == 4 and t >= 10):
                continue
            # B has constant training flow, D only appears after cutoff, E disappears.
            value = 5 if i == 1 and t < 10 else t + 1
            if i == 0 and t < 3:
                value = ["-4", "NaN", "inf"][t]
            rows.append([day.date().isoformat(), str(value), "ft^3/s",
                         "Provisional" if t == 13 else "Approved",
                         {10: ["ICE"], 11: ["ESTIMATED"]}.get(t, [])])
        request = dict(monitoring_location_id=site, time="2021-12-22/2022-01-04")
        _gzip_json(daily / f"{site}.json.gz", dict(request=request, data=rows))
    prep.main(args)
    train, val = dl.load_training(USGS, splits), dl.load_validation(USGS, splits)
    assert list(train.site_ids) == [ids[0], ids[2], ids[4]]
    assert (train.domain, train.unit, train.nonnegative, train.n_test_locked) == (
        "hydrology", "m^3/s", True, 731)
    assert np.isnan(train.y[:3, 0]).all() and train.mask[:, 0].sum() == 7
    assert train.metadata["train_invalid"] == {
        "negative": 1, "nonfinite": 2, "duplicate_site_days": 0, "duplicate_value_conflicts": 0,
    }
    assert train.y[3, 0] == pytest.approx(4 * .028316846592)
    assert train.metadata["drainage_area_km2"][0] == pytest.approx(10 * 2.589988110336)
    assert train.metadata["huc8"][0] == "05010001" and train.metadata["state_name"][0] == "Ohio"
    directed = train.W_phys_directed
    assert directed.nnz == 1 and 0 < directed[0, 1] < 1
    assert (train.W_phys != directed.maximum(directed.T)).nnz == 0
    assert val.y.shape == (4, 3) and not val.mask[:, 2].any()
    np.testing.assert_allclose(val.y[:, 0], np.arange(11, 15) * .028316846592)
    with np.load(splits / USGS / "val_flags.npz") as flags:
        clean = flags["approved_clean_mask"]
        assert clean.shape == val.mask.shape and not clean[:, 2].any()
        np.testing.assert_array_equal(clean[:, 0], [False, False, True, False])
    _verify_inventory(splits, [USGS])


def test_usgs_duplicate_site_days_are_order_independent(tmp_path):
    daily = tmp_path / "daily_by_site"
    daily.mkdir()
    dates = pd.date_range("2022-01-01", periods=6)

    def reading(day, flow, *flags, status="Approved"):
        return [f"2022-01-{day:02d}", str(flow), "ft^3/s", status, flags]

    rows = [
        reading(1, 10), reading(1, 90, "BACKWATER"), reading(1, 20, "ESTIMATED"),
        reading(2, 4), reading(2, 12), reading(2, 99, status="Provisional"),
        reading(3, 5, "backwater"), reading(3, 70, status="Provisional"),
        reading(4, 6, "BACKWATER"), reading(4, 10, "E"),
        reading(5, 3, "ICE"), reading(5, 3, "ICE"),
        reading(6, 7, "BACKWATER"), reading(6, -1), reading(6, "NaN"),
    ]

    def window(records, validation=True):
        _gzip_json(daily / "A.json.gz", {"data": records})
        return prep._usgs_window(tmp_path, ["A"], dates, validation=validation)

    y, clean, counts = window(rows)
    reversed_y, reversed_clean, reversed_counts = window(rows[::-1])
    assert y.tobytes() == reversed_y.tobytes()
    assert clean.tobytes() == reversed_clean.tobytes()
    np.testing.assert_allclose(y[:, 0], np.array([10, 8, 5, 8, 3, 7]) * .028316846592)
    np.testing.assert_array_equal(clean[:, 0], [True, True, True, False, False, True])
    assert counts == reversed_counts == {
        "negative": 1, "nonfinite": 1, "duplicate_site_days": 5, "duplicate_value_conflicts": 4,
    }
    train_y, train_clean, train_counts = window(rows, validation=False)
    assert train_y.tobytes() == y.tobytes() and train_clean is None and train_counts == counts


def test_materialize_lamah_ce_restores_minus_999_and_seals_locked_tail(tmp_path, monkeypatch):
    root = tmp_path / "lamah_ce"
    root.mkdir()
    tables = {"1_attributes/Gauge_attributes.csv": (
        b"ID;nextdown_id;area_calc;degimpact;lat;lon\n1;2;10;low;48;13\n"
        b"2;3;20;low;48;14\n3;0;30;high;49;14\n")}
    tail = b"2016;01;01;999999\n2016;01;02;\xff\n"
    for site in (1, 2, 3):
        rows = ["YYYY;MM;DD;qobs\n"]
        # Gauge 3 lacks the last validation day, so the reader must inspect
        # the next date prefix without consuming the corresponding discharge.
        for day in range(18, 31 if site == 3 else 32):
            value = 2 if site == 2 else {19: -999, 29: -1}.get(day, day * site)
            rows.append(f"2015;12;{day};{value}\n")
        tables[f"2_timeseries/daily/ID_{site:03d}.csv"] = "".join(rows).encode() + tail
    with tarfile.open(root / "2_LamaH-CE_daily.tar.gz", "w:gz") as archive:
        for name, data in tables.items():
            member = tarfile.TarInfo("LamaH-CE/D_gauges/" + name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))

    # Check consumption of each member, including the first locked row.
    positions = []
    extract = tarfile.TarFile.extractfile

    def observe(archive, member):
        stream = extract(archive, member)
        if "/daily/" in member.name:
            close = stream.close

            def record():
                if not stream.closed:
                    limit = member.size - len(tail)
                    if member.name.endswith("ID_003.csv"):
                        limit += len(b"2016;01;01;")
                    positions.append((stream.tell(), limit))
                close()

            stream.close = record
        return stream

    monkeypatch.setattr(tarfile.TarFile, "extractfile", observe)
    prep.main(_materialize(tmp_path, LAMAH) + ["--lamah-train-start", "2015-12-18",
                                                "--lamah-train-end", "2015-12-27"])
    assert len(positions) >= 3 and all(read <= end for read, end in positions)
    splits = tmp_path / "splits"
    train, val = dl.load_training(LAMAH, splits), dl.load_validation(LAMAH, splits)
    assert list(train.site_ids) == ["1", "3"] and train.unit == "m^3/s" and train.nonnegative
    assert np.isnan(train.y[1]).all() and not train.mask[1].any()
    assert (train.W_phys_directed[0, 1] > 0 and train.W_phys_directed.nnz == 1)
    assert train.metadata["degimpact"] == ["low", "high"]
    assert train.metadata["drainage_area_km2"] == [10, 30]
    assert val.dates[-1] == pd.Timestamp("2015-12-31")
    np.testing.assert_allclose(val.y[:, 0], [28, np.nan, 30, 31])
    assert np.isnan(val.y[-1, 1])
    _verify_inventory(splits, [LAMAH])


def test_materialize_feederbw_hourly_coverage_and_signed_vs_apparent(tmp_path, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    root = tmp_path / "feederbw"
    root.mkdir()
    (root / "feeder_metadata.csv").write_text(
        "feeder_id,substation_id,pv_kw,hp\nA,01,5,1\nB,01,2,0\nC,02,0,0\nD,03,8,1\n",
        encoding="utf-8")

    def member(site, minutes):
        per_hour = 60 // minutes
        stamp = pd.date_range("2024-01-01", periods=48 * per_hour + 1, freq=f"{minutes}min", tz="UTC")
        hour = np.arange(len(stamp)) // per_hour
        p = np.where(hour % 2, -6., 3.)
        s = np.abs(p) + 1.
        if site == "A":
            p[20:60] = np.nan
            p[60:75] = np.nan
        elif site == "B":
            p[:2] = np.nan
            p[4] = np.nan
        elif site == "C":
            p[hour < 24] = 1.  # Strong apparent support cannot rescue constant P.
        else:
            s[hour < 24] = 7.  # Constant S cannot remove a feeder with supported P.
        p[-1] = s[-1] = 999999.
        if site == "B":
            channels = {f"{key}_L{i}": values / 3 for key, values in [("P", p), ("S", s)]
                        for i in (1, 2, 3)}
        else:
            channels = {"p_total" if site == "D" else "P": p, "S": s}
        buf = io.BytesIO()
        pq.write_table(pa.table(dict(timestamp=stamp, **channels)), buf, row_group_size=24 * per_hour)
        return buf.getvalue()

    for index, entries in enumerate([[("A", 1), ("B", 15)], [("C", 60), ("D", 60)]]):
        with zipfile.ZipFile(root / f"feeder_measurement_data_{index}.zip", "w",
                             compression=zipfile.ZIP_DEFLATED) as archive:
            for site, minutes in entries:
                archive.writestr(f"data/{site}.parquet", member(site, minutes))

    read_groups = pq.ParquetFile.read_row_groups
    calls = []

    def observe(reader, indices, **kwargs):
        assert 2 not in indices, "Locked measurement group was read"
        calls.append(indices)
        return read_groups(reader, indices, **kwargs)

    monkeypatch.setattr(pq.ParquetFile, "read_row_groups", observe)
    args = _materialize(tmp_path, POWER, APPARENT) + [
        "--feederbw-train-start", "2024-01-01", "--feederbw-train-end", "2024-01-01",
        "--feederbw-val-end", "2024-01-02"]
    prep.main(args)
    assert len(calls) == 4
    splits = tmp_path / "splits"
    p, s = (dl.load_training(panel, splits) for panel in (POWER, APPARENT))
    assert (p.domain, p.unit, p.nonnegative) == ("power", "kW", False)
    assert (s.domain, s.unit, s.nonnegative) == ("power", "kVA", True)
    assert list(p.site_ids) == list(s.site_ids) == ["A", "B", "D"]
    assert p.dates.equals(s.dates) and len(p.dates) == 24 and p.dates[0] == pd.Timestamp("2024-01-01")
    assert (p.W_phys != s.W_phys).nnz == 0 and p.W_phys.nnz
    assert "GDPR" in p.metadata["graph"] and "feeder_metadata" in p.metadata["graph"]
    assert p.metadata["group_ids"] == ["01", "01", "03"]
    assert p.metadata["locked_length"] == "Unknown, no locked observations decoded"
    np.testing.assert_allclose(p.y[:2], [[np.nan, np.nan, 3], [-6, -6, -6]])
    np.testing.assert_allclose(s.y[:2], [[4, 4, 7], [7, 7, 7]])
    vp, vs = (dl.load_validation(panel, splits) for panel in (POWER, APPARENT))
    assert vp.dates.equals(vs.dates) and vp.dates[-1] == pd.Timestamp("2024-01-02 23:00")
    np.testing.assert_allclose(vp.y[:, 0], np.tile([3, -6], 12))
    np.testing.assert_allclose(vs.y[:, 0], np.tile([4, 7], 12))
    _verify_inventory(splits, [POWER, APPARENT])

    # Mixed groups cannot be row-filtered without decoding locked observations.
    buffer = io.BytesIO()
    pq.write_table(pa.table({"timestamp": pd.date_range("2024-01-02 23:00", periods=2, freq="h"),
                             "P": [-1., 999999.], "S": [2., 999999.]}), buffer)
    with pytest.raises(ValueError, match="straddles the locked cutoff"):
        prep._parquet_window(pq.ParquetFile(buffer), vp.dates)
    assert len(calls) == 4
    with pytest.raises(ValueError, match="Q_var"):
        prep._power_columns(["Q_var", "P_L1"], "P")

    # The validation weather is deliberately extreme. Only training can set similarities.
    stamps = pd.date_range("2024-01-01", periods=48, freq="h", tz="UTC")
    weather = dict(timestamp=stamps, A=np.zeros(48), B=np.ones(48), D=np.full(48, 2.))
    weather["A"][24:] = 1.e6
    pq.write_table(pa.table(weather), root / "weather_data.parquet")
    prep.main(args)
    train = dl.load_training(POWER, splits)
    assert "weather" in train.metadata["graph"]
    assert train.W_phys[0, 1] == pytest.approx(train.W_phys[1, 2])
    with pytest.raises(ValueError, match="calendar changed"):
        prep.main(_materialize(tmp_path, APPARENT) + [
            "--feederbw-train-start", "2024-01-01", "--feederbw-train-end", "2024-01-02",
            "--feederbw-val-end", "2024-01-03"])


def test_transform_conditional_variance_uses_the_live_sensors():
    fit = SimpleNamespace(decoder=np.array([[2., 1.], [1., 3.]]), support=np.ones(2, bool),
                          target_var=np.array([1., 4.]))
    valid = np.array([[True, True], [False, True]])
    variance = phase2b._conditional_variance(fit, np.array([1]), np.array([0]), valid)
    np.testing.assert_allclose(variance[:, 0], [4 * (3 - 1 / 2), 4 * 3])


def test_backtransforms_match_gaussian_mean_and_empirical_smearing():
    held = np.array([1])
    rotation = dict(held=held, budgets=[dict(effective_b=1)],
                    orders={name: [0] for name in phase2b.LAYOUTS})
    fit = SimpleNamespace(decoder=np.eye(2), mu=np.array([0., .6]), sd=np.array([1., .4]),
                          target_var=np.array([1., .16]), support=np.ones(2, bool))
    val = SimpleNamespace(y=np.array([[1., 0.]]))
    scale = np.array([1., 2.])
    residual = np.array([-.3, -.1, .4])
    fit.smearing = {(name, 1): (np.cosh(residual).mean(), np.sinh(residual).mean())
                    for name in phase2b.LAYOUTS}
    # For one zero truth the physical RMSE equals the positive prediction.
    for name, naive, corrected in (
        ("log1p", np.expm1(.6), np.exp(.6) * np.exp(.16 / 2) - 1),
        ("asinh", np.sinh(.6), np.sinh(.6 + residual).mean()),
    ):
        row = phase2b._score_transform(name, fit, scale, val, np.isfinite(val.y), held, rotation)[0]
        assert row["backtransformed_naive_rmse"] == pytest.approx(2 * naive)
        assert row["backtransformed_bias_corrected_rmse"] == pytest.approx(2 * corrected)


def test_symmetric_or_empty_routing_leaves_retention_unchanged():
    y = np.random.default_rng(4).normal(size=(50, 8))
    graph = sparse.diags([np.ones(7), np.ones(7)], [-1, 1], format="csr")
    args = (y, graph, np.full(5, .2), 0)
    reference = rep.retention(rep.fit_representation(*args), y)
    assert "directed_routing" not in reference
    for routing in (graph, sparse.csr_matrix(graph.shape)):
        assert rep.retention(rep.fit_representation(*args, W_phys_directed=routing), y) == reference


def _synthetic_panels(splits):
    rng = np.random.default_rng(74)
    n = 20
    graph = sparse.diags(np.ones(n-1), 1, shape=(n, n), format="csr")
    dates = pd.date_range("2021-10-13", periods=112)
    flow = rng.lognormal(size=(112, n))
    flow[::3, 0], flow[1::3, 0] = 0., 0.
    flow[:80, 1] = np.arange(80) % 10 == 0
    flow[9, 3] = np.nan
    flow[80], flow[81] = 500., 0.
    flow[83, ::2] = np.nan
    clean = np.ones((32, n), bool)
    clean[::4] = False
    args = SimpleNamespace(splits_root=splits, min_train_coverage=.7)
    prep._write_panel(args, USGS, np.arange(n), graph, dates[:80], dates[80:], flow[:80], flow[80:],
                      dict(drainage_area_km2=[172.8] * n,
                           regulation_class=["regulated", "unregulated"] * (n // 2)),
                      domain="hydrology", unit="m^3/s", nonnegative=True, n_test_locked=731)
    np.savez(splits / USGS / "val_flags.npz", approved_clean_mask=clean)

    power = np.tile([-8., -3., 2., 6.], 28)[:, None] + .2 * rng.normal(size=flow.shape)
    hours = pd.date_range("2024-01-01", periods=112, freq="h")
    prep._write_panel(args, POWER, np.arange(n), graph.maximum(graph.T), hours[:80], hours[80:],
                      power[:80], power[80:], dict(group_ids=(np.arange(n) // 2).tolist()),
                      domain="power", unit="kW", nonnegative=False, n_test_locked=-1)
    rc.write(dl.phase2b_manifest(splits), {"sha256": {
        f"{panel}/{p.name}": rc.digest(p)
        for panel in (USGS, POWER) for p in (splits / panel).glob("*.npz")}})
    return flow


def test_end_to_end_phase2b_four_stage_hydrology_and_signed_power(tmp_path, monkeypatch):
    splits, out, cache = tmp_path / "splits", tmp_path / "out", tmp_path / "cache"
    flow = _synthetic_panels(splits)
    args = ["--splits-root", str(splits), "--out-dir", str(out), "--checkpoint-root", str(cache),
            "--panels", f"{USGS},{POWER}", "--threads", "1", "--skip-d4", "--stage"]
    original_open = io.open

    def train_only(path, *a, **kw):
        if isinstance(path, (Path, str)):
            assert Path(path).name not in ("val.npz", "val_flags.npz")
        return original_open(path, *a, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(io, "open", train_only)
        run.main(args + ["fit"])
    with (cache / f"{USGS}.pkl").open("rb") as stream:
        base, state = pickle.load(stream)
    np.testing.assert_allclose(state["q95"], np.nanpercentile(flow[:80], 95, axis=0))
    assert state["s_train"][0] == pytest.approx(np.percentile(flow[:80, 0], 75))
    assert state["s_train"][1] == 1.
    assert set(state["transforms"]) == {"log1p", "asinh"}
    for fit in state["transforms"].values():
        assert fit.decoder.shape == (20, 20) and fit.residual_var
        assert not hasattr(fit, "filled") and not hasattr(fit, "z")
    # The same asymmetric input in a traffic refit must leave every original control intact.
    traffic = dl.load_training(USGS, splits)
    traffic.domain = "traffic"
    selection = rc.load(out / "chosen_parameters.json")[USGS]
    selection["weights"] = np.asarray(selection["weights"])
    traffic_fit = phase2a._refit(traffic, len(traffic.y), selection, final=True)
    assert "directed_routing" not in traffic_fit.basis.controls
    assert set(base.basis.controls) == set(traffic_fit.basis.controls) | {"directed_routing"}
    for key, basis in traffic_fit.basis.controls.items():
        np.testing.assert_allclose(np.abs(basis), np.abs(base.basis.controls[key]), atol=1e-10)

    monkeypatch.setattr(dl, "load_training", lambda *_: pytest.fail("Unexpected refit"))
    flags = splits / USGS / "val_flags.npz"
    original = flags.read_bytes()
    flags.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="val_flags"):
        run.main(args + ["score"])
    flags.write_bytes(original)
    run.main(args + ["score"])
    rc.verify_validation(out, out)
    result = run.main(args + ["aggregate"])
    hydro = result[USGS]
    assert np.isfinite(hydro["retention"]["directed_routing"])
    assert "directed_routing" not in result[POWER]["retention"]
    diag = hydro["domain_diagnostics"]
    specific = diag["specific_discharge_mm_day"]
    rotation = rc.load(out / "placement_orders.json")[USGS]["rotations"][0]
    held = np.array(rotation["held"])
    assert specific["n_area_sites"] == len(held)
    assert {r["placement"] for r in specific["rows"]} == {*phase2b.LAYOUTS, "legacy_qr"}
    for row in specific["rows"]:
        d1 = next(r for r in hydro["rotations"] if r["rotation"] == 0
                  and r["placement"] == row["placement"] and r["requested_b"] == row["requested_b"])
        assert row["pooled_rmse"] == pytest.approx(.5 * d1["rmse"])
        assert np.isfinite(row["equal_site_rmse"])
    tails = diag["flow_regime_tails"]
    for label, mask in (("flood_ge_q95", flow[80:, held] >= state["q95"][held]),
                        ("low_le_q10", flow[80:, held] <= state["q10"][held])):
        group = [r for r in tails if r["regime"] == label]
        assert len(group) == 4 * len(phase2a.PERCENT)
        assert all(r["cells"] == mask.sum() > 0 and np.isfinite(r["rmse"]) for r in group)
    strata = {r["stratum"] for r in diag["quality_and_regulation_strata"] if r["cells"]}
    assert {"approved_clean", "flagged_ice_or_estimated_or_provisional"} <= strata
    assert {"regulated", "unregulated"} & strata
    for transform in ("log1p", "asinh"):
        rows = diag["transform_sensitivities"][transform]
        assert len(rows) == 4 * len(phase2a.PERCENT)
        for key in ("transformed_rmse", "equal_site_transformed_rmse", "backtransformed_naive_rmse",
                    "backtransformed_bias_corrected_rmse"):
            assert all(np.isfinite(r[key]) for r in rows)
        assert any(r["backtransformed_naive_rmse"] != r["backtransformed_bias_corrected_rmse"]
                   for r in rows)

    diag = result[POWER]["domain_diagnostics"]
    assert diag["train_negative_fraction"] == .5 and diag["train_min"] < 0 < diag["train_max"]
    check = diag["group_leakage_check"]
    assert len(check["rotations"]) == 3 and check["max_shared_groups"] == 0
    signed = diag["signed_flow_regimes"]
    assert {r["regime"] for r in signed} == {"reverse_export_lt_0", "net_import_ge_0"}
    assert all(r["cells"] == 32 and r["export_fraction"] == .5 for r in signed)
    assert all(r["pred_min"] < 0 for r in signed if r["regime"] == "reverse_export_lt_0")
    for row in signed:
        assert 0 <= row["sign_match_accuracy"] <= 1 and 0 <= row["mae"] <= row["rmse"]
    assert run.main(args + ["restart-check"]) == 0
    assert rc.load(out / "restart/restart_check.json") == {"changed_scientific_fields": 0}
    assert rc.load(out / run.RESULTS) == rc.load(out / "restart" / run.RESULTS)
    assert set(rc.load(out / "phase2b_resources.json")) == {"fit", "score", "aggregate"}


def test_feederbw_timestamped_metadata_cutoff_and_padded_ids(tmp_path):
    from datetime import date

    csv_path = tmp_path / "feeder_metadata.csv"
    csv_path.write_text(
        "feeder,date,housing_units_count,batteries_kW,PV_systems_kW,EV_chargers_kW\n"
        "1,2023-04-01,70,0.0,0.0,0.0\n"
        "1,2024-06-18,72,0.0,20.0,0.0\n"
        "1,2024-11-06,73,0.0,20.0,999.0\n"
        "2,2023-04-01,22,23.6,75.0,11.0\n",
        encoding="utf-8",
    )
    sites = prep._load_feeder_metadata(csv_path, date(2024, 6, 30))
    assert list(sites.index) == ["1", "2"]
    assert sites.loc["1", "pvsystemskw"] == "20.0"
    assert sites.loc["1", "evchargerskw"] == "0.0"  # Locked-window 999.0 upgrade excluded!
    assert prep._match_feeder_id("data/feeder_001.parquet", sites.index) == "1"
    assert prep._match_feeder_id("002.parquet", sites.index) == "2"
    graph, note = prep._feeder_graph(tmp_path, sites, pd.date_range("2023-04-01", periods=2, freq="h"),
                                     pd.Timestamp("2024-07-01"))
    assert "pre-cutoff feeder_metadata.csv asset" in note and graph.nnz > 0


def test_lamah_multidir_b_basins_hierarchy_and_epsg3035_to_wgs84(tmp_path):
    from scripts.v2 import audit_phase2b_lamah_ce as lamah_audit

    # Known LamaH-CE gauge 1 (Bangs, Rhein, Austria): EPSG:3035 (4285776, 2684573) -> ~47.273N, 9.534E
    wgs = prep._epsg3035_to_wgs84([4285776.0, 4314439.0], [2684573.0, 2662977.0])
    assert 47.20 < wgs[0, 0] < 47.35 and 9.45 < wgs[0, 1] < 9.65
    assert 47.00 < wgs[1, 0] < 47.15 and 9.85 < wgs[1, 1] < 10.00

    root = tmp_path / "lamah_ce"
    root.mkdir()
    archive_path = root / "2_LamaH-CE_daily.tar.gz"
    tables = {
        "A_basins_total_upstrm/1_attributes/Catchment_attributes.csv":
            b"ID;area_calc\n1;4668.379\n2;102.287\n",
        "A_basins_total_upstrm/1_attributes/Stream_dist.csv":
            b"ID;dist_hup\n1;136.3\n2;22.2\n",
        "B_basins_intermediate_all/1_attributes/Catchment_attributes.csv":
            b"ID;area_calc;NEXTDOWNID\n1;442.343;0\n2;102.287;1\n",
        "B_basins_intermediate_all/1_attributes/Gauge_hierarchy.csv":
            b"ID;HIERARCHY;NEXTUPID;NEXTDOWNID\n1;2;2;0\n2;1;0;1\n",
        "D_gauges/1_attributes/Gauge_attributes.csv":
            b"ID;lon;lat;degimpact\n1;4285776;2684573;s\n2;4314439;2662977;l\n",
    }
    for site in (1, 2):
        rows = ["YYYY;MM;DD;qobs;ckhs;qceq;qcol\n"]
        for day in range(18, 32):
            rows.append(f"2015;12;{day};{day * site}.0;0;0;0\n")
        tables[f"D_gauges/2_timeseries/daily/ID_{site}.csv"] = "".join(rows).encode()
    with tarfile.open(archive_path, "w:gz") as tar:
        for name, data in tables.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))

    aud = lamah_audit.audit_lamah_ce(archive_path, "2015-12-31")
    assert aud["n_directed_edges"] == 1 and aud["is_dag"] is True
    assert "Gauge_hierarchy.csv" in aud["routing_source"]
    assert aud["area_calc"]["max"] == pytest.approx(4668.379)
    assert aud["coordinates"]["n_projected_epsg3035"] == 2

    prep.main(_materialize(tmp_path, LAMAH) + ["--lamah-train-start", "2015-12-18",
                                                "--lamah-train-end", "2015-12-27"])
    train = dl.load_training(LAMAH, tmp_path / "splits")
    assert list(train.site_ids) == ["1", "2"]
    assert train.metadata["drainage_area_km2"] == pytest.approx([4668.379, 102.287])
    assert train.metadata["coords_crs"] == "EPSG:3035->EPSG:4326"
    assert train.coords is not None and 47.0 < train.coords[0, 0] < 47.4
    assert train.W_phys_directed.nnz == 1 and 0 < train.W_phys_directed[1, 0] < 1


def test_feederbw_string_utc_single_rowgroup_and_weather_feeder_col(tmp_path):
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")

    root = tmp_path / "feederbw"
    root.mkdir()
    (root / "feeder_metadata.csv").write_text(
        "feeder,date,PV_systems_kW\n1,2023-04-01,10.0\n2,2023-04-01,25.0\n",
        encoding="utf-8",
    )
    stamps = pd.date_range("2024-01-01", periods=72, freq="h")
    dates, locked = stamps[:48], stamps[48]
    ts_str = [t.strftime("%Y-%m-%d %H:%M:%S") for t in stamps]
    # Long multi-feeder weather_data.parquet ordered by feeder in a SINGLE straddling row group
    w_rows = {
        "feeder": [1] * 72 + [2] * 72,
        "timestamp_UTC": ts_str * 2,
        "air_temperature_C": [5.0] * 24 + [999.0] * 48 + [12.0] * 24 + [-999.0] * 48,
    }
    pq.write_table(pa.table(w_rows), root / "weather_data.parquet")

    with zipfile.ZipFile(root / "feeder_measurement_data_001-040.zip", "w") as zf:
        for fid, sign in ((1, -4.0), (2, 6.0)):
            p = [sign if i % 2 else 3.0 for i in range(48)] + [999999.0] * 24
            s = [abs(x) + 1.0 for x in p]
            buf = io.BytesIO()
            pq.write_table(pa.table({
                "feeder": [fid] * 72,
                "timestamp_UTC": ts_str,
                "active_power_kW": p,
                "apparent_power_kVA": s,
            }), buf)
            pf = pq.ParquetFile(buf)
            frame = prep._parquet_window(pf, dates, allow_straddling=True)
            assert len(frame) == len(dates) > 0
            assert frame.index.max() < locked
            zf.writestr(f"feeder_measurement_data_001-040/feeder_{fid:03d}.parquet", buf.getvalue())

    args = _materialize(tmp_path, POWER, APPARENT) + [
        "--feederbw-train-start", "2024-01-01", "--feederbw-train-end", "2024-01-01",
        "--feederbw-val-end", "2024-01-02",
    ]
    with pytest.raises(ValueError, match="straddles the locked cutoff"):
        prep.main(args)
    prep.main(args + ["--allow-straddling-row-groups"])
    tr_p = dl.load_training(POWER, tmp_path / "splits")
    va_p = dl.load_validation(POWER, tmp_path / "splits")
    assert list(tr_p.site_ids) == ["1", "2"]
    assert "train-window weather_data.parquet" in tr_p.metadata["graph"]
    assert tr_p.metadata["row_group_cutoff_isolation"] == "stream_filtered_before_aggregation_locked_discarded"
    assert tr_p.metadata["locked_length"] == (
        "Unknown; single-row-group Parquet batches stream-filtered at < locked UTC prior to aggregation"
    )
    assert float(np.nanmax(va_p.y)) < 100.0  # Locked 999999.0 strictly excluded!
