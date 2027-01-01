#!/usr/bin/env python3
"""Read-only audit of Round 17. Python 3.10+, standard library only.
Usage: python Round17_Evidence_Checks.py round17_tier2b_hydrology_eval_evidence.zip
       [--freeze tier2a_freeze_audit_summary.json]
Prints derived diagnostics. No extraction, network, provider calls, model runs or resampling.
Pins are for the supplied archive members. They do not authenticate off-host events.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import isclose, fsum
from pathlib import Path
from statistics import mean
import zipfile

PIN = "5d82fe94de7c81acf116ad42f5f8cefedb46af5f"
AUTH = "9fc72c10ed10c52aebf3142d4c85aa7a92ec417678c35c143ae38c6310067cbc"
FROZEN = "91eae623f5daab21480bbea9fdac271ff0cfdc6cf9a79ced7459dd9275122d5f"
PROJECTION = "fddfa55f2fedeed8edf451c7a3094cbe6b02dbec0ad4565312e8111cb7d2f100"
US, FR, MS, OH, LA = "usgs_conus_L2_q hubeau_L1_q usgs_mississippi_L1_q usgs_huc05_L0_q lamah_ce_L0_q".split()
N = {US:7780, FR:2273, MS:2508, OH:617, LA:874}
A, C, S = "path_a", "null_const_frac", "null_size_only_hazard_matched_reg"
B, LW, REP = "option_b_regime_envelope", "calibrated_lw", "historical_d1_replay"
D, Z, P = "downstream_directed", "equal_site_standardized", "physical"
J, E, Q = "joint_log_loss", "event_log_loss", "conditional_budget_contribution"
PINS = {
    "02_codex_audit_tier2b_eval.md": "313fdc91cd4156b6404af7daef5201cdb9f3d3670be867f31bea9319629feb6d",
    "acquisition_ledger_summary.json": "bdaaf225407ceda9b9f2f10bb6e2e694c81129e1066b477367fe59d29ae95dc8",
    "authority_eval.json": "022c72cf35ed063e19b65ef22108d44b3351abeb7e1dcc4437cf40ae1108de82",
    "custodian_acquisition_receipt.json": "a9cc45f9f247f35a0542b3e6d49d51919bdc60dfbe3173b2901cae9f1c3fb519",
    "eval_grant_issuance_receipt.json": "87a3e45ed71ac91c6d01eea3a3f81ed32bd2105faa58e4d01b3a4852f847b6f4",
    "eval_inputs_manifest.json": "dae7809a8739a4743d6567de48939029cbed1f41dbcb965fa822e897ad7a1a7c",
    "evaluation.json": "119815e4eaa34b5c6afd6269b632769f8e035f109c4f8d56e6fab2b047660834",
    "issue_tier2b_eval_grant.py": "021ae9d9d4b38ec3220d21d03067da43d07618d206ebcda82e93668654da15b5",
    "lamah_selected_member_sha256.json": "35ca02dc3465222462cb861b4e29812c3c027f02385d46b2166095fdaf7f528c",
    "post_eval_custody_receipt.json": "23f4297c4bce52966bd2d7e711ccee974611e8ddf26fe6fefddfdd534a24606a",
    "pre_acquisition_external_rehash_receipt.json": "cab6bb508ddda99e4e863d6baf5868fd14d4e41d7c016c22f1610cad6b78efec",
    "pre_score_attestation.json": "a729e51ae01a859aceaeca6485504e8d28a6d4f0a9750616fffe73f68cd82e8f",
    "release_journal.json": "6bcaaff9b2448db25aabfd4ec1d597b5240acd46e6ec2f43be2daca1ec2a378e",
    "run_tier2b_stage1_custodian.py": "edd3afaf9e335421090f33635d4ee98f05de90cf84772ea95fae326ee88f9625",
    "tier2b_eval_grant.json": "0c738ea19c7d9e78a6561b0bd2c90ad4bb08b892a26dc417c2f818dff1ecbf19",
    "tier2b_evaluation_summary.json": "d7e29aa3a0cc5471849ae70184381524edaa64d393688d93a9129e4d63a1e439"
}


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def unique(pairs):
    out = dict(pairs)
    check(len(pairs) == len(out), "duplicate JSON key")
    return out


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique)


def utc(t):
    d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    check(d.utcoffset() == timedelta(0), "UTC required")
    return d


def subset(small, big):
    return all(k in big and v == big[k] for k,v in small.items())


def close(a,b):
    return isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)


def read_pack(path):
    with zipfile.ZipFile(path) as z:
        check(sorted(z.namelist()) == sorted(PINS), "unexpected or repeated ZIP member")
        check(sum(x.file_size for x in z.infolist()) < 22000000, "oversized member set")
        raw = {n:z.read(n) for n in PINS}
    check({n:digest(b) for n,b in raw.items()} == PINS, "member digest mismatch")
    check(len(raw["evaluation.json"]) == 16159947, "evaluation length")
    return {n[:-5]:parse(b) for n,b in raw.items() if n.endswith(".json")}


def custody(o):
    e, r, post = (o[k] for k in ("evaluation","release_journal","post_eval_custody_receipt"))
    i, c, a = (o[k] for k in ("eval_inputs_manifest","custodian_acquisition_receipt","acquisition_ledger_summary"))
    grant, att, issued = (o[k] for k in ("tier2b_eval_grant","pre_score_attestation","eval_grant_issuance_receipt"))
    pre = o["pre_acquisition_external_rehash_receipt"]
    v = pre["verifier_output"]
    check(pre["task_id"] == "t51243" and not pre["tier2b_eval_accessed_before_check"] and
          pre["exit_code"] == 0 and v["checks"] == "PASS" and v["scientific_pin"] == PIN and
          v["source_files_checked"] == 14 and all(v["external"].values()) and
          pre["verifier_sha256"] == "3324d58017d79f8ce2bc914d0642884bc5e89ed46ada1591bf611d95703ef8b6", "rehash receipt")
    h = post["hashes"]
    for name in ("authority_eval","custodian_acquisition_receipt","eval_inputs_manifest","tier2b_eval_grant","tier2b_evaluation_summary"):
        check(h[name+"_sha256"] == PINS[name+".json"], name)
    check(h["evaluation_json_sha256"] == PINS["evaluation.json"] and h["evaluation_json_bytes"] == 16159947
          and h["release_journal_file_sha256"] == PINS["release_journal.json"], "file pins")
    t = r["transitions"]
    check([x["event"] for x in t] == ["ready","completed","ready","score_start","completed"], "event order")
    prev = None
    for idx,x in enumerate(t):
        check(x["prior_journal_sha256"] == prev and x["release_id"] == e["release_id"] == r["release_id"], "chain")
        prev = digest(canon({k:y for k,y in x.items() if k!="journal_sha256"}))
        check(prev == x["journal_sha256"] and subset(post["journal_events"][idx], dict(x,index=idx)), "event hash")
    check(prev == r["journal_sha256"] == h["release_journal_head_sha256"], "final head")
    old = dict(r, transitions=t[:2],journal_sha256=t[1]["journal_sha256"])
    check(digest(canon(old)) == v["custody"]["journal_file_sha256"] ==
          "680b7760a1dd7b64a9949cd5d8871f372124f41384939eb768e653dfae9f8dc1", "Round 16 journal")
    _,fr,ready,start,end = [x["fields"] for x in t]
    check(end["evaluation_sha256"] == PINS["evaluation.json"] and start["score_start"] == e["scoring_started_at"], "score")
    check({x["attempt_id"] for x in t[2:]} == {issued["attempt_id"]} == {att["eval_attempt_id"]}, "one attempt")
    check(e["pre_score_attestation"] == ready["pre_score_attestation"] == att and
          issued["pre_score_attestation_sha256"] == PINS["pre_score_attestation.json"], "attestation")
    check(grant["offline"] and grant["requeues_disabled"] and grant["allowed_role"] == "eval"
          and grant["status"] == "authorized" and issued["journal_head_unchanged"], "grant scope")
    check(grant["authorized_host"] == issued["host"] == ready["host"] and
          grant["authorized_job_id"] == issued["job_id"] == ready["job_id"], "binding")
    check(subset(e["commitments"],grant) and PIN == grant["code_ref"] == post["scientific_code_ref"] ==
          ready["code_ref"] == issued["code_ref"] == a["code_ref"], "execution pin")
    check(c["allowed_panels"] == ready["allowed_panels"] == grant["allowed_panels"] == sorted(N)
          and c["allow_conditional_panels"] and not c["synthetic"] and not c["broad_inventory_discovery_performed"]
          and c["replacement_stations_added"] == 0, "cohort")
    check(e["isolation"]["strict_posix_isolation"] and e["isolation"]["euid"] != 0 and
          sorted(e["isolation"]["authorized_files"]) == sorted(p+"/observations.jsonl" for p in N), "stage receipt")
    check(ready["grant_evidence"]["stage_grant_sha256"] == o["authority_eval"]["authorized_grants"]["eval"]
          == issued["eval_grant_sha256"] == PINS["tier2b_eval_grant.json"] and
          ready["grant_evidence"]["custodian_authority_sha256"] == issued["authority_eval_sha256"] ==
          PINS["authority_eval.json"], "authority")
    check(ready["inputs_ref"] == e["inputs_ref"] == c["staged_inputs_manifest_sha256"] == grant["authorized_inputs_ref"]
          == a["eval_inputs_manifest_sha256"] == issued["inputs_ref_eval"] == PINS["eval_inputs_manifest.json"], "manifest")
    for x in (att,grant,e,ready,a,issued):
        check(x["custodian_acquisition_receipt_sha256"] == PINS["custodian_acquisition_receipt.json"], "receipt")
    for x in (att,grant,e,ready,c):
        check(x["tier2_freeze_authorization_review_sha256"] == AUTH and
              x["freeze_manifest_sha256"] == fr["freeze_manifest_sha256"] == v["custody"]["manifest_commitment"] and
              x["freeze_receipt_sha256"] == fr["freeze_receipt_sha256"] == v["custody"]["receipt_sha256"] and
              x["freeze_journal_sha256"] == old["journal_sha256"] == issued["prior_journal_sha256"] ==
              grant["expected_prior_journal_sha256"] == v["custody"]["journal_head"], "prior authority")
        check(x["first_custodian_eval_access_at"] == c["first_custodian_eval_access_at"] and
              x["authorization_issued_at"] == c["authorization_issued_at"], "first access")
    snaps = c["snapshot_utc_by_provider"]
    for x in (ready,i,a,e):
        check(x["snapshot_utc_by_provider"] == snaps, "snapshots")
    check(c["acquisition_completed_at"] == a["acquisition_completed_at"] == e["acquisition_completed_at"] ==
          ready["acquisition_completed_at"], "completion")
    times = [fr["freeze_committed_at"],c["authorization_issued_at"],c["first_custodian_eval_access_at"],
             c["acquisition_completed_at"],grant["issued_at"],att["attested_at"],ready["first_outcome_access_at"],
             start["score_start"],end["ended_at"],grant["expires_at"]]
    fields = ("freeze_committed_at authorization_issued_at first_custodian_eval_access_at acquisition_completed_at "
              "grant_issued_at attestation_attested_at scorer_first_outcome_access_at scorer_score_start "
              "scorer_ended_at grant_expires_at").split()
    check(dict(zip(fields,times)) == post["chronology_utc"], "chronology receipt")
    expanded = [t[0]["committed_at"],times[0],t[1]["committed_at"],times[1],pre["executed_at_utc"],
                pre["finished_at_utc"],times[2],snaps["lamah"],snaps["hubeau"],snaps["usgs"],*times[3:7],
                t[2]["committed_at"],e["isolation"]["verified_at"],times[7],t[3]["committed_at"],
                times[8],t[4]["committed_at"],times[9]]
    check(all(utc(x)<utc(y) for x,y in zip(expanded,expanded[1:])), "UTC chronology")
    tasks = {x["task_id"]:x for x in post["scheduleurm_tasks"].values()}
    check(set(tasks)=={"t51243","t51244","t51245","t51246","t51247"} and
          tasks["t51244"]["status"]=="failed" and tasks["t51245"]["status"]=="cancelled" and
          all(tasks[t]["exit_code"]==0 and tasks[t]["no_auto_requeue"] for t in ("t51243","t51246","t51247")),
          "reported tasks")
    check((utc(times[9])-utc(times[4]))==timedelta(hours=96) and issued["attested_at"]==times[5] and
          issued["issued_at"]==times[4] and issued["expires_at"]==times[9],"issuance times")
    return {"head":prev,"strictly_ordered_times":len(expanded),"grant_hours":(utc(times[9])-utc(times[4])).total_seconds()/3600,
            "recorded_scoring_attempts":1, "recorded_acquisition_tasks":["t51244","t51245","t51246"]}


def providers(o):
    e, a, i, c = (o[k] for k in ("evaluation","acquisition_ledger_summary","eval_inputs_manifest","custodian_acquisition_receipt"))
    check(a["panel_summary"] == c["panels"] and a["usgs_nested_consistency"] == e["usgs_nested_overlap"]
          and e["usgs_nested_overlap"]["consistency_verified"], "overlap")
    out = {}
    for p,n in N.items():
        v, row, d = i["panels"][p], c["panels"][p], e["diagnostics"][p]
        source = a["providers"][p.split("_")[0]]
        ids = v["station_ids"]
        check(n == row["station_count"] == len(set(ids)) == len(ids) and set(ids) == set(v["site_status"])
              and digest(canon(ids)) == row["roster_sha256"], "roster")
        check(source["snapshot_utc"] == v["snapshot_utc"] == row["snapshot_utc"] == i["snapshot_utc_by_provider"][source["provider"]]
              and v["dates"] == row["dates"] == (["2016-01-01","2017-12-31"] if p==LA else ["2023-01-01","2024-12-31"])
              and v["sha256"] == {"observations.jsonl":row["observations_sha256"]}, "manifest link")
        absent = sorted(k.split("::")[-1].removeprefix("USGS-") for k,s in v["site_status"].items() if s!="ok")
        check(absent == sorted(d["genuine_site_absence"]) and Counter(v["site_status"].values()) == d["site_status_counts"]
              and len(absent) == row["genuine_absence_count"] and len(absent)/n == row["genuine_absence_fraction"] <= .2
              and d["transfer_failure_count"] == row["transfer_failure_count"] == 0, "absence")
        check(subset(a["panel_diagnostics"][p],d) and d["valid_site_days"] == row["valid_site_days"]
              and d["returned_site_days"] == row["returned_site_days"], "diagnostics")
        out[p] = {"empty":len(absent),"valid_site_days":row["valid_site_days"]}
        if p!=LA:
            hist = d["revision_counts"]
            check(sum(hist.values()) == d["returned_site_days"]+d["duplicate_rows"], "revision histogram")
            mx = max(map(utc,hist))
            check(mx < utc(c["first_custodian_eval_access_at"]), "revision label after access")
            if p in (US,FR):
                check(mx == utc(source["max_dated_revision"]), "provider maximum")
            out[p].update(rows=sum(hist.values()), latest_revision=mx.isoformat())
    us = a["providers"]["usgs"]
    check(us["http_status_counts"] == {"200":445,"429":9} and us["csv_batches_succeeded"] == 173
          and us["csv_batches_fallback"] == 0 and us["canonical_union_gauges"] == N[US], "USGS history")
    out["USGS_prior_200_batches_by_subtraction"] = us["http_status_counts"]["200"]-us["csv_batches_succeeded"]
    x = o["lamah_selected_member_sha256"]
    la = a["providers"]["lamah"]
    check(x["archive_sha256"] == la["archive_sha256"] and set(x["selected_member_sha256"]) == set(i["panels"][LA]["station_ids"])
          and digest(canon(x["selected_member_sha256"])) == la["selected_member_sha256_manifest_sha256"] ==
          x["selected_member_sha256_manifest_sha256"] and x["selected_member_paths"] ==
          {k:f"D_gauges/2_timeseries/daily/ID_{k}.csv" for k in x["selected_member_sha256"]}, "member manifest")
    y = c["panels"][LA]
    bad = y["returned_site_days"] - y["valid_site_days"]
    check(y["returned_site_days"] == 874*731 and bad == 1040 and la["blank_flag_on_invalid_flow_counts"] == {"qcol":bad}
          and la["value_kind_counts"] == {"neg_-999":bad,"valid":y["valid_site_days"]} and
          not la["out_of_window_payloads_decoded"], "reported invalid flows")
    out[LA].update(invalid=bad,valid_strict_exclusions=y["valid_site_days"]-y["clean_site_days"])
    return out

def project(obj, original):
    """Common information in the pre-access and evaluated ledgers, at archive precision."""
    ans = {}
    for p in N:
        if original:
            meta = obj["panels"][p]
            roster = meta["station_roster_sha256"]
            seeds = meta["directed"].get("r1_seed_adjacency_sha256",{})
            forecasts = obj["level1_predictions"][p]
            actions = obj["g3_action_ledgers"][p]
        else:
            e = obj["evaluation"]
            roster = obj["custodian_acquisition_receipt"]["panels"][p]["roster_sha256"]
            seeds = {str(x["seed"]):x["matched"]["adjacency_sha256"]
                     for x in e["directed_mechanism"]["panels"][p].get("rewiring",[])}
            forecasts = panels(e)[p]["targets"]
            actions = [x for r in e["g3"]["panels"][p] for group in r["action_ledger"].values() for x in group]
        targets = []
        for t in forecasts:
            models = t["models" if original else "forecasts"]
            targets.append([t["rotation"],t["placement"],t["metric" if original else "service"],t["eps_ratio"],
                            t["eps_abs"],t["unseen_hazard_steps"],
                            [[name,round(models[name]["no_hit_probability"],8),models[name]["central_90_interval"]]
                             for name in (A,C,S)]])
        keys = "rotation method placement ratio epsilon nominal_b effective_b escalated declared abstained raw_predicted_rmse upper_bound_rmse".split()
        vectors = [[x[k] for k in keys] for x in actions]
        check(len(targets) == len(set(tuple(t[:4]) for t in targets)) == 36, "forecast grid")
        check(len(vectors) == len(set(tuple(t[:4]) for t in vectors)) == 756, "action grid")
        check(len(seeds) == (0 if p == FR else 25), "R1 count")
        ans[p] = [roster,seeds,sorted(targets),sorted(vectors)]
    return ans


def panels(e):
    l = e["level1"]
    return l["primary"] | l["conditional_secondary"] | l["nested_sensitivity"]


def summary_checks(o):
    """Independently rederive each retained compact value from the full evaluation."""
    def derived(x,k):
        if k in x:
            return x[k]
        if k.endswith("_count"):
            return len(x[k[:-6]])
        if k == "revision_counts_summary":
            rev = x["revision_counts"]
            return {"total_revisioned_rows":sum(rev.values()),"unique_revisions":len(rev)}
        if k == "controls_nrmse":
            return {name:y["nrmse"] for name,y in x["controls"].items()}
        if k == "uncertainty_summary":
            return x["uncertainty"]
        if k == "matched_rewired_nrmse_summary":
            result = {}
            for service in (P,Z):
                vals = [z["nrmse"][service] for z in x["matched_rewired"]]
                avg = x["nrmse"]["matched_rewired"][service]
                check(close(mean(vals),avg),"R1 mean")
                result[service] = dict(min=min(vals),max=max(vals),mean=avg)
            return result
        if k == "lag_analysis_summary":
            lag = x["lag_analysis"]
            sel = [t for t in lag["cells"] if t["rotation"]==0 and t["layout"]=="P2_phys" and t["fraction"]==.1]
            check(len(sel)==1,"lag sample")
            return dict(causal_propagation=lag["causal_propagation"],n_cells=len(lag["cells"]),sample_p2_phys_10pct=sel[0])
        raise ValueError(k)

    def rebuild(x,y):
        if isinstance(y,dict):
            return {k:rebuild(derived(x,k),v) for k,v in y.items()}
        if isinstance(y,list):
            check(len(x)==len(y),"summary list length")
            return [rebuild(xx,yy) for xx,yy in zip(x,y)]
        return x

    def count(y):
        if isinstance(y,dict):
            return sum(count(v) for v in y.values())
        if isinstance(y,list):
            return sum(count(v) for v in y)
        return 1

    s = o["tier2b_evaluation_summary"]
    expected = rebuild(dict(o["evaluation"],source_evaluation_sha256=PINS["evaluation.json"],source_evaluation_bytes=16159947),s)
    check(digest(canon(expected)) == PINS["tier2b_evaluation_summary.json"],"compact canonical reconstruction")
    return {"exact_scalars":count(s),"paired_QC_subset":count(s["paired_qc"])}


def level(e):
    l = e["level1"]
    ps = panels(e)
    out = {}
    def passes(loss):
        return all(loss[A][J] < loss[n][J] and loss[A]["brier"] <= loss[n]["brier"]+1e-12 for n in (C,S))
    for p,q in ps.items():
        valid = [t for t in q["targets"] if t["status"]!="insufficient_support"]
        check(len(q["targets"])==36 and len(valid)==q["scored"], "support")
        for name,base in q["losses"].items():
            losses = [t["forecasts"][name]["losses"] for t in valid]
            check(all(close(mean(x[k] for x in losses),v) for k,v in base.items()), "target loss means")
            check(all(close(x[E]+x[Q],x[J]) for x in losses),"decomposition")
        check(q["adequate"] and q["passed"] == passes(q["losses"]), "panel decision")
        ds = q["spatial_deletions"]
        out[p] = dict(scored=len(valid),passed=q["passed"],hits=q["positive_hits"],JLL=q["losses"][A][J],
                      deltas=[q["losses"][A][J]-q["losses"][n][J] for n in (C,S)],
                      deletion_pass_usable_total=[sum(t["passed"] for t in ds),sum(t["usable"] for t in ds),len(ds)])
    macro = l["equal_parent"]["losses"]
    for name,base in macro.items():
        for k,v in base.items():
            check(close(mean(ps[p]["losses"][name][k] for p in (US,FR)),v), "equal weighting")
    check(l["adequate"] and l["passed"] == passes(macro) == False and not l["replicated_both_parents"],"primary")
    rows = [t for p in (US,FR) for t in ps[p]["targets"] if t["status"]!="insufficient_support"]
    z = [t for t in rows if t["service"]==Z]
    check(len(z)==30 and all(t["status"]=="no_hit" for t in z),"standardized censoring")
    fr = [t for t in ps[FR]["targets"] if t["status"]!="insufficient_support"]
    six = [t for t in fr if t["service"]==Z and t["eps_ratio"]==.5]
    def total(items, name, field):
        return fsum(t["forecasts"][name]["losses"][field] for t in items)
    def excess(items):
        return total(items,A,J)-total(items,C,J)
    probs = [t["forecasts"][A]["no_hit_probability"] for t in six]
    check(len(six)==6,"six French high-tolerance standardized no-hits")
    out["descriptive_French_subset"] = dict(no_hit_p_range=[min(probs),max(probs)],event_loss_sum=total(six,A,E),
        event_share=total(six,A,E)/total(fr,A,E),fraction_net_JLL_excess_vs_const=excess(six)/excess(fr))
    out["primary"] = dict(losses=macro,standardized_no_hits=len(z),delta_vs_constant={k:macro[A][k]-macro[C][k] for k in macro[A]})
    return out


def direction(e):
    out = {}
    for p in (US,MS,OH,LA):
        v = e["directed_mechanism"]["panels"][p]
        obs = v["symmetrized_Q1_spatial_nontrivial"]
        refs = v["matched_rewired_Q1_spatial_nontrivial"]
        check(len(refs)==25 and refs == [z["Q1_spatial_nontrivial"] for z in v["matched_rewired"]],"Q1 inputs")
        rank = (1+sum(z>=obs-1e-12 for z in refs))/26
        topo = obs > mean(refs) and rank <= .05
        err = v["nrmse"]
        gains = {s:{k:1-err[D][s]/x[s] for k,x in err.items() if k!=D} for s in (P,Z)}
        floors = [min(gains[s].values()) for s in (P,Z)]
        pred = max(floors)>=.01 and min(floors)>=-.01
        check(rank==v["Q1_topology_empirical_p"] and topo==v["topology_retention_passed"] and
              pred==v["predictive_advantage_passed"] and v["passed"]==(pred and topo),"M2 decision")
        out[p] = dict(Q1=obs,reference_mean=mean(refs),rank=rank,relative_gains=gains,predictive=pred)
    d = e["directed_mechanism"]["panels"][US]
    gap = d["uncertainty"]["common_mode_only"]["deletion"][Z]["differences"]
    check(len(gap)==18 and min(gap)>0,"standardized deletion contrast")
    out["CONUS_downstream_minus_common_by_deletion"] = dict(zip(d["deletion_groups"],gap))
    out["CONUS_physical_lower_counts"] = {n:x["bootstrap"][P]["downstream_lower"] for n,x in d["uncertainty"].items()}
    return out


def decisions(e):
    g = e["g3"]
    out = {}
    for p in N:
        for rot in g["panels"][p]:
            maps = {}
            for name,items in rot["action_ledger"].items():
                maps[name] = {(z["placement"],z["ratio"]):z["effective_b"] for z in items}
                check(len(items)==len(maps[name])==36,"query set")
            for name in (LW,REP):
                check(maps[B].keys()==maps[name].keys(),"aligned queries")
                diff = sum(maps[B][k]!=maps[name][k] for k in maps[B])
                ref = rot["action_vector_comparison"][name]
                check(diff == ref["n_differing_queries"] and (diff==0)==ref["positive_success_gain_structurally_impossible"],"identity")
            if rot["rotation"]!=0:
                continue
            out[p] = {}
            for name in (B,"all_six_max"):
                t = rot["full"][name]
                check(t["queries"]==864 and t["declarations"]==24*sum(x is not None for x in maps[name].values())
                      and t["false_feasible"]+t["successes"]==t["declarations"] and
                      t["ff_rate"]==t["false_feasible"]/t["declarations"] and t["fa_rate"]==t["false_abstain"]/t["achievable"], "risk denominators")
                out[p][name] = {k:t[k] for k in ["false_feasible","declarations","ff_rate","false_abstain","achievable","fa_rate","feasible"]}
    check(g["status"]=="infeasible_comparator" and g["success_gains"]=={LW:None,REP:None} and
          g["panels"][FR][0]["action_vector_comparison"][LW]["n_differing_queries"]==0,"G3")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("zip")
    ap.add_argument("--freeze",type=Path,help="Optional archived Round 16 tier2a_freeze_audit_summary.json")
    args = ap.parse_args()
    o = read_pack(args.zip)
    e = o["evaluation"]
    output = {"custody":custody(o),"providers":providers(o),"summary":summary_checks(o)}
    view = project(o,False)
    check(digest(canon(view))==PROJECTION,"cross-round projection pin")
    if args.freeze:
        raw = args.freeze.read_bytes()
        check(digest(raw)==FROZEN and canon(view)==canon(project(parse(raw),True)), "Round 16 cross-check")
    output["freeze_comparison"] = dict(round16_file_supplied=bool(args.freeze),projection_sha256=PROJECTION,
        targets=180,models_per_target=3,actions=3780,R1_hashes=100,rosters=5)
    output.update(level1=level(e),directed=direction(e),g3_rotation_zero=decisions(e))
    l,m,g = e["level1"],e["directed_mechanism"],e["g3"]
    verdicts = dict(level1_adequate=l["adequate"],level1_passed=l["passed"],
                    level1_replicated_both_parents=l["replicated_both_parents"],
                    directed_mechanism_passed=m["passed"],
                    directed_mechanism_topology_retention_passed=m["topology_retention_passed"],
                    directed_mechanism_predictive_advantage_passed=m["predictive_advantage_passed"],
                    g3_passed=g["passed"],g3_status=g["status"],conditional_lamah_status=e["conditional_exposure"]["status"])
    post = o["post_eval_custody_receipt"]["endpoint_verdicts"]
    check(subset(verdicts,post) and post["tier3_traffic_status"]=="DEFERRED_AND_SEALED","endpoint receipt")
    output["endpoints"] = {k:e[k]["passed"] for k in ("level1","directed_mechanism","g3")}
    check(not any(output["endpoints"].values()),"endpoint record")
    output["scope"] = "Evidence consistency only. The acquisition deviation remains. No rescore or raw-provider verification."
    print(json.dumps(output,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()

