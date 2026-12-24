"""Offline Stage 3B population, blind descriptor and development scoring checks."""

import builtins
from hashlib import sha256
import io
from itertools import product
import json
from pathlib import Path

import numpy as np
import pytest
from scipy import sparse

from scripts.v2 import build_stage3b_roster_and_crosswalk as builder
from scripts.v2 import export_stage3b_descriptors as exporter
from scripts.v2 import run_phase2c_prescale_diagnostics as runner
from scripts.v2.materialize_dev_splits import write_meta
from sensingcompress.v2 import decoders, exposure_ledger as ledger, phase2a
from sensingcompress.v2 import phase2c_controls as controls, receipts, transformer_d4 as d4
from sensingcompress.v2.scaling_protocol import canonical_budget_grid


WINDOW = dict(window_start="2022-01-01", window_end="2022-12-31")
EEA = dict(**WINDOW, provider="eea", variable="pm25_concentration")


def test_nested_eea_novel_sentinels_keep_full_network():
    ids = [f"eea::{i:04d}" for i in range(725)]
    lower = dict(L0=dict(EEA, site_ids=ids[:146], role="historical_target"),
                 L1=dict(EEA, site_ids=ids[:368], role="validation_input"))
    target = dict(EEA, site_ids=ids, n_candidates=1960)
    result = ledger.build_prior_use_crosswalk(lower, {"L2": target})["L2"]
    assert (result["raw_roster_count"], result["eligible_site_count"]) == (1960, 725)
    assert result["prior_used_site_ids"] == ids[:368]
    assert result["prior_use_by_role"]["historical_target"] == ids[:146]
    assert result["prior_use_by_role"]["validation_input"] == ids[:368]
    assert result["novel_target_count"] == 357
    assert result["novel_target_site_ids"] == ids[368:]
    draws = ledger.select_novel_sentinel_rotations(ids, result["novel_target_site_ids"])
    assert len(draws) == 3
    assert [r["rotation_seed"] for r in draws] == list(runner.SEEDS)
    distinct = set()
    for r in draws:
        held, pool = set(r["held_site_ids"]), set(r["candidate_site_ids"])
        assert len(held) == 73 and len(pool) == 652 and held | pool == set(ids)
        assert held.isdisjoint(distinct) and set(ids[:368]) <= pool
        assert [ids[i] for i in r["pool_indices"]] == r["candidate_site_ids"]
        assert [ids[i] for i in r["held_indices"]] == r["held_site_ids"]
        assert r["disjoint_verification_ok"] is True
        distinct |= held
    assert len(distinct) == 219


def test_prior_alias_roles_and_spatial_blocks_are_distinct():
    lower = [dict(EEA, panel_id="L0", station_id="a", lat=50., lon=9.,
                  roles=["validation_input", "calibration_use"]),
             dict(EEA, panel_id="L1", station_id="b", variable="ozone"),
             dict(EEA, panel_id="L1", station_id="c", window_end="2021-12-31",
                  window_start="2021-01-01"),
             dict(EEA, panel_id="L1", station_id="d", window_start="2022-12-31")]
    target = dict(EEA, site_ids=list("xbcdye"), provider_ids=["eea::a"] + [None] * 5,
                  coords=[[50., 9.], [30., 9.], [35., 9.], [42., 9.], [50.002, 9.], [40., 9.]],
                  supported_site_ids=list("xbcdy"))
    r = ledger.build_prior_use_crosswalk(lower, {"L2": target})["L2"]
    assert r["prior_used_site_ids"] == ["x", "d"]
    assert r["prior_use_by_role"]["calibration_use"] == ["x"]
    assert r["prior_use_by_role"]["whole_field_diagnostic"] == ["d"]
    assert r["novel_target_site_ids"] == ["b", "c", "y"]
    x, y = r["sites"][0], r["sites"][4]
    assert x["physical_alias_component"] != y["physical_alias_component"]
    assert x["spatial_block_component"] == y["spatial_block_component"]
    assert r["conflicts"][-1]["reason"] == "unsupported_training_site"


def test_grouped_draw_exact_capacity_and_partial_prior_group():
    ids = list("abcdefghijklmnop")
    # Six pairs, one triple and one singleton. The singleton was already used.
    groups = np.repeat(np.arange(8), [2] * 6 + [3, 1])
    select = ledger.select_novel_sentinel_rotations
    with pytest.raises(ValueError, match="maximum feasible held count is 4"):
        select(ids, ids[:-1], group_ids=groups, held_frac=.3125)
    rows = select(ids, ids[:-1], group_ids=groups, held_frac=.3125, allow_capped=True)
    assert all(r["max_feasible_held_count"] == len(r["held_indices"]) == 4 for r in rows)
    assert len({s for r in rows for s in r["held_site_ids"]}) == 12
    for r in rows:
        assert set(groups[r["held_indices"]]).isdisjoint(groups[r["pool_indices"]])
    rows = select(ids, ids[1:], group_ids=groups, held_frac=.125)
    assert all(set("ab") <= set(r["candidate_site_ids"]) for r in rows)
    with pytest.raises(ValueError, match="maximum feasible held count is 1"):
        select(ids, ids[:5])


def test_power_ancestry_standardizes_scales_and_compares_training_instants():
    rng = np.random.default_rng(25)
    x, y = rng.normal(size=(2, 80))
    a = np.column_stack((x, x, 50 * x + 5, y, np.ones_like(y)))
    b = np.column_stack((x[::2] + .002 * y[::2], y[::2]))
    meta = dict(scenario_id="summer", network="grid", profile_ids=["feeder"])
    audit = ledger.audit_power_profile_ancestry({
        "A": ([f"A::bus_{i}" for i in range(5)], a, dict(meta, dates_train_ns=np.arange(80))),
        "B": (["B::bus_2", "B::bus_6"], b, dict(meta, dates_train_ns=np.arange(0, 80, 2)))})
    stats = audit["panels"]["A"]
    assert stats["active_profiles"] == 4 and stats["d95"] == 2
    assert 1 < stats["d_eff"] < 2 and stats["top3_var_frac"] == pytest.approx(1.)
    within, cross, _ = audit["comparisons"]
    assert within["exact_duplicate_count"] == 3
    assert (cross["exact_duplicate_count"], cross["near_duplicate_count"]) == (1, 3)
    assert cross["common_steps"] == 40
    assert cross["shared_tags"] == dict(raw_bus=["2"], scenario=["summer"], network=["grid"],
                                        version=[], profile=["feeder"])
    assert all(r["cosine"] >= .9999 for r in cross["examples"])


def test_positive_development_allowlist_and_seal_precedence():
    check = ledger.check_stage3c_dev_eligibility
    spec = dict(WINDOW, role="incremental_novel_target")
    allowlist = {"eea_L2": spec}
    row = dict(spec, panel_id="eea_L2", exposure_status="DEV_ONLY")
    assert check([row], allowlist)
    for field in ("embargo_status", "status", "exposure_status", "original_embargo_status"):
        for status in ("SEALED_ELIGIBLE", "STRICT_BLIND_SEALED", "CONDITIONAL_SEALED",
                       "SEALED_AFTER_OVERLAP_AUDIT", "UNREGISTERED"):
            with pytest.raises(ValueError, match=status):
                check([dict(row, **{field: status})], allowlist)
    for change in (dict(panel_id="new"), dict(role="descriptive_nested"),
                   dict(window_end="2023-01-01"), dict(window_start="2022-05-01"),
                   dict(window_id="noaa_ghcnh_e1"), dict(exposure_status="DEV_EXPOSED")):
        with pytest.raises(ValueError):
            check([row, dict(row, **change)], allowlist)
    retrospective = dict(row, role="retrospective_dev_exposed", exposure_status="DEV_EXPOSED")
    assert check([retrospective], [retrospective])


def _split(root, panel, n, *, power=False, validation=False):
    folder = root / panel
    folder.mkdir(parents=True)
    ids = [f"{panel}::bus_{i}" if power else f"eea::{i}" for i in range(n)]
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    info = dict(panel_id=panel, n_candidates=n + 10, n_sites=n, val_date_range=list(WINDOW.values()),
                variable="voltage_pu" if power else EEA["variable"], exposure_status="DEV_ONLY",
                dataset="tamu" if power else "eea", parent_group="grid" if power else "eea")
    write_meta(folder / "meta.npz", graph, ids, domain="power" if power else "air",
               unit="pu" if power else "ug/m3", nonnegative=False, n_test_locked=0, metadata=info)
    rng = np.random.default_rng(384)
    y = rng.normal(size=(80, n)) * np.geomspace(.1, 10., n)
    y[::4, 1] = np.nan
    y[:, 0] = 4.
    if power:
        y[:, 2] = 7 * y[:, 3]
    dates = np.arange(92, dtype=np.int64) * 3600_000_000_000
    np.savez(folder / "train.npz", Y_train_raw=y, mask_train=np.isfinite(y), dates_train_ns=dates[:80])
    if validation:
        val = rng.normal(size=(12, n))
        val[::3, ::2] = np.nan
        np.savez(folder / "val.npz", Y_val_raw=val, mask_val=np.isfinite(val), dates_val_ns=dates[80:])
    hashes = {f"{panel}/{name}.npz": receipts.digest(folder / f"{name}.npz") for name in ("meta", "train")}
    hashes[f"{panel}/val.npz"] = "e" * 64
    return info, hashes, y


def _never_open(monkeypatch):
    def guard(fn):
        def checked(path, *args, **kwargs):
            if isinstance(path, (str, Path)) and Path(path).name == "val.npz":
                pytest.fail(f"Blind entry point attempted to open {path}")
            return fn(path, *args, **kwargs)
        return checked
    for module, attr in ((builtins, "open"), (io, "open"), (np, "load")):
        monkeypatch.setattr(module, attr, guard(getattr(module, attr)))


def _verify_commitment(record, key):
    payload = {k: v for k, v in record.items() if k != key}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    assert sha256(encoded).hexdigest() == record[key]


def test_blind_roster_and_descriptor_commands(tmp_path, monkeypatch):
    low, high = tmp_path / "lower", tmp_path / "target"
    p, q, power = "eea_L1", "eea_L2", "tamu_voltage_N2000"
    info, hashes, _ = _split(low, p, 10)
    receipts.write(low / "manifest.json", dict(panel=p, sha256=hashes, **info))
    info, hashes, y = _split(high, q, 24)
    other, more, _ = _split(high, power, 8, power=True)
    receipts.write(high / "manifest.json", dict(panels={q: info, power: other}, sha256=hashes | more))
    roster, out = tmp_path / "roster.json", tmp_path / "export.json"
    build = ["--lower-panels", p, "--target-panels", f"{q},{power}", "--out-json", str(roster)]
    export = ["--panels", q, "--threads", "1", "--out-json", str(out)]
    for root in (low, high):
        build.extend(["--splits-root", str(root), "--manifest", str(root / "manifest.json")])
        export.extend(["--splits-root", str(root), "--manifest-path", str(root / "manifest.json")])
    committed = export + ["--roster-json", str(roster)]
    for hidden in (1., 10000.):
        np.savez(high / q / "val.npz", Y_val_raw=np.full((12, 24), hidden))
        with monkeypatch.context() as m:
            _never_open(m)
            builder.main(build)
            exporter.main(committed)
        current = roster.read_bytes(), out.read_bytes()
        if hidden == 1.:
            original = current
        else:
            assert current == original
    r, data = receipts.load(roster), receipts.load(out)
    assert r["val_files_opened"] == data["val_files_opened"] == 0
    _verify_commitment(r, "roster_sha256")
    _verify_commitment(data, "export_sha256")
    assert len(r["sampling_frame"]) == 8 and r["sampling_frame"]["F4"]["materialized_count"] == 2
    assert r["power_profile_ancestry"]["comparisons"][0]["exact_duplicate_count"] == 1
    assert r["prior_use_crosswalk"][q]["novel_target_count"] == 14
    panel = data["panels"][q]
    assert panel["raw_roster_count"] == 34 and panel["n_supported"] == 23
    assert len(panel["rotations"]) == 3
    for row, split in zip(panel["rotations"], r["novel_sentinel_rotations"][q], strict=True):
        _verify_commitment(row, "descriptor_sha256")
        assert row["held_site_ids"] == split["held_site_ids"]
        assert row["partition_commitment_sha256"] == "e" * 64 and row["mask_rule_id"]
        assert row["n_candidates"] == row["installation_capacity"] == 21
        assert row["zero_anchor"] == 0 and row["budgets"] == [0, *row["effective_budgets"]]
        assert row["effective_budgets"] == canonical_budget_grid(21, n_supported=23)["effective_budgets"]
        assert row["missing_denominator"] == 23 * 80 and row["missing_cells"] == 20
        assert row["missing_rate"] == pytest.approx(20 / (23 * 80))
        assert 1 < row["d_eff"] <= 23
        scales = np.nanstd(y[:, 1:], axis=0)
        assert row["c_sigma"] == pytest.approx(scales.std() / scales.mean())
        target = y[:, split["held_indices"]]
        assert row["baseline_scale"] == pytest.approx(np.sqrt(np.mean(target.var(0))))
        assert row["standardized_baseline_scale"] == pytest.approx(1.)
        assert set(row["candidate_site_ids"]) == set(split["candidate_site_ids"]) - {"eea::0"}
        assert set(row["supported_site_ids"]) == set(row["held_site_ids"] + row["candidate_site_ids"])
        assert set(row["installation_order"]) == {"P2_phys", "P2_std", "MI"}
        for order in row["installation_order"].values():
            assert len(order) == len(set(order)) == max(row["budgets"])
            assert set(order) <= set(row["candidate_site_ids"])
    with monkeypatch.context() as m:
        _never_open(m)
        exporter.main(export + ["--sparse-layers"])
        rows = receipts.load(out)["panels"][q]["rotations"]
        assert len(set().union(*(s["held_site_ids"] for s in rows))) == 9
        r["novel_sentinel_rotations"][q][0]["held_site_ids"].reverse()
        receipts.write(roster, r)
        with pytest.raises(ValueError, match="commitment"):
            exporter.main(committed)
        r["novel_sentinel_rotations"][q][0]["held_site_ids"].reverse()
        r["prior_use_crosswalk"][q]["sites"][0]["supported"] = True
        del r["roster_sha256"]
        r["roster_sha256"] = builder.canonical_sha256(r)
        receipts.write(roster, r)
        with pytest.raises(ValueError, match="support changed"):
            exporter.main(committed)


def test_q3_service_denominators_and_preissue_shift(monkeypatch):
    monkeypatch.setattr(phase2a, "THRESHOLDS", (.05, .2, .4, .6))
    sizes, baseline = [1, 3], np.array([.16, .08])
    raw = {"MI": {p: baseline for p in controls.PREDICTORS}}
    origins = [dict(raw=raw, budgets=sizes, cells=20, activity=i, fit_end=i * 10, hold_end=i * 10 + 10,
                    actual={"MI": baseline}, log_ratio={"MI": {p: np.zeros(2) for p in controls.PREDICTORS}})
               for i in range(1, 5)]
    forecast = controls._forecast_policies(origins, raw, sizes, 1., 5.)
    rows, shifted = [controls.score_q3_three_endpoints(forecast, {"MI": truth})["budget_sufficiency"]
                     for truth in ([.45, .3], [3., 2.])]
    assert rows
    for row, other in zip(rows, shifted, strict=True):
        assert row["infeasible_errors"] == row["underbudget_errors"] == 1
        assert row["infeasible_errors"] + row["underbudget_errors"] == row["false_feasible"]
        assert row["successes"] == row["declarations"] - row["false_feasible"] == 1
        assert row["declarations_all_rate"] == row["declarations"] / row["queries"] == .75
        shift = row["shift_stratification"]
        assert shift == other["shift_stratification"]
        assert shift["calibration_block_count"] == 4 and shift["block_length_steps"] == [10] * 4
        assert shift["origin_activity_percentiles"] == pytest.approx([50, 75, 100 * 5 / 6, 87.5])
        assert shift["delete_one_decision_stable"] is True
        assert row["earlier_only_errors"] == 0
    reversal = controls._sufficiency([dict(placement="MI", epsilon=.4, effective_b=3)],
                                     sizes, {"MI": [.3, .45]})
    assert reversal["earlier_only_errors"] == reversal["underbudget_errors"] == 1
    assert reversal["infeasible_errors"] == 0


def test_option_a_all_rotations_and_identical_sentinel_scores(tmp_path):
    panel = "tiny"
    _split(tmp_path, panel, 24, validation=True)
    runner.main(["--mode", "option-a-d4", "--panels", panel, "--device", "cpu", "--epochs", "1",
                 "--splits-root", str(tmp_path), "--out-dir", str(tmp_path)])
    val = runner._validation(panel, tmp_path)
    seen = set()
    expected = set(product([3, 5, 12], d4.D4_OPTION_A_7_NAMES, runner.SEEDS))
    assert len(expected) * len(runner.OPTION_A_ANCHORS) * 3 == 756
    nonempty = set()
    for i in range(3):
        result = receipts.load(tmp_path / f"option_a_d4_{panel}_r{i}.json")
        assert result["rotation"] == i and result["n_fits"] == 63
        assert result["budget_fracs"] == [.1, .2, .5]
        held = set(result["sentinels"])
        assert held.isdisjoint(seen) and held.isdisjoint(result["retained"])
        seen.update(held)
        scores = result["panels"][panel]
        full = {(r["b"], r["model"], r["seed"]): r for r in scores["per_seed"]}
        assert full.keys() == expected
        full.update({(r["b"], r["model"], None): r for r in scores["baselines"]})
        assert len(scores["subset_aligned_comparison"]) == 3
        for group in scores["subset_aligned_comparison"]:
            b = group["b"]
            selected = np.asarray(result["retained"][:b])
            # On a path the two-hop topology mask is directly observable from index distance.
            degree = {s: int((abs(selected - s) <= 2).sum()) for s in held}
            assert set(group["constrained_sentinels"]) == {s for s in held if 0 < degree[s] < b}
            assert set(group["fallback_sentinels"]) == {s for s in held if not degree[s]}
            assert {r["model"] for r in group["scores"]} == set(d4.D4_OPTION_A_7_NAMES) | {
                "D1_graph_reg_lmmse", decoders.D3_GRAPH}
            assert len(group["scores"]) == 23
            for row in group["scores"]:
                overall = full[b, row["model"], row["seed"]]
                for kind in ("constrained", "fallback"):
                    subset = group[kind + "_sentinels"]
                    cells = int(val.mask[:, subset].sum())
                    assert row[kind + "_only_n_cells"] == cells
                    if cells:
                        nonempty.add(kind)
                        assert row[kind + "_only_rmse"] == pytest.approx(
                            np.sqrt(row[kind + "_only_sse"] / cells))
                    else:
                        assert row[kind + "_only_rmse"] is None
                    if row["model"] == d4.TOPOLOGY_CONSTRAINED:
                        assert row[kind + "_only_rmse"] == overall[kind + "_only_rmse"]
                if b not in degree.values():
                    assert row["constrained_only_sse"] + row["fallback_only_sse"] == pytest.approx(
                        overall["sse"])
    assert nonempty == {"constrained", "fallback"}
