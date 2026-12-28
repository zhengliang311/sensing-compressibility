"""Read-only, offline Round 10 checks for 80c9343b3e878cb871d6542226aa4ebf6ac60e8a.

Run with Python 3.10+ and the v2 test dependencies:
  python Round10_TierW_Checks.py --repo /path/to/checkout [--zip round10_phase2d_prereg_receipts.zip]

This is an audit reproducer for the named revision. Success means the reported
behavior was reproduced, including defects. It never grants access. The supplied
training and scoring fixtures are synthetic. No downloads or remote operations.
"""

import argparse
import json
import os
import runpy
import sys
import zipfile
from collections import Counter, defaultdict
from hashlib import sha256
from math import sqrt
from pathlib import Path
from statistics import mean

if not __debug__:
    raise RuntimeError("Use Python without -O")
sys.dont_write_bytecode = True
for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--repo", type=Path, default=Path("."))
ap.add_argument("--zip", type=Path)
args = ap.parse_args()
root = args.repo.resolve()
sys.path.insert(0, str(root))
batch = "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/"
results = root / batch / "results"
# Pinned repository text, LF-normalized for checkout portability.
MEMBERS = [
    "configs/phase2d_e1_australia_spec.json",
    "configs/phase2d_exposure_registry.json",
    "docs/phase2d_e1_australia_preregistration_v1.md",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/04_codex_reaudit.md",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/04b_codex_p1_closure.md",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/check_e1_spec_receipt.json",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/check_registry_receipt.json",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/linux_py310_pytest.txt",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt.json",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt_v2.json",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c2_auxiliary_metadata_export.json",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c_reporting_sidecar.json",
]
PINS = {
    "configs/phase2d_e1_australia_spec.json": "ad69ac04dfd479007972c17b2c533575dbdd95546a9177ea858f4a97ec88b297",
    "configs/phase2d_exposure_registry.json": "bcf07b70aedb73afd2d66eb5f83a5fa6756ba8ffa08b00d918db4c4c39c26694",
    "docs/phase2d_e1_australia_preregistration_v1.md": "036ede2cd75a7f136972695f2cf46eccc54f7c88b0e1f69a89e8d588e184ba41",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/04_codex_reaudit.md": "bdaa38852d532c5aee4c51430e8e550d7de18bc58e8081b9055ab3e22635d35e",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/04b_codex_p1_closure.md": "842fceeeb21b02c791bfcf2e7247896c962b3af1983a6b74f7b61a705ecbd1c4",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/check_e1_spec_receipt.json": "59022d4ebe72795b4f3e9ec9290c0c9087d1177c47cec6efa7b28f15dc7db34b",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/check_registry_receipt.json": "c47cc8409e270f0f40c9296e4388c576a4f1e1cb1ac7ac5ec6b4d15cec23cf6b",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/linux_py310_pytest.txt": "03487a6164ea15944fa6a76508446857f7ee60b3337a4e4a046303143108b14e",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt.json": "fef81c2deb536a722211ce26c809f21715b291cfad86f348f6e174684f26ce32",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3b_primary_adapter_parity_receipt_v2.json": "c59c649722953b1884585005bb1b71c179a4a8324e89f393259579bbadfda9ea",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c2_auxiliary_metadata_export.json": "da32ae192c48579effeeeab23885ed2a440fab420f08f558c053bbcb910c2c3a",
    "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry/results/stage3c_reporting_sidecar.json": "beddc32d294abf0227d17e83c430575d9dd2d2b8a3f5a51492c178e6a74745f3",
    "sensingcompress/v2/phase2d_adapter.py": "0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023",
    "sensingcompress/v2/phase2d_registry.py": "d81749d450521c0894a22668d0cfeed6216d42389cc31d7a498ffc0331191070",
    "sensingcompress/v2/phase2d_e1_harness.py": "77533ce27c342a8c85b7b7758f7615ef5686bb878d713c8f50f3a45cc82cb8f5",
    "sensingcompress/v2/phase2c_controls.py": "92e3bd68132310cd227e36cf1d7838828e67c0ab91cdc9b532c7598f3671a918",
    "sensingcompress/v2/scaling_protocol.py": "746be4ffce1296f5e26469dfb143c80b2e3944d6c92bbfefbb2d4bfca52081eb",
    "tests/test_v2_phase2d_protocol.py": "6596182839615463c0308def6d402825ad3cf2d3f5c3b15fc99710e21e8e3634",
    "scripts/v2/verify_phase2d_preregistration.py": "ed7c0a379dbf2acc416c7c2e6ce0a127382b4e253cf5be790233b1190167f6fa",
}


def normalized(data):
    return data.replace(b"\r\n", b"\n")


for path, digest in PINS.items():
    assert sha256(normalized((root / path).read_bytes())).hexdigest() == digest, path
print("Pinned files match", len(PINS))
if args.zip:
    with zipfile.ZipFile(args.zip) as z:
        assert sorted(z.namelist()) == MEMBERS
        changed = []
        for path in MEMBERS:
            a, b = z.read(path), (root / path).read_bytes()
            assert normalized(a) == normalized(b)
            if a != b:
                changed.append(Path(path).name)
        print("Archive members", len(MEMBERS), "EOL-only differences", changed)

import numpy as np
from scripts.v2 import verify_phase2d_preregistration as cli
from sensingcompress.v2 import phase2c_controls as pc
from sensingcompress.v2 import phase2d_adapter as adapter
from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import phase2d_registry as rg


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def receipt(name):
    return read(results / (name + ".json"))


registry = rg.load_registry(root / "configs/phase2d_exposure_registry.json")
assert rg.check_registry(cli.REGISTRY) == receipt("check_registry_receipt")
assert cli.check_e1_spec() == receipt("check_e1_spec_receipt")
assert e1.level2_prior(380, 0.25)["central_90_interval"]["lower"] == 10
assert (
    adapter.discrete_central_interval(np.log([0.25, 0.35, 0.35, 0.05]), [1, 2, 5])[
        "upper"
    ]
    == 5
)
for suffix in ("", "_v2"):
    r = receipt("stage3b_primary_adapter_parity_receipt" + suffix)
    assert r["freeze_sha256"] == adapter.STAGE3B_FREEZE_SHA256
    assert (r["n_targets"], r["n_models"], r["n_model_target_pairs"]) == (180, 10, 1800)
    assert set(r["max_abs_error_by_field"]) == set(adapter._FIELDS)
    assert r["max_abs_error"] == max(r["max_abs_error_by_field"].values()) <= 1e-10
    assert r["npz_access"] == "blocked" and r["npz_files_opened"] == 0
    if suffix:
        assert r["is_production_primary_freeze"] and r["max_abs_error"] == 0
    print("Archived parity receipt only", suffix or "original", r["max_abs_error"])

s = receipt("stage3c_reporting_sidecar")
assert (
    rg.registry_sha256(s)
    == "271b4bd7b5812a4bde110086bdee8e3acc7574a7b84b7cdb8cc19b42b097400b"
)
dec = s["path_a_decomposition"]
assert (
    abs(
        dec["log_loss"]
        - dec["hit_nohit_log_loss"]
        - dec["hits"] / dec["targets"] * dec["hit_weighted_conditional_mean"]
    )
    < 1e-12
)
old = root / s["sources"]["directory"]
p = read(old / "stage3c_primary_5l2_scored_report.json")["slices"]
e = read(old / "stage3c_retro_epa_scored_report.json")["slices"]
a = receipt("stage3c2_auxiliary_metadata_export")["rotation_level_d4_baselines"]
d = read(old / "stage3c2_option_a_d4_compact_summary.json")["panels"]
r = read(old / "stage3c2_option_a_d4_per_fit_provenance.json")["fits"]
n = 0
for k, h in s["strata_summary"].items():
    for m in h["joint_wins_vs_all6_nulls"]:
        losses = []
        for sl in e if k == "retro_epa_l2" else p:
            losses.append(
                [
                    all(
                        sum(
                            sl["family_deltas"][panel][m][null][field]
                            for panel in h["families"]
                        )
                        < 0
                        for null in s["scoring"]["nulls"]
                    )
                    for field in ("proper_log_score", "achievability_brier")
                ]
            )
        for metric, fn in zip(
            ["log_loss", "brier", "joint"], [lambda x: x[0], lambda x: x[1], all]
        ):
            assert sum(map(fn, losses)) == h[metric + "_wins_vs_all6_nulls"][m]
            n += 1
print("win counts", n)
counts = Counter()
averages = defaultdict(list)
for panel, rotations in a.items():
    for rr in rotations.values():
        for row in rr["baselines"]:
            assert abs(row["rmse"] - sqrt(row["sse"] / row["n_cells"])) < 1e-10
            averages[
                panel, str(row["b"]), "baselines_natural_mean_rmse", row["model"]
            ].append(row["rmse"])
            counts["baselines"] += 1
        for group in rr["subset_aligned_baselines"]:
            counts["groups"] += 1
            for row in group["scores"]:
                for pre in ("fallback_only", "constrained_only"):
                    if row[pre + "_n_cells"]:
                        assert (
                            abs(
                                row[pre + "_rmse"]
                                - sqrt(row[pre + "_sse"] / row[pre + "_n_cells"])
                            )
                            < 1e-10
                        )
                        averages[
                            panel,
                            str(group["b"]),
                            pre + "_aligned_mean_rmse",
                            row["model"],
                        ].append(row[pre + "_rmse"])
                        counts[pre] += 1
pair = defaultdict(dict)
for row in r:
    averages[
        row["panel"], str(row["budget"]), "natural_d4_mean_rmse", row["variant"]
    ].append(row["val_rmse"])
    if row["is_canary_repeat"]:
        continue
    pair[tuple(row[k] for k in s["D4_signed_readout"]["novel_pair_keys"])][
        row["variant"]
    ] = row["val_rmse"]
for (panel, b, key, m), vv in averages.items():
    val = mean(vv)
    rep = d[panel]["budgets"][b][key][m]
    assert abs(val - rep) <= 5.01e-7, (panel, b, key, m, val, rep)
    counts["means-" + key] += 1
for panel, stat in s["D4_signed_readout"]["novel_paired_wins_vs_D4_full"].items():
    vals = [
        row["D4_signed_readout"] < row["D4_full"]
        for k, row in pair.items()
        if k[0] == panel
    ]
    assert {"wins": sum(vals), "pairs": len(vals)} == stat
    print(panel, sum(vals), len(vals))
print(counts)
assert n == 180 and counts["baselines"] == 72 and counts["groups"] == 36
assert sum(v for k, v in counts.items() if k.startswith("means-")) == 279

fixtures = runpy.run_path(str(root / "tests/test_v2_phase2d_protocol.py"))
print("Synthetic counterexamples follow. Success reproduces the audited defects.")


def rejected(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except ValueError as exc:
        return str(exc)
    raise AssertionError("Expected ValueError")


def req(prefix, ids):
    row = next(x for x in registry["entries"] if x["entry_id"].startswith(prefix))
    keys = [
        "provider",
        "product_version",
        "panel_id",
        "time_convention",
        "inclusive_date_start",
        "inclusive_date_end",
        "quantity",
        "unit",
    ]
    return dict(
        {k: row[k] for k in keys},
        station_ids=ids,
        source_sha256="a" * 64,
        purpose="strict_confirmation",
        min_ts=row["inclusive_date_start"] + "T10:00",
        max_ts=row["inclusive_date_end"] + "T10:00",
    )


lama = "lamah_ce_L0_q_2016_2017"
q = req(lama, ["001"])
q["degimpact_excluded"] = True
out = rg.authorize_phase2d_request(registry, q, allow_conditional={lama})
assert (
    out["approved_purpose"] == "conditional_confirmation"
    and q["purpose"] == "strict_confirmation"
)
print("P1-01 requested/returned", q["purpose"], out["approved_purpose"])
assert "Duplicate" in rejected(
    rg.authorize_phase2d_request, registry, req("usgs_conus", ["001", "usgs::USGS-001"])
)
assert rg.authorize_phase2d_request(
    registry, req("usgs_conus", ["001", "usgs:: USGS-001"])
)
print("P1-01 accepted two spellings of one USGS ID")

rid = rg.RELEASE_ID
train = {
    "attempt_id": "a",
    "host": "train",
    "release_id": rid,
    "process_id": "1",
    "role": "train",
    "can_read_outcomes": False,
    "environment": "env1",
    "code_ref": "code1",
    "inputs_ref": "train-only",
    "status": "completed",
    "ended_at": "2026-12-28T10:00:00Z",
    "forecast_sha256": "a" * 64,
}
att = {
    "attested_at": "2026-12-27T09:59:59Z",
    "release_id": rid,
    "train_attempt_id": "a",
    "eval_attempt_id": "b",
    "forecasts_frozen": True,
    "outcomes_sealed_at_freeze": True,
}
ev = {
    "attempt_id": "b",
    "process_id": "2",
    "host": "evaluation",
    "role": "eval",
    "inputs_ref": "other",
    "code_ref": "code1",
    "environment": "env1",
    "release_id": rid,
    "can_read_outcomes": True,
    "status": "ready",
    "score_start": "2026-12-27T10:00:00Z",
    "pre_score_attestation": att,
    "forecast_sha256": "b" * 64,
}


def manifest(*attempts):
    return {
        "release_id": rid,
        "preregistered_release_id": rid,
        "scheduleurm_hosts": [
            {"host": h, "release_id": rid} for h in ("train", "evaluation")
        ],
        "prior_attempts": [],
        "attempts": list(attempts),
    }


print("P1-01 train-only", rejected(rg.validate_release_namespace, manifest(train)))
assert rg.validate_release_namespace(manifest(train, ev))
print("P1-01 accepted inconsistent optional forecast hashes and time metadata")
print(
    "Next panel pair cannot start in one flat ledger",
    rejected(
        rg.validate_release_namespace,
        manifest(
            train,
            dict(ev, status="completed"),
            dict(train, attempt_id="c", process_id="3"),
        ),
    ),
)


def synthetic_raw(**overrides):
    r = {
        "Station_ID": "AS000000001",
        "Station_name": "synthetic",
        "Latitude": -25,
        "Longitude": 132,
        "Elevation": 320,
        "DATE": "2018-01-01T03:00:00Z",
        "sea_level_pressure": 1000,
        "temperature": -5,
        "wind_speed": 5,
    }
    for v in ["sea_level_pressure", "temperature", "wind_speed"]:
        for a, c in zip(
            [
                "Measurement_Code",
                "Quality_Code",
                "Report_Type",
                "Source_Code",
                "Source_Station_ID",
            ],
            ["", "", "FM12", "1", "synthetic"],
        ):
            r[v + "_" + a] = c
    r.update(**overrides)
    return r


catalog = [
    {
        "station_id": "AS000000001",
        "physical_site_id": "p",
        "longitude": 132,
        "latitude": -25,
        "country": "AU",
        "offshore": False,
        "mobile": False,
        "platform": "land",
    }
]


def aligned(*rr):
    return e1.align_reports(catalog, [e1.normalize_ghcnh_v110_row(x) for x in rr])["p"][
        1
    ]


assert "coordinates" in rejected(aligned, synthetic_raw(Longitude=145))
for label, rows in [
    ("inconsistent longitude aliases", [synthetic_raw(LONGITUDE=145)]),
    (
        "missing wind marker column",
        [
            {
                k: v
                for k, v in synthetic_raw().items()
                if k != "wind_speed_Measurement_Code"
            }
        ],
    ),
    (
        "inconsistent raw duplicates",
        [
            synthetic_raw(temperature_Quality_Code="3"),
            synthetic_raw(temperature=40, temperature_Quality_Code="3"),
        ],
    ),
    (
        "different source IDs",
        [synthetic_raw(), synthetic_raw(temperature_Source_Station_ID="other")],
    ),
]:
    print("P1-02 accepted", label, aligned(*rows))

# Create one synthetic frozen law. Both evaluations below use this same object.
f, obs = fixtures["_transfer"]()
service, placement = e1.L1["services"][0], e1.L1["placements"][0]
for target in f["predictions"]:
    if (target["metric"], target["placement"], target["rotation"]) == (
        service,
        placement,
        0,
    ):
        g = target["effective_budgets"]
        prob = 1e-6
        logs = np.log(np.maximum(np.r_[prob, np.zeros(len(g) - 1), 1 - prob], 1e-300))
        target["models"]["path_a"] = {
            "log_probabilities": logs.tolist(),
            "achievability": prob,
            "central_90_interval": adapter.discrete_central_interval(logs, g),
        }
f = fixtures["_reseal"](f)
for zero, count, passed in [(1.0, 108, False), (0.1, 102, True)]:
    for var in e1.VARIABLES:
        obs[var, service, placement, 0]["errors"][0] = zero
    result = e1.evaluate_level1_scaling_transfer(f, obs)
    assert sum(row["scored"] for row in result["variables"].values()) == count
    assert result["passed"] == passed
    print("P1-03 zero", zero, "scored", count, "pass", passed, "macro", result["macro"])

forecasts, curves = fixtures["_g3"]()
for c, expected_ff, passed in [(270, 324, False), (300, 0, True)]:
    grid = e1.sc.canonical_budget_grid(c)["effective_budgets"]
    for block_map in curves.values():
        for day in block_map:
            block_map[day] = {
                "budgets": grid,
                **{
                    m: [0.65 if b <= 150 else 0.15 if b <= 189 else 0.10 for b in grid]
                    for m in e1.G3["layouts"]
                },
            }
    result = e1.evaluate_g3_decision_sufficiency(forecasts, curves)
    counts = [row["full"][e1.G3["method"]] for row in result["variables"].values()]
    assert sum(x["false_feasible"] for x in counts) == expected_ff
    assert sum(x["declarations"] for x in counts) == 3888
    assert result["passed"] == passed
    print(
        "P1-04 realized budget max", max(grid), "FF", expected_ff, "/3888 pass", passed
    )

# Show why the earlier component-preserving null alone cannot supply a distance null.
n = 40
adj = np.zeros((n, n))
for i in range(n):
    for j in [1, 2]:
        adj[i, (i + j) % n] = adj[(i + j) % n, i] = 1.0
rw = pc.rewire_physical_preserving_components(adj, np.random.default_rng(20261223))
assert np.array_equal(adj.sum(1), rw.sum(1))


def max_arc(mat):
    i, j = np.nonzero(mat)
    return np.minimum(abs(i - j), n - abs(i - j)).max()


assert max_arc(adj) == 2 and max_arc(rw) > 2
print(
    "P1-05 synthetic equally spaced ring. Maximum arc in site intervals before/after",
    max_arc(adj),
    max_arc(rw),
)
g4 = fixtures["_g4"]()
for row in g4.values():
    row["installed_losses"][:] = 4.0
assert e1.evaluate_g4_resilience(g4)["passed"]
print("G4 trusted four losses even on a footprint containing only two candidates")
print("Reproduction finished. Data access remains sealed.")
