"""Offline regressions for matched D4 fits, historical controls and resource sizing."""
import gzip
import io
import json
from pathlib import PurePosixPath
import tarfile
from types import SimpleNamespace
import zipfile

import numpy as np
import pandas as pd
import pytest
import torch

from scripts.v2 import benchmark_phase2c_d4_and_l2 as bench
from scripts.v2 import materialize_phase2c_controls as prep
from scripts.v2 import run_phase2c_l0_controls as run
from sensingcompress.v2 import data_loading as dl, receipts, transformer_d4 as d4


@pytest.fixture
def series():
    threads = torch.get_num_threads()
    torch.set_num_threads(1)
    rng = np.random.default_rng(77)
    y = rng.normal(size=(183, 7))
    y[rng.random(y.shape) < .1] = np.nan
    graph = np.zeros((7, 7))
    graph[np.arange(5), np.arange(1, 6)] = 1
    graph += graph.T
    lap = np.diag(graph.sum(1)) - graph
    yield SimpleNamespace(y=y, mask=np.isfinite(y)), np.zeros(7), np.ones(7), lap, np.array([0, 5])
    torch.set_num_threads(threads)


def test_k_hop_softmax_support_and_causality(series, monkeypatch):
    train, mu, sd, lap, sites = series
    model = d4.CausalGraphTemporalTransformer(lap, sites, d4.TOPOLOGY_CONSTRAINED, k_hops=2)
    expected = torch.tensor([[1, 0]] * 3 + [[0, 1]] * 3 + [[1, 1]], dtype=torch.bool)
    assert torch.equal(model.support_mask, expected)
    assert model.constrained_target_fraction == 6/7 and model.mean_allowed_fraction == 8/14
    assert isinstance(model.constrained_target_fraction, float)
    seen = []
    linear = torch.nn.functional.linear

    def capture(signal, weight, bias=None):
        if weight.shape == expected.shape:
            seen.append(weight.detach())
        return linear(signal, weight, bias)

    monkeypatch.setattr(torch.nn.functional, "linear", capture)
    z = torch.tensor(train.y, dtype=torch.float32)
    live = torch.tensor(train.mask)
    with torch.no_grad():
        # A learned score cannot overcome the hard mask.
        model.spatial[~expected] = 1000.
        pred = model(z, live)
        w, = seen
        assert (w[~expected] == 0).all() and (w[expected] > 0).all()
        torch.testing.assert_close(w.sum(1), torch.ones(7))
        z[91:], live[91:] = -123., True
        torch.testing.assert_close(model(z, live)[:91], pred[:91], rtol=0, atol=0)
    near = d4.CausalGraphTemporalTransformer(lap, sites, d4.TOPOLOGY_CONSTRAINED, k_hops=1)
    assert near.support_mask.all(1).nonzero().flatten().tolist() == [2, 3, 6]


def test_full_window_seed_chronology_and_restored_weights(series):
    train, mu, sd, lap, sites = series
    variant = d4.TOPOLOGY_CONSTRAINED
    args = (train.y, train.mask, mu, sd, lap, sites, variant)
    options = dict(max_train_rows=None, val_fraction=.2, batch_size=17, history=3, width=6,
                   k_hops=1, epochs=8, patience=2, weight_decay=.0001)
    predictions = []
    for seed in (30, 30, 31):
        state, meta = d4.fit_d4(*args, seed=seed, **options)
        assert (meta["training_rows"], meta["es_rows"]) == (144, 36)
        assert meta["cuda_peak_mb"] == 0. and meta["constrained_target_fraction"] == 4/7
        assert 1 <= meta["best_epoch"] <= meta["epochs"] <= 8
        assert (state["history"], state["width"], state["k_hops"], state["seed"]) == (3, 6, 1, seed)
        model = d4.CausalGraphTemporalTransformer(lap, sites, variant, 3, 6, 1, seed)
        model.load_state_dict(state["weights"])
        z, valid = torch.tensor(train.y).float(), torch.tensor(train.mask)
        with torch.no_grad():
            residual = (model(z, valid) - z)[-36:]
        scored = valid[-36:].clone()
        scored[:, sites] = False
        assert meta["best_es_loss"] == pytest.approx(residual[scored].square().mean().item(), rel=1e-5)
        pred, _ = d4.score_d4(state, *args, nonnegative=False)
        predictions.append(pred)
    np.testing.assert_array_equal(predictions[0], predictions[1])
    assert not np.allclose(predictions[0][:, 1:5], predictions[2][:, 1:5])
    _, plateau = d4.fit_d4(*args, **options, lr=0.)
    assert plateau["best_epoch"] == 1 and plateau["epochs"] == 3
    # The held-out suffix can change validation loss but cannot update an epoch's weights.
    changed = train.y.copy()
    changed[-36:, 1:5] += 1000.
    one = {**options, "epochs": 1}
    first, original = d4.fit_d4(*args, **one)
    second, altered = d4.fit_d4(changed, *args[1:], **one)
    assert altered["best_es_loss"] > original["best_es_loss"]
    for key, value in first["weights"].items():
        assert torch.equal(value, second["weights"][key])


def test_legacy_smoke_and_checkpoint_predictions(series):
    train, mu, sd, lap, sites = series
    assert d4.SEED == 20261222
    assert d4.D4_NAMES == ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only",
                           "D4_spatial_only_no_history")
    assert d4.D4_ALL_NAMES == d4.D4_NAMES + ("D4_topology_constrained",)
    fits = d4.fit_smoke(train, mu, sd, lap, sites, [2], 1)
    assert [r["model"] for r in fits] == list(d4.D4_NAMES)
    assert all(r["training_rows"] == 128 and r["seed"] == d4.SEED for r in fits)
    # One historical epoch used AdamW defaults and the post-initialization RNG state.
    torch.manual_seed(d4.SEED)
    model = d4.CausalGraphTemporalTransformer(lap, sites)
    opt = torch.optim.AdamW(model.parameters(), lr=.001)
    idx = torch.linspace(4, len(train.y) - 1, 128).round().long()
    z = torch.tensor(np.nan_to_num(train.y)).float()
    mask = torch.tensor(train.mask)
    windows = model.windows(z, mask, idx)
    scored = mask[idx]
    scored[:, sites] = False
    for rows in torch.randperm(128).split(64):
        loss = ((model.decode(windows[rows]) - z[idx[rows]]).square() * scored[rows]).sum()
        opt.zero_grad(set_to_none=True)
        (loss / scored[rows].sum()).backward()
        opt.step()
    args = train.y, train.mask, mu, sd, lap, sites, "D4_full"
    state, meta = d4.fit_d4(*args, epochs=1)
    for key, value in model.state_dict().items():
        assert torch.equal(state["weights"][key], value)
        assert torch.equal(fits[0]["state"]["weights"][key], value)
    old = {k: state[k] for k in ("weights", "tail", "tail_mask")}
    np.testing.assert_array_equal(d4.score_d4(old, *args)[0], d4.score_d4(state, *args)[0])
    assert meta["training_rows"] == 128


@pytest.mark.parametrize("key,value", [("epochs", 0), ("batch_size", -1)])
def test_nonpositive_d4_settings_rejected_before_fit(series, tmp_path, key, value):
    train, mu, sd, lap, sites = series
    options = {key: value}
    with pytest.raises(ValueError, match=key):
        d4.fit_d4(train.y, train.mask, mu, sd, lap, sites, "D4_full", **options)
    with pytest.raises(ValueError, match=key):
        d4.fit_d4_suite(train, mu, sd, lap, sites, [], **options)
    with pytest.raises(ValueError, match=key):
        bench.main(["--mode", "d4-canary", "--out-dir", str(tmp_path), "--synthetic-n", "7",
                    "--" + key.replace("_", "-"), str(value)])


def test_common_minutes_and_training_diagnostics():
    stamps = pd.date_range("2024-10-31 20:00", periods=300, freq="min")
    dates = stamps[:240:60]
    p = np.repeat([-2., 4., 8., 2., 1e6], 60)
    p[90:120] = -4.
    p[120:128] = np.nan
    s = np.abs(np.nan_to_num(p)) + 1
    s[128:136] = -1.
    s[180:195] = np.nan
    q = np.abs(p) * .5
    q[180:] = 1e6
    frame = pd.DataFrame({"active_power_kW": p, "apparent_power_kVA": s,
                          prep.REACTIVE: q, prep.VOLTAGE: np.arange(300.)}, index=stamps)
    values, volts, intensity, cancel = prep._minutes(frame, dates, dates[3], .75, stamps[::15])
    np.testing.assert_allclose(values, [[-2, 2, 2, 3], [0, 0, 4, 5], [np.nan]*4, [2, 2, 2, 3]])
    assert intensity == .5 and cancel == 2.
    assert np.isnan(volts[12:]).all()


def test_voltage_overlap_and_anonymous_connected_components():
    v = 230. + np.sin(np.arange(601) / 13.)
    traces = np.stack([v, v + .1, v + .2, v + 1., v.copy(), v.copy(), v[::-1]])
    traces[4, :102] = np.nan
    traces[5, :101] = np.nan
    groups, stats = prep.voltage_groups(traces)
    assert groups == ["vg_000", "vg_000", "vg_000", "vg_001", "vg_002", "vg_000", "vg_003"]
    assert stats == dict(n_groups=4, n_multi_feeder_groups=1, max_group_size=4)


def _run_controls(splits, out):
    result = run.main(["--splits-root", str(splits), "--out-dir", str(out),
                       "--n-rewire-seeds", "1", "--n-random-seeds", "1"])
    assert receipts.load(out / "restart/restart_check.json")["changed_scientific_fields"] == 0
    return result


def _canary(splits, out, panel):
    bench.main(["--mode", "d4-canary", "--out-dir", str(out), "--splits-root", str(splits),
                "--panel", panel, "--device", "cpu", "--epochs", "1"])
    return receipts.load(out / "d4_canary_benchmark.json")


def _feeder_cache(root, *, n=4, train_hours=168, constant_magnitude=False, voltage_change=None):
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    root.mkdir(exist_ok=True)
    ids = np.arange(1, n + 1)
    (root / "feeder_metadata.csv").write_text(
        "feeder,date\n" + "".join(f"{i},2024-10-01\n" for i in ids))
    hours = pd.date_range(end="2024-11-01 23:00", periods=train_hours + 48, freq="h")
    stamps = pd.date_range(hours[0], periods=60 * len(hours), freq="min")
    minute = np.arange(len(stamps))
    with zipfile.ZipFile(root / f"feeder_measurement_data_001-{n:03d}.zip", "w") as archive:
        for i in ids:
            p = np.where(minute % 120 >= 90, -2., 2.)
            if not constant_magnitude:
                # Vary the magnitude on unidirectional hours, keeping cancellation exact.
                p += (minute % 120 < 60) * ((minute // 120 + i) % 3)
                p[(minute // 120) % 2 == 1] *= -1
            p[120:137] = np.nan
            p[(train_hours + 24)*60:] = 1.e6
            v = 230 + np.sin(minute / 120) + max(0, i - 2)
            if i == 2 and voltage_change is not None:
                v[voltage_change*60:] += 10
            v[train_hours*60:] += 10 * i
            buf = io.BytesIO()
            pq.write_table(pa.table(dict(timestamp_UTC=stamps, active_power_kW=p, apparent_power_kVA=np.abs(p)+2,
                                         voltage_one_phase_V=v, reactive_power_kVar=np.abs(p)*.25)), buf)
            archive.writestr(f"feeder_{i:03d}.parquet", buf.getvalue())
    weather = np.repeat(2. * ids, len(hours))
    pq.write_table(pa.table(dict(timestamp_UTC=np.tile(hours, n), feeder=np.repeat(ids, len(hours)),
                                 temperature=weather)), root / "weather_data.parquet")
    return hours


def test_feederbw_paired_panels_and_origin_weather(tmp_path):
    root, splits = tmp_path / "feederbw", tmp_path / "splits"
    hours = _feeder_cache(root)
    import pyarrow as pa
    import pyarrow.parquet as pq

    args = ["--task", "feederbw-4ch", "--data-root", str(tmp_path), "--splits-root", str(splits),
            "--feederbw-train-start", "2024-10-24", "--feederbw-train-end", "2024-10-30"]
    with pytest.raises(SystemExit):
        prep.main(args + ["--feederbw-val-end", "2024-11-01"])

    def materialize():
        prep.main(args)
        weather_graphs = receipts.load(splits / "origin_weather_graphs.json")
        assert weather_graphs["site_ids"] == ["1", "2", "3", "4"]
        manifest = receipts.load(splits / "manifest_phase2c_feederbw4ch.json")
        assert manifest["sha256"]["origin_weather_graphs.json"] == receipts.digest(splits / "origin_weather_graphs.json")
        return weather_graphs["origins"]

    original = materialize()
    assert sorted(map(int, original)) == [42, 84, 96, 108, 120, 132, 144, 156]
    first, last = "42", "156"
    assert original[first]["edges"]
    path = root / "weather_data.parquet"
    weather = pq.read_table(path).to_pandas()
    weather.loc[int(first):len(hours) - 1, "temperature"] = 100.
    pq.write_table(pa.Table.from_pandas(weather), path)
    changed = materialize()
    assert original[first] == changed[first] and original[last] != changed[last]
    receipts.verify_splits(splits, prep.FEEDER, ("meta", "train", "val"),
                           splits / "manifest_phase2c_feederbw4ch.json")
    for i, panel in enumerate(prep.FEEDER):
        with np.load(splits / panel / "meta.npz") as data:
            meta = json.loads(data["metadata_json"].item())
            assert data["nonnegative"].item() == (i != 0)
            assert data["unit"].item() == ("kVA" if i == 3 else "kW")
            assert data["n_test_locked"] == -1 and meta["status"] == "DEV_ONLY"
            assert meta["voltage_group_ids"] == ["vg_000", "vg_000", "vg_001", "vg_002"]
            assert meta["voltage_grouping_cutoff_utc"] == hours[int(first)].isoformat()
            assert meta["n_groups"] == 3 and meta["reactive_intensity"] == [.25]*4
            assert meta["within_hour_cancellation"] == pytest.approx([2 * 84 / 167]*4)
    for window in ("train", "val"):
        values, masks = [], []
        for panel in prep.FEEDER:
            with np.load(splits / panel / f"{window}.npz") as data:
                values.append(data[f"Y_{window}_raw"])
                masks.append(data[f"mask_{window}"])
                assert data[f"dates_{window}_ns"].max() < pd.Timestamp("2024-11-01").value
        assert all(np.array_equal(m, masks[0]) for m in masks)
        p, abs_mean, mean_abs, s = [v[masks[0]] for v in values]
        np.testing.assert_array_equal(abs_mean, np.abs(p))
        assert (p < 0).any() and (p > 0).any()
        assert (abs_mean <= mean_abs).all() and (abs_mean < mean_abs).any()
        assert (abs_mean == mean_abs).any() and (s == mean_abs + 2).all()
        assert all(np.all(np.nanstd(v, axis=0) > 0) for v in values)
    out = tmp_path / "controls"
    results = _run_controls(splits, out)
    assert set(results) == set(prep.FEEDER)
    for panel, scored in results.items():
        assert scored["parameters"]["replay_graph_mode"] == "origin_specific_strict"
        assert scored["q3"]["point_forecasts"]
        result = _canary(splits, tmp_path, panel)
        assert result["panel"] == panel and len(result["per_seed"]) == 18
        assert (0 in result["sentinels"]) == (1 in result["sentinels"])
    (splits / "origin_weather_graphs.json").write_text("{}")
    with pytest.raises(ValueError, match="SHA-256 mismatch for origin_weather_graphs.json"):
        run.main(["--splits-root", str(splits), "--out-dir", str(out), "--stage", "fit"])


def test_feederbw_future_voltage_leaves_groups_sentinels_and_forecasts_unchanged(tmp_path, monkeypatch):
    splits, out = tmp_path / "splits", tmp_path / "out"

    def fit(change_hour):
        hours = _feeder_cache(tmp_path / "feederbw", n=20, train_hours=300, voltage_change=change_hour)
        # The production CLI rounds windows to days. Reproduce the audit's 300-hour calendar.
        monkeypatch.setattr(prep.base, "_calendar", lambda *_: (hours[:300], hours[300:324]))
        prep.main(["--task", "feederbw-4ch", "--data-root", str(tmp_path), "--splits-root", str(splits),
                   "--feederbw-train-end", "2024-10-30"])
        panel = prep.FEEDER[0]
        run.main(["--splits-root", str(splits), "--panels", panel, "--stage", "fit", "--out-dir", str(out)])
        meta = run._training(panel, splits).metadata
        assert meta["n_groups"] == 19 and meta["voltage_grouping_cutoff_utc"] == hours[75].isoformat()
        rotations = receipts.load(out / "placement_orders.json")[panel]["rotations"]
        forecast = receipts.load(out / "forecast_arrays.json")[panel]
        origins = [forecast["warmup"], *forecast["origins"]]
        assert [o["fit_end"] for o in origins] == [150, 171, 192, 214, 235, 257, 278]
        assert all(o["weather_stop"] == o["fit_end"] for o in origins)
        return meta["voltage_group_ids"], [r["held"] for r in rotations], forecast

    # The audit perturbed hour 225 onward. Also test the very first excluded hour.
    assert fit(None) == fit(225) == fit(75)


def test_constant_feederbw_channels_are_unestimable_without_stopping_batch(tmp_path):
    splits = tmp_path / "splits"
    _feeder_cache(tmp_path / "feederbw", constant_magnitude=True)
    prep.main(["--task", "feederbw-4ch", "--data-root", str(tmp_path), "--splits-root", str(splits),
               "--feederbw-train-start", "2024-10-24", "--feederbw-train-end", "2024-10-30"])
    results = _run_controls(splits, tmp_path / "controls")
    assert all(results[p]["q3"]["point_forecasts"] for p in prep.FEEDER[:2])
    for panel in prep.FEEDER[2:]:
        for report in (results[panel], _canary(splits, tmp_path, panel)):
            assert report["status"] == "unestimable_insufficient_supported_variation"
            assert report["n_supported"] == 0 and report["reason"]


def _check_clean_scores(splits, out, panels, path, key):
    results = _run_controls(splits, out)
    assert set(results) == set(panels)
    designs = receipts.load(out / "placement_orders.json")
    with np.load(path) as data:
        clean = data[key]
    for panel in panels:
        result = results[panel]
        held = [r["held"] for r in designs[panel]["rotations"]]
        counts = [int(clean[:, sites].sum()) for sites in held]
        matched = result["matched_qc_clean_rotations"]
        assert matched and result["matched_qc_clean_summary"]
        for row, native in zip(matched, result["rotations"], strict=True):
            assert all(row[k] == native[k] for k in ("rotation", "placement", "requested_b"))
            assert row["cells"] == counts[row["rotation"]] <= native["cells"]
        assert all(row["cells"] == sum(counts) for row in result["matched_qc_clean_summary"])
        if panel == prep.LAMAH[1]:
            assert result["matched_qc_clean_summary"] == result["rotation_summary"]
        else:
            assert any(r["cells"] > c["cells"] for r, c in zip(result["rotations"], matched))
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match=path.name):
        run.main(["--splits-root", str(splits), "--out-dir", str(out), "--stage", "score"])


@pytest.mark.parametrize("packed", [True, False])
def test_lamah_cutoff_qc_and_separate_gap_inventory(tmp_path, packed):
    splits = tmp_path / "splits"
    gap_path = "G_appendix/Original_gaps.csv"
    files = {
        "A_basins_total_upstrm/1_attributes/Catchment_attributes.csv": "ID;area_calc\n1;100\n2;200\n",
        "B_basins_intermediate_all/1_attributes/Gauge_hierarchy.csv": "ID;NEXTDOWNID\n1;2\n2;3\n3;0\n",
        "D_gauges/1_attributes/Gauge_attributes.csv": "ID;degimpact;gaps_pre\n1;x;777\n2;u;888\n",
        gap_path: ("ID;YYYY;MM;DD;hours\n1;2014;12;31;3\n2;2015;01;03;8\n2;2016;01;01;2\n"),
        "G_appendix/README.txt": "Original source notes\n",
    }
    for site in (1, 2, 3):
        rows = ["YYYY;MM;DD;qobs;ckhs;qceq;qcol\n"]
        for i, day in enumerate(pd.date_range("2011-01-01", "2015-12-31")):
            if site == 2 and day == pd.Timestamp("2015-12-31"):
                break
            value = -999 if i == 4 else (i + 1) * site
            eq = int(site == 1 and i in (0, 1, 1461))
            outlier = "1" if site <= 2 and i in (1, 1462) else ""
            rows.append(f"{day:%Y;%m;%d};{value};0;{eq};{outlier}\n")
        rows.append("2016;01;01;999999;0;1;1\n")
        files[f"D_gauges/2_timeseries/daily/ID_{site}.csv"] = "".join(rows)
    if packed:
        archive = tmp_path / "2_LamaH-CE_daily.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for name, data in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(data.encode())
                tar.addfile(member, io.BytesIO(data.encode()))
    else:
        archive = tmp_path / "extracted"
        for name, data in files.items():
            path = archive / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf-8")
    args = ["--task", "lamah-qc", "--archive", str(archive), "--splits-root", str(splits)]
    with pytest.raises(SystemExit):
        prep.main(args + ["--lamah-val-end", "2016-01-01"])
    prep.main(args)
    audit = receipts.load(splits / "lamah_qc_audit.json")
    assert audit["per_gauge"]["1"]["train"] == dict(qceq=2, qcol=1, either=2)
    assert audit["global_counts"] == dict(train=dict(qceq=2, qcol=2, either=3),
                                          val=dict(qceq=1, qcol=2, either=3))
    gaps = {item["path"]: item for item in audit["gap_members"]}
    assert gaps[gap_path]["counts"] == dict(before_train=0, train=1, val=1)
    assert gaps[gap_path]["n_at_most_6h"] == 1 and gaps[gap_path]["last"] == "2015-01-03"
    assert gaps["G_appendix/README.txt"]["status"] == "inventory_only"
    published, strict = [splits / panel for panel in prep.LAMAH]
    for folder in (published, strict):
        with np.load(folder / "meta.npz") as data:
            meta = json.loads(data["metadata_json"].item())
            assert meta["degimpact_policy"] == "retrospective_diagnostic_only_never_prospective"
            assert meta["degimpact"] == ["x", "u", None] and meta["drainage_area_km2"] == [100., 200., None]
            assert data["site_ids"].tolist() == ["1", "2", "3"]
    with np.load(published / "train.npz") as raw, np.load(strict / "train.npz") as qc:
        assert raw["mask_train"][:2].all() and not raw["mask_train"][4].any()
        np.testing.assert_array_equal(np.isnan(qc["Y_train_raw"][:2]), [[True, False, False], [True, True, False]])
    with np.load(strict / "val.npz") as qc, np.load(strict / "val_qc_mask.npz") as flags:
        assert qc["dates_val_ns"][-1] == pd.Timestamp("2015-12-31").value
        np.testing.assert_array_equal(qc["mask_val"], flags["val_qc_mask"])
        np.testing.assert_array_equal(qc["mask_val"][:2], [[False, True, True], [False, False, True]])
        assert not qc["mask_val"][-1, 1]
    receipts.verify_splits(splits, prep.LAMAH, ("meta", "train", "val"),
                           splits / "manifest_phase2c_lamah_qc.json")
    if packed:
        _check_clean_scores(splits, tmp_path / "out", prep.LAMAH, strict / "val_qc_mask.npz", "val_qc_mask")


def test_lamah_does_not_consume_post_cutoff_discharge():
    prefix = b"YYYY;MM;DD;qobs;qceq;qcol\n2015;12;30;1;0;1\n2016;1;1;"
    stream = io.BytesIO(prefix + b"DO_NOT_READ;1;1\n")
    prep._daily(stream, pd.Timestamp("2015-12-30").date(), pd.Timestamp("2015-12-31").date())
    assert stream.tell() == len(prefix)


def test_lamah_gap_cutoff_reads_only_the_date_prefix():
    args = tuple(pd.Timestamp(day).date() for day in ("2011-01-01", "2015-01-01", "2015-12-31"))
    path = PurePosixPath("Original_gaps.csv")
    prefix = b"date;duration_h\n2014-12-31;3\n2015-12-31;8\n2016-01-01;"
    stream = io.BytesIO(prefix + b"999999\n")
    result = prep._gap_summary(path, stream, *args)
    assert stream.tell() == len(prefix)
    assert result["n_records"] == 2 and result["n_at_most_6h"] == 1

    # A later gauge can still contain historical records.
    stream = io.BytesIO(b"ID;YYYY;MM;DD;hours\n1;2016;1;1;\xff\n2;2014;12;31;6\n")
    result = prep._gap_summary(path, stream, *args)
    assert result["post_cutoff_payload_parsed"] is False
    assert result["counts"] == dict(before_train=0, train=1, val=0)
    assert result["n_at_most_6h"] == 1


def test_usgs_uses_deterministic_resolver_in_separate_root(tmp_path):
    root, splits = tmp_path / "usgs_huc05_l0", tmp_path / "v2_splits_phase2c_usgs_det"
    (root / "daily_by_site").mkdir(parents=True)
    ids = ["A", "B", "C"]
    receipts.write(root / "cutoff_cohort.json", ids)
    receipts.write(root / "nldi_topology.json", {"edges": [["A", "B"], ["B", "C"]]})
    with gzip.open(root / "monitoring_locations.json.gz", "wt") as out:
        json.dump(dict(data=[dict(id=s, lat=39. + j, lon=-81.) for j, s in enumerate(ids)]), out)
    for j, site in enumerate(ids):
        rows = [[day.date().isoformat(), (i + j) % 11, "ft^3/s", "Approved", []]
                for i, day in enumerate(pd.date_range("2021-11-01", "2021-12-31"))]
        rows.extend([["2022-01-01", 10., "ft^3/s", "Approved", []],
                     ["2022-01-01", 100., "ft^3/s", "Provisional", []],
                     ["2022-01-01", 20., "ft^3/s", "Approved", []],
                     ["2022-01-02", 16., "ft^3/s", "Approved", ["ICE"]]])
        with gzip.open(root / f"daily_by_site/{site}.json.gz", "wt") as out:
            json.dump(dict(data=rows), out)
    args = ["--task", "usgs-det", "--data-root", str(tmp_path), "--usgs-train-start", "2021-11-01",
            "--usgs-val-end", "2022-01-02", "--splits-root"]
    receipts.write(tmp_path / "manifest_phase2b.json", {})
    with pytest.raises(SystemExit):
        prep.main(args + [str(tmp_path)])
    prep.main(args + [str(splits)])
    assert receipts.load(tmp_path / "manifest_phase2b.json") == {}
    assert dl.load_validation(dl.PHASE2B[0], splits).y[0, 0] == pytest.approx(15 * .028316846592)
    receipts.verify_splits(splits, dl.PHASE2B[:1], ("meta", "train", "val", "val_flags"),
                           splits / "manifest_phase2c_usgs_det.json")
    _check_clean_scores(splits, tmp_path / "out", dl.PHASE2B[:1],
                        splits / dl.PHASE2B[0] / "val_flags.npz", "approved_clean_mask")


@pytest.mark.parametrize("version", [1, 2])
def test_linux_available_bytes_uses_nested_job_and_parent_limits(tmp_path, version):
    proc, cgroup = tmp_path / "proc", tmp_path / "cgroup"
    (proc / "self").mkdir(parents=True)
    (proc / "meminfo").write_text("MemAvailable: 64 kB\n")
    if version == 2:
        record, root = "0::/job/step", cgroup
        limit, usage = "memory.max", "memory.current"
    else:
        record, root = "5:cpu:/other\n4:memory:/job/step", cgroup / "memory"
        limit, usage = "memory.limit_in_bytes", "memory.usage_in_bytes"
    (proc / "self/cgroup").write_text(record + "\n")
    step = root / "job/step"
    step.mkdir(parents=True)
    (root / limit).write_text("max" if version == 2 else "9223372036854771712")
    (step.parent / limit).write_text("40000")
    (step.parent / usage).write_text("20000")
    (step / limit).write_text("30000")
    (step / usage).write_text("1000")
    assert bench._linux_available_bytes(proc, cgroup) == 20000
    (step / limit).write_text("12000")
    assert bench._linux_available_bytes(proc, cgroup) == 11000
    (proc / "meminfo").write_text("MemAvailable: 5 kB\n")
    assert bench._linux_available_bytes(proc, cgroup) == 5 * 1024


def test_cpu_canary_and_guarded_l2_benchmark(tmp_path):
    bench.main(["--mode", "both", "--out-dir", str(tmp_path), "--synthetic-n", "60",
                "--epochs", "1", "--device", "cpu", "--sizes", "50,100,17000",
                "--max-ram-gb", "0.1"])
    report = receipts.load(tmp_path / "d4_canary_benchmark.json")
    assert report["budget"] == 12 and set(report["retained"]).isdisjoint(report["sentinels"])
    assert report["wall_seconds"] > 0 and report["peak_rss_mb"] > 0 and report["cuda_peak_mb"] == 0
    assert report["projected_gpu_hours"] == {"180": None, "540": None}
    proj = report["projected_device_hours"]
    assert proj["540"] == pytest.approx(3 * proj["180"]) and proj["180"] > 0
    assert set(report["baselines"]) == {"D1", "D3"}
    assert len(report["per_seed"]) == 18
    assert {r["model"] for r in report["summary"]} == set(d4.D4_ALL_NAMES)
    cells = {r["n_cells"] for r in report["per_seed"] + list(report["baselines"].values())}
    assert len(cells) == 1 and min(cells) > 0
    for summary in report["summary"]:
        rows = [r for r in report["per_seed"] if r["model"] == summary["model"]]
        assert [r["seed"] for r in rows] == [20261222, 20261223, 20261224]
        assert all(r["training_rows"] + r["es_rows"] == report["train_rows"] - 4 for r in rows)
        rmse = [r["rmse"] for r in rows]
        assert summary["mean_rmse"] == pytest.approx(np.mean(rmse))
        assert summary["std_rmse"] == pytest.approx(np.std(rmse))
        assert summary["mean_train_seconds"] > 0 and summary["mean_latency_ms"] > 0
        assert summary["max_cuda_peak_mb"] == 0
    rows = receipts.load(tmp_path / "l2_memory_benchmark.json")["rows"]
    assert [row["n"] for row in rows] == [50, 100, 17000]
    for row in rows[:2]:
        assert row["status"] == "ok" and row["wall_seconds"] > 0 and row["peak_rss_mb"] > 0
        assert set(row["stages"]) == {"covariance", "cholesky", "schur_placement", "eigh", "eigsh", "graph"}
        assert row["max_abs_eigenvalue_error"] < 1e-6
    assert rows[-1]["status"] == "skipped" and rows[-1]["reason"] == "max_ram_gb"
    assert rows[-1]["theoretical_bytes"] == 3 * 17000**2 * 8
