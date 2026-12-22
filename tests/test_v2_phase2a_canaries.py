"""Synthetic controls for the Phase 2A development panels and canary stages."""
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from scripts.v2 import materialize_phase2a_canaries as prep
from scripts.v2 import run_phase2a_canaries as run
from sensingcompress.v2 import data_loading as dl, receipts
from sensingcompress.v2 import placement as pl, representation as rep


def test_webtris_filters_dates_before_parsing_values(monkeypatch):
    report = (b"x,Report Date,x,Time Interval,x,Total Volume,site_id\n"
              b"x,2024-03-04,unparseable locked row\n"
              b"x,2024-02-12,x,0,x,17,4\n"
              b"x,2024-02-11,x,95,x,6,4\n"
              b"x,2024-02-11,x,95,x,3,4\n")
    monkeypatch.setattr(prep.gzip, "open", lambda _: io.BytesIO(report))

    def window(day):
        return prep._webtris_window({4: "fake"}, [4], pd.date_range(day, periods=96, freq="15min"))

    assert window("2024-02-11")[-1, 0] == 9
    assert window("2024-02-12")[0, 0] == 17
    with pytest.raises(ValueError, match="outside development"):
        window("2024-03-04")
    y = np.tile(np.arange(10.)[:, None], (1, 4))
    y[7:, 0], y[6:, 1], y[:, 2], y[:, 3] = np.nan, np.nan, 2., y[:, 3] * 1e-13
    np.testing.assert_array_equal(prep.eligible(y, .70), [True, False, False, False])


def test_pems_calendar_and_quality(monkeypatch):
    def read(path, **kwargs):
        assert path == Path("fake/pems/d04_text_station_5min_2026_05_03.txt.gz")
        assert kwargs["usecols"] == [0, 1, 7, 8, 9]
        return pd.DataFrame([["05/03/2026 23:55:00", 2, 1, 100, 11],
                             ["05/03/2026 00:00:00", 1, 0, 100, 7],
                             ["05/03/2026 00:05:00", 2, 5, 90, 8]])

    monkeypatch.setattr(pd, "read_csv", read)
    dates = pd.date_range("2026-05-03", periods=288, freq="5min")
    pub, obs = prep._pems_window([1, 2], dates, Path("fake"))
    assert np.isfinite(pub).sum() == 3 and np.isfinite(obs).sum() == 1
    assert pub[0, 0] == 7 and pub[1, 1] == 8 and obs[-1, 1] == 11
    with pytest.raises(ValueError, match="outside development"):
        prep._pems_window([1, 2], dates + pd.Timedelta(days=1), Path("fake"))


def test_pems_directed_mainline_and_interchange_links():
    sites = pd.DataFrame(dict(ID=range(6), Fwy=[101]*4 + [80]*2, Dir=list("NNSSWW"),
                              Abs_PM=[1, 2]*3, Latitude=37., Longitude=[0, .01, 0, .01, .006, .08]))
    w = prep.pems_graph(sites).toarray()
    assert w[0, 1] > 0 and w[1, 0] == 0
    assert w[3, 2] > 0 and w[2, 3] == 0 and w[0, 2] == 0
    assert w[5, 4] > 0 and w[4, 5] == 0
    assert w[0, 4] == w[4, 0] > 0 and w[0, 5] == w[5, 0] == 0


def test_materialize_subset_preserves_round2_and_freezes_ids(tmp_path, monkeypatch):
    root, raw = tmp_path / "splits", tmp_path / "fake"
    root.mkdir()
    old = root / "manifest.json"
    old.write_text('{"round2_audits_sha256":"original","sha256":{}}', encoding="utf-8")
    before = old.read_bytes()

    def inventory(path, **kwargs):
        assert path == raw / "pems/d04_text_meta_2026_04_08.txt"
        return pd.DataFrame(dict(ID=[3, 1, 2], Fwy=101, Type="ML", Dir="N", Abs_PM=[3, 1, 2],
                                 Latitude=37., Longitude=[.03, .01, .02]))

    def window(ids, dates, data_root):
        assert data_root == raw
        training = dates[0] == pd.Timestamp("2026-04-13")
        assert list(ids) == ([1, 2, 3] if training else [1, 2])
        assert dates[-1].date().isoformat() == ("2026-04-26" if training else "2026-05-03")
        pub = np.tile(np.arange(len(dates), dtype=float)[:, None], (1, len(ids)))
        obs = pub.copy()
        if training:
            pub[:, 2] = 1.
            obs[:, 0] = np.nan
        return pub, obs

    monkeypatch.setattr(pd, "read_csv", inventory)
    monkeypatch.setattr(prep, "_pems_window", window)
    monkeypatch.setattr(prep, "webtris", lambda *_: pytest.fail("Unexpected WebTRIS access"))
    args = ["--data-root", str(raw), "--splits-root", str(root), "--panels"]
    prep.main(args + [prep.OBS100])
    assert not (root / prep.ASPUB).exists()
    t = dl.load_training(prep.OBS100, root)
    assert list(t.site_ids) == ["1", "2"] and t.metadata["n_supported"] == 1
    assert dl.load_validation(prep.OBS100, root).mask[:, 0].all()
    assert t.W_phys_directed[1, 0] == 0 and t.W_phys_sym[1, 0] > 0
    manifest = root / "manifest_phase2a.json"
    prep.main(args + [prep.ASPUB, "--manifest-path", str(manifest)])
    hashes = json.loads(manifest.read_text(encoding="utf-8"))["sha256"]
    assert hashes == {f"{panel}/{name}.npz": receipts.digest(root / panel / f"{name}.npz")
                      for panel in (prep.ASPUB, prep.OBS100) for name in ("train", "val", "meta")}
    with pytest.raises(SystemExit):
        prep.main(args + [prep.ASPUB, "--manifest-path", str(old)])
    assert old.read_bytes() == before


def test_rank_deficient_qr_frozen_span_and_zero_tail():
    basis = np.array([[0, 0, 1], [0, 2, 0], [3, 0, 0], [1, 1, 0],
                      [2, 0, 0], [0, 0, 0], [0, 0, 0]], dtype=float)
    c = np.array([4, 6, 5, 1, 2, 3])
    order = pl._legacy_qr(basis, c)
    np.testing.assert_array_equal(order, [2, 1, 4, 3, 5, 6])
    np.testing.assert_array_equal(np.sort(order), np.sort(c))
    # Rotate the missing mode away from the coordinate axes.
    rotation = np.linalg.qr(np.random.default_rng(23).normal(size=(3, 3)))[0]
    np.testing.assert_array_equal(pl._legacy_qr(basis @ rotation, c), order)
    np.testing.assert_array_equal(pl._legacy_qr(basis[:, 2:], c), np.sort(c))


def test_retention_supported_only_is_invariant_to_new_reports():
    u = np.eye(3)
    model = SimpleNamespace(U=u, metrics={"K_optw": 1},
                            controls=dict(R1_std_eq=u[:, 1:2], train_pca=u[:, :1]))
    z = np.array([[1., 2., 0.], [3., 4., 0.]])
    support = np.array([True, True, False])
    original = rep.retention(model, z, support)
    z[:, 2] = 1e6
    changed = rep.retention(model, z, support)
    assert changed["R2_std_optw"] < 1e-10
    assert changed["R2_supported_only"] == pytest.approx(1/3)
    assert changed["R1_supported_only"] == pytest.approx(2/3)
    for key in original:
        if key.endswith("_supported_only"):
            assert changed[key] == pytest.approx(original[key])
    assert rep.retention(model, z)["R2_std_optw"] == changed["R2_std_optw"]


def test_decoupled_selection_and_chronological_support():
    n = 12
    rng = np.random.default_rng(4)
    data = rng.normal(size=(72, 3)) @ rng.normal(size=(3, n)) + .6 * rng.normal(size=(72, n))
    lap = np.eye(n) - np.ones((n, n)) / n

    def fold(t):
        mu, sd = data[:t].mean(0), data[:t].std(0)
        z = (data[:t+16] - mu) / sd
        return z[:t], z[t:], np.ones_like(z[t:], bool), sd, lap, np.arange(n-2), mu, False

    decoder, placement, rows = pl.tune_decoupled_covariance(*fold(40), extra_folds=[fold(56)])
    assert decoder["fusion"] == "lw"
    assert (placement["fusion"], placement["weight"]) == ("precision_raw", .15)
    assert {(r["fusion"], r["weight"]) for r in rows} == {
        ("lw", 0.), ("covariance", .15), ("covariance", .40), ("covariance", .50),
        ("precision_raw", .15), ("precision_raw", .40), ("precision_corr", .40)}
    assert all([f["fit_rows"] for f in r["folds"]] == [40, 56] for r in rows)
    assert rows[-1]["ablation"] and not rows[-1]["decoder_selected"] and not rows[-1]["placement_selected"]
    assert all(np.isfinite(r["placement_mse"] + r["decoder_mse"]) for r in rows)

    # The internal feature construction must also ignore everything after the last fold.
    train = SimpleNamespace(y=data, mask=np.isfinite(data), W_phys=sparse.eye(n), nonnegative=False)
    args = (train, np.arange(n-2), [20, 30, 40, 56])
    before = run.engine.select_models(*args)
    data[56:] += 1e6
    train.mask[56:] = False
    after = run.engine.select_models(*args)
    np.testing.assert_array_equal(before.pop("weights"), after.pop("weights"))
    assert before == after


def test_spatial_only_is_current_retained_only_and_capacity_matched():
    import torch
    from sensingcompress.v2.transformer_d4 import CausalGraphTemporalTransformer, D4_NAMES, SPATIAL_ONLY

    torch.manual_seed(172)
    t, n = 8, 12
    z = torch.randn(16, n)
    mask = torch.ones_like(z, dtype=torch.bool)
    mask[t, 4] = False
    sites = np.array([1, 4, 9])
    lap = np.eye(n) - np.ones((n, n)) / n
    lap[0, 1] = -.5
    model = CausalGraphTemporalTransformer(lap, sites, SPATIAL_ONLY).eval()
    full = CausalGraphTemporalTransformer(lap, sites, "D4_full")
    assert len(D4_NAMES) == 5
    assert [p.shape for p in model.parameters()] == [p.shape for p in full.parameters()]
    assert model.bias[0, 0] > model.bias[0, 1] > 0
    targets = np.setdiff1d(np.arange(n), sites)
    with torch.inference_mode():
        baseline = model(z, mask)[t]
        assert not model.windows(z, mask)[t, :, :-1].any()
        for index in (slice(0, t), slice(t+1, None), (slice(None), targets), (t, 4)):
            changed, flags = z.clone(), mask.clone()
            changed[index] += 1e6
            if index != (t, 4):
                flags[index] = ~flags[index]
            assert (model(changed, flags)[t] - baseline).abs().max().item() < 1e-6
        z[t, 1] += 3.
        assert (model(z, mask)[t] - baseline).abs().max().item() > .01


@pytest.fixture
def synthetic_run(tmp_path, monkeypatch):
    splits, out, cache = tmp_path / "splits", tmp_path / "out", tmp_path / "cache"
    manifest = splits / "manifest.json"
    rng = np.random.default_rng(93)
    n = 24
    y = rng.lognormal(size=(112, n))
    y[rng.random(y.shape) < .17] = np.nan
    dates = pd.date_range("2024-01-01", periods=112, freq="15min")
    ids = np.arange(n)
    coords = np.column_stack((np.linspace(49., 52., n), np.zeros(n)))
    graph = sparse.diags(np.ones(n-1), 1, shape=(n, n), format="csr")
    rotations = pl.sentinel_rotations(ids, graph.maximum(graph.T), coords, stratify_all=True)
    # Keep sentinels fixed while enforcing a real capacity cap and unequal cell counts.
    y[:80, np.setdiff1d(ids, rotations[0][1])[:10]] = np.nan
    y[80:96, rotations[1][1]] = np.nan
    prep._write_training(splits, prep.M25, ids, coords, graph, dates[:80], y[:80], {})
    prep._write_validation(splits, prep.M25, dates[80:], y[80:])
    files = (splits / prep.M25).glob("*.npz")
    receipts.write(manifest, {"sha256": {f"{prep.M25}/{p.name}": hashlib.sha256(p.read_bytes()).hexdigest()
                                         for p in files}, "other_panel": "unchanged"})
    args = ["--splits-root", str(splits), "--manifest-path", str(manifest),
            "--checkpoint-root", str(cache), "--out-dir", str(out), "--panels", prep.M25,
            "--threads", "1", "--device", "cpu", "--skip-d4", "--stage"]
    original_open = io.open

    def train_only(path, *a, **kw):
        if isinstance(path, (Path, str)):
            assert Path(path).name != "val.npz"
        return original_open(path, *a, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(io, "open", train_only)
        patch.setattr(dl, "load_validation", lambda *_: pytest.fail("Stage A opened validation"))
        run.main(args + ["fit"])
    monkeypatch.setattr(dl, "load_training", lambda *_: pytest.fail("Unexpected refit"))
    run.main(args + ["score"])
    return out, splits, cache, manifest, args


def test_stage_c_rejects_each_changed_artifact_before_export(synthetic_run):
    out, splits, cache, manifest, _ = synthetic_run
    for path in (manifest, out / receipts.CONFIG, *(out / key for key in receipts.FIT_FILES),
                 cache / f"{prep.M25}.pkl", out / receipts.FORECAST,
                 out / receipts.SCORES, out / receipts.VALIDATION):
        original = path.read_bytes()
        path.write_bytes(original + b" ")
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            run.aggregate_and_summarize(out, splits, cache, manifest_path=manifest)
        assert not (out / run.RESULTS).exists()
        path.write_bytes(original)


def test_three_stage_restart_on_synthetic_24_sites(synthetic_run):
    out, splits, cache, manifest, args = synthetic_run
    run.main(args + ["aggregate"])
    original = receipts.load(out / run.RESULTS)
    row = original[prep.M25]
    params = row["parameters"]
    assert (params["n"], params["n_supported"], params["train_rows"], row["validation_rows"]) == (24, 14, 80, 32)
    design = receipts.load(out / "placement_orders.json")[prep.M25]
    assert len(set().union(*(r["held"] for r in design["rotations"]))) == 9
    assert design["hazards"]["non_overlapping"]
    assert all(v["radius_km"] == 8 for v in row["hazards"])
    assert any(v["placement"] == "P5_block_a_opt" for v in row["hazards"])
    summary = next(v for v in row["rotation_summary"] if v["placement"] == "P2_phys"
                   and v["requested_b"] == 17)
    draws = [v for v in row["rotations"] if v["placement"] == "P2_phys" and v["requested_b"] == 17]
    assert summary["capacity_capped"] and summary["rotations"] == 3
    assert len({v["cells"] for v in draws}) > 1
    assert summary["equal_weight_rmse"] == pytest.approx(np.mean([v["rmse"] for v in draws]))
    pooled = np.sqrt(sum(v["sse"] for v in draws) / sum(v["cells"] for v in draws))
    assert summary["pooled_observed_cell_rmse"] == pytest.approx(pooled)
    assert row["q3"]["calibrated_decisions"] and row["q3"]["raw_point_forecasts"]
    assert params["unique_missing_patterns"] > 1 and row["unique_missing_patterns"] > 1
    assert run.main(args + ["restart-check"]) == 0
    assert original == receipts.load(out / "restart" / run.RESULTS) == receipts.load(out / run.RESULTS)
    stats = receipts.load(out / "phase2a_resources.json")
    assert stats["aggregate"]["peak_rss_mb"] > 0 and stats["aggregate"]["seconds"] >= 0


def test_observed_scale_and_min_coverage_prevent_sparse_support_z_explosion():
    t, n = 2000, 3
    y = np.full((t, n), np.nan)
    # Column 0: only 5 late observations (0.25% coverage) with true observed std ~ 10.
    y[-5:, 0] = [90., 95., 100., 105., 110.]
    # Column 1: 20% coverage with true observed std ~ 20.
    rng = np.random.default_rng(7)
    y[:400, 1] = 200. + 20. * rng.normal(size=400)
    # Column 2: completely unobserved.
    mask = np.isfinite(y)
    _, _, sd_filled = dl.fit_window(y, mask, observed_scale=False)
    _, mu_obs, sd_obs = dl.fit_window(y, mask, observed_scale=True)
    assert sd_filled[0] < 1.0 and sd_obs[0] == pytest.approx(np.std(y[-5:, 0]))
    assert sd_obs[1] == pytest.approx(np.std(y[:400, 1]))
    assert sd_obs[2] == 1.0 and mu_obs[2] == 0.0
    np.testing.assert_array_equal(dl.supported_inputs(y, mask, min_coverage=0.05), [False, True, False])
    np.testing.assert_array_equal(dl.supported_inputs(y, mask, min_coverage=0.0), [True, True, False])


def test_choose_weights_ignores_unsupported_high_magnitude_holdout_columns():
    rng = np.random.default_rng(19)
    n = 12
    z_fit = rng.normal(size=(80, n))
    z_hold = rng.normal(size=(40, n))
    support = np.array([True] * 8 + [False] * 4)
    z_fit[:, ~support] = 0.0
    w_phys = sparse.diags(np.ones(n - 1), 1, shape=(n, n), format="csr")
    w_phys = w_phys + w_phys.T
    laps = rep.layers(z_fit, w_phys)
    w_clean, best_clean = rep.choose_weights(laps, z_fit, z_hold, supported_mask=support)
    z_hold_hijack = z_hold.copy()
    z_hold_hijack[:, ~support] = 500.0
    w_hijack, best_hijack = rep.choose_weights(laps, z_fit, z_hold_hijack, supported_mask=support)
    np.testing.assert_array_equal(w_clean, w_hijack)
    assert best_clean == best_hijack
