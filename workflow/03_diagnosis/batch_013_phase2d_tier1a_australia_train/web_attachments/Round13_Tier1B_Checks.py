"""Round 13 read-only Tier 1B checks. Python 3.10+, standard library.

python Round13_Tier1B_Checks.py round13_tier1b_australia_freeze_receipts.zip
Optional --stage3c FILE checks the older primary 5-L2 scored report.
Optional --training-root DIR compares existing Tier 1A metadata against the
external commitments before discovery. Only named files are read. No listing,
network, data acquisition, stage execution, grant issuance or journal writes.
An exception or a missing required binding is a stop. Compact-only success
does not verify the bytes of the two large files on the production machine.
"""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

if not __debug__:
    raise SystemExit("Run without -O. Assertions are required.")
PINS = {
    "zip": "e352e609b4b2571ce3823cb8086c908222deb0a21502f5a220bcf4b09d5c1eb8",
    "code": "47bedea2c0919fc038a555c153782bf8a5ce7a74",
    "registry": "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977",
    "spec": "d70706bf8bf5b88d505e8725708c2e4485f476656864f5d3e7cdd2de732bbec3",
    "document": "6a5bf9ab2c31fdab6c7c2d010c9d6ee485e811e62402d6354781d1ad52be1342",
    "authority": "0cc8ba8a5691656a27ae362a11ad3dd3d27bf41cc7153cf07a794d4591c561be",
    "grant": "3a00b405958ae7e7f1ec9a2163266a8b2e41f403efefad9b4d5549f2303acf0e",
    "inputs": "39fca57daf283884082ae28cf33fc1b81f539279a526a74d0163eecc06dc24fa",
    "isolation": "3fb24f742e8960a6ddaa543503802f89fe44396bc3b1e0f629b26f2c02cc2970",
    "forecast": "2ec312fa284c2a84db2522c15fe5ca885a1f1bedca84deb03b0e617da26613b4",
    "receipt": "97b5a2f6b2469253824c57bb39d0c9b157999b15bfbe40749057dfcd8741fc24",
    "stage3b": "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde",
    "l1": "5efa315be8b4efec72f0910848ec1749cd93495b28dee1169897671eea10df1d",
    "journal": "0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5",
    "roster": "c4a60d30f629e90cf337e5527d50935fa1287c96aef0dd366f334dce0fb38266",
}
FILES = {
    "authority": "custodian/authority.json",
    "grant": "custodian/tier1a_train_grant.json",
    "receipt": "tier1a_train_out/freeze_receipt.json",
    "isolation": "tier1a_train_out/physical_isolation_receipt.json",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def canon(value):
    return sha(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    )


def moment(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))  # noqa: FURB162 - Python 3.10


def chain(j):
    assert j["release_id"] == "phase2d_e1_australia_v1"
    assert len(j["transitions"]) == 2
    previous = None
    for event, status in zip(j["transitions"], ("ready", "completed"), strict=True):
        assert event["prior_journal_sha256"] == previous
        a = event["attempt"]
        assert (
            a["role"] == "train"
            and a["status"] == status
            and a["can_read_outcomes"] is False
        )
        assert (
            a["attempt_id"] == "tier1a_australia_train_001"
            and a["code_ref"] == PINS["code"]
        )
        previous = canon({k: v for k, v in event.items() if k != "journal_sha256"})
        assert previous == event["journal_sha256"]
        print(status, previous)
    assert previous == PINS["journal"] == j["journal_sha256"]
    return j["transitions"][-1]["attempt"]


def compact(src):
    assert sha(src.read_bytes()) == PINS["zip"], (
        "Use the supplied ZIP, without repacking."
    )
    with ZipFile(src) as z:
        assert len(z.namelist()) == len(set(z.namelist())) == 18
        data = {i[8:]: z.read(i) for i in z.namelist() if i.startswith("results/")}

    def read(n):
        return json.loads(data[n])

    for name, f in FILES.items():
        assert sha(data[f]) == canon(read(f)) == PINS[name], name
    authority, grant, receipt, iso = (
        read(FILES[k]) for k in ("authority", "grant", "receipt", "isolation")
    )
    job = read("t50273_scheduleurm_summary.json")
    staging = read("manifests/tier1a_staging_receipt.json")
    train = read("tier1a_production_train_summary.json")
    f = train["freeze_summary"]
    d = read("tier1a_freeze_diagnostics_compact.json")
    j = read("release_journal.json")
    a = chain(j)
    assert authority["authorized_grants"] == {"train": PINS["grant"], "eval": None}
    assert (
        not authority["synthetic"]
        and not grant["synthetic"]
        and grant["allowed_role"] == "train"
    )
    assert grant["source_years"] == [2018, 2019, 2020, 2021] and grant[
        "prohibited_years"
    ] == [2022, 2023, 2024]
    assert grant["expected_prior_journal_sha256"] is None
    assert (
        job["node"] == "gpu2"
        and job["authoritative_task_id"] == "t50273"
        and job["exit_code"] == 0
    )
    assert (
        a["job_id"] == grant["authorized_job_id"]
        and grant["authorized_host"] == a["host"] == iso["host"]
    )
    assert (
        a["grant_evidence"]["custodian_authority_sha256"]
        == PINS["authority"]
        == staging["custodian_authority_sha256"]
        == d["restored_custodian_authority_sha256"]
    )
    assert (
        a["grant_evidence"]["stage_grant_sha256"]
        == PINS["grant"]
        == staging["train_grant_sha256"]
        == d["restored_train_grant_sha256"]
    )
    assert (
        grant["authorized_inputs_ref"]
        == staging["inputs_ref"]
        == d["restored_inputs_manifest_sha256"]
        == PINS["inputs"]
    )
    assert train["staging"] == staging and train["prod_eval_denied_before_journal"]
    assert (
        train["git_head"] == job["pinned_git_head"] == grant["code_ref"] == PINS["code"]
    )
    c = d["commitments"]
    assert (
        c["environment"]
        == a["environment"]
        == grant["environment"]
        == job["environment"]
    )
    assert c["code_ref"] == PINS["code"] and c["rehearsal"] is False
    for k in ("spec", "document", "registry"):
        assert c[k] == PINS[k] == grant[k + "_sha256"] == staging[k + "_sha256"]
    assert (
        c["stage3b"]
        == PINS["stage3b"]
        == grant["stage3b_freeze_sha256"]
        == receipt["stage3b_sha256"]
    )
    assert a["inputs_ref"] == canon([c, PINS["inputs"], PINS["stage3b"]])
    print("Composite input identity", a["inputs_ref"])
    assert (
        a["physical_isolation"] == iso
        and a["physical_isolation_receipt_sha256"] == PINS["isolation"]
    )
    assert iso["uid"] == iso["euid"] == iso["gid"] == 1000
    assert (
        iso["train_files_readonly_verified"]
        and iso["train_dir_readonly_verified"]
        and iso["os_permission_denied_verified"]
    )
    assert iso["can_read_outcomes"] is False and any(
        p.get("errno") == 13 for p in iso["inaccessible_path_probes"]
    )
    assert any(p["status"] == "absent" for p in iso["inaccessible_path_probes"])
    assert (
        a["forecast_sha256"]
        == PINS["forecast"]
        == d["forecast_sha256"]
        == receipt["forecast_sha256"]
    )
    assert a["freeze_receipt_sha256"] == d["freeze_receipt_sha256"] == PINS["receipt"]
    assert (
        d["freeze_receipt"] == receipt
        and receipt["level1_sha256"] == PINS["l1"] == f["level1_freeze_sha256"]
    )
    assert train["journal_sha256"] == d["journal_sha256"] == PINS["journal"]
    assert d["eligible_sites_sha256"] == PINS["roster"]
    times = list(
        map(
            moment,
            [
                job["started_at_utc"],
                grant["issued_at"],
                iso["probed_at"],
                a["started_at"],
                a["ended_at"],
                a["freeze_committed_at"],
                j["transitions"][-1]["committed_at"],
                job["finished_at_utc"],
                grant["expires_at"],
            ],
        )
    )
    assert times == sorted(times) and (times[-2] - times[0]).total_seconds() == 1713
    parity = read(
        "v11_verify_receipts/stage3b_primary_adapter_parity_receipt_r13_v11.json"
    )
    assert (
        parity["freeze_sha256"] == PINS["stage3b"]
        and parity["n_model_target_pairs"] == 1800
    )
    assert (
        parity["npz_files_opened"] == parity["max_abs_error"] == 0
        and parity["is_production_primary_freeze"]
    )
    assert not any(parity["max_abs_error_by_field"].values())
    cns = read("tier1a_2018_2021_census_summary.json")
    deep = read("tier1a_2018_2021_deep_compat_audit.json")
    assert (
        sum(cns["listed_counts_by_year"].values())
        == cns["total_downloaded_or_cached"]
        == cns["total_listed"]
        == 3094
    )
    assert cns["total_transfer_failed"] == cns["arrow_p2_01_violations_count"] == 0
    assert cns["date_format_counts"]["iso_naive_utc"] == 21158030
    mirror = cns["ncei_mirror_spot_checks"]
    assert len(mirror) == 8 and all(
        p["match"] and p["ncei_sha256"] == p["s3_sha256"] for p in mirror
    )
    assert (
        2911 == staging["staged_files_count"]
        and staging["excluded_out_of_geography_files"] == 183
    )
    assert staging["staged_in_polygon_stations"] == 750 == cns["in_au_tasmania_polygon"]
    counts = deep["eligible_joint_tick_source_codes"]
    assert counts["401"] == 4627720 and sum(counts.values()) == 4739637
    print("Eligibility projections", cns["eligibility_projection_2018_2021"])
    print("Preliminary source count share", counts["401"] / sum(counts.values()))
    assert (
        f["eligible_count"] == d["eligible_count"] == 348
        and f["freeze_manifest_bytes"] == 59522329
    )
    support = d["graph_support_audit"]
    assert (
        support["positive_edges"] == support["expected_edges"] == 1735
        and support["support_matches_intended_mask"]
    )
    assert (
        f["spatial_null_ok_count"] == d["graph_trials_count"] == 25
        and f["spatial_null_min_changed"] >= 0.8
    )
    assert all(
        (row["n_candidates"], row["n_held"]) == (313, 35) for row in f["rotations"]
    )
    return d, receipt, j


def science(d):
    preds = d["level1_predictions_compact"]
    keys = {
        (p["variable"], p["rotation"], p["metric"], p["placement"], p["eps_ratio"])
        for p in preds
    }
    assert len(keys) == len(preds) == 108
    assert len({p["installation_order_sha256"] for p in preds}) == 27
    for p in preds:
        assert (p["n_candidates"], p["n_supported"], p["installation_order_len"]) == (
            313,
            348,
            219,
        )
        assert len(p["models"]) == 10 and p["status"] == "ok"
        for m in p["models"].values():
            assert (
                0 <= m["achievability"] <= 1
                and abs(m["achievability"] + m["no_hit_probability"] - 1) < 1e-12
            )
        exceptional = (p["metric"], p["placement"], p["eps_ratio"]) == (
            "physical",
            "P2_phys",
            0.50,
        )
        assert p["unseen_hazard_steps"] == (2 if exceptional else 0)
    assert sum(p["unseen_hazard_steps"] == 0 for p in preds) == 99
    print(
        "108 unique forecasts, 1080 models. Zero unseen steps in 99/108 targets, 11/12 cells."
    )
    fields = ("sea_level_pressure", "air_temperature", "sustained_wind_speed")
    for v in fields:
        for metric in ("physical", "equal_site_standardized"):
            vals = [
                p["models"]["path_a"]["achievability"]
                for p in preds
                if p["variable"] == v
                and p["metric"] == metric
                and p["eps_ratio"] == 0.5
            ]
            assert len(vals) == 9
            print(v, metric, "mean Pr(hit), tolerance .50", round(mean(vals), 8))
    for v in fields:
        g = d["g1_inner_representation"][v]
        assert sum(w > 0 for w in g["layer_weights"]) == (5 if v == fields[1] else 1)
        for t in d["g4_frozen_summary"][v]:
            risks = t["training_risks"]
            assert (
                t["redundancy"]
                == [0, 0.05, 0.20][risks.index(min(risks))]
                == (0.20 if v == fields[2] else 0)
            )
            assert t["n_scenarios"] == 900
    assert d["evaluation_blocks_count"] == 38
    for r in d["g3_frozen_policies_compact"]:
        print("Rotation", r["rotation"], "G3 necessary bounds over 36 full blocks")
        for v in fields:
            row = r["policies"][v]
            assert row["graph_weight"] == 0.0 and row["deleted_origin_count"] == 6
            policies = row["policy_summary"]
            assert all(m["n_queries"] == 36 for m in policies.values())
            b = 36 * policies["option_b_regime_envelope"]["declared"]
            replay = 36 * policies["historical_d1_replay"]["declared"]
            # FP/declarations <= 5% implies at least ceil(.95 * replay) successes.
            # FA/achievable <= 20% implies .80 * achievable <= declarations.
            min_achievable = (19 * replay + 19) // 20
            max_achievable = (5 * b) // 4
            print(
                v,
                "B declarations",
                b,
                "replay declarations",
                replay,
                "required A >=",
                min_achievable,
                "and A <=",
                max_achievable,
            )
            if r["rotation"] == 0:
                assert b < min_achievable
            if v == fields[1]:
                assert max_achievable < min_achievable
    print("G1, G3 and G4 cannot pass. No outcome estimates were used.")


def stage3c(path):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    assert (
        sha(raw) == "25359df305f7d9e037825c30211d88173c87d947f1bdf2afa1b2472c21789a12"
    )
    rows = json.loads(raw)["slices"]
    assert len(rows) == 12 and all(r["n_scored"] == 15 for r in rows)
    scores = {
        m: mean(r["metrics"][m]["proper_log_score"] for r in rows)
        for m in rows[0]["metrics"]
    }
    assert (
        min((k for k in scores if k.startswith("null_")), key=scores.get)
        == "null_const_frac"
    )
    for key in ["path_a", "null_const_frac", "null_size_only_hazard_matched_reg"]:
        print("Stage 3C mean log loss", key, scores[key])


def check_training_root(root, d, receipt, j):
    # Fixed original filenames only. No discovery, evaluation mount or station reads.
    def raw(name):
        p = root / name
        assert p.is_file() and not p.is_symlink(), name
        return p.read_bytes()

    for k, n in FILES.items():
        assert sha(raw(n)) == PINS[k], k
    assert json.loads(raw("release_journal.json")) == j
    manifest = raw("manifests/tier1a_train_inputs_manifest.json")
    assert (
        sha(manifest) == PINS["inputs"]
        and canon(json.loads(manifest)) == PINS["inputs"]
    )
    name = "tier1a_train_out/freeze_manifest.json"
    assert (root / name).stat().st_mode & 0o222 == 0
    payload = raw(name)
    assert len(payload) == 59522329 and sha(payload) == PINS["forecast"]
    f = json.loads(payload)
    assert f["commitments"] == d["commitments"] and f["inputs"] == json.loads(manifest)
    assert f["inputs"]["role"] == "train" and f["inputs"]["synthetic"] is False
    assert len(f["inputs"]["catalog"]) == 750 and len(f["inputs"]["files"]) == 2911
    assert (
        f["unit_id"] == receipt["unit_id"] and f["release_id"] == receipt["release_id"]
    )
    assert [canon(row) for row in f["g3"]] == receipt["g3_sha256"]
    assert len(f["g3"]) == 3
    for i, rot in enumerate(f["g3"]):
        for field, g in rot.items():
            compact_policy = d["g3_frozen_policies_compact"][i]["policies"][field]
            assert g["forecast_sha256"] == compact_policy["forecast_sha256"]
            for method, pol in compact_policy["policy_summary"].items():
                choices = g["policies"][method]
                assert len(choices) == pol["n_queries"]
                assert (
                    sum(a["effective_b"] is not None for a in choices)
                    == pol["declared"]
                )
    level1 = f["level1"].copy()
    digest = level1.pop("freeze_sha256")
    assert digest == canon(level1) == PINS["l1"]
    assert (
        level1["source_freeze_sha256"] == PINS["stage3b"]
        and len(level1["predictions"]) == 108
    )
    design = f["design"]
    sites = design["physical_sites"]
    assert len(sites) == len(set(sites)) == design["eligible_count"] == 348
    assert canon(sites) == PINS["roster"]
    assert (
        sites[:10] == d["eligible_sites_first10"]
        and sites[-10:] == d["eligible_sites_last10"]
    )
    assert len(design["rotations"]) == 3
    for i, rot in enumerate(design["rotations"]):
        assert rot["rotation"] == i and rot["held_site_ids"] == sites[i:105:3]
        assert rot["geometry_order"] == [
            s for s in sites if s not in rot["held_site_ids"]
        ]
    print("ON_HOST_TRAINING_ARTIFACTS: MATCH")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--training-root", type=Path)
    parser.add_argument("--stage3c", type=Path)
    args = parser.parse_args()
    d, receipt, j = compact(args.zip)
    science(d)
    if args.stage3c:
        stage3c(args.stage3c)
    if args.training_root is not None:
        check_training_root(args.training_root, d, receipt, j)
    else:
        print("ON_HOST_TRAINING_ARTIFACTS: NOT_CHECKED")
    print("COMPACT_AUDIT: PASS")


if __name__ == "__main__":
    main()
