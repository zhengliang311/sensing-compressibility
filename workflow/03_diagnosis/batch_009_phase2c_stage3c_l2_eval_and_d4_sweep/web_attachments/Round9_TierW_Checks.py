"""Round 9 independent offline audit. Python 3.10+, standard library.
Usage: python Round9_TierW_Checks.py round9_stage3c_receipts.zip [--repo /path/to/pinned/checkout]
Can also use the unpacked receipts directory. No network, raw outcomes, or experimental runs.
--repo adds checks against the Stage 3B summary, published metadata and R7 CUDA canaries.
Use the exact checkout without a text-mode line-ending conversion for byte comparisons.
"""

import argparse
import csv
import json
import math
import zipfile
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import fmean

REV = "8ff5934860e456bdaac64e36d67ac160230205fb"
OLD = "workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results"
B9 = "workflow/03_diagnosis/batch_009_phase2c_stage3c_l2_eval_and_d4_sweep/results"
# SHA-256 over pinned GitHub bytes. Only three supplementary members use CRLF in the uploaded ZIP.
PINS = {
    "custody_eea_europe_L2.json": "6e65a8593081c0318a7a64bbc1be09bbd5c5955553ae9bc9aa7d09d3ef66789c",
    "custody_epa_us_L2.json": "f2ec911e36dd31bdb6ae876d45ccc6ca2fb04b81c4a380c04d7a15043f22e355",
    "custody_simbench_L2.json": "62ec02f704d56570ae5048287011e8e9d7801979138ae67e4dd76e5e93013cec",
    "custody_tamu_voltage_N10000.json": "9e0af90fc6e291c47e2abcb85336d64bdb919feb87e5b522086d0d9b28ebbec4",
    "custody_usgs_conus_L2_q.json": "7daee5551ce01977784886fd9fd63e73b91ff443f6dff5fede3be274032e1f1d",
    "custody_webtris_all_active_L2.json": "5895c8dafb9c767b4e4bb9151558cfb9599260bf455836831da3d7984daa3975",
    "gpu2_remote_rehash_receipt.txt": "c5a07c2319703bd6c9d14d8bef0e52c96fe8c8d99c9cc9a43517e9a94a42f6ee",
    "ledger_verification_receipt.json": "e41d588c588220696ba59698a70aedd923e35bff347ff674f9502a0ef0be8861",
    "primary_5l2_release_completed.json": "2f23dd65e7cc78554636272af1395a26e075ae17da9d0abea21ffb98319157ac",
    "retro_epa_release_completed.json": "5db9ebcccc038821c310f8c591dd5f778e14b682cc0bc3608000d961b944f8d8",
    "stage3b_historical_exposure_reconciliation.json": "ace939eb58e61714bd499f9a39ac0767288f3fc57bded84af039aa7737f85b95",
    "stage3b_legacy_v1_historical_reconciliation.json": "f2a404f5fde5eee5b79bf27b1cdc4068d07ceb24417bfd7a316ba0e63eb4d017",
    "stage3c1_preaccess_release_record.md": "a46123d8ea4335422e3700e0f9e492a0b5ab1bd8e141408f316a530bbb5b58f1",
    "stage3c2_option_a_d4_compact_summary.json": "805ff91f76dfea603ab4b2c609daab93d2632d109ed19fbcbac65098faa30538",
    "stage3c2_option_a_d4_per_fit_provenance.json": "2594a9fd2ae43e36121f86c5e81bd50bc93bf529abeaff2c7561895d93063893",
    "stage3c_path1_path2_analysis.json": "6ac8ebb6d962d45ed4835035a57eb0d0693a345318a529ddd0b67e380dda5d72",
    "stage3c_primary_5l2_scored_report.json": "25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12",
    "stage3c_q3_and_tamu_audit.json": "38edbaf822a5c7a153ce4e0ae332de895386f7de97971abef2cd26ec84d95bfd",
    "stage3c_retro_epa_scored_report.json": "ac28022c9e5a82282781f0d6e38174d4be13d88ced412d28d4f3c8114a0c654d",
    "stage3c_usgs_conus_service_divergence_decomposition.json": "a97e74cbb4a9b504f2209b3330b8096dd19514d77481b371c284e4ddaee5c985",
}
CRLF = [
    "stage3b_legacy_v1_historical_reconciliation.json",
    "stage3c2_option_a_d4_per_fit_provenance.json",
    "stage3c_q3_and_tamu_audit.json",
]
PRIMARY = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
RETRO = "82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc"
ROSTER = "78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705"
ALLOW = "3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a"
EXPORT = "cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd"
FAMILIES = {
    "eea": "eea_europe_L2",
    "webtris": "webtris_all_active_L2",
    "usgs": "usgs_conus_L2_q",
    "tamu_synthetic_us": "tamu_voltage_N10000",
    "simbench_synthetic_eu": "simbench_L2",
}
REAL = list(FAMILIES)[:3]
LL, BR, CG, MAE = "proper_log_score", "achievability_brier", "calibration_gap", "log_budget_mae"
A, CSP, F = "path_a", "path_a_common_size_prior", "null_const_frac"


def digest(data):
    return sha256(data).hexdigest()


def mean(values):
    v = [x for x in values if x is not None]
    return fmean(v) if v else None


def close(x, y, t=1e-12):
    if x is None or y is None:
        assert x is y, (x, y)
    else:
        assert abs(x - y) <= t, (x, y, t)


def read_files(path, repo):
    if path.is_dir():
        raw = {k: (path / k).read_bytes() for k in PINS}
    else:
        with zipfile.ZipFile(path) as z:
            assert sorted(z.namelist()) == sorted(PINS)
            raw = {k: z.read(k) for k in PINS}
    normalized = []
    for k, v in raw.items():
        if k in CRLF and b"\r\n" in v:
            v = v.replace(b"\r\n", b"\n")
            normalized.append(k)
        assert digest(v) == PINS[k], k
        if repo:
            assert (repo / B9 / k).read_bytes() == v
    print("PASS 20/20 pinned artifacts. CRLF-only conversions:", normalized)
    return raw


def load(raw, stem):
    return json.loads(raw[stem + ".json"])


def custody(raw, repo):
    j = lambda x: load(raw, x)
    ledger = j("ledger_verification_receipt")
    assert ledger == {
        "files_verified": 8,
        "slices_verified": 24,
        "val_files_opened": 0,
        "roster_sha256": ROSTER,
        "export_sha256": EXPORT,
        "primary_freeze_sha256": PRIMARY,
        "retro_freeze_sha256": RETRO,
        "allowlist_sha256": ALLOW,
    }
    assert (
        b"PASS 8/8 host byte hashes, 4/4 canonical objects, 24 slice hashes"
        in raw["gpu2_remote_rehash_receipt.txt"]
    )
    starts = []
    for label, tag, commit, panels in [
        ("primary_5l2", "primary_5l2", PRIMARY, set(FAMILIES.values())),
        ("retro_epa", "retrospective_epa_l2", RETRO, {"epa_us_L2"}),
    ]:
        end = j(label + "_release_completed")
        assert (
            end["freeze_sha256"] == commit
            and end["roster_sha256"] == ROSTER
            and end["suite"] == tag
        )
        assert end["allowlist_sha256"] == ALLOW and set(end["per_panel_custody_hashes"]) == panels
        for name, h in end["per_panel_custody_hashes"].items():
            c = j("custody_" + name)
            for k in ["release_id", "suite", "allowlist_sha256", "roster_sha256", "freeze_sha256"]:
                assert c[k] == end[k]
            assert (
                c["panel"] == name
                and c["exit_code"] == 0
                and c["mech_json_sha256"] == h
                and c["threads"] == 1
            )
            assert c["started_at_utc"] < c["completed_at_utc"] < end["completed_at_utc"]
            starts.append(datetime.fromisoformat(c["started_at_utc"]))
        original = raw[Path(end["out_json"]).name]
        assert (
            digest(original) == end["out_json_sha256"]
            and json.loads(original)["freeze_sha256"] == commit
        )
        print(tag, digest(original))
    # Pinned GitHub created_at of 380b1611. This alone cannot prove absence of other host accesses.
    lag = (min(starts) - datetime.fromisoformat("2026-12-25T13:28:47+00:00")).total_seconds()
    assert lag > 0
    print(
        "PASS six receipt-to-completion links. First recorded start minus pre-access commit (s)",
        lag,
    )
    h = j("stage3b_historical_exposure_reconciliation")
    assert h["val_files_opened"] == 0 and h["roster_sha256"] == ROSTER
    rows = 0
    for fam, n in zip(REAL, [73, 608, 778]):
        item = h["panels"][FAMILIES[fam]]
        assert item["disjoint_across_rotations"] and not item["unrecoverable_sources"]
        for s in item["sources"].values():
            for i in range(3):
                v = s["r" + str(i)]
                assert (
                    v["total_held_sentinels"] == n
                    and v["any_window_held_overlap_count"]
                    == v["overlapping_window_held_overlap_count"]
                    == 0
                )
                rows += 1
    assert rows == 48
    legacy = j("stage3b_legacy_v1_historical_reconciliation")
    ee = legacy["eea_europe_L2"]
    assert (
        sum(x["n_overlap_with_legacy_v1_eea_669"] for x in ee["rotations"].values())
        == 182
        == ee["union_n_overlap_with_legacy_v1_eea_669"]
    )
    if repo:
        assert (
            digest((repo / "scripts/v2/run_stage3c_single_shot.py").read_bytes())
            == "f3ed9b0ac91ba359150af16ae53e2d8fc0ebba8016bdf3c341a367fd0749aaa7"
        )
        assert digest((repo / OLD / "stage3c_dev_allowlist.json").read_bytes()) == ALLOW
        with (repo / ee["legacy_source"].replace(chr(92), "/")).open(encoding="utf-8-sig") as fp:
            ids = {row["station_eoi_code"] for row in csv.DictReader(fp)}
        sample = {code for x in ee["rotations"].values() for code in x["sample_overlap_ids"]}
        assert len(ids) == 669 and len(sample) == 30 and sample <= ids
    print(
        "PASS 48 reported v2 historical checks and EEA legacy counts. Full held IDs are not in the ZIP."
    )


def key(x):
    return x["metric"], x["placement"], x["eps_ratio"]


def check_suites(raw, repo):
    p = load(raw, "stage3c_primary_5l2_scored_report")
    e = load(raw, "stage3c_retro_epa_scored_report")
    a = load(raw, "stage3c_path1_path2_analysis")
    slices = p["slices"]
    models = list(slices[0]["metrics"])
    nulls = [m for m in models if m.startswith("null_")]
    fitted = [m for m in models if m.startswith("path_")]
    assert len(nulls) == 6 and len(fitted) == 4
    keys = set(
        product(("physical", "equal_site_standardized"), ("P2_phys", "P2_std", "MI"), (0.25, 0.50))
    )
    for suite, n, hits, nt, nepa in [(p, 180, 82, 51, 6), (e, 36, 0, 45, 0)]:
        assert (
            suite["n_targets"] == suite["n_scored"] == n
            and suite["n_unestimable"] == suite["n_zero_hits"] == 0
        )
        assert suite["roster_sha256"] == ROSTER and len(suite["slices"]) == 12
        assert {key(s["slice"]) for s in suite["slices"]} == keys
        assert sum(s["metrics"][A]["n_hits"] for s in suite["slices"]) == hits
        nd = 0
        for s in suite["slices"]:
            fold = s["folds"][0]
            assert fold["train_parents"].count("epa") == nepa and len(fold["train_indices"]) == nt
            assert fold["test_indices"] == list(range(n // 12))
            assert set(s["family_deltas"]) == (set(FAMILIES) if nepa else {"epa"})
            for m, group in s["deltas"].items():
                for b, v in group.items():
                    for k, x in v.items():
                        y, z = s["metrics"][m][k], s["metrics"][b][k]
                        close(x, None if y is None or z is None else y - z)
                        nd += int(x is not None)
        print("Suite", n, "hits", hits, "non-null deltas", nd)
    frozen = {}
    if repo:
        src = (repo / OLD / "stage3b_freeze_summary.json").read_bytes()
        assert digest(src) == "be5858ec0c7cc073d81f975f06d58540581a97fac25d81e92a31e5b2d1e8e40d"
        frozen = {(key(x), x["panel_id"]): x["models"] for x in json.loads(src)["forecasts"]}

    def parent(s, m, f, k):
        value = s["metrics"][m][k]
        if k == MAE:
            if count(s, f) == 0:
                return None
            mult = sum(count(s, t) > 0 for t in FAMILIES) - 1
        else:
            mult = 4
        return value - mult * s["leave_one_family_influence"][f][m][k] if mult else value

    def count(s, f):
        # Four panels have constant hit status across all cells in the Path I summary.
        if f == "usgs":
            return s["metrics"][A]["n_hits"] - 6
        return 3 if f in ("webtris", "simbench_synthetic_eu") else 0

    def score(s, m, f, k):
        if k in [LL, BR, MAE]:
            return parent(s, m, f, k)
        nh = count(s, f)
        rate = nh / 3
        prob = parent(s, m, f, CG) + rate
        if frozen:
            expected = frozen[key(s["slice"]), FAMILIES[f]][m]["mean_achievability"]
            close(prob, expected)
            prob = expected
        # Rotation means approximate individual risks. Check the implied Brier score within 1e-10.
        close(parent(s, m, f, BR), rate * (1 - prob) ** 2 + (1 - rate) * prob**2, 1e-10)
        binary = -(rate * math.log(prob) if nh else 0) - (
            (1 - rate) * math.log1p(-prob) if nh < 3 else 0
        )
        if k == "binary":
            return binary
        return (parent(s, m, f, LL) - binary) / rate if nh else None

    def macro(s, m, fams, k):
        return mean(score(s, m, f, k) for f in fams)

    def agg(m, fams, k, service=None):
        return mean(
            macro(s, m, fams, k) for s in slices if not service or s["slice"]["metric"] == service
        )

    def wins(m, fams):
        y = [
            [macro(s, m, fams, k) < min(macro(s, b, fams, k) for b in nulls) for k in [LL, BR]]
            for s in slices
        ]
        return sum(t[0] for t in y), sum(t[1] for t in y), sum(all(t) for t in y)

    byid = {v: k for k, v in FAMILIES.items()}
    groups = {
        "all_5_primary": list(FAMILIES),
        "strict_zero_v1_2_real": ["eea", "usgs"],
        "operational_3_real": REAL,
        "descriptive_2_synthetic_10k": list(FAMILIES)[3:],
    }
    for name, fam in byid.items():
        groups["panel_" + name] = [fam]
        groups["lopo_minus_" + name] = [x for x in FAMILIES if x != fam]
    assert set(groups) == set(a["strata_summary"])
    for name, fs in groups.items():
        rec = a["strata_summary"][name]
        assert rec["n_records"] == len(fs) * 36 and rec["outcome_taxonomy"].get(
            "positive_hit", 0
        ) == sum(count(s, f) for s in slices for f in fs)
        for m in models:
            expected = {
                "overall_log_loss": agg(m, fs, LL),
                "std_log_loss": agg(m, fs, LL, "equal_site_standardized"),
                "phys_log_loss": agg(m, fs, LL, "physical"),
                "brier": agg(m, fs, BR),
                "hit_nohit_log_loss": agg(m, fs, "binary"),
                "cond_budget_log_loss_on_hits": agg(m, fs, "conditional"),
                "log_budget_mae_on_hits": agg(m, fs, MAE),
                "n_slices_with_hits": sum(any(count(s, f) > 0 for f in fs) for s in slices),
            }
            for k, v in expected.items():
                close(v, rec["models"][m][k], 5.0001e-5)
        for m, w in rec["slice_wins_vs_all6_nulls"].items():
            assert wins(m, fs)[0] == w
        desc = "EEA plus USGS (legacy overlap)" if name.startswith("strict_zero") else name
        print(
            desc,
            "A LL and Brier",
            *(round(agg(A, fs, k), 6) for k in [LL, BR]),
            "wins LL/Brier/joint",
            wins(A, fs),
        )
    for s in slices:
        for f in FAMILIES:
            for m in fitted:
                for b in nulls:
                    for k in (LL, BR, CG):
                        close(
                            parent(s, m, f, k) - parent(s, b, f, k), s["family_deltas"][f][m][b][k]
                        )
        gap = parent(s, A, "usgs", LL) - parent(s, F, "usgs", LL)
        if gap > 0:
            print("USGS loss vs constant fraction", key(s["slice"]), gap)
    print("PASS 14 strata × 10 models × 8 displayed fields")
    for m in (A, F, CSP):
        print(
            "USGS",
            m,
            "phys/std",
            *[agg(m, ["usgs"], LL, k) for k in ("physical", "equal_site_standardized")],
        )
    total = agg(A, FAMILIES, LL)
    binary = agg(A, FAMILIES, "binary")
    print(
        "LL total/binary/parent-macro conditional/per-hit conditional",
        total,
        binary,
        agg(A, FAMILIES, "conditional"),
        (total - binary) * 180 / 82,
    )
    print("EPA LL", mean(s["metrics"][A][LL] for s in e["slices"]))
    for k in (LL, BR):
        assert all(s["metrics"][A][k] < min(s["metrics"][m][k] for m in nulls) for s in e["slices"])
    for panel, traces in (
        a["path2_power_stress_test"] | a["path2_real_operational_stress_test"]
    ).items():
        for cell, trials in traces.items():
            service, ep = cell.split("|eps=")
            s = next(ss for ss in slices if key(ss["slice"]) == (service, "P2_phys", float(ep)))
            assert sum(t["obs_status"] == "positive_hit" for t in trials) == count(s, byid[panel])
            for label, m in [
                ("path_a", A),
                ("size_csp", "null_size_only_common_size_prior"),
                ("const_frac", F),
                ("path_a_csp", CSP),
            ]:
                close(
                    mean(t[label + "_ll"] for t in trials), parent(s, m, byid[panel], LL), 5.0001e-5
                )
    print("PASS 60 P2_phys observed hit labels, 80 parent-slice log losses at stored precision")


def mechanism(raw):
    q = load(raw, "stage3c_q3_and_tamu_audit")
    ctr = 0
    rates = {
        "ff_rate_given_declared": ("false_feasible", "declarations"),
        "fa_rate_given_achievable": ("false_abstain", "achievable"),
        "boundary_ff_rate": ("boundary_false_feasible", "boundary_declarations"),
    }
    for group, table in q["q3_aggregate"].items():
        ids = {
            "primary_5_l2": list(FAMILIES.values()),
            "real_3_l2": [FAMILIES[x] for x in REAL],
            "retro_epa_l2": ["epa_us_L2"],
        }[group]
        for label, agg in table.items():
            rows = [
                r
                for name in ids
                for r in q["panels"][name]["budget_sufficiency_rows"]
                if r["method"] + "__" + r["predictor"] == label
            ]
            assert len(rows) == len(ids) == agg["panels"]
            for k, x in agg.items():
                if k in rates:
                    a, b = rates[k]
                    close(x, agg[a] / agg[b] if agg[b] else None, 5.0001e-5)
                elif k != "panels":
                    assert x == sum(r[k] for r in rows)
                ctr += 1
            if group == "primary_5_l2" and label.endswith("__mask_averaged_mismatched_risk"):
                print(
                    label.split("__")[0],
                    "FF/declared, FA/achievable, successes",
                    *(
                        agg[k]
                        for k in (
                            "false_feasible",
                            "declarations",
                            "false_abstain",
                            "achievable",
                            "successes",
                        )
                    ),
                )
    print("Q3 verified aggregate fields", ctr)
    for name, y in q["panels"].items():
        b = next(
            r
            for r in y["budget_sufficiency_rows"]
            if r["method"] == "option_b_regime_envelope"
            and r["predictor"] == "mask_averaged_mismatched_risk"
        )
        print(
            name,
            "B vs A newly served, lost, max delete-one FF",
            b["paired_excess_vs_option_a"]["newly_served_by_b"],
            b["paired_excess_vs_option_a"]["lost_vs_a"],
            b.get("max_delete_one_ff"),
        )
    for x in q["tamu_std_dip_audit"].values():
        for name, m in x["models"].items():
            prob = m["achievability"]
            close(math.log(prob / (1 - prob)), m["z_threshold"], 5.001e-5)
    u = load(raw, "stage3c_usgs_conus_service_divergence_decomposition")
    print("USGS layer weights", u["layer_weights"])
    for rot, data in u["rotations"].items():
        for b, t in data["budgets"].items():
            assert max(t["verify_max_abs_diff"].values()) < 1e-12
            close(
                t["phys_rmse_m3s"] / data["official_phys_train_scale"],
                t["phys_rel_to_train_scale"],
                5.01e-5,
            )
            close(
                t["eq_std_rmse"] / data["official_std_train_scale"],
                t["eq_std_rel_to_train_scale"],
                5.01e-5,
            )
            sd = t["by_training_sd"]["top_5pct_sd"]
            da = t["by_drainage_area"]["Q4_large_da"]
            print(
                rot,
                b,
                "resolved",
                data["n_resolved_held"],
                "high SD SSE share baseline/gain",
                sd["share_of_total_base_phys_sse"],
                sd["share_of_total_phys_sse_gain"],
                "DA Q4 gain share",
                da["share_of_total_phys_sse_gain"],
            )


def check_d4(d, canaries=None):
    import statistics as stat

    compact = json.loads(d["stage3c2_option_a_d4_compact_summary.json"])
    provenance = json.loads(d["stage3c2_option_a_d4_per_fit_provenance.json"])
    assert compact["remote_file_sha256"] == provenance["r9_source_files"]
    assert (
        compact["total_baseline_scores"] == 72
        and compact["total_aligned_groups"] == 36
        and compact["aligned_group_score_counts"] == [23]
    )
    fits = provenance["fits"]
    assert len(fits) == len({r["design_hash"] for r in fits}) == 756
    assert all(math.isfinite(r["val_rmse"]) for r in fits)
    key = lambda r: (r["panel"], r["rotation"], r["budget"], r["variant"], r["seed"])
    rows = {key(r): r for r in fits}
    assert len(rows) == 756
    assert {key(r) for r in fits} == {
        (p, i, int(b), v, j)
        for p, table in compact["panels"].items()
        for b, col in table["budgets"].items()
        for i in range(3)
        for v in col["natural_d4_mean_rmse"]
        for j in (20261222, 20261223, 20261224)
    }
    assert all(r["budget_convention"] == "round5_legacy_ceil_total" for r in fits)
    assert len({(r["panel"], r["rotation"], r["sentinels_sha256"]) for r in fits}) == 12
    assert (
        len({(r["panel"], r["rotation"], r["budget"], r["retained_prefix_sha256"]) for r in fits})
        == 36
    )
    print("Design labels, full factorial, score finiteness and 12 source digest pairs agree.")
    repeats = {key(r) for r in fits if r["is_canary_repeat"]}
    assert len(repeats) == 84
    assert all(
        r["canary_match_type"] == "exact_design_hash"
        and r["r7_stop_epoch"] == r["stop_epoch"]
        and r["r7_val_rmse"] == r["val_rmse"]
        for r in fits
        if r["is_canary_repeat"]
    )
    if canaries:
        comp = lambda item: sha256(
            json.dumps(item, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        actual = set()
        for filename, m in provenance["r7_canary_files"].items():
            data = Path(canaries, filename).read_bytes()
            assert sha256(data).hexdigest() == m["sha256"] and len(data) == m["bytes"]
            canary = json.loads(data)
            layout = {g["b"]: g["retained"] for g in canary["layouts"]}
            for panel, z in canary["panels"].items():
                if panel not in compact["panels"]:
                    continue
                for val in z["per_seed"]:
                    k = (panel, 0, val["b"], val["model"], val["seed"])
                    actual.add(k)
                    r = rows[k]
                    assert r["val_rmse"] == val["rmse"] and r["stop_epoch"] == val["stop_epoch"]
                    assert r["retained_prefix_sha256"] == comp(layout[val["b"]])
                    assert r["sentinels_sha256"] == comp(canary["sentinel_ids"])
                    assert r["canary_file"] == filename
        assert repeats == actual
        print(
            "84/84 R7 canary design tuples, held ID and retained-index digests, RMSEs and stop epochs match."
        )
    wins = Counter()
    for panel, z in compact["panels"].items():
        for budget, col in z["budgets"].items():
            linear = col["baselines_natural_mean_rmse"]
            baseline = min(linear.values())
            assert col["best_linear"]["rmse"] == baseline
            agg = {}
            for variant, ref in col["natural_d4_mean_rmse"].items():
                y = [
                    x["val_rmse"]
                    for k, x in rows.items()
                    if k[0] == panel and k[2] == int(budget) and k[3] == variant
                ]
                assert len(y) == 9 and abs(stat.fmean(y) - ref) <= 5.000001e-7, (
                    panel,
                    budget,
                    variant,
                    stat.fmean(y),
                    ref,
                )
                agg[variant] = stat.fmean(y)
                wins[variant] += int(agg[variant] < baseline)
            assert min(agg, key=agg.get) == col["best_d4"]["model"]
            assert abs(min(agg.values()) - baseline - col["d4_minus_best_linear"]) < 1.1e-6
            sign = "D4_signed_readout"
            un = "D4_full"
            delta = [
                rows[k]["val_rmse"] - rows[(*k[:3], un, k[-1])]["val_rmse"]
                for k in sorted(rows)
                if k[0] == panel and k[2] == int(budget) and k[3] == sign
            ]
            rdiff = [round(stat.fmean(delta[i : i + 3]), 5) for i in (0, 3, 6)]
            print(
                panel,
                budget,
                "signed minus best linear (%)",
                round(100 * (agg[sign] / baseline - 1), 3),
                "vs full, by rotation",
                rdiff,
                "signed wins",
                sum(x < 0 for x in delta),
            )
    for panel in compact["panels"]:
        diff = [
            rows[k]["val_rmse"] - rows[(*k[:3], "D4_full", k[-1])]["val_rmse"]
            for k in rows
            if k[0] == panel and k[3] == "D4_signed_readout" and k not in repeats
        ]
        print(panel, "new signed vs full wins", sum(x < 0 for x in diff), "of", len(diff))
    assert wins["D4_signed_readout"] == 5 and wins["D4_full"] == 1
    print("D4 wins vs best linear:", wins)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python -O. Checks use assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--repo", type=Path)
    parser.add_argument(
        "--canaries",
        type=Path,
        help="Optional directory with two original Round 7 CUDA canary files",
    )
    args = parser.parse_args()
    files = read_files(args.receipts, args.repo)
    custody(files, args.repo)
    check_suites(files, args.repo)
    mechanism(files)
    canaries = args.canaries
    if args.repo and not canaries:
        folder = (
            args.repo / "workflow/03_diagnosis/batch_007_phase2c_stage3a_and_r61_hardening/results"
        )
        canaries = next(folder.rglob("grouped_d4_canary_feederbw.json")).parent
    check_d4(files, canaries)
    print("PASS scoped checks. No inference of host access history or raw outcome recovery.")
