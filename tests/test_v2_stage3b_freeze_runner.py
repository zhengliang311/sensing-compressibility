"""Offline CLI tests using materialized synthetic panels and actual scaling models."""

from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from scripts.v2 import build_stage3b_roster_and_crosswalk as builder
from scripts.v2 import export_stage3b_descriptors as exporter
from scripts.v2 import run_phase2c_prescale_diagnostics as diagnostics
from scripts.v2 import run_stage3b_blind_freeze as cli
from sensingcompress.v2 import phase2c_controls as controls, receipts, scaling_protocol as sc
from tests.test_v2_stage3b_roster_and_freeze import _never_open, _split


def _cohort(root, sizes):
    infos, hashes = {}, {}
    statuses = {"eea_retro_L2": "DEV_EXPOSED", "eea_sealed_L2": "STRICT_BLIND_SEALED"}
    for panel, n in sizes.items():
        infos[panel], files, _ = _split(
            root, panel, n, power=panel.startswith("tamu"), validation=True,
            status=statuses.get(panel, "DEV_ONLY"))
        hashes.update(files)
    manifest = root / diagnostics.STAGE3A_MANIFEST
    receipts.write(manifest, dict(panels=infos, sha256=hashes))
    return ["--manifest", str(manifest), "--splits-root", str(root)]


def _mechanistic(root, panel, **authorization):
    path = root / f"mechanistic_{panel}.json"
    receipts.write(path, diagnostics.mechanistic(panel, root, **authorization))
    return path


def _novel_reveal(root, lower, panel):
    # The ordinary L1 diagnostics CLI uses spatial rotations. Prepare the concealed
    # JSON on the committed novel sentinels with the same underlying evaluator.
    manifests = builder.load_manifests([root / diagnostics.STAGE3A_MANIFEST])
    roster = builder.build_roster([lower], [panel], [root], manifests)
    train, info, _ = builder.load_panel(panel, [root], manifests)
    meta = builder.panel_metadata(panel, train, info, roster=roster)
    trial = controls.fit_prescale_mechanisms(
        train, panel=panel, meta=meta, roster=roster, scaling_grid=sc.canonical_budget_grid)
    result = controls.score_prescale_mechanisms(trial, diagnostics._validation(panel, root))
    path = root / "concealed.json"
    receipts.write(path, dict(panel=panel, unit=train.unit, **result))
    return path


def test_nested_rehearsal_blind_until_frozen(tmp_path, monkeypatch):
    low, high = "eea_L0", "eea_L1"
    common = _cohort(tmp_path, {low: 12, high: 24})
    lower = _mechanistic(tmp_path, low)
    ordinary = _mechanistic(tmp_path, high)
    concealed = _novel_reveal(tmp_path, low, high)
    args = ["rehearsal", *common, "--train-panels", low, "--target-panels", high,
            "--train-mech-json", str(lower), "--target-mech-json"]
    load = receipts.load
    for run in range(2):
        out = tmp_path / f"run{run}"
        if run:
            # Keep the opaque manifest commitment and the precomputed reveal fixed.
            np.savez(tmp_path / high / "val.npz", Y_val_raw=np.full((12, 24), 1e6))
        digest = out / "rehearsal_freeze_sha256.txt"
        predictions = out / "rehearsal_frozen_predictions.json"
        descriptors = out / "rehearsal_descriptors.json"
        fit = Mock(wraps=sc._fit_models)
        score = Mock(wraps=sc.score_frozen_predictions_suite)

        def reveal(path):
            if Path(path) == concealed:
                assert fit.call_count == 12 and score.call_count == 0
                assert load(predictions)["freeze_sha256"] == digest.read_text().strip()
            return load(path)

        with monkeypatch.context() as guard:
            _never_open(guard)
            guard.setattr(receipts, "load", reveal)
            guard.setattr(sc, "_fit_models", fit)
            guard.setattr(sc, "score_frozen_predictions_suite", score)
            cli.main([*args, str(concealed), "--out-dir", str(out)])
        assert fit.call_count == 12
        score.assert_called_once()
        report = load(out / "rehearsal_scored_report.json")
        roster = load(out / "rehearsal_roster.json")
        assert report["roster_sha256"] == roster["roster_sha256"]
        assert report["freeze_sha256"] == digest.read_text().strip()
        assert report["val_files_opened_in_blind_phase"] == load(descriptors)["val_files_opened"] == 0
        checks = report["adversarial_checks"]
        assert len(checks) >= 4 and all(check["passed"] is True for check in checks)
        assert len(report["slices"]) == 12 and report["n_targets"] == 36
        assert all(len(s["metrics"]) == 10 and s["n_scored"] == 3 for s in report["slices"])
        prior = set(roster["lower_panel_rosters"][low]["site_ids"])
        assert roster["prior_use_crosswalk"][high]["level"] == "L1"
        for part in load(predictions)["slices"]:
            assert part["mode"] == "within_parent_extrapolation"
            for row in part["predictions"]:
                draw = roster["novel_sentinel_rotations"][high][row["rotation"]]
                assert row["level"] == "L2" and row["held_site_ids"] == draw["held_site_ids"]
                assert prior.isdisjoint(row["physical_station_ids"])
        snapshot = digest.read_bytes(), descriptors.read_bytes(), predictions.read_bytes()
        if run:
            assert snapshot == original
        else:
            original = snapshot

    wrong = tmp_path / "wrong_draw"
    with monkeypatch.context() as guard:
        _never_open(guard)
        with pytest.raises(ValueError):
            cli.main([*args, str(ordinary), "--out-dir", str(wrong)])
    assert (wrong / "rehearsal_freeze_sha256.txt").read_bytes() == original[0]
    assert not (wrong / "rehearsal_scored_report.json").exists()


def test_disjoint_rehearsal_accepts_ordinary_l1_diagnostics(tmp_path):
    low, high = "eea_L0", "tamu_voltage_N2000"
    common = _cohort(tmp_path, {low: 12, high: 16})
    out = tmp_path / "rehearsal"
    cli.main(["rehearsal", *common, "--train-panels", low, "--target-panels", high,
              "--train-mech-json", str(_mechanistic(tmp_path, low)),
              "--target-mech-json", str(_mechanistic(tmp_path, high)),
              "--placements", "MI", "--eps-ratios", "0.25", "--out-dir", str(out)])
    report = receipts.load(out / "rehearsal_scored_report.json")
    assert report["rehearsal_mode"] == {high: "descriptive_nested"}
    assert report["n_scored"] == 6 and report["excluded_parent_groups"] == []
    descriptors = receipts.load(out / "rehearsal_descriptors.json")["panels"][high]
    assert all(r["level"] == "L1" and len(r["site_ids"]) == 16 for r in descriptors["rotations"])


def test_non_l2_mechanistic_uses_committed_roster_rotations(tmp_path):
    low, high, l2 = "eea_L0", "eea_L1", "eea_L2"
    common = _cohort(tmp_path, {low: 12, high: 24, l2: 36})
    roster_path = tmp_path / "rehearsal_roster.json"
    builder.main([*common, "--lower-panels", low, "--target-panels", high, "--out-json", str(roster_path)])
    roster = receipts.load(roster_path)
    lower = _mechanistic(tmp_path, low)
    # Mechanistic CLI on a non-L2 target accepts --roster-json and emits exact committed novel draws.
    committed_high = _mechanistic(tmp_path, high, roster_json=roster_path)
    curves = receipts.load(committed_high)["canonical_curves"]
    for draw in roster["novel_sentinel_rotations"][high]:
        matching = [c for c in curves if c["rotation"] == draw["rotation"]]
        assert matching and all(c["held_site_ids"] == draw["held_site_ids"] for c in matching)
    out = tmp_path / "rehearsal"
    cli.main(["rehearsal", *common, "--train-panels", low, "--target-panels", high,
              "--train-mech-json", str(lower), "--target-mech-json", str(committed_high),
              "--placements", "MI", "--eps-ratios", "0.25", "--out-dir", str(out)])
    assert receipts.load(out / "rehearsal_scored_report.json")["n_scored"] == 6
    # L2 still fails closed even when --roster-json is provided without full Stage 3C authorization.
    with pytest.raises(ValueError, match="--allow-l2"):
        diagnostics.mechanistic(l2, tmp_path, roster_json=roster_path)
    with pytest.raises(ValueError, match="Stage 3C authorization"):
        diagnostics.mechanistic(l2, tmp_path, allow_l2=True, roster_json=roster_path)
    # Tampered roster fails closed on non-L2 targets too.
    tampered = tmp_path / "tampered_roster.json"
    receipts.write(tampered, dict(roster, roster_sha256="0" * 64))
    with pytest.raises(ValueError, match="Roster commitment mismatch"):
        diagnostics.mechanistic(high, tmp_path, roster_json=tampered)
    # Tampered on-disk validation archive fails closed before loading on roster-bound non-L2 runs.
    np.savez(tmp_path / high / "val.npz", Y_val_raw=np.full((12, 24), 999.0))
    with pytest.raises(ValueError, match="SHA-256|mismatch|digest"):
        diagnostics.mechanistic(high, tmp_path, roster_json=roster_path)


def test_freeze_authorized_mechanistic_and_score(tmp_path, monkeypatch):
    lower = ["eea_L0", "eea_L1", "tamu_voltage_N2000"]
    fresh, retro, sealed = "eea_L2", "eea_retro_L2", "eea_sealed_L2"
    targets = ",".join([fresh, retro, sealed])
    common = _cohort(tmp_path, {lower[0]: 12, lower[1]: 16, lower[2]: 16,
                                fresh: 28, retro: 16, sealed: 28})
    training = [arg for p in lower for arg in ("--mech-json", str(_mechanistic(tmp_path, p)))]
    roster = tmp_path / "roster.json"
    descriptors = tmp_path / "descriptors.json"
    out = tmp_path / "frozen"
    freeze = ["freeze", *common, *training, "--roster-json", str(roster),
              "--descriptors-json", str(descriptors), "--eps-ratios", "0.40",
              "--placements", "MI,P2_phys", "--out-dir", str(out)]
    with monkeypatch.context() as guard:
        _never_open(guard)
        builder.main([*common, "--lower-panels", ",".join(lower), "--target-panels", targets,
                      "--out-json", str(roster)])
        exporter.main(["--manifest-path", *common[1:], "--panels", targets,
                       "--roster-json", str(roster), "--out-json", str(descriptors)])
        cli.main(freeze)
    summary = receipts.load(out / "stage3b_freeze_summary.json")
    assert summary["val_files_opened"] == 0
    assert (summary["n_slices"], summary["n_models"]) == (4, 10)
    assert set(summary["train_panels"]) == set(lower) and summary["target_panels"] == [fresh]
    assert [d["total"] for d in summary["training_denominators"]] == [9] * 4
    assert summary["companions"]["retrospective"]["excluded_parent_groups"] == ["eea"]
    for forecast in summary["forecasts"]:
        assert forecast["panel_id"] == fresh and forecast["rotations"] == 3
        assert len(forecast["models"]) == 10
        for model in forecast["models"].values():
            assert 0 <= model["mean_achievability"] <= 1
            assert model["geometric_mean_budget_given_hit"] >= 1
    assert summary["roster_sha256"] == receipts.load(roster)["roster_sha256"]
    assert summary["export_sha256"] == receipts.load(descriptors)["export_sha256"]
    assert summary["freeze_sha256"] == (out / "stage3b_freeze_sha256.txt").read_text().strip()
    allow = out / "stage3c_dev_allowlist.json"
    assert {r["panel_id"]: r["role"] for r in receipts.load(allow)} == {
        fresh: "incremental_novel_target", retro: "retrospective_dev_exposed"}

    sealed_suite = out / "stage3b_frozen_sealed_predictions.json"
    assert sealed in summary["excluded_from_development"]
    with pytest.raises(ValueError, match="STRICT_BLIND_SEALED"):
        cli.main(["score", *common, "--roster-json", str(roster),
                  "--frozen-predictions-json", str(sealed_suite),
                  "--expected-freeze-sha256", receipts.load(sealed_suite)["freeze_sha256"],
                  "--mech-json", str(tmp_path / "never_read.json"),
                  "--out-json", str(tmp_path / "never_scored.json")])

    for panel, label in ((fresh, "l2"), (retro, "retrospective")):
        frozen = out / f"stage3b_frozen_{label}_predictions.json"
        suite = receipts.load(frozen)
        digest = suite["freeze_sha256"]
        if panel == fresh:
            assert digest == summary["freeze_sha256"]
        for part in suite["slices"]:
            assert {p["panel_id"] for p in part["predictions"]} == {panel}
            assert set(part["fold"]["train_parents"]) == (
                {"eea", "grid"} if panel == fresh else {"grid"})
        authorization = dict(allow_l2=True, roster_json=roster, stage3c_allowlist_json=allow,
                             frozen_predictions_json=frozen, expected_freeze_sha256=digest)
        if panel == fresh:
            with pytest.raises(ValueError, match="STRICT_BLIND_SEALED"):
                diagnostics.mechanistic(sealed, tmp_path, **authorization)
        path = _mechanistic(tmp_path, panel, **authorization)
        report_path = tmp_path / f"{panel}_scored.json"
        score = ["score", *common, "--roster-json", str(roster), "--mech-json", str(path),
                 "--frozen-predictions-json", str(frozen), "--out-json", str(report_path),
                 "--expected-freeze-sha256"]
        with monkeypatch.context() as guard:
            _never_open(guard)
            guard.setattr(sc, "_fit_models", lambda *a, **kw: pytest.fail("unexpected refit"))
            with pytest.raises(ValueError, match="L2"):
                cli.main([*freeze, "--mech-json", str(path)])
            with pytest.raises(ValueError, match="expected_freeze_sha256"):
                cli.main([*score, "0" * 64])
            changed = receipts.load(common[1])
            changed["sha256"][f"{panel}/val.npz"] = "0" * 64
            other = tmp_path / "different_partition.json"
            receipts.write(other, changed)
            with pytest.raises(ValueError, match="partition commitment"):
                cli.main([*score[:2], str(other), *score[3:], digest])
            assert not report_path.exists()
            scorer = Mock(wraps=sc.score_frozen_predictions_suite)
            guard.setattr(sc, "score_frozen_predictions_suite", scorer)
            cli.main([*score, digest])
            scorer.assert_called_once()
        report = receipts.load(report_path)
        assert report["freeze_sha256"] == digest and report["n_targets"] == 12
        assert all(len(s["metrics"]) == 10 and s["slice"]["eps_ratio"] == .4
                   for s in report["slices"])

    mixed = receipts.load(training[1])
    mixed["canonical_curves"][0]["level"] = "L2"
    mixed_path = tmp_path / "mixed.json"
    receipts.write(mixed_path, mixed)
    with pytest.raises(ValueError, match="L2"):
        cli.main([str(mixed_path) if arg == training[1] else arg for arg in freeze])

    def validation_read(path):
        if str(path) == training[1]:
            (tmp_path / fresh / "val.npz").read_bytes()
        return load(path)

    load = receipts.load
    with monkeypatch.context() as guard:
        guard.setattr(receipts, "load", validation_read)
        with pytest.raises(AssertionError, match="val.npz"):
            cli.main(freeze)
    # A failed blind call must release the process-wide guard for the next phase.
    assert (tmp_path / fresh / "val.npz").read_bytes()

    for path, key in ((descriptors, "export_sha256"), (roster, "roster_sha256")):
        payload = load(path)
        receipts.write(path, dict(payload, **{key: "0" * 64}))
        with pytest.raises(ValueError):
            cli.main(freeze)
        payload.pop(key)
        payload["val_files_opened"] = 1
        receipts.write(path, dict(payload, **{key: sc.canonical_sha256(payload)}))
        with pytest.raises(ValueError):
            cli.main(freeze)
        payload["val_files_opened"] = 0
        receipts.write(path, dict(payload, **{key: sc.canonical_sha256(payload)}))
