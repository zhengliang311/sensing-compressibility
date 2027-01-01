#!/usr/bin/env python3
"""Round 16, read-only independent checks. Python 3.10+, standard library only.

Run with the supplied ZIP. --source optionally checks selected files from a
pristine LF export of 5d82fe94. --freeze-dir optionally checks external DEV
outputs and --freeze-inputs the original input manifest, both BEFORE discovery.
Never pass an observation path. No extraction, network, fitting, grants or scoring.
Exit 0 means the selected evidence checks passed. This program cannot certify
unlogged activity, reconstruct omitted inputs or grant access.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import re
import stat
import sys
from zipfile import ZipFile

PIN = "5d82fe94de7c81acf116ad42f5f8cefedb46af5f"
ARCHIVE = "db5c3e6012959e506da8a470f439e5fd26b4d7b3"
REL = "phase2d_tier2_hydrology_v1"
MAN = "2cb47b7c98051a9bdd7f160056577d943576eb98c844f2032f9c0508397a2521"
HEAD = "68ee15925d0c45cc8a8bd848d7a6f45b05eb2963a144a08898911bbb06efb60c"
INPUT = "a922a6c31bd28843a9fcaec3ee0d0241b9eedbae83766eec5d59e5994a78f1f9"
STAGE = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
CON, FR, MS, OH, LA = ("usgs_conus_L2_q", "hubeau_L1_q", "usgs_mississippi_L1_q",
                       "usgs_huc05_L0_q", "lamah_ce_L0_q")
N = {CON: 7780, FR: 2273, MS: 2508, OH: 617, LA: 874}
BASE = "results/tier2a_freeze/"
# All packet members matched the Git blobs at ARCHIVE before these pins were made.
PACKET = {
    "02_codex_audit_final_5d82fe94.md": "12fd02fff2bee23e1c5af6e27c3f786eb2bc32b233c773a443cb07aac8f40c7b",
    "02_codex_audit_tier2a_freeze.md": "c3b6840c23347c5bb9451a7369b8cd6a191331b913bf0f8cf0586e844a0388d5",
    "results/conus_huc2_crosswalk_dev.json": "22ff678a30618d944ebb10d8323bf928c882502ade8dc1c710c3508e9849a66d",
    "results/r16_gpu2_qualification_final_receipt.json": "494b226aedfd2ffbaf056d7701578d6f07b54ae9916def19df2e35a900ff8cbc",
    "results/tier2a_freeze/authority.json": "5a2876fb1d6f3218820d1f0ae05c3a61eba3048322ceaef7bd24be2098bcd680",
    "results/tier2a_freeze/freeze_receipt.json": "531da2d384f94838d5ccdb7ad462a839d6931b00e02b435002a6bbeca02e422b",
    "results/tier2a_freeze/lamah_redaction_receipt.json": "cebe3588e7b4c1151d01c12762e689d8ef2fa8eef8df028d90836454ae093933",
    "results/tier2a_freeze/panel_level1_freeze_sha256.json": "9e9363b4c847e2a49abab46a7deaba7f2da0e78270ca6e14e7a0fdb7864eb18f",
    "results/tier2a_freeze/physical_isolation_receipt.json": "f736b9b48b76ca07fd9771745caf64cb2cf897b2f2c6698c2cb76579616eca9e",
    "results/tier2a_freeze/release_journal.json": "680b7760a1dd7b64a9949cd5d8871f372124f41384939eb768e653dfae9f8dc1",
    "results/tier2a_freeze/tier2a_freeze_audit_summary.json": "91eae623f5daab21480bbea9fdac271ff0cfdc6cf9a79ced7459dd9275122d5f",
    "results/tier2a_freeze/tier2a_freeze_executive_summary.json": "44b8ea06dcc5f90d7b9259ae8f6f97e266e28b29e3cd7a3ccdec4729cca6024a",
    "results/tier2a_freeze/tier2a_freeze_grant.json": "3be3a0bea4780247345a76b427560767fcce9f1288434679449e8d329b2893fa"
}
SOURCE = {
    "configs/phase2d_tier2_hydrology_spec.json": "539580849fde8425ac4d525f13191d1fee3b2f20059f512e6c3adedd34aa0989",
    "docs/phase2d_tier2_hydrology_preregistration_v1.md": "e84d1a098d10554566c79336d9b5d84a3ace412e2d6f3c8c7b07e4dc89445f3a",
    "scripts/v2/verify_phase2d_tier2_hydrology.py": "425b03121d01789fc87bbb11011f8920cdd0d9c6ac2490176fa9391c862a6d0c",
    "sensingcompress/v2/phase2d_tier2_hydrology_custody.py": "b6c4906190917571591a12e00215467280bf660aed02d5edc6b9212e7258b4b3",
    "sensingcompress/v2/phase2d_tier2_hydrology_harness.py": "2b5d1b52a93bfb6e45119af57f2736b84364bc287703dfe6b1e101c465874163",
    "sensingcompress/v2/phase2d_tier2_hydrology_runner.py": "22f55fa788e84c9b267cef714fe1695e4d272d7e256dc50c5ff41f8eeec1c6d0",
    "sensingcompress/v2/phase2d_tier2_hydrology_spec.py": "1c8b41999b5098fe8721bb2af235cdcde075bfb1c0be430323fa36afe3774809",
    "tests/test_v2_phase2d_tier2_hydrology.py": "3b65e84a461a2c20272391a7f9a90d337716bbf542cfadf0a207d169fc38891e",
    "sensingcompress/v2/phase2d_adapter.py": "0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023",
    "sensingcompress/v2/phase2d_registry.py": "9ceacf141014f76ce63956d019a4f58ca8877f8363bfa9ecc76af252bb304050",
    "scripts/v2/run_phase2d_tier2_hydrology_runner.py": "6a236391c045dade3facea2b75d970ff2ad7c06b1397e091ba99714f2d2d12ce",
    "configs/phase2d_exposure_registry.json": "084651dfe74b885916fc72d2d78048c8fe2ff05eecc13cc1cad088cf9c10e37c",
    "workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/web_attachments/Round15_TierW_Ruling.md": "bb36807dd8126c710d6faadeeb6a13e927ab9c5c233ec83c6da0000dec94d688",
    "workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol/results/r15_gpu2_qualification_receipt.json": "0296a3cb6e5f82badf468abf7780bb4b4cc9903d4e33e6b618503423f7ecd588"
}


def require(condition, what):
    if not condition:
        raise ValueError(what)


def digest(b):
    return sha256(b).hexdigest()


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def objhash(x):
    return digest(canon(x))


def valid(h):
    return isinstance(h, str) and bool(re.fullmatch(r"[0-9a-f]{64}", h))


def parse(b):
    def unique(items):
        r = dict(items)
        require(len(r) == len(items), "duplicate JSON key")
        return r
    v = json.loads(b, object_pairs_hook=unique)
    canon(v)  # excludes non-finite numbers
    return v


def packet(path):
    with ZipFile(path) as z:
        require(len(z.namelist()) == len(PACKET) and set(z.namelist()) == set(PACKET),
                "unexpected or repeated member")
        require(sum(f.file_size for f in z.infolist()) < 3_000_000, "unexpected size")
        raw = {k: z.read(k) for k in PACKET}
    for k, pin in PACKET.items():
        require(digest(raw[k]) == pin, k + " differs from archive")
        if k.endswith(".md"):
            report = raw[k].decode()
            require(all(s in report for s in (PIN, "PASS_ZERO_P0_ZERO_P1",
                                               "OPEN_P0_COUNT: 0", "OPEN_P1_COUNT: 0")), k)
    return {Path(k).stem: parse(b) for k, b in raw.items() if k.endswith(".json")}


def check_source(root, c):
    for name, h in SOURCE.items():
        require(digest((root/name).read_bytes()) == h, name + " source bytes")
    for key, name in (("spec", "phase2d_tier2_hydrology_spec"),
                      ("registry", "phase2d_exposure_registry")):
        value = parse((root/"configs"/(name + ".json")).read_bytes())
        require(objhash(value) == c[key + "_sha256"], key)
        if key == "spec":
            require(value["access"] == "sealed" and value["release_id"] == REL, "access")
    require(SOURCE["docs/phase2d_tier2_hydrology_preregistration_v1.md"] == c["document_sha256"], "doc")


def custody(data, c):
    def sha(name):
        h = objhash(data[name])
        require(h == PACKET[BASE + name + ".json"], "noncanonical " + name)
        return h
    a, g, iso, r, j = (data[k] for k in ("authority", "tier2a_freeze_grant",
                                         "physical_isolation_receipt", "freeze_receipt", "release_journal"))
    ah, gh, ih, rh, jh, lh = map(sha, ("authority", "tier2a_freeze_grant", "physical_isolation_receipt",
                                     "freeze_receipt", "release_journal", "lamah_redaction_receipt"))
    require(all(x["release_id"] == REL for x in (a, g, iso, r, j, c)), "release ID")
    require(a["authorized_grants"] == {"freeze": gh, "eval": None} and c["eval_grant_strictly_null"],
            "freeze-only authority")
    require(g["allowed_role"] == iso["role"] == "freeze" and g["status"] == "authorized"
            and g["expected_prior_journal_sha256"] is None and g["requeues_disabled"] and g["offline"]
            and g["allow_conditional_panels"] and g["allowed_panels"] == sorted(N), "grant scope")
    require(c["all_checks_passed"] and not c["git_dirty"] and c["spec_access"] == "sealed"
            and not c["tier2_or_3_data_accessed"] and c["val_npz_staged_or_opened"] == 0
            and c["excluded_panels"] == {} and c["allowed_panels"] == sorted(N), "freeze boundary")
    require([e["event"] for e in j["transitions"]] == ["ready", "completed"], "events")
    prev = None
    for e in j["transitions"]:
        require(e["release_id"] == REL and e["attempt_id"] == r["freeze_attempt_id"] ==
                c["freeze_attempt_id"] == "tier2a_freeze_attempt_001", "attempt identity")
        require(e["prior_journal_sha256"] == prev, "broken predecessor")
        prev = objhash({k: v for k, v in e.items() if k != "journal_sha256"})
        require(prev == e["journal_sha256"], "event digest")
    require(prev == HEAD == j["journal_sha256"] == c["journal_sha256"] != jh, "head")
    ev1, ev2 = j["transitions"]
    start, end = ev1["fields"], ev2["fields"]
    evidence = start["grant_evidence"]
    require(ah == evidence["custodian_authority_sha256"] == c["custodian_authority_sha256"]
            and gh == evidence["stage_grant_sha256"] == c["stage_grant_sha256"], "authority linkage")
    require(g["code_ref"] == start["code_ref"] == c["git_head"] == PIN
            and c["stage3b_freeze_sha256"] == STAGE and start["role"] == "freeze"
            and g["authorized_job_id"] == start["job_id"] == c["freeze_job_id"]
            and all(start[k] == g[k] for k in ("allowed_panels", "allow_conditional_panels",
                                                 "environment", "expires_at")), "job linkage")
    require(all(g[k] == c[k] for k in ("spec_sha256", "document_sha256", "registry_sha256",
                                       "stage3b_freeze_sha256", "environment")), "commitments")
    require(iso["host"] == start["host"] == g["authorized_host"] and iso["process_id"] == start["process_id"]
            and iso["euid"] == c["euid"] == 1000 and iso["strict_posix_isolation"]
            and iso["can_read_outcomes"] is start["can_read_outcomes"] is False, "isolation")
    want = ["stage3b.json"] + [p+"/"+f for p in N for f in ("meta.npz", "train.npz")]
    require(iso["authorized_files"] == sorted(want) and all(
        mode == ("0o555" if name == "stage_freeze" else "0o444")
        for name, mode in c["file_modes"].items()), "recorded files and modes")
    require(ih == r["physical_isolation_receipt_sha256"] == c["physical_isolation_receipt_sha256"]
            and r["inputs_ref"] == INPUT == start["inputs_ref"] == g["authorized_inputs_ref"] == c["inputs_ref"]
            and MAN == end["freeze_manifest_sha256"] == r["freeze_manifest_sha256"] == c["freeze_manifest_sha256"]
            and rh == end["freeze_receipt_sha256"] == c["freeze_receipt_sha256"]
            and r["all_frozen_parents_present"] and end["all_frozen_parents_present"], "receipt chain")
    require(end["freeze_committed_at"] == end["ended_at"] == c["freeze_committed_at"]
            and all(g[k] == evidence[k] for k in ("issued_at", "expires_at")), "times")
    times = list(map(datetime.fromisoformat, [g["issued_at"], start["started_at"], ev1["committed_at"],
        iso["verified_at"], end["ended_at"], ev2["committed_at"], g["expires_at"]]))
    require(times == sorted(times) and times[-1]-times[0] == timedelta(hours=48), "chronology")
    return dict(manifest_commitment=MAN, receipt_sha256=rh, journal_file_sha256=jh,
                journal_head=HEAD, seconds=(times[4]-times[1]).total_seconds(), no_eval_grant_at_freeze=True)


def qualification(data, audit):
    q = data["r16_gpu2_qualification_final_receipt"]
    c, panels = audit["custody"], audit["panels"]
    require(q["git_head"] == PIN and not q["git_dirty"] and q["os"].startswith("Linux")
            and q["euid"] == 1000 and q["environment"] == c["environment"]
            and not q["tier2_or_3_data_accessed"] and not q["val_npz_opened"], "qualification")
    checks = q["cli_checks"]
    require(len(checks) == 5 and all(z["returncode"] == 0 for z in checks.values())
            and "149 passed in " in checks["pytest_tier2_hydrology"]["stdout_tail"], "tests")
    reports = {k: parse(v["stdout_tail"]) for k, v in checks.items() if k != "pytest_tier2_hydrology"}
    s = reports["check_spec"]
    require(s["access"] == "sealed" and s["dev_receipts_checked"] == 5 and all(
        s[k] == c[k] for k in ("spec_sha256", "document_sha256", "registry_sha256",
                                "stage3b_freeze_sha256", "stage3b_archive_sha256")), "sealed pins")
    synth = reports["run_synthetic_rehearsal"]
    require(synth["synthetic"] and synth["primary_scored"] == 72 and synth["secondary_targets"] == 108
            and synth["g3_action_rows"] == 3780 and synth["g3_complete_block_queries"] == 90720
            and synth["bootstrap_usable"] == 1000 and synth["consistency_verified"], "rehearsal")
    h = q["synthetic_end_to_end_freeze_headroom"]
    require({v["n_sites"] for v in h.values() if v["directed_status"] == "ready"
             and v["g3_rotations"] == 3 and v["archive_npz_mb"] > 0} == {617, 2508}, "headroom")
    cross = data["conus_huc2_crosswalk_dev"]
    evidence = q["conus_huc2_crosswalk_verification"]
    w = cross["huc2_by_station"]
    codes = {f"{i:02}" for i in range(1, 19)}
    require(len(w) == 7780 and set(w.values()) == codes and all(re.fullmatch(r"usgs::\d+", k) for k in w)
            and Counter(w.values()) == cross["huc2_counts"] == evidence["huc2_counts"] ==
            panels[CON]["basin_group_counts"], "HUC-2 counts")
    require(evidence["status"] == "verified" and evidence["source_huc_files_verified"] == 18 and
            evidence["crosswalk_file_sha256"] == PACKET["results/conus_huc2_crosswalk_dev.json"]
            and objhash(w) == c["conus_huc2_crosswalk_sha256"] == cross["huc2_crosswalk_sha256"] ==
            evidence["huc2_crosswalk_sha256"], "crosswalk commitments")
    src = cross["source_monitoring_locations_sha256"]
    require(set(src) == codes and all(valid(v["sha256"]) and v["bytes"] > 0 and
        v["path"].endswith(f"/huc_{k}/monitoring_locations.json.gz") for k, v in src.items()), "sources")
    # HUC05 used a different provider prefix. Neither conversion discards leading zeros.
    rosters = {CON: sorted(w), OH: [k.replace("usgs::", "USGS-") for k in sorted(w) if w[k] == "05"],
               MS: [k for k in sorted(w) if w[k] in {"05", "06", "07", "08", "10", "11"}]}
    physical = {}
    for p, ids in rosters.items():
        physical[p] = {k.removeprefix("usgs::").removeprefix("USGS-") for k in ids}
        require(len(ids) == len(physical[p]) == N[p] and objhash(ids) == panels[p]["station_roster_sha256"],
                "ordered roster " + p)
    n = audit["nested_roster"]
    seen = set()
    for p, ids in physical.items():
        require(n["panels"][p] == dict(gauges=len(ids), gauge_dates=len(ids)*731,
                duplicate_gauge_dates=len(ids & seen)*731, unique_contribution=len(ids-seen)*731), p)
        seen |= ids
    for item in n["pairwise"]:
        left, right = item["panels"]
        common = len(physical[left] & physical[right])
        require(common == item["shared_gauges"] and 731*common == item["shared_gauge_dates"], "pairs")
    total = sum(map(len, physical.values()))*731
    require(n["nominal_gauge_dates"] == total and n["unique_gauge_dates"] == n["primary_gauge_dates"]
            == 731*len(seen) == 5687180 and n["duplicate_gauge_dates"] == total-731*len(seen), "USGS union")
    l = q["real_dev_lamah_projection_proof"]
    proof = data["lamah_redaction_receipt"]
    marker = reports["check_lamah_clearance"]["qc_audit"]
    require(marker["post_cutoff_payload_parsed_false"] == marker["dated_gap_members"] == 230
            and marker["kept_gauges"] == l["n_sites"] == 874 and l["status"] == "verified" and l["is_dag"]
            and l["original_train_sha256"] == "1413d634f9634df897e6df59ead27e8c1fa35f376b6ab222d46dc8df3f317bd0"
            and l["original_meta_sha256"] == "49843743e9f6092b2d8a00f5d87e02a1ed8cda2cb289e302198203ba04c2ae91",
            "LamaH Batch 005")
    require(proof == c["lamah_redaction_receipt"] == l["lamah_redaction_receipt"]
            and objhash(proof) == l["redaction_receipt_sha256"]
            and l["redacted_meta_sha256"] == proof["redacted_meta_sha256"]
            and l["original_meta_sha256"] == proof["original_meta_sha256"]
            and l["removed_keys"] == proof["removed_keys"] == ["degimpact", "degimpact_policy"], "projection")
    members = l["member_audit"].copy()
    meta = members.pop("metadata_json")
    require(len(members) == 18 and {k: v["sha256"] for k, v in members.items()} == proof["preserved_member_sha256"]
            and all("shape" in v and "dtype" in v for v in members.values())
            and members["site_ids"]["shape"] == [874] and meta["has_drainage_area_km2"]
            and "NEXTDOWNID" in meta["graph"] and meta["preserved_metadata_sha256"] ==
            proof["preserved_metadata_sha256"], "preserved LamaH members")
    clean = dict(audit, custody={k: v for k, v in c.items() if k != "lamah_redaction_receipt"})
    require(b"degimpact" not in canon(clean).lower(), "unexpected retrospective field in summaries")
    return q


def graphs(q, panels):
    result = {}
    for p, v in panels.items():
        a = v["directed"]
        geom = q["dev_r1_geometry_qualification"][p]
        if p == FR:
            require(a["status"] == "unavailable_no_routing" and not a["routed"] and not geom["routed"], p)
            continue
        r = geom["r1_25_seeds"]
        hashes = {k: v["adjacency_sha256"] for k, v in r["seed_hashes"].items()}
        require(a["routed"] and a["status"] == "ready" and a["is_dag"] and a["n_cells"] == 24
                and r["n_seeds"] == r["passes_ge_80pct"] == a["r1_passes_ge_80pct"] == 25
                and r["all_invariants_verified"] and a["r1_all_invariants_verified"], "R1 " + p)
        require(q["r1_fresh_process_reproducibility"]["fresh_process_matches"][p] == 25
                and hashes == a["r1_seed_adjacency_sha256"] and set(hashes) == {str(i) for i in range(20261231, 20261256)}
                and all(valid(x) for x in hashes.values()), "R1 hashes " + p)
        m = r["total_edges"]
        require(m == geom["sym_undirected_edges"] == N[p]-geom["n_components"]
                and r["attempted_swaps_per_seed"] == 40*r["multi_edge_component_edges"] ==
                40*(m-r["immutable_edges"]), "R1 denominator " + p)
        rates = [r[k + "_changed_fraction"] for k in ("min", "median", "mean", "max")]
        require(rates == a["r1_turnover_min_median_mean_max"] and rates[0] >= .80
                and rates[0] <= min(rates[1:3]) <= max(rates[1:3]) <= rates[3] <= 1, "R1 turnover")
        by_seed = [s["changed_edge_fraction"] for s in r["seed_hashes"].values()]
        changed = sorted(round(m*x) for x in by_seed)
        require(all(abs(round(m*x)/m-x) <= 5.01e-9 for x in by_seed)
                and changed[0] >= math.ceil(.8*m) and changed[-1] <= m-r["immutable_edges"], "per-seed turnover")
        estimates = [changed[0]/m, changed[12]/m, sum(changed)/(25*m), changed[-1]/m]
        require(all(abs(x-y) <= 5.01e-7 for x, y in zip(rates, estimates)), "rounded edge counts")
        stats = r["rewiring_summary"]
        tree = stats["prufer_tree_benchmark"]
        require(stats == a["rewiring_summary"] and stats["between_seed_overlap"]["n_pairs"] == math.comb(25, 2)
                and tree["all_components_are_trees"] and tree["tree_edges"] == m, "R1 tree/overlap")
        expected = 1-tree["expected_retained_edges"]/m
        observed = tree["empirical_mean_changed_fraction"]
        require(abs(expected-tree["expected_changed_fraction"]) < 1e-12 and abs(observed-rates[2]) <= 5.01e-7
                and abs(observed-expected-tree["empirical_minus_expected_changed_fraction"]) < 1e-12,
                "Pruefer summary arithmetic")
        two = a["distance_2bin_sensitivity"]
        require(two["passes_ge_50pct"] == geom["distance_2bin_sensitivity_25_seeds"]["passes_ge_50pct"]
                == two["stored_companion_graphs"] == (25 if p == OH else 0), "two-bin sensitivity")
        result[p] = dict(hashes_matched=len(hashes), minimum=estimates[0], proposed=r["attempted_swaps_per_seed"],
                         mean_minus_prufer=observed-expected, two_bin=two["passes_ge_50pct"])
    return result


B = "option_b_regime_envelope"
LW, REPLAY = "calibrated_lw", "historical_d1_replay"
METHODS = (B, LW, REPLAY, "latest_three_max", "all_six_max", "pooled_legacy", "option_a_partial_pool")
KEYS = list(product(("P2_phys", "MI", "random"), (.1,.15,.2,.25,.3,.35,.4,.45,.5,.6,.75,1.)))
LKEYS = set(product(range(3), ("P2_phys","P2_std","MI"), ("physical","equal_site_standardized"), (.25,.5)))
MODELS = set(("null_const_count null_const_frac null_size_only null_size_only_common_size_prior "
              "null_size_only_hazard null_size_only_hazard_matched_reg path_a path_a_common_size_prior "
              "path_b path_b_capacity_size").split())


def level1(panel, p, rows, side, cap, grid, counts):
    meta = panel["level1_summary"]
    require(meta["freeze_digest"] is None and side["verified_by_scaling_protocol"] and valid(side["freeze_sha256"])
            and side["n_predictions"] == meta["n_predictions"] == len(rows) == 36
            and side["source_freeze_sha256"] == meta["source_freeze_sha256"] == STAGE
            and side["provenance_tag"] == meta["provenance_tag"] == "level1_train_informed_transfer", "sidecar")
    keys = {(x["rotation"], x["placement"], x["metric"], x["eps_ratio"]) for x in rows}
    require(keys == LKEYS, "target grid " + p)
    for row in rows:
        s = panel["scales"][row["rotation"]] if row["metric"] == "physical" else 1.
        require(row["n_candidates"] == cap and set(row["models"]) == MODELS
                and abs(row["baseline_scale"]-s) <= 1e-12
                and row["eps_abs"] == row["eps_ratio"]*row["baseline_scale"], "scale or model set " + p)
        for pred in row["models"].values():
            prob = pred["no_hit_probability"]
            ci = pred["central_90_interval"]
            lo, hi = ci["lower"], ci["upper"]
            require(pred["n_grid_bins"] == len(grid)+1 == 13 and 0 <= prob <= 1, "no-hit mass")
            require(lo in [*grid, None] and hi in [*grid, None] and ci["open_tail"] == (hi is None)
                    and (hi is None or (lo is not None and lo <= hi)), "interval bounds")
            # The retained no-hit probability is rounded to eight decimal places.
            for x, limit in ((lo, .95), (hi, .05)):
                require(abs(prob-limit) <= 5.01e-9 or ((x is None) == (prob > limit)), "tail consistency")
            counts["model_summaries"] += 1
            counts["upper_open"] += int(hi is None)
            counts["lower_open"] += int(lo is None)
    counts["targets"] += len(rows)
    counts["primary_targets"] += len(rows) if p in (FR, CON) else 0


def science(data, audit):
    counts, pairs = Counter(), {}
    side = data["panel_level1_freeze_sha256"]
    require(side["freeze_manifest_sha256"] == MAN and set(side["panel_level1_commitments"]) == set(N), "sidecar pin")
    for p, n in N.items():
        v = audit["panels"][p]
        held = (n+9)//10
        cap = n-held
        grid = sorted({1,2,5,10,20,40} | {cap*i//100 for i in (5,10,20,30,50,70)})
        role = "primary" if p in (CON, FR) else "conditional_secondary" if p == LA else "nested_sensitivity"
        require(v["panel_id"] == p and v["n_sites"] == n and v["analysis_role"] == role
                and valid(v["arrays_sha256"]) and v["npz_filename"] == p+".npz" and v["npz_mode"] == "0o444"
                and v["selection"]["selection_stops"] == ([274,365,456,548] if p == FR else [365,487,608,730]),
                "panel design " + p)
        counts["archive_bytes_committed"] += v["npz_bytes"]
        level1(v, p, audit["level1_predictions"][p], side["panel_level1_commitments"][p], cap, grid, counts)
        rows = audit["g3_action_ledgers"][p]
        lookup = {(x["rotation"],x["method"],x["placement"],x["ratio"]): x for x in rows}
        require(len(rows) == len(lookup) == 756 and len(v["g3_rotations"]) == 3, "action keys")
        pairs[p] = []
        for r, rot in enumerate(v["g3_rotations"]):
            require(rot["rotation"] == r and rot["training_scale"] == v["scales"][r] > 0
                    and rot["n_candidates"] == cap and rot["n_held"] == held and rot["budgets"] == grid,
                    "rotation design")
            vectors = {}
            for method in METHODS:
                vec = []
                esc = 0
                for placement, ratio in KEYS:
                    x = lookup[r,method,placement,ratio]
                    b, b0 = x["effective_b"], x["nominal_b"]
                    chosen = b is not None
                    upper, raw = x["upper_bound_rmse"], x["raw_predicted_rmse"]
                    require(x["epsilon"] == ratio*rot["training_scale"] and (b0 is None or b0 in grid)
                            and x["declared"] == chosen and x["abstained"] != chosen
                            and x["escalated"] == (chosen and b0 is not None and b > b0), "action flags")
                    if chosen:
                        require(b in grid and 0 <= upper <= x["epsilon"] and raw >= 0, "declaration")
                    else:
                        require(upper is None and raw is None, "abstention")
                    esc += int(x["escalated"])
                    vec.append(b)
                vectors[method] = vec
                declared = 36-vec.count(None)
                calc = dict(queries=36, abstained=36-declared, total_declared=declared,
                            escalated_declared=esc, non_escalated_declared=declared-esc)
                require(calc == rot["action_counts"][method], "action counts")
                counts.update(calc)
                counts["groups"] += 1
            diffs = []
            for comp in (LW, REPLAY):
                different = sum(b != t for b, t in zip(vectors[B], vectors[comp]))
                exp = dict(n_queries=36, n_differing_queries=different,
                           identical_effective_budget_vector=different == 0,
                           positive_success_gain_structurally_impossible=different == 0)
                require(exp == rot["action_vector_comparison"][comp], "G3 comparison")
                counts["comparisons"] += 1
                counts["identical_vectors"] += int(different == 0)
                counts["equal_declared_counts"] += int(vectors[B].count(None) == vectors[comp].count(None))
                diffs.append(different)
            pairs[p].append(diffs)
            if p == FR and r == 0:
                require(vectors[B] == vectors[LW] and vectors[B].count(None) == 29 and
                        all(rot["action_counts"][m]["escalated_declared"] == 7 for m in (B,LW)), "Hub'Eau identity")
                common = [[key[0], key[1], b] for key, b in zip(KEYS, vectors[B]) if b is not None]
    t = audit["totals"]
    require(t["n_panels"] == len(N) and t["total_npz_bytes"] == counts["archive_bytes_committed"]
            and counts["queries"] == t["n_total_g3_action_rows"] == 3780
            and counts["targets"] == t["n_total_level1_predictions"] == 180
            and counts["primary_targets"] == t["n_primary_level1_predictions"] == 72, "totals")
    return dict(counts=dict(counts), differing_queries_LW_then_replay=pairs,
                hubeau_rot0_common_declarations=common, primary_g3_positive_gain_possible=False)


def external(folder, source_path, data, audit):
    """Optional read-only verification on the freeze custodian's host. Open only named DEV artifacts."""
    def check_file(path, expected):
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o444, "file/type mode " + path.name)
        h = sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        require(h.hexdigest() == expected, "external digest " + path.name)
        return st.st_size

    for name in ("freeze_receipt.json", "physical_isolation_receipt.json"):
        check_file(folder/name, PACKET[BASE + name])
    path = folder/"freeze_manifest.json"
    require(check_file(path, MAN) == audit["custody"]["freeze_manifest_bytes"], "manifest size")
    frozen = parse(path.read_bytes())
    require(frozen["release_id"] == REL and not frozen["excluded"] and set(frozen["panels"]) == set(N)
            and frozen["commitments"]["code_ref"] == PIN and frozen["nested_roster"] == audit["nested_roster"],
            "external scope")
    if source_path:
        check_file(source_path, INPUT)
        require(parse(source_path.read_bytes()) == frozen["inputs"], "external input manifest")
    src = frozen["inputs"]
    require(src["stage3b_archive_sha256"] == audit["custody"]["stage3b_archive_sha256"]
            and src["panels"][LA]["lamah_redaction_receipt"] == data["lamah_redaction_receipt"]
            and src["panels"][CON]["huc2_by_station"] == data["conus_huc2_crosswalk_dev"]["huc2_by_station"],
            "external DEV inputs")
    for p, body in frozen["panels"].items():
        summary = audit["panels"][p]
        require(body["arrays_sha256"] == summary["arrays_sha256"]
                and check_file(folder/(p+".npz"), body["arrays_sha256"]) == summary["npz_bytes"], "array archive")
        require(body["station_ids"] == src["panels"][p]["station_ids"]
                and objhash(body["station_ids"]) == summary["station_roster_sha256"], "external roster")
        level = body["level1"].copy()
        pin = data["panel_level1_freeze_sha256"]["panel_level1_commitments"][p]["freeze_sha256"]
        require(level.pop("freeze_sha256") == pin and objhash(level) == pin
                and level["source_freeze_sha256"] == STAGE and len(level["predictions"]) == 36, "external Level 1")
        for row in level["predictions"]:
            for model in row["models"].values():
                lp = model["log_probabilities"]
                require(len(lp) == 13 and abs(math.fsum(math.exp(v) for v in lp)-1) < 1e-12, "probability vector")
        if p != FR:
            rows = body["directed"]["rewiring"]
            require(len(rows) == 25 and all(x["matched"]["invariants_verified"] and
                    x["matched"]["changed_edge_fraction"] >= .8 for x in rows)
                    and {str(x["seed"]): x["matched"]["adjacency_sha256"] for x in rows} ==
                    summary["directed"]["r1_seed_adjacency_sha256"], "external R1")
        ledger = {(x["rotation"], x["method"], x["placement"], x["ratio"]): x
                  for x in audit["g3_action_ledgers"][p]}
        for rot in body["g3"]:
            for method, decisions in rot["policies"].items():
                for row in decisions:
                    key = rot["rotation"], method, row["placement"], row["ratio"]
                    require(all(row[k] == v for k, v in ledger.pop(key).items()), "external G3")
        require(not ledger, "missing G3 actions")
    return dict(manifest_and_archives_rehashed=True, freeze_input_bytes_rehashed=bool(source_path))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("zip", type=Path, help="unaltered Round 16 13-member ZIP")
    ap.add_argument("--source", type=Path, help="optional LF checkout or export of the scientific pin")
    ap.add_argument("--freeze-dir", type=Path, help="optional directory containing only Tier 2A freeze outputs")
    ap.add_argument("--freeze-inputs", type=Path, help="optional freeze_inputs_manifest.json with --freeze-dir")
    args = ap.parse_args()
    if args.freeze_inputs and not args.freeze_dir:
        ap.error("--freeze-inputs requires --freeze-dir")
    data = packet(args.zip)
    a = data["tier2a_freeze_audit_summary"]
    e = data["tier2a_freeze_executive_summary"]
    require(all(a[k] == e[k] for k in ("custody","nested_roster","totals","panels")), "shared summaries")
    result = dict(scientific_pin=PIN, archive_pin=ARCHIVE, members=len(PACKET), custody=custody(data,a["custody"]))
    if args.source:
        check_source(args.source, a["custody"])
    result["source_files_checked"] = len(SOURCE) if args.source else 0
    q = qualification(data, a)
    result["R1"] = graphs(q, a["panels"])
    result["science"] = science(data, a)
    result["external"] = (external(args.freeze_dir, args.freeze_inputs, data, a) if args.freeze_dir else
                          dict(manifest_and_archives_rehashed=False, freeze_input_bytes_rehashed=False))
    print(json.dumps(dict(checks="PASS", **result), indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("CHECK FAILED", type(error).__name__, str(error), file=sys.stderr)
        sys.exit(1)

