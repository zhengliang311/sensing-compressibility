"""Offline Stage 3C custody and historical exposure checks on synthetic data."""

import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from scripts.v2 import audit_stage3b_historical_exposure as audit
from scripts.v2 import build_stage3b_roster_and_crosswalk as builder
from scripts.v2 import export_stage3b_descriptors as exporter
from scripts.v2 import run_stage3b_blind_freeze as freeze
from scripts.v2 import run_stage3c_single_shot as cli
from sensingcompress.v2 import receipts, scaling_protocol as sc
from tests.test_v2_stage3b_freeze_runner import _cohort, _mechanistic


WEBTRIS = "webtris_all_active_L2"
PRIMARY = ("eea_L2", "eea_extra_L2")
RETRO = ("eea_retro_L2",)
ROSTER = "stage3b_roster_and_crosswalk.json"
EXPORT = "stage3b_l2_descriptors.json"
ALLOW = "frozen/stage3c_dev_allowlist.json"
FROZEN = "frozen/stage3b_frozen_l2_predictions.json"
COMPANION = "frozen/stage3b_frozen_retrospective_predictions.json"


@pytest.fixture(scope="module")
def stage3b(tmp_path_factory):
    """One actual 12+12 slice synthetic freeze shared by all custody probes."""
    root = tmp_path_factory.mktemp("stage3b")
    lower = {"eea_L0": 12, "eea_L1": 16, "tamu_voltage_N2000": 16}
    targets = {PRIMARY[0]: 28, PRIMARY[1]: 32, RETRO[0]: 16}
    common = _cohort(root, {**lower, **targets})
    train = [arg for p in lower for arg in ("--mech-json", str(_mechanistic(root, p)))]
    artifacts = root / "artifacts"
    artifacts.mkdir()
    roster, descriptors = str(artifacts / ROSTER), str(artifacts / EXPORT)
    with cli.no_validation_reads():
        builder.main([*common, "--lower-panels", ",".join(lower),
                      "--target-panels", ",".join(targets), "--out-json", roster])
        exporter.main(["--manifest-path", *common[1:], "--panels", ",".join(targets),
                       "--roster-json", roster, "--sparse-layers", "--out-json", descriptors])
        freeze.main(["freeze", *common, *train, "--roster-json", roster,
                     "--descriptors-json", descriptors, "--out-dir", str(artifacts / "frozen")])
    return artifacts, Path(common[1])


def _ledger_args(root, tmp_path):
    ledger = tmp_path / "ledger.txt"
    lines = [f"{receipts.digest(p)}  {p.relative_to(root).as_posix()}"
             for p in root.rglob("*") if p.is_file()]
    assert len(lines) == 8
    ledger.write_text("# External commitments\n\n" + "\n".join(lines), encoding="utf-8")
    return ["verify-remote-ledger", "--remote-root", str(root), "--ledger-txt", str(ledger),
            "--expected-roster-sha256", receipts.load(root / ROSTER)["roster_sha256"],
            "--expected-export-sha256", receipts.load(root / EXPORT)["export_sha256"],
            "--expected-primary-freeze-sha256", receipts.load(root / FROZEN)["freeze_sha256"],
            "--expected-retro-freeze-sha256", receipts.load(root / COMPANION)["freeze_sha256"],
            "--expected-allowlist-sha256", receipts.digest(root / ALLOW)]


def test_ledger_verifies_all_commitments_once(stage3b, tmp_path, capsys):
    root, _ = stage3b
    output = tmp_path / "verified.json"
    args = [*_ledger_args(root, tmp_path), "--out-json", str(output)]
    cli.main(args)
    result = receipts.load(output)
    assert json.loads(capsys.readouterr().out) == result
    assert (result["val_files_opened"], result["files_verified"], result["slices_verified"]) == (0, 8, 24)
    with pytest.raises(FileExistsError):
        cli.main(args)
    with pytest.raises(AssertionError, match="val.npz"):
        cli.main([*args, "--ledger-txt", str(tmp_path / "VAL.NPZ")])


@pytest.mark.parametrize("damage", ["bytes", "allowlist", "canonical", "slice", "count", "opened"])
def test_ledger_rejects_corruption(stage3b, tmp_path, damage):
    root = shutil.copytree(stage3b[0], tmp_path / "artifacts")
    if damage in ("canonical", "opened"):
        obj = receipts.load(root / EXPORT)
        if damage == "canonical":
            obj["changed"] = True
        else:
            obj["panels"][PRIMARY[0]]["val_files_opened"] = 1
            del obj["export_sha256"]
            obj["export_sha256"] = sc.canonical_sha256(obj)
        receipts.write(root / EXPORT, obj)
    if damage in ("slice", "count"):
        obj = receipts.load(root / COMPANION)
        if damage == "slice":
            obj["slices"][4]["freeze_sha256"] = "0" * 64
        else:
            obj["slices"].pop()
        del obj["freeze_sha256"]
        obj["freeze_sha256"] = sc.canonical_sha256(obj)
        receipts.write(root / COMPANION, obj)
    # Rebuild the byte ledger so the independent internal checks have to catch the change.
    args = _ledger_args(root, tmp_path)
    if damage == "bytes":
        (root / "frozen/stage3b_freeze_summary.json").write_bytes(b"changed")
    if damage == "allowlist":
        args[-1] = "0" * 64
    with pytest.raises(ValueError):
        cli.main(args)


def _release(stage3b, folder, panels=PRIMARY):
    root, manifest = stage3b
    retro = panels == RETRO
    suite = "retrospective_epa_l2" if retro else "primary_5l2"
    predictions = root / (COMPANION if retro else FROZEN)
    release = ["--release-dir", str(folder)]
    init = ["init-release", *release, "--release-id", suite + "_fixture", "--suite", suite,
            "--panels", ",".join(panels), "--code-commit", "synthetic",
            "--expected-roster-sha256", receipts.load(root / ROSTER)["roster_sha256"],
            "--expected-freeze-sha256", receipts.load(predictions)["freeze_sha256"],
            "--expected-allowlist-sha256", receipts.digest(root / ALLOW)]
    cli.main(init)
    common = [*release, "--splits-root", str(manifest.parent), "--roster-json", str(root / ROSTER),
              "--stage3c-allowlist-json", str(root / ALLOW),
              "--frozen-predictions-json", str(predictions)]
    run = ["run-panel", *common, "--manifest-path", str(manifest), "--out-dir", str(folder)]
    score = ["score-suite", *common, "--manifest", str(manifest), "--out-json", str(folder / "score.json")]
    return init, run, score


@pytest.fixture(scope="module")
def generated(stage3b, tmp_path_factory):
    files = {}
    for panels in (PRIMARY, RETRO):
        folder = tmp_path_factory.mktemp("generated")
        init, run, score = _release(stage3b, folder, panels)
        for panel in panels:
            cli.main([*run, "--panel", panel])
            score += ["--custody-json", str(folder / f"custody_{panel}.json")]
        files[panels] = folder, init, run, score
    return files


@pytest.mark.parametrize("panels", [PRIMARY, RETRO])
def test_single_shot_real_runner_and_scorer(generated, panels, tmp_path):
    folder, init, run, score = generated[panels]
    with pytest.raises(FileExistsError):
        cli.main(init)
    with pytest.raises(FileExistsError):
        cli.main([*run, "--panel", panels[0]])
    hashes = {}
    for panel in panels:
        receipt = receipts.load(folder / f"custody_{panel}.json")
        source = Path(receipt["mech_json_path"])
        hashes[panel] = receipts.digest(source)
        assert receipt["exit_code"] == 0 and receipt["wall_seconds"] > 0
        assert receipt["mech_json_sha256"] == hashes[panel]
        assert receipt["mech_json_bytes"] == source.stat().st_size
        assert (folder / f"attempt_{panel}.lock").exists()
    # A byte-identical copy can be consolidated on another host.
    copied = shutil.copyfile(source, tmp_path / "consolidated.json")
    score = [*score, "--mech-json-override", f"{panel}={copied}"]
    cli.main(score)
    completed = receipts.load(folder / "release_completed.json")
    report = folder / "score.json"
    assert receipts.load(report)["n_targets"] == len(panels) * 3 * 12
    assert completed["per_panel_custody_hashes"] == hashes
    assert completed["out_json_sha256"] == receipts.digest(report)
    with pytest.raises(FileExistsError, match="release_completed"):
        cli.main(score)
    assert receipts.digest(report) == completed["out_json_sha256"]


@pytest.mark.parametrize("damage", ["errors", "physical_errors", "standardized_errors", "allowlist",
                                    "mixed", "missing", "duplicate", "release_id", "existing"])
def test_score_rejects_substitution_before_subprocess(stage3b, generated, tmp_path, monkeypatch, damage):
    _, _, score = _release(stage3b, tmp_path)
    folder = generated[PRIMARY][0]
    first, second = (folder / f"custody_{p}.json" for p in PRIMARY)
    if damage in ("errors", "physical_errors", "standardized_errors"):
        # Reproduce Tier-W's substitution using real, already receipted curve arrays.
        original = receipts.load(first)
        result = receipts.load(original["mech_json_path"])
        for curve in result["canonical_curves"]:
            curve[damage] = [1e9] * len(curve[damage])
        changed = tmp_path / "substituted.json"
        receipts.write(changed, result)
        score += ["--mech-json-override", f"{PRIMARY[0]}={changed}"]
        reason = "custody SHA-256"
    elif damage == "allowlist":
        changed = tmp_path / "allowlist.json"
        changed.write_bytes((stage3b[0] / ALLOW).read_bytes() + b" ")
        score += ["--stage3c-allowlist-json", str(changed)]
        reason = "SHA-256"
    elif damage == "release_id":
        altered = dict(receipts.load(first), release_id="different")
        first = tmp_path / "foreign.json"
        receipts.write(first, altered)
        reason = "release_id"
    elif damage == "missing":
        reason = "Missing custody"
    elif damage == "existing":
        (tmp_path / "score.json").write_bytes(b"retained")
    else:
        second = first if damage == "duplicate" else generated[RETRO][0] / f"custody_{RETRO[0]}.json"
        reason = "Unexpected or duplicate"
    score += ["--custody-json", str(first)]
    if damage != "missing":
        score += ["--custody-json", str(second)]
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("scorer started"))
    if damage == "existing":
        with pytest.raises(FileExistsError):
            cli.main(score)
        assert (tmp_path / "score.json").read_bytes() == b"retained"
    else:
        with pytest.raises(ValueError, match=reason):
            cli.main(score)
        assert not (tmp_path / "score.json").exists()
        with pytest.raises(FileExistsError, match="score_attempt.lock"):
            cli.main(score)
    assert not (tmp_path / "release_completed.json").exists()


def test_production_panel_sets_and_default_pins(tmp_path):
    for name, (panels, digest) in cli.SUITES.items():
        args = ["init-release", "--release-dir", str(tmp_path / name), "--release-id", name,
                "--suite", name, "--code-commit", "fixture"]
        cli.main(args)
        lock = receipts.load(tmp_path / name / "release_lock.json")
        assert lock["expected_panels"] == sorted(panels)
        assert lock["expected_freeze_sha256"] == digest
        assert lock["expected_roster_sha256"] == cli.EXPECTED_ROSTER_SHA256
        assert lock["expected_allowlist_sha256"] == cli.EXPECTED_ALLOWLIST_SHA256
        with pytest.raises(ValueError, match="separate releases"):
            cli.main([*args, "--panels", ",".join(cli.PRIMARY_5_PANELS + cli.RETROSPECTIVE_EPA_PANELS)])


@pytest.mark.parametrize("damage", ["train.npz", "meta.npz", "val.npz", "panel", "extra", "absent"])
def test_panel_preflight_before_child_or_validation(stage3b, tmp_path, monkeypatch, damage):
    root, manifest = stage3b
    if damage == "absent":
        root = tmp_path / "artifacts"
        shutil.copytree(stage3b[0], root)
        receipts.write(root / ALLOW, [r for r in receipts.load(root / ALLOW) if r["panel_id"] != PRIMARY[0]])
    _, run, _ = _release((root, manifest), tmp_path)
    panel = RETRO[0] if damage == "panel" else PRIMARY[0]
    data = receipts.load(manifest)
    if damage == "val.npz":
        del data["sha256"][f"{panel}/{damage}"]
    elif damage in ("train.npz", "meta.npz"):
        data["sha256"][f"{panel}/{damage}"] = "0" * 64
    elif damage == "extra":
        run += ["--extra-check-allowlist-sha256", "0" * 64]
    receipts.write(tmp_path / "manifest.json", data)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("runner started"))
    with pytest.raises(ValueError):
        cli.main([*run, "--panel", panel, "--manifest-path", str(tmp_path / "manifest.json")])
    assert not (tmp_path / f"attempt_{panel}.lock").exists()


def test_failed_child_preserves_first_attempt(stage3b, tmp_path, monkeypatch):
    _, run, _ = _release(stage3b, tmp_path)
    panel = PRIMARY[0]
    run.extend(["--panel", panel])
    calls = []

    def failed(command, **kwargs):
        calls.append(command)
        assert all(kwargs["env"][key] == "1" for key in cli.THREAD_VARS)
        return subprocess.CompletedProcess(command, 7, "progress", "failure")

    monkeypatch.setattr(subprocess, "run", failed)
    with pytest.raises(RuntimeError, match="exited 7"):
        cli.main(run)
    failure = tmp_path / f"attempt_{panel}_failed.json"
    record = receipts.load(failure)
    assert (record["exit_code"], record["stdout"], record["stderr"]) == (7, "progress", "failure")
    assert not (tmp_path / f"custody_{panel}.json").exists()
    with pytest.raises(FileExistsError, match="attempt_"):
        cli.main(run)
    assert receipts.load(failure) == record and len(calls) == 1


def test_runner_cannot_replace_new_output(stage3b, tmp_path, monkeypatch):
    _, run, _ = _release(stage3b, tmp_path)
    panel = PRIMARY[0]
    output = tmp_path / f"mechanistic_{panel}.json"

    def simultaneous_output(command, **kwargs):
        stage = Path(command[command.index("--out-dir") + 1])
        output.write_bytes(b"reserved elsewhere")
        receipts.write(stage / output.name, dict(panel_id=panel))
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", simultaneous_output)
    with pytest.raises(FileExistsError):
        cli.main([*run, "--panel", panel])
    assert output.read_bytes() == b"reserved elsewhere"
    assert not (tmp_path / f"custody_{panel}.json").exists()


@pytest.mark.parametrize("damage", [None, "L2", "N10000", "manifest", "bytes", "digest", "file", "groups"])
def test_d4_anchors(tmp_path, damage):
    root = tmp_path / "anchors"
    manifest, out = root / "manifest.json", tmp_path / "receipt.json"
    hashes = {}
    for panel in cli.ANCHORS:
        folder = root / panel
        folder.mkdir(parents=True)
        for name in cli.SPLIT_FILES:
            path = folder / name
            if panel == "feederbw_4ch_p_mean" and name == "meta.npz":
                info = {} if damage == "groups" else {"voltage_group_ids": [11, 11, 14]}
                np.savez(path, metadata_json=json.dumps(info))
            else:
                np.savez(path, values=np.arange(3))
            hashes[f"{panel}/{name}"] = receipts.digest(path)
    if damage in ("L2", "N10000"):
        (root / f"another_{damage.lower()}").mkdir()
    if damage == "manifest":
        receipts.write(root / "manifest_other.json", dict(panels={"other": {"level": "L2"}}))
    val = f"{panel}/val.npz"
    if damage == "digest":
        del hashes[val]
    elif damage == "bytes":
        (root / val).write_bytes(b"mutated")
    elif damage == "file":
        (root / val).unlink()
    receipts.write(manifest, dict(sha256=hashes))
    args = ["verify-d4-anchors", "--anchors-root", str(root), "--manifest", str(manifest),
            "--out-json", str(out)]
    if damage:
        with pytest.raises(ValueError):
            cli.main(args)
        assert not out.exists()
    else:
        cli.main(args)
        panels = receipts.load(out)["panels"]
        assert panels["feederbw_4ch_p_mean"]["group_count"] == 2
        assert panels[panel]["sha256"]["val.npz"] == hashes[val]
        with pytest.raises(FileExistsError):
            cli.main(args)


def _audit_args(root, panel=WEBTRIS, *, repeated_draw=False):
    ids = [f"{i:05d}" for i in range(1, 729)]
    draws = [dict(rotation=i, held_site_ids=ids[i * 73:(i + 1) * 73]) for i in range(3)]
    if repeated_draw:
        draws[2]["held_site_ids"][0] = ids[0]
    target = dict(panel_id=panel, site_ids=ids, window_start="2024-02-12", window_end="2024-03-03",
                  variable="vehicle_count" if panel == WEBTRIS else "daily_mean_discharge")
    roster = dict(val_files_opened=0, prior_use_crosswalk={panel: target},
                  novel_sentinel_rotations={panel: draws})
    roster["roster_sha256"] = sc.canonical_sha256(roster)
    receipts.write(root / "roster.json", roster)
    return ["--roster-json", str(root / "roster.json"), "--target-panels", panel,
            "--expected-roster-sha256", roster["roster_sha256"], "--out-json", str(root / "audit.json")]


@pytest.mark.parametrize("overlaps", [[], ["00074", "00075"]])
def test_audit_historical_743_vs_728(tmp_path, overlaps):
    args = _audit_args(tmp_path)
    before = (tmp_path / "roster.json").read_bytes()
    old = tmp_path / "webtris_m25_L0_cutoff_w6"
    old.mkdir()
    ids = overlaps + [str(i) for i in range(1000, 1743 - len(overlaps))]
    np.savez(old / "meta.npz", site_ids=ids)
    receipts.write(old / "manifest.json", dict(
        panel_id=old.name, variable="vehicle_count", val_date_range=["2024-02-12", "2024-03-03"],
        roles=["historical_target", "validation_input", "calibration_use", "whole_field_diagnostic"]))
    for directory in (old, tmp_path / WEBTRIS):
        directory.mkdir(exist_ok=True)
        (directory / "val.npz").write_bytes(b"sealed")
    audit.main([*args, "--historical-panel-dir", f"{old.name}={old}"])
    assert (tmp_path / "roster.json").read_bytes() == before
    report = receipts.load(tmp_path / "audit.json")
    assert report["val_files_opened"] == 0
    result = report["panels"][WEBTRIS]
    assert result["disjoint_across_rotations"] is True
    assert result["stratum"] == ("descriptive_historical_overlap" if overlaps else "operational_novel")
    assert result["total_overlapping_window_held_overlap"] == len(overlaps)
    source = result["sources"][old.name]
    assert source["recovered_site_count"] == 743
    assert set(source["roles"]) == {"target", "validation_input", "calibration", "whole_field"}
    assert source["union"]["total_held_sentinels"] == 219
    for key in ("r0", "r1", "r2", "union"):
        expected = overlaps if key in ("r1", "union") else []
        assert source[key]["overlapping_window_held_overlap_count"] == len(expected)
        assert source[key]["overlapping_site_ids_sample"] == expected


def test_audit_provider_aliases_and_inclusive_windows(tmp_path):
    panel = "usgs_conus_L2_q"
    args = _audit_args(tmp_path, panel)
    old = tmp_path / "usgs.json"
    receipts.write(old, dict(family="F7", variable="daily_mean_discharge",
                             window_start="2024-01-01", window_end="2024-02-11",
                             rotations=[dict(held_site_ids=[" USGS-000001 "])]))
    current = tmp_path / "gauges.csv"
    current.write_text("site_id,family,variable,window_start,window_end\n"
                       "USGS-2,F7,daily_mean_discharge,2024-01-01,2024-02-12\n"
                       "USGS-3,F7,temperature,2024-01-01,2024-02-12\n", encoding="utf-8")
    audit.main([*args, "--historical-json", f"old={old}", "--historical-id-file", f"gauges={current}"])
    sources = receipts.load(tmp_path / "audit.json")["panels"][panel]["sources"]
    assert sources["old"]["union"]["any_window_held_overlap_count"] == 1
    assert sources["old"]["union"]["overlapping_window_held_overlap_count"] == 0
    assert sources["gauges"]["union"]["overlapping_site_ids_sample"] == ["00002"]


def test_audit_usgs_calendar_and_physical_aliases(tmp_path):
    panel = "usgs_conus_L2_q"
    args = _audit_args(tmp_path, panel)
    roster = receipts.load(tmp_path / "roster.json")
    roster["prior_use_crosswalk"][panel]["sites"] = [
        dict(station_id="00074", physical_alias_component="usgs::9911")]
    del roster["roster_sha256"]
    roster["roster_sha256"] = sc.canonical_sha256(roster)
    args[args.index("--expected-roster-sha256") + 1] = roster["roster_sha256"]
    receipts.write(tmp_path / "roster.json", roster)

    folder = tmp_path / "usgs_huc05_L0_q"
    folder.mkdir()
    info = dict(variable="daily_mean_discharge", train_end="2024-02-11T00:00:00",
                val_end="2024-03-01T00:00:00", alias_components=["USGS-009911"])
    np.savez(folder / "meta.npz", site_ids=["USGS-9999"], metadata_json=json.dumps(info))
    audit.main([*args, "--historical-panel-dir", f"huc05={folder}"])
    result = receipts.load(tmp_path / "audit.json")["panels"][panel]
    assert not result["unrecoverable_sources"]
    source = result["sources"]["huc05"]
    assert source["windows"] == [["2024-02-12", "2024-03-01"]]
    assert source["r1"]["overlapping_site_ids_sample"] == ["00074"]


def test_audit_nested_sources_keep_missing_cohorts_and_distinct_windows(tmp_path):
    args = _audit_args(tmp_path)
    summary = tmp_path / "summary.json"
    receipts.write(summary, {"panels": {
        "webtris_m25_L0": {"n_sites": 735},
        "webtris_m25_L0_cutoff_w6": {"canonical_curves": [
            {"supported_site_ids": ["webtris::74"], "candidate_site_ids": ["75"],
             "sentinel_ids": ["00075"]}]},
        "eea_L0": {"site_ids": ["76"]},
    }})
    ids = tmp_path / "legacy.txt"
    ids.write_text("00077\n00078\n", encoding="utf-8")
    audit.main([*args, "--historical-json", f"summary={summary}",
                "--historical-id-file", f"{WEBTRIS}={ids}"])
    result = receipts.load(tmp_path / "audit.json")["panels"][WEBTRIS]
    assert result["total_any_window_held_overlap"] == 4
    assert result["total_overlapping_window_held_overlap"] == 2
    assert result["sources"]["summary"]["r1"]["overlapping_site_ids_sample"] == ["00074", "00075"]
    assert {s["label"] for s in result["unrecoverable_sources"]} == {"summary", WEBTRIS}


@pytest.mark.parametrize("unrecoverable", [True, False])
def test_audit_unrecoverable_source_or_repeated_draw(tmp_path, unrecoverable):
    args = _audit_args(tmp_path, repeated_draw=not unrecoverable)
    if unrecoverable:
        args += ["--unrecoverable-source", f"{WEBTRIS}:M25_735:missing site IDs"]
    audit.main(args)
    result = receipts.load(tmp_path / "audit.json")["panels"][WEBTRIS]
    assert result["stratum"] == "descriptive_historical_overlap"
    assert bool(result["unrecoverable_sources"]) == unrecoverable
    assert result["disjoint_across_rotations"] == unrecoverable


def test_audit_hook_and_external_roster_pin(tmp_path):
    args = _audit_args(tmp_path)
    forbidden = tmp_path / "VaL.npz"
    receipts.write(forbidden, {"site_ids": ["00001"]})
    with pytest.raises(AssertionError):
        audit.main([*args, "--historical-json", f"{WEBTRIS}={forbidden}"])
    args[args.index("--expected-roster-sha256") + 1] = "0" * 64
    with pytest.raises(ValueError):
        audit.main(args)
    assert not (tmp_path / "audit.json").exists()
