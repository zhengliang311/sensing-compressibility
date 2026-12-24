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
from scripts.v2 import run_phase2c_l0_controls as l0
from scripts.v2 import run_phase2c_prescale_diagnostics as runner
from scripts.v2.materialize_dev_splits import write_meta
from sensingcompress.v2 import decoders, exposure_ledger as ledger, phase2a
from sensingcompress.v2 import phase2c_controls as controls, receipts, scaling_protocol as sc, transformer_d4 as d4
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
    for key in ("status", "exposure_status", "embargo_status", "original_embargo_status"):
        approved = dict(row, **{key: "DEV_ONLY"})
        sealed = dict(row, **{key: "STRICT_BLIND_SEALED"})
        for target, train in ((approved, sealed), (sealed, approved)):
            with pytest.raises(ValueError, match="STRICT_BLIND_SEALED"):
                check([ledger.stage3c_record("eea_L2", target, train)], allowlist)


def _split(root, panel, n, *, power=False, validation=False, status="DEV_ONLY", missing_rotation=None):
    folder = root / panel
    folder.mkdir(parents=True)
    ids = [f"{panel}::bus_{i}" if power else f"eea::{i}" for i in range(n)]
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    info = dict(panel_id=panel, n_candidates=n + 10, n_sites=n, val_date_range=list(WINDOW.values()),
                variable="voltage_pu" if power else EEA["variable"], exposure_status=status,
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
        # Preserve the training scale so the zero-sensor baseline does not
        # automatically clear the thresholds for the higher-variance L2 sites.
        val = rng.normal(size=(12, n)) * np.geomspace(.1, 10., n)
        val[::3, ::2] = np.nan
        if missing_rotation is not None:
            _, pairs = controls.selection_cohort(runner._training(panel, root), None)
            val[:, pairs[missing_rotation][1]] = np.nan
        np.savez(folder / "val.npz", Y_val_raw=val, mask_val=np.isfinite(val), dates_val_ns=dates[80:])
    hashes = {f"{panel}/{name}.npz": receipts.digest(folder / f"{name}.npz") for name in ("meta", "train")}
    hashes[f"{panel}/val.npz"] = receipts.digest(folder / "val.npz") if validation else "e" * 64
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


def test_training_metadata_controls_access_and_cutoff_identity(tmp_path, monkeypatch):
    _split(tmp_path, "voltage", 12)
    train = runner._training("voltage", tmp_path)
    train.metadata.update(level="L2")
    monkeypatch.setattr(runner, "_training", lambda *_: train)
    _never_open(monkeypatch)
    with pytest.raises(ValueError, match="Stage 3C authorization"):
        runner.mechanistic("voltage", tmp_path, allow_l2=True)
    with pytest.raises(ValueError, match="ambiguous panel level"):
        builder.panel_metadata("voltage", train, dict(level="L0"))
    train.metadata = dict(variable="qobs", source="LamaH-CE", val_end="2015-12-31")
    with pytest.raises(ValueError, match="missing or ambiguous"):
        builder.panel_metadata("unknown", train)
    meta, _, _ = runner._panel_context("lamah_ce_L0_q", tmp_path, train, allow_l2=False)
    assert meta["variable"] == "daily_mean_discharge"
    assert meta["window_start"] == "1970-01-04T08:00:00"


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
    fit = phase2a._prefix(runner._training(q, high), len(y))
    concentration = controls.variance_concentration(fit.sd[fit.support])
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
        assert abs(row["c_sigma"] - concentration) < 1e-12
        assert row["scale_cv"] == pytest.approx(scales.std() / scales.mean())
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


def test_stage3b_blind_freeze_to_authorized_stage3c_scoring(tmp_path, monkeypatch):
    lower = ["eea_L0", "eea_L1"]
    panel, sealed = "eea_L2", "eea_sealed_L2"
    infos, hashes = {}, {}
    for name, n in zip([*lower, panel, sealed], (12, 16, 28, 28), strict=True):
        status = "STRICT_BLIND_SEALED" if name == sealed else "DEV_ONLY"
        infos[name], files, _ = _split(tmp_path, name, n, validation=True, status=status)
        hashes.update(files)
    manifest = tmp_path / l0.STAGE3A_MANIFEST
    receipts.write(manifest, dict(panels=infos, sha256=hashes))
    train_rows = []
    for name in lower:
        result = runner.mechanistic(name, tmp_path)
        rows = sc.split_canonical_service_curves(result["canonical_curves"])
        assert all(r["level"] == name[-2:] and r["is_l2_derived_thinning"] is False for r in rows)
        assert all(len(r["site_ids"]) == infos[name]["n_sites"] for r in rows)
        train_rows.extend(rows)

    def blind_freeze():
        manifests = builder.load_manifests([manifest])
        roster = builder.build_roster(lower, [panel, sealed], [tmp_path], manifests)
        exported = exporter.export_panel(*builder.load_panel(panel, [tmp_path], manifests), roster=roster)
        assert roster["val_files_opened"] == exported["val_files_opened"] == 0
        targets = sc.expand_descriptor_targets(exported)
        assert targets == sc.expand_descriptor_targets(exported["rotations"])
        assert len(targets) == 36
        suite = sc.export_frozen_predictions_suite(train_rows, targets)
        return roster, exported, targets, suite

    hidden = tmp_path / panel / "val.npz"
    original = hidden.read_bytes()
    with monkeypatch.context() as guard:
        _never_open(guard)
        roster, exported, targets, suite = blind_freeze()
    np.savez(hidden, Y_val_raw=np.full((12, 28), 999.))
    with monkeypatch.context() as guard:
        _never_open(guard)
        assert sc._canonical_json(blind_freeze()[-1]) == sc._canonical_json(suite)
    hidden.write_bytes(original)
    assert len(suite["slices"]) == 12
    assert all(len(part["models"]) == 10 for part in suite["slices"])
    assert {tuple(part["predictions"][0][k] for k in suite["slice_keys"]) for part in suite["slices"]} == set(
        product(("physical", "equal_site_standardized"), ("P2_phys", "P2_std", "MI"), (.25, .5)))
    physical = [r for r in train_rows if (r["metric"], r["placement"], r["eps_ratio"]) ==
                ("physical", "P2_phys", .25)]
    standardized = next(r for r in targets if r["metric"] == "equal_site_standardized")
    with pytest.raises(ValueError, match="metric"):
        sc.export_frozen_predictions(physical, [standardized])
    with pytest.raises(ValueError, match="Overlapping evaluation labels"):
        sc.export_frozen_predictions(physical, [dict(targets[0], held_site_ids=["eea::1"])])

    allow = [dict(WINDOW, panel_id=name, role="incremental_novel_target") for name in (panel, sealed)]
    paths = [tmp_path / name for name in ("roster.json", "allow.json", "freeze.json")]
    for path, obj in zip(paths, (roster, allow, suite), strict=True):
        receipts.write(path, obj)
    digest = suite["freeze_sha256"]
    inputs = dict(roster_json=paths[0], stage3c_allowlist_json=paths[1], frozen_predictions_json=paths[2],
                  expected_freeze_sha256=digest)
    cli = [flag for key, value in inputs.items() for flag in ("--" + key.replace("_", "-"), str(value))]
    common = ["--splits-root", str(tmp_path), "--out-dir", str(tmp_path / "out"), "--allow-l2"]
    d4_args = ["--device", "cpu", "--epochs", "1", "--seeds", "1", "--rotations", "0"]
    control_args = [*common, "--panels", panel, "--n-random-seeds", "1", "--n-rewire-seeds", "1"]
    with monkeypatch.context() as guard:
        _never_open(guard)
        for mode in ("mechanistic", "option-a-d4", "grouped-d4-canary", "d4-diagnostics"):
            run = ["--mode", mode, *common, *d4_args, "--panels"]
            with pytest.raises(ValueError, match="Stage 3C authorization"):
                runner.main([*run, panel])
            with pytest.raises(ValueError, match="STRICT_BLIND_SEALED"):
                runner.main([*run, sealed, *cli])
        with pytest.raises(ValueError, match="STRICT_BLIND_SEALED"):
            l0.main([*common, "--panels", sealed, *cli])
        with pytest.raises(ValueError, match="Stage 3C authorization"):
            l0.main(control_args)
        for key in inputs:
            incomplete = {k: v for k, v in inputs.items() if k != key}
            with pytest.raises(ValueError, match="Stage 3C authorization"):
                runner.mechanistic(panel, tmp_path, allow_l2=True, **incomplete)
        with pytest.raises(ValueError, match="--allow-l2"):
            runner.mechanistic(panel, tmp_path, **inputs)
        with pytest.raises(ValueError, match="expected_freeze_sha256"):
            runner.mechanistic(panel, tmp_path, allow_l2=True, **dict(inputs, expected_freeze_sha256="0" * 64))
        with pytest.raises(ValueError, match="Roster commitment"):
            runner.mechanistic(panel, tmp_path, allow_l2=True,
                               **dict(inputs, roster_json=dict(roster, val_files_opened=1)))
        with pytest.raises(ValueError, match="Unregistered"):
            runner.mechanistic(panel, tmp_path, allow_l2=True, **dict(inputs, stage3c_allowlist_json=[]))
        single = suite["slices"][0]
        for key, change in (("role", "descriptive_nested"), ("window_end", "2023-01-01"),
                            ("panel_id", "other_L2"), ("roster_sha256", "0" * 64)):
            changed = dict(single, predictions=[dict(p, **{key: change}) for p in single["predictions"]])
            del changed["freeze_sha256"]
            changed["freeze_sha256"] = sc.canonical_sha256(changed)
            with pytest.raises(ValueError, match="mismatched frozen panel"):
                runner.mechanistic(panel, tmp_path, allow_l2=True, **dict(
                    inputs, frozen_predictions_json=changed, expected_freeze_sha256=changed["freeze_sha256"]))
        for field in ("supported_site_ids", "held_site_ids", "candidate_site_ids", "installation_order"):
            changed = json.loads(json.dumps(single))
            changed["predictions"][0][field].reverse()
            del changed["freeze_sha256"]
            changed["freeze_sha256"] = sc.canonical_sha256(changed)
            with pytest.raises(ValueError, match=field):
                runner.mechanistic(panel, tmp_path, allow_l2=True, **dict(
                    inputs, frozen_predictions_json=changed, expected_freeze_sha256=changed["freeze_sha256"]))

    evaluated = runner.mechanistic(panel, tmp_path, allow_l2=True, **inputs)
    outcomes = sc.build_outcome_records(evaluated, infos[panel], roster=roster,
                                        partition_commitment_sha256=hashes[f"{panel}/val.npz"])
    assert len(outcomes) == len(targets)
    prior = {site for lower_panel in roster["lower_panel_rosters"].values() for site in lower_panel["site_ids"]}
    for part in suite["slices"]:
        for prediction in part["predictions"]:
            i = prediction["rotation"]
            descriptor = exported["rotations"][i]
            assert prior.isdisjoint(prediction["held_site_ids"])
            row = next(r for r in outcomes if r["rotation"] == i and
                       all(r[k] == prediction[k] for k in suite["slice_keys"]))
            for key in ("held_site_ids", "candidate_site_ids", "supported_site_ids", "c_sigma", "d_eff",
                        "descriptor_sha256", "role", "roster_sha256"):
                assert descriptor[key] == prediction[key] == row[key]
            order = descriptor["installation_order"][row["placement"]]
            assert order == prediction["installation_order"] == row["installation_order"]

    runner.main(["--mode", "option-a-d4", *common, "--panels", panel, *d4_args, *cli])
    option = receipts.load(tmp_path / "out" / f"option_a_d4_{panel}_r0.json")
    draw = exported["rotations"][0]
    assert option["sentinel_ids"] == draw["held_site_ids"]
    assert option["layouts"][-1]["retained_ids"] == draw["installation_order"]["P2_phys"][:14]
    single_path = tmp_path / "single.json"
    receipts.write(single_path, single)
    single_cli = [*cli[:4], "--frozen-predictions-json", str(single_path),
                  "--expected-freeze-sha256", single["freeze_sha256"]]
    for mode, prefix in (("grouped-d4-canary", "grouped_d4_canary"), ("d4-diagnostics", "d4")):
        runner.main(["--mode", mode, *common, "--panels", panel, *d4_args, *single_cli])
        result = receipts.load(tmp_path / "out" / f"{prefix}_{panel}.json")
        assert result["sentinel_ids"] == draw["held_site_ids"]
    result = l0.main([*control_args, *cli])
    assert result[panel]["rotations"]
    assert receipts.load(tmp_path / "out/restart/restart_check.json")["changed_scientific_fields"] == 0
    with monkeypatch.context() as guard:
        _never_open(guard)
        for stage in ("score", "restart-check"):
            with pytest.raises(ValueError, match="Stage 3C authorization"):
                l0.main([*common, "--panels", panel, "--stage", stage])
    report = sc.score_frozen_predictions_suite(suite, outcomes, expected_freeze_sha256=digest)
    assert len(report["slices"]) == 12
    assert all(len(s["metrics"]) == 10 for s in report["slices"])
    for field, altered in (("role", "descriptive_nested"), ("candidate_site_ids", []),
                           ("original_embargo_status", "UNREGISTERED"), ("roster_sha256", "0" * 64),
                           ("is_l2_derived_thinning", True)):
        with pytest.raises(ValueError, match=field):
            sc.score_frozen_predictions_suite(suite, [dict(outcomes[0], **{field: altered}), *outcomes[1:]],
                                              expected_freeze_sha256=digest)


def test_blind_freeze_excludes_unobserved_training_rotation(tmp_path, monkeypatch):
    lower, panel = ["eea_L0", "eea_L1"], "eea_L2"
    infos, hashes = {}, {}
    for name, n in zip([*lower, panel], (12, 16, 28), strict=True):
        infos[name], files, _ = _split(tmp_path, name, n, validation=name in lower,
                                      missing_rotation=1 if name == "eea_L1" else None)
        hashes.update(files)
    manifest = tmp_path / l0.STAGE3A_MANIFEST
    receipts.write(manifest, dict(panels=infos, sha256=hashes))
    training = []
    for name in lower:
        result = runner.mechanistic(name, tmp_path)
        training.extend(sc.split_canonical_service_curves(result["canonical_curves"]))
    missing = [r for r in training if r["level"] == "L1" and r["rotation"] == 1]
    assert missing and all(r["physical_cells"] == r["standardized_sites"] == 0
                           and r["unestimable_service"] and r["errors"] == [None] * len(r["budgets"])
                           for r in missing)

    _never_open(monkeypatch)
    manifests = builder.load_manifests([manifest])
    roster = builder.build_roster(lower, [panel], [tmp_path], manifests)
    exported = exporter.export_panel(*builder.load_panel(panel, [tmp_path], manifests), roster=roster)
    assert roster["val_files_opened"] == exported["val_files_opened"] == 0
    targets = sc.expand_descriptor_targets(exported)
    suite = sc.export_frozen_predictions_suite(training, targets)
    assert len(suite["slices"]) == 12
    for part in suite["slices"]:
        fold = part["fold"]
        assert fold["train_total_count"] == 6
        assert fold["train_unestimable_count"] == 1 and fold["train_estimable_count"] == 5
        assert fold["train_unestimable_indices"] == [4]
        assert fold["train_zero_hit_indices"] == []
        assert fold["train_indices"] == [0, 1, 2, 3, 5]
    with pytest.raises(ValueError, match="No estimable positive-grid training observations remain "
                                        "after excluding unestimable and zero-hit rows"):
        sc.export_frozen_predictions_suite(missing, targets[:1])


def _authorized_tamu(tmp_path, *, missing_rotation=None):
    """Freeze one physical service on three ordinary, lexicographically drawn rotations."""
    lower, panel = "tamu_voltage_N2000", "tamu_voltage_N10000"
    low, hashes, _ = _split(tmp_path, lower, 16, power=True, validation=True)
    info, files, _ = _split(tmp_path, panel, 28, power=True, validation=True, missing_rotation=missing_rotation)
    archive = tmp_path / panel / "val.npz"
    with np.load(archive) as data:
        val = dict(data)
    val["dates_val_ns"] += np.datetime64("2022-01-01", "ns").astype(np.int64)
    np.savez(archive, **val)
    files[f"{panel}/val.npz"] = receipts.digest(archive)
    manifest = tmp_path / l0.STAGE3A_MANIFEST
    receipts.write(manifest, dict(panels={lower: low, panel: info}, sha256=hashes | files))
    manifests = builder.load_manifests([manifest])
    roster = builder.build_roster([lower], [panel], [tmp_path], manifests)
    exported = exporter.export_panel(*builder.load_panel(panel, [tmp_path], manifests), roster=roster)
    service = dict(metrics=("physical",), placements=("P2_phys",), eps_ratios=(.25,))
    training = sc.build_outcome_records(runner.mechanistic(lower, tmp_path), low, **service)
    suite = sc.export_frozen_predictions_suite(training, sc.expand_descriptor_targets(exported, **service))
    allow = [dict(WINDOW, panel_id=panel, role="descriptive_nested")]
    inputs = dict(roster_json=tmp_path / "roster.json", stage3c_allowlist_json=tmp_path / "allow.json",
                  frozen_predictions_json=tmp_path / "freeze.json")
    for path, obj in zip(inputs.values(), (roster, allow, suite), strict=True):
        receipts.write(path, obj)
    inputs["expected_freeze_sha256"] = suite["freeze_sha256"]
    return panel, info, roster, exported, suite, inputs


def _prescale_args(root, panel, inputs):
    auth = [flag for key, value in inputs.items() for flag in ("--" + key.replace("_", "-"), str(value))]
    return ["--splits-root", str(root), "--out-dir", str(root / "out"), "--panels", panel, "--allow-l2",
            "--device", "cpu", "--epochs", "1", "--seeds", "1", *auth]


@pytest.mark.parametrize("missing", [1, 0])
def test_unobserved_rotation_preserves_other_frozen_scores(tmp_path, missing):
    panel, info, roster, _, suite, inputs = _authorized_tamu(tmp_path, missing_rotation=missing)
    evaluated = runner.mechanistic(panel, tmp_path, allow_l2=True, **inputs)
    if missing == 0:
        assert evaluated["q3"]["status"] == "unestimable_no_validation_targets"
    outcomes = sc.build_outcome_records(evaluated, info, roster=roster, metrics=("physical",),
                                        placements=("P2_phys",), eps_ratios=(.25,))
    unavailable = outcomes[missing]
    assert unavailable["rotation"] == missing and unavailable["physical_cells"] == 0
    assert unavailable["errors"] == [None] * len(unavailable["budgets"])
    assert unavailable["unestimable_service"] and not unavailable.get("no_hit")
    assert unavailable["unestimable_reason"] == "no_observed_validation_targets"
    report = sc.score_frozen_predictions_suite(suite, outcomes, expected_freeze_sha256=suite["freeze_sha256"])
    part, = report["slices"]
    for summary in (report, part):
        assert (summary["n_targets"], summary["n_unestimable"], summary["n_estimable"]) == (3, 1, 2)
        assert summary["unestimable_indices"] == [missing]
        assert summary["n_zero_hits"] == 0 and summary["n_scored"] == 2
    assert part["folds"][0]["test_indices"] == [i for i in range(3) if i != missing]
    assert all(m["n_observations"] == 2 and np.isfinite(m["proper_log_score"])
               for m in part["metrics"].values())


def test_prescale_rejects_replaced_or_withdrawn_validation_before_loading(tmp_path, monkeypatch):
    panel, _, _, _, _, inputs = _authorized_tamu(tmp_path)
    args = _prescale_args(tmp_path, panel, inputs)
    manifest = tmp_path / l0.STAGE3A_MANIFEST
    active = receipts.load(manifest)
    archive = tmp_path / panel / "val.npz"
    original = archive.read_bytes()
    with np.load(archive) as data:
        npz = dict(data)
    npz["Y_val_raw"] *= 7
    npz["dates_val_ns"] += 365 * 86400 * 10**9
    np.savez(archive, **npz)
    monkeypatch.setattr(runner, "_validation", lambda *_: pytest.fail("Validation loaded before verification"))
    modes = ("mechanistic", "option-a-d4", "grouped-d4-canary", "d4-diagnostics")
    for mode in modes:
        with pytest.raises(ValueError, match="val.npz"):
            runner.main(["--mode", mode, *args])
    # A replacement can match its updated manifest and still differ from the frozen forecast.
    updated = {**active["sha256"], f"{panel}/val.npz": receipts.digest(archive)}
    receipts.write(manifest, dict(active, sha256=updated))
    with pytest.raises(ValueError):
        runner.main(["--mode", "mechanistic", *args])
    archive.write_bytes(original)
    # The materializer also emits a digest-only copy, which may lag a withdrawal.
    receipts.write(tmp_path / "manifest.json", dict(sha256=active["sha256"]))
    withdrawn = receipts.load(manifest)
    del withdrawn["panels"][panel]
    for name in ("train", "meta", "val"):
        del withdrawn["sha256"][f"{panel}/{name}.npz"]
    receipts.write(manifest, withdrawn)
    for mode in modes:
        with pytest.raises(ValueError):
            runner.main(["--mode", mode, *args])

    for name in ("train", "meta", "val"):
        key = f"{panel}/{name}.npz"
        for hashes in ({k: v for k, v in active["sha256"].items() if k != key},
                       {**active["sha256"], key: "0" * 64}):
            receipts.write(manifest, dict(active, sha256=hashes))
            with pytest.raises(ValueError):
                runner.main(["--mode", "mechanistic", *args])
    manifest.unlink()
    with pytest.raises(ValueError):
        runner.main(["--mode", "mechanistic", *args])


def test_authorized_d4_preserves_ordinary_draw_and_placement_prefix(tmp_path, monkeypatch):
    panel, _, roster, exported, suite, inputs = _authorized_tamu(tmp_path)
    args = _prescale_args(tmp_path, panel, inputs)
    ids = roster["prior_use_crosswalk"][panel]["site_ids"]
    for draw in exported["rotations"]:
        candidates = draw["candidate_site_ids"]
        assert candidates == sorted(candidates) and candidates != [sid for sid in ids if sid in candidates]
    runner.main(["--mode", "option-a-d4", *args])
    runner.main(["--mode", "grouped-d4-canary", *args])
    manifest = tmp_path / l0.STAGE3A_MANIFEST
    receipts.write(tmp_path / "manifest_phase2c_other.json", receipts.load(manifest))
    with pytest.raises(ValueError, match="[Aa]mbiguous"):
        runner.main(["--mode", "d4-diagnostics", *args])
    runner.main(["--mode", "d4-diagnostics", "--manifest-path", str(manifest), *args])
    outputs = [(f"option_a_d4_{panel}_r{i}", i) for i in range(3)]
    outputs.extend([(f"grouped_d4_canary_{panel}", 0), (f"d4_{panel}", 0)])
    for label, rotation in outputs:
        draw = exported["rotations"][rotation]
        result = receipts.load(tmp_path / "out" / f"{label}.json")
        assert result["sentinel_ids"] == draw["held_site_ids"]
        retained = [ids[i] for i in result["retained"]]
        assert retained == draw["installation_order"]["P2_phys"][:len(retained)]

    single = suite["slices"][0]
    row = single["predictions"][0]
    candidates, held, order = (row[key] for key in ("candidate_site_ids", "held_site_ids", "installation_order"))
    with monkeypatch.context() as guard:
        _never_open(guard)
        for field, changed in (("candidate_site_ids", [held[0], *candidates[1:]]),
                               ("candidate_site_ids", [candidates[1], *candidates[1:]]),
                               ("held_site_ids", [candidates[0], *held[1:]]),
                               ("installation_order", [order[1], order[0], *order[2:]])):
            altered = dict(single, predictions=[dict(row, **{field: changed}), *single["predictions"][1:]])
            del altered["freeze_sha256"]
            altered["freeze_sha256"] = sc.canonical_sha256(altered)
            receipts.write(inputs["frozen_predictions_json"], altered)
            inputs["expected_freeze_sha256"] = altered["freeze_sha256"]
            altered_args = _prescale_args(tmp_path, panel, inputs)
            for mode in ("mechanistic", "option-a-d4", "grouped-d4-canary", "d4-diagnostics"):
                with pytest.raises(ValueError, match=field):
                    runner.main(["--mode", mode, "--manifest-path", str(manifest), *altered_args])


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
        assert all(shift[k] is None for k in ("origin_months", "origin_seasons", "issue_month", "issue_season",
                                               "horizon_step_ratio", "horizon_matched"))
        assert shift["calibration_block_count"] == 4 and shift["block_length_steps"] == [10] * 4
        assert shift["origin_activity_percentiles"] == pytest.approx([50, 75, 100 * 5 / 6, 87.5])
        assert shift["delete_one_decision_stable"] is True
        assert row["earlier_only_errors"] == 0
    reversal = controls._sufficiency([dict(placement="MI", epsilon=.4, effective_b=3)],
                                     sizes, {"MI": [.3, .45]})
    assert reversal["earlier_only_errors"] == reversal["false_feasible"] == 1
    assert reversal["infeasible_errors"] == reversal["underbudget_errors"] == 0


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


def test_feederbw_4ch_canonical_level_resolves_to_l0():
    from scripts.v2 import run_phase2c_l0_controls as controls_cli

    for panel in ("feederbw_4ch_p_mean", "feederbw_4ch_s_mean",
                  "feederbw_4ch_abs_p_mean", "feederbw_4ch_mean_abs_p"):
        assert controls_cli._canonical_level(panel, {}) == "L0"
