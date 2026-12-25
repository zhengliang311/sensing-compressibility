#!/usr/bin/env python3
"""Independent offline checks for sensing-compressibility @ 745e96da.

python Round8_TierW_Checks.py round8_stage3b_receipts.zip
Optional --remote-root /path/to/r8_stage3b_definitive reads only the eight
pre-outcome files named in the ledger. Never supply a validation directory.
Optional --synthetic-repo /path/to/745e96da imports the pinned v2 test
fixtures with project dependencies and runs two scratch-only probes.
The default and remote hash checks use only the Python standard library.
No live scoring, submission, NPZ searches or real outcome reads.
"""

import argparse
import json
import math
import sys
import zipfile
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import fmean

COMMIT = "745e96dacd0778739291760e41f2fd0be4f14823"
# Pinned Round 8 results directory, raw file hashes
FILES = {
    "hubeau_L1_q_manifest.json": "b8a73a41f717dcbc4d593136e18eb9d09a51d5fadf6d97344f151964ef830e1e",
    "l0_l1_20panel_compact_summary.json": "67532c8917725fed20952a2f86468a4426ef7a32d3edc99f2728457e2e109cec",
    "rehearsal_freeze_sha256.txt": "e4cf6518ba6e8bf23af8213da58731d9831035f55e869b1a496679d4b99b0575",
    "rehearsal_scored_report.json": "05a5953142d56463170007785cd33b32dd945d4dafd3aad23a1eeee3fa794cc5",
    "stage3b_freeze_sha256.txt": "a5ad46ad10123c3083bdc78f97bd8df88e3d8e74fcecd5b324c646e2980e5bfe",
    "stage3b_freeze_summary.json": "be5858ec0c7cc073d81f975f06d58540581a97fac25d81e92a31e5b2d1e8e40d",
    "stage3b_remote_artifact_sha256.txt": "26781c2dd7e865104e51956935ef68b1f55678e8ad322eab9753b52f407dd6a2",
    "stage3b_retrospective_freeze_sha256.txt": "8f6e61840f73455447b5166cc470e429be1487eb3b30eb4c8943ec9ca48732dd",
    "stage3b_roster_summary.json": "162612fdee576528681dddae8d25c292e1e40470fb73ccd79f18566c249f2ba6",
    "stage3c_dev_allowlist.json": "3929cf38045b16c4fdabbf1be9f5a23e64128145fbc212a0c9ddbd2f8c3e323a",
    "usgs_conus_L2_q_manifest.json": "63374ef1e6bb71c2938019fe59653b886cb588f8709abf6abe9b6c1a7f316403",
    "usgs_conus_l2_daily_cache_audit_v2.json": "2c89ba54b415255e05af67515411476a70d229a709f7fac4a92942c1f7cfb5a0",
    "usgs_mississippi_L1_q_manifest.json": "8867e44b9fdd991d593ddbb12193b271df9c8542eec295f83f6c5c6bad4ea1ba",
    "webtris_stage3a_manifest.json": "39baa12de652b8f6734d9be4ec69a2208677de2849d9e8830306df1f97259aa0",
}
# Validation commitments in the four Round 7 manifests at the same HEAD
# results/manifests/simbench_stage3a_manifest.json and
# results/rehearsals/data/stage3a_splits/{eea,epa,tamu}/stage3a_hpc_manifest.json
PRIOR = {
    "eea_europe_L2/val.npz": "a319cb6af1d403783d8d503095e2dd1e46e5155d987b9983daed86c0e5bd92c1",
    "epa_us_L2/val.npz": "03cd2ec19d2f4c4d7e94b43925346121d219dfa1754d3ba7baa9b31d0ddf8f9d",
    "simbench_L2/val.npz": "6d794fc2a1e5f86ee3d5f7b772663a06f923080f609aa4d13832421bc46d0925",
    "tamu_voltage_N10000/val.npz": "032039d08a5b5d7b786dd46046b3dcc5fbef780bab4a36716cb200899bb1d739",
}
ROSTER = "78f8e59c23dd970507498ccfeb88735b8bf5c34f54dfbc7fb99c47fc4f4ad705"
EXPORT = "cf7c82fcd703d2664ce62af5bf2318ece57eb0555369076babd8cef414fe11cd"
MAIN = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
RETRO = "82955a211274c9f91edd2c55171c0c39bc2a136d5006d2e5f4604870b1a434bc"
REAL = {"eea_europe_L2", "webtris_all_active_L2", "usgs_conus_L2_q"}
SYN = {"simbench_L2", "tamu_voltage_N10000"}
EPA = {"epa_us_L2"}
A = "path_a_common_size_prior"
SIZE = "null_size_only_common_size_prior"
FRAC = "null_const_frac"
LOG = "proper_log_score"
BRIER = "achievability_brier"
STD = "equal_site_standardized"
PHY = "physical"
GRID = set(product((PHY, STD), ("P2_phys", "P2_std", "MI"), (0.25, 0.5)))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(data):
    return sha256(data).hexdigest()


def canonical(obj, key, expected):
    value = {k: v for k, v in obj.items() if k != key}
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    check(digest(raw) == expected == obj[key], "canonical digest " + key)


def read_files(source):
    if source.is_dir():
        raw = {k: (source / k).read_bytes() for k in FILES}
    else:
        with zipfile.ZipFile(source) as archive:
            check(sorted(archive.namelist()) == sorted(FILES), "unexpected ZIP members")
            raw = {k: archive.read(k) for k in FILES}
    check(
        len(raw) == 14 and all(digest(raw[k]) == v for k, v in FILES.items()), "pinned file bytes"
    )
    return raw


def ledger_checks(raw, root):
    ledger = raw["stage3b_remote_artifact_sha256.txt"].decode()
    entries = {
        p: h
        for h, p in (
            line.split()
            for line in ledger.splitlines()
            if line.strip() and not line.startswith("#")
        )
    }
    check(len(entries) == 8 and all(v in ledger for v in (ROSTER, EXPORT, MAIN, RETRO)), "ledger")
    compact = {k: v for k, v in entries.items() if Path(k).name in raw}
    check(
        len(compact) == 4 and all(digest(raw[Path(k).name]) == h for k, h in compact.items()),
        "compact",
    )
    print("PASS 14/14 pinned files, 4/4 available ledger file hashes")
    if root is None:
        print(
            "PENDING host verification of four full payloads. No host file-access history inferred."
        )
        return
    for name, h in entries.items():
        check(digest((root / name).read_bytes()) == h, "remote file " + name)
    for name, key, h, count in (
        ("stage3b_roster_and_crosswalk.json", "roster_sha256", ROSTER, 0),
        ("stage3b_l2_descriptors.json", "export_sha256", EXPORT, 0),
        ("frozen/stage3b_frozen_l2_predictions.json", "freeze_sha256", MAIN, 180),
        ("frozen/stage3b_frozen_retrospective_predictions.json", "freeze_sha256", RETRO, 36),
    ):
        obj = json.loads((root / name).read_bytes())
        canonical(obj, key, h)
        if key == "roster_sha256":
            check(obj["val_files_opened"] == 0, "roster assertion")
            summary = json.loads(raw["stage3b_roster_summary.json"])
            for panel in REAL:
                expected = summary["prior_use_crosswalk_summary"][panel]
                target = obj["prior_use_crosswalk"][panel]
                draws = obj["novel_sentinel_rotations"][panel]
                held = [sid for draw in draws for sid in draw["held_site_ids"]]
                check(
                    [len(x["held_site_ids"]) for x in draws] == expected["rotation_held_counts"],
                    "rotation sizes",
                )
                check(
                    len(held) == len(set(held))
                    and set(held) <= set(target["novel_target_site_ids"])
                    and set(held).isdisjoint(target["prior_used_site_ids"]),
                    "current roster disjointness",
                )
            print(
                "Current held sets verified. External historical site identities still require a separate join."
            )
        if key == "export_sha256":
            check(
                set(obj["panels"]) == REAL | SYN | EPA
                and obj["val_files_opened"] == 0
                and all(v["val_files_opened"] == 0 for v in obj["panels"].values()),
                "descriptor flags",
            )
        if count:
            check(len(obj["slices"]) == 12, "slice count")
            panels = REAL | SYN if h == MAIN else EPA
            for part in obj["slices"]:
                canonical(part, "freeze_sha256", part["freeze_sha256"])
                preds = part["predictions"]
                check(
                    len(preds) == count // 12 and all(p["roster_sha256"] == ROSTER for p in preds),
                    "prediction counts or roster",
                )
                check(
                    {(p["panel_id"], p["rotation"]) for p in preds}
                    == set(product(panels, range(3))),
                    "prediction keys",
                )
        del obj
    print("PASS 8/8 host byte hashes, 4/4 canonical objects, 24 slice hashes")


def slice_id(row):
    return row["metric"], row["placement"], row["eps_ratio"]


def check_archive(raw):
    def get(stem):
        return json.loads(raw[stem + ".json"])

    def pin(stem):
        return raw[stem + ".txt"].decode().strip()

    f = get("stage3b_freeze_summary")
    companion = f["companions"]["retrospective"]
    o = get("stage3b_roster_summary")
    t = get("rehearsal_scored_report")
    lower = get("l0_l1_20panel_compact_summary")
    check(
        o["roster_sha256"] == f["roster_sha256"] == ROSTER and f["export_sha256"] == EXPORT, "IDs"
    )
    check(
        o["val_files_opened"] == f["val_files_opened"] == t["val_files_opened_in_blind_phase"] == 0,
        "reported blind reads",
    )
    check(MAIN == f["freeze_sha256"] == pin("stage3b_freeze_sha256"), "primary")
    check(RETRO == companion["freeze_sha256"] == pin("stage3b_retrospective_freeze_sha256"), "EPA")
    check(
        companion["excluded_parent_groups"] == ["epa"] and not f["excluded_parent_groups"],
        "parents",
    )
    check(
        len(lower) == 20 and sum(v["n_canonical_curves"] for v in lower.values()) == 300,
        "diagnostics",
    )
    check(
        set(o["lower_panels"]) == set(f["train_panels"]) and len(o["lower_panels"]) == 17, "roster"
    )
    print(
        "20 diagnostics, 17 training panels. Absent from prior lower list:",
        sorted(set(lower) - set(o["lower_panels"])),
    )
    cache = get("usgs_conus_l2_daily_cache_audit_v2")
    us = get("usgs_conus_L2_q_manifest")
    cal = us["calendar_audit"]
    check(
        cache["n_files"] == 8996
        and cache["total_rows"] == 14934532 == cal["returned_site_days"] + cal["duplicate_rows"]
        and all(cache["bad_" + k] == 0 for k in ("stat", "param", "date", "unit")),
        "USGS",
    )
    web = get("webtris_stage3a_manifest")
    hashes = {**PRIOR, **us["sha256"], **web["sha256"]}
    cw = o["prior_use_crosswalk_summary"]
    allow = get("stage3c_dev_allowlist")
    check(
        len(allow) == 6 and {k["panel_id"] for k in allow} == set(cw) == REAL | SYN | EPA,
        "allowlist",
    )
    for a in allow:
        name = a["panel_id"]
        x = cw[name]
        role = (
            "incremental_novel_target"
            if name in REAL
            else "descriptive_nested"
            if name in SYN
            else "retrospective_dev_exposed"
        )
        check(
            all(a[k] == x[k] for k in ("window_start", "window_end", "role"))
            and x["role"] == role
            and x["exposure_status"] == ("DEV_EXPOSED" if name in EPA else "DEV_ONLY"),
            name,
        )
        check(hashes[name + "/val.npz"] == x["partition_commitment_sha256"], name + " manifest")
    check(sum(sum(cw[k]["rotation_held_counts"]) for k in REAL) == 4377, "held counts")
    print(
        "PASS six allowlist roles/windows, 6/6 manifest commitments. Counts do not verify historical ID sets."
    )
    for sheet, panels, n in ((f, REAL | SYN, 51), (companion, EPA, 45)):
        ds = sheet["training_denominators"]
        check(
            len(ds) == 12
            and {slice_id(d) for d in ds} == GRID
            and all(d["total"] == d["estimable"] == d["fitted"] == n for d in ds),
            "denominators",
        )
        check(
            set(sheet["target_panels"]) == panels and len(sheet["train_panels"]) == n // 3,
            "targets",
        )
        rows = sheet["forecasts"]
        check(
            len(rows) == 12 * len(panels)
            and {(x["panel_id"], slice_id(x)) for x in rows} == set(product(panels, GRID)),
            "grid",
        )
        for x in rows:
            check(x["rotations"] == 3 and len(x["models"]) == 10, "models")
            for m in x["models"].values():
                b = m["geometric_mean_budget_given_hit"]
                check(0 <= m["mean_achievability"] <= 1 and math.isfinite(b) and b > 0, "forecast")
    print("PASS 180 primary and 36 retrospective target records implied by the summary")
    pairs = [
        row
        for row in f["forecasts"]
        if row["models"][SIZE] == row["models"]["null_size_only_hazard"]
    ]
    print("Equal size comparator summary pairs in primary:", len(pairs))
    for row in f["forecasts"]:
        if row["placement"] == "P2_phys":
            print(
                "Forecast",
                slice_id(row),
                row["panel_id"],
                *(
                    tuple(
                        row["models"][m][key]
                        for key in ("mean_achievability", "geometric_mean_budget_given_hit")
                    )
                    for m in (A, SIZE)
                ),
            )
    for policy in ("option_a_partial_pool", "option_b_regime_envelope"):
        summaries = [v["q3_mismatched_lw"][policy] for v in lower.values()]
        check(all(y["predictor"] == "mismatched_graph_under_lw" for y in summaries), "Q3")
        print(
            policy,
            {
                k: sum(y[k] for y in summaries)
                for k in (
                    "false_feasible",
                    "declarations",
                    "false_abstain",
                    "achievable",
                    "successes",
                    "boundary_declarations",
                    "boundary_queries",
                    "boundary_false_feasible",
                )
            },
        )
    check(
        t["freeze_sha256"] == pin("rehearsal_freeze_sha256")
        and t["n_targets"] == t["n_scored"] == 108
        and len(t["adversarial_checks"]) == 4
        and all(x["passed"] for x in t["adversarial_checks"]),
        "rehearsal",
    )
    slices = t["slices"]
    check(len(slices) == 12 and {slice_id(x["slice"]) for x in slices} == GRID, "rehearsal keys")
    n = 0
    for x in slices:
        met = x["metrics"]
        for m, comparisons in x["deltas"].items():
            for comparator, gaps in comparisons.items():
                for k, v in gaps.items():
                    check(
                        math.isclose(met[m][k] - met[comparator][k], v, abs_tol=1e-12, rel_tol=0),
                        "gap",
                    )
                    n += 1
        if x["slice"]["metric"] == PHY and x["slice"]["eps_ratio"] == 0.5:
            by_parent = {k: y[A][FRAC][LOG] for k, y in x["family_deltas"].items()}
            print(
                "Physical 0.50 log gaps vs constant fraction",
                x["slice"]["placement"],
                by_parent,
                "without TAMU",
                fmean(v for k, v in by_parent.items() if "tamu" not in k),
            )
    check(n == 1728, "delta count")
    print(
        "PASS 1728/1728 arithmetic contrasts. Slice wins on both scores:",
        sum(all(v[LOG] < 0 and v[BRIER] < 0 for v in x["deltas"][A].values()) for x in slices),
    )
    for m in (A, FRAC, SIZE, "path_a"):
        print(
            m,
            "log std, physical, overall, overall Brier",
            *(
                fmean(x["metrics"][m][LOG] for x in slices if not s or x["slice"]["metric"] == s)
                for s in (STD, PHY, None)
            ),
            fmean(x["metrics"][m][BRIER] for x in slices),
        )


def probes(repo):
    """Run controlled local fixtures under the exact pinned code."""
    sys.path.insert(0, str(repo.resolve()))
    sys.dont_write_bytecode = True
    import tempfile
    from pathlib import Path

    import numpy as np
    from tests.test_v2_stage3b_freeze_runner import (
        _cohort,
        _mechanistic,
        builder,
        cli,
        diagnostics,
        exporter,
        receipts,
    )

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        l, h = "eea_L0", "eea_L1"
        common = _cohort(root, {l: 12, h: 24})
        roster = root / "roster.json"
        builder.main(
            [*common, "--lower-panels", l, "--target-panels", h, "--out-json", str(roster)]
        )
        r1 = diagnostics.mechanistic(h, root, roster_json=roster)
        manifest = receipts.load(common[1])
        path = root / h / "val.npz"
        with np.load(path) as npz:
            data = dict(npz)
        data["Y_val_raw"] *= 2
        np.savez(path, **data)
        try:
            diagnostics.mechanistic(h, root, roster_json=roster)
        except ValueError as e:
            print("Tamper with complete manifest rejected", e)
        else:
            raise ValueError("Changed archive accepted despite complete manifest")
        del manifest["sha256"][h + "/val.npz"]
        receipts.write(common[1], manifest)
        r2 = diagnostics.mechanistic(h, root, roster_json=roster)
        for r in [r1, r2]:
            q = r["canonical_curves"][0]
            print("nonL2 commitment, RMSE", q["partition_commitment_sha256"], q["errors"][0])
        print("actual", receipts.digest(path))
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        l, h = "eea_L0", "eea_L2"
        common = _cohort(root, {l: 12, h: 24})
        roster = root / "roster.json"
        train = _mechanistic(root, l)
        builder.main(
            [*common, "--lower-panels", l, "--target-panels", h, "--out-json", str(roster)]
        )
        d = root / "descriptors.json"
        exporter.main(
            [
                "--manifest-path",
                *common[1:],
                "--panels",
                h,
                "--roster-json",
                str(roster),
                "--out-json",
                str(d),
            ]
        )
        out = root / "frozen"
        cli.main(
            [
                "freeze",
                *common,
                "--mech-json",
                str(train),
                "--roster-json",
                str(roster),
                "--descriptors-json",
                str(d),
                "--out-dir",
                str(out),
            ]
        )
        suite = out / "stage3b_frozen_l2_predictions.json"
        digest = receipts.load(suite)["freeze_sha256"]
        allow = out / "stage3c_dev_allowlist.json"
        auth = {
            "allow_l2": True,
            "roster_json": roster,
            "stage3c_allowlist_json": allow,
            "frozen_predictions_json": suite,
            "expected_freeze_sha256": digest,
        }
        x = _mechanistic(root, h, **auth)
        report = root / "scored.json"
        args = [
            "score",
            *common,
            "--roster-json",
            str(roster),
            "--frozen-predictions-json",
            str(suite),
            "--mech-json",
            str(x),
            "--out-json",
            str(report),
            "--expected-freeze-sha256",
            digest,
        ]
        for i in range(2):
            if i:
                data = receipts.load(x)
                for curve in data["canonical_curves"]:
                    for k in ("errors", "physical_errors", "standardized_errors"):
                        curve[k] = [0.0 for _ in curve[k]]
                receipts.write(x, data)
            cli.main(args)
            print(
                "score iteration, n_scored, n_zero_hits",
                i,
                *[receipts.load(report)[k] for k in ("n_scored", "n_zero_hits")],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--remote-root", type=Path)
    parser.add_argument("--synthetic-repo", type=Path)
    args = parser.parse_args()
    files = read_files(args.receipts)
    ledger_checks(files, args.remote_root)
    check_archive(files)
    if args.synthetic_repo:
        probes(args.synthetic_repo)
