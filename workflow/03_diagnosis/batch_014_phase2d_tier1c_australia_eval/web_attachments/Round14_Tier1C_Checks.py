#!/usr/bin/env python3
"""Read-only audit of the completed E1 Australia compact archive. Python 3.10+.

python Round14_Tier1C_Checks.py round14_tier1c_australia_eval_receipts.zip --repo .
Run against the 589d2a71 checkout. Only the listed prior receipts, review, checker,
and protocol documents are read from that directory. No runner, data or network.
The compact outputs support arithmetic reconciliation, not a remote disk audit.
"""
import argparse
import calendar
import collections
import hashlib
import json
import math
import statistics as stats
import zipfile
from datetime import datetime
from pathlib import Path

if not __debug__:
    raise SystemExit("Use Python without -O. Assertions are required.")
ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("archive", type=Path)
ap.add_argument("--repo", type=Path, default=Path("."))
args = ap.parse_args()
prior = args.repo / "workflow/03_diagnosis/batch_013_phase2d_tier1a_australia_train"
code = "47bedea2c0919fc038a555c153782bf8a5ce7a74"
result = "a98a5e5090a94209f939cd474d419728ca87e0302c3b7e295c3984a0eabc1f87"
head = "465ae5cc29eecae90095609521165f213d7b66e7eb286841f19cde12bb8c6a2e"
stage3b = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
train_head = "0d3701e3cbfc2e9050f8312d77be69abb2b02a97a2b60725792e4a86f51d60f5"
P, T, W = fields = ("sea_level_pressure", "air_temperature", "sustained_wind_speed")
path, const, size = models = ("path_a", "null_const_frac", "null_size_only_hazard_matched_reg")
B = "option_b_regime_envelope"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canon(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())


def close(a, b):
    assert math.isclose(a, b, abs_tol=1e-12, rel_tol=1e-12), (a, b)


assert sha(args.archive.read_bytes()) == "6d9744d5d0e720e847e01cdb5672b22dad80caa3ae5e5995dea0e6311ca173a3"
with zipfile.ZipFile(args.archive) as z:
    raw = {Path(n).stem: z.read(n) for n in z.namelist() if n.endswith(".json")}
    assert len(raw) == 15 and len(z.namelist()) == 19 and not z.testzip()
    log = z.read("results/stage2_eval/sched_t50297_stdout.txt").decode()
data = {name: json.loads(blob) for name, blob in raw.items()}
D = json.loads((prior / "results/tier1a_freeze_diagnostics_compact.json").read_bytes())
J0 = json.loads((prior / "results/release_journal.json").read_bytes())
receipt = (prior / "results/tier1a_train_out/freeze_receipt.json").read_bytes()
F = json.loads(receipt)
review = (prior / "web_attachments/Round13_Tier1B_Review.md").read_bytes()
checker = (prior / "web_attachments/Round13_Tier1B_Checks.py").read_bytes()
J = data["release_journal_post_tier1c"]
S = data["tier1c_eval_results_summary"]
G = data["tier1c_eval_grant"]
A = data["tier1c_pre_score_attestation"]
I = data["approved_eval_invocation"]
X = data["tier1c_pre_discovery_rehash"]
V = X["verified_sha256"]
M = data["t50283_t50297_scheduleurm_summary"]
assert b"canon(sites)" in checker.splitlines()[418]
assert "line 419" in M["stage1_custodian_task"]["prior_aborted_pre_discovery_task"]["cause"]
for label, task in zip(("stage1_custodian_task", "stage2_singleshot_eval_task"), ("t50283", "t50297")):
    row = M[label]
    assert row["task_id"] == task and row["node"] == "gpu2"
    assert row["no_auto_requeue"] and row["exit_code"] == 0
assert M["stage2_singleshot_eval_task"]["pinned_git_head"] == code
assert J["transitions"][:2] == J0["transitions"]
prev = None
for event in J["transitions"]:
    assert event["prior_journal_sha256"] == prev
    prev = canon({k: v for k, v in event.items() if k != "journal_sha256"})
    assert prev == event["journal_sha256"]
assert prev == J["journal_sha256"] == S["journal_sha256"] == head
t0, t, e0, e1, e = [x["attempt"] for x in J["transitions"]]
assert [a["role"] for a in (t0,t,e0,e1,e)] == ["train"]*2 + ["eval"]*3
assert [a["status"] for a in (t0,t,e0,e1,e)] == ["ready","completed","ready","ready","completed"]
assert "score_start" not in e0 and e1 == dict(e0, score_start=e["score_start"])
assert e == dict(e1, status="completed", ended_at=S["ended_at"], evaluation_sha256=result)
assert e["score_start"] == S["scoring_started_at"] and e["pre_score_attestation"] == A
assert A["eval_attempt_id"] == e["attempt_id"] and A["tier1b_authorization_review_sha256"] == sha(review)
assert data["tier1c_eval_stdout"] == S["runner_stdout"]
assert result == S["evaluation_sha256"] == S["runner_stdout"]["evaluation_sha256"]
assert result in log and head in log and S["evaluation_bytes"] == 8654702
assert V["journal"] == J0["journal_sha256"] == J["transitions"][1]["journal_sha256"] == train_head
assert G["expected_prior_journal_sha256"] == train_head
assert F == D["freeze_receipt"] and V["freeze_receipt"] == sha(receipt) == t["freeze_receipt_sha256"]
assert V["level1"] == F["level1_sha256"] and V["g3_sha256"] == F["g3_sha256"]
assert V["stage3b"] == F["stage3b_sha256"] == D["commitments"]["stage3b"] == stage3b
assert V["roster_json_dumps_sha256"] == D["eligible_sites_sha256"]
assert V["freeze_manifest"] == F["forecast_sha256"] == t["forecast_sha256"] == S["forecast_sha256"]
assert V["authority"] == I["tier1a_authority_untouched_sha256"] == t["grant_evidence"]["custodian_authority_sha256"]
assert V["grant"] == t["grant_evidence"]["stage_grant_sha256"]
assert V["physical_isolation"] == t["physical_isolation_receipt_sha256"]
assert V["inputs_manifest"] == D["restored_inputs_manifest_sha256"]
for k, v in dict(train_attempt_id=t["attempt_id"], train_journal_sha256=train_head,
                 freeze_receipt_sha256=sha(receipt), forecast_sha256=F["forecast_sha256"],
                 stage3b_freeze_sha256=stage3b).items():
    assert G[k] == A[k] == v
assert G["code_ref"] == e["code_ref"] == t["code_ref"] == S["git_head"] == code
assert G["authorized_host"] == e["host"] == I["host"]
assert G["authorized_job_id"] == e["job_id"] and G["source_years"] == [2022,2023,2024]
assert G["environment"] == S["environment"] == D["commitments"]["environment"]
assert G["stage"] == "tier1c_eval_only" and G["allowed_role"] == "eval" and not G["synthetic"]
assert sha(raw["tier1c_pre_score_attestation"]) == I["attestation_sha256"]
assert sha(raw["approved_eval_invocation"]) == "343c8373ff4148deeee0b54f5e02edc19541661379a1308090c22d037731762c"
assert sha(raw["authority"]) == I["tier1c_authority_sha256"] == e["grant_evidence"]["custodian_authority_sha256"]
grant = sha(raw["tier1c_eval_grant"])
assert grant == I["tier1c_eval_grant_sha256"] == e["grant_evidence"]["stage_grant_sha256"]
assert data["authority"]["authorized_grants"] == {"eval":grant, "train":None}
for key, filename in (("registry","configs/phase2d_exposure_registry.json"),
                      ("spec","configs/phase2d_e1_australia_spec.json"),
                      ("document","docs/phase2d_e1_australia_preregistration_v1.md")):
    blob = (args.repo/filename).read_bytes()
    pin = sha(blob) if key == "document" else canon(json.loads(blob))
    assert D["commitments"][key] == G[key+"_sha256"] == pin
assert G["authorized_inputs_ref"] == I["inputs_ref"]
assert e["inputs_ref"] == canon([D["commitments"], I["inputs_ref"], F])
timeline = list(map(datetime.fromisoformat, [t["freeze_committed_at"],A["first_custodian_eval_access_at"],
                G["issued_at"],A["attested_at"],I["approved_at"],e["first_outcome_access_at"],
                e["score_start"],e["ended_at"],G["expires_at"]]))
assert all(a < b for a,b in zip(timeline, timeline[1:]))
print("Five transitions, prior prefix, bindings and timeline OK. Recorded result",result)

acq = data["tier1c_2022_2024_roster_acquisition_receipt"]
assert acq["first_custodian_eval_access_at"] == A["first_custodian_eval_access_at"]
assert acq["total_physical_site_year_pairs"] == 1044 and acq["frozen_roster_count"] == 348
assert acq["status_counts"] == {"absent_404":7,"downloaded_ok":1037}
assert not any(acq[k] for k in ["audit_errors_count","empty_files_count",
                                "broad_inventory_discovery_performed","replacement_stations_added"])
assert I["staged_files_count"] == 1037 and I["absent_404_count"] == 7
assert {(a["station_id"],a["year"]) for a in acq["absent_404_records"]} == (
    {(i,yr) for yr in (2022,2023,2024) for i in ("ASU095296-1","ASU095641-1")} | {("ASN00014508",2024)})
annual = acq["by_year_summary"]
assert [annual[str(y)]["non_empty"] for y in range(2022,2025)] == [346,346,345]
assert sum(v["total_rows"] for v in annual.values()) == acq["total_audited_rows"] == 9119229
assert sum(acq["qc_counts"].values()) == 9119229*3
mirrors = acq["ncei_mirror_spot_checks"]
assert len(mirrors) == 6 and all(a["ncei_sha256"] == a["s3_sha256"] for a in mirrors)
m = data["tier1a_p2_02_exact_354_vs_348_membership"]
assert (m["preliminary_count"],m["production_count"],m["in_final_not_prelim_count"]) == (354,348,0)
assert m["in_prelim_not_final_count"] == len(m["in_prelim_not_final"]) == 6
assert {a["station_id"] for a in m["in_prelim_not_final"]} == {
    "ASI0000"+x for x in ("YBLN","YCFS","YCIN","YGLA","YMLT","YPKU")}
for a in m["in_prelim_not_final"]:
    assert a["prelim_overall"] >= .8 and min(a["prelim_by_year"].values()) >= .7
    assert a["prod_overall"] < .8 or min(a["prod_by_year"].values()) < .7


def key(r):
    return r["variable"], r["rotation"], r["placement"]


pairs = data["tier1c_p2_01_order_reconciliation"]["p2_01_pairs"]
orders = {key(q): q for q in pairs}
assert len(orders) == len(pairs) == 27
assert all(z["length"] == 219 and z["matches_eval_curve_sha256"] for z in pairs)
curves, masks, rosters, anchors = {}, {}, {}, {}
for c in data["tier1c_eval_curves_compact"]:
    v,r,p = key(c)
    svc = c["service"]
    assert c["installation_order_sha256"] == orders[key(c)]["canonical_sha256"]
    assert c["budgets"] == [0,1,2,5,10,15,20,31,40,62,93,156,219] and c["decoder"] == "D1"
    assert len(c["errors"]) == 13 and all(math.isfinite(y) for y in c["errors"])
    assert (key(c),svc) not in curves
    curves[key(c),svc] = c
    mask = (c["target_mask_sha256"],c["valid_ticks"])
    assert masks.setdefault((v,r),mask) == mask
    held = set(c["valid_ticks"])
    assert len(held) == 35 and rosters.setdefault(r,held) == held
    assert sum(n >= 4384 for n in c["valid_ticks"].values()) == [34,35,35][r]
    close(anchors.setdefault((v,r,svc),c["errors"][0]),c["errors"][0])
assert len(curves) == 54 and len(set.union(*rosters.values())) == 105

# Reconcile disclosed curve crossings with the frozen tolerances. No decoder
# execution, model fitting, mass-function scoring, or new outcome is produced.
rows = collections.defaultdict(list)
ids = set()
for p in D["level1_predictions_compact"]:
    v,r,_ = key(p)
    s,ratio = p["metric"],p["eps_ratio"]
    c = curves[key(p),s]
    ids.add((key(p),s,ratio))
    assert p["installation_order_sha256"] == orders[key(p)]["json_dumps_sha256"]
    assert p["installation_order_len"] == 219 and p["n_candidates"] == 313
    close(c["baseline_scale"],p["baseline_scale"])
    close(p["eps_abs"],p["baseline_scale"]*ratio)
    assert c["errors"][0] > p["eps_abs"]
    crossing = next((b for b,y in zip(c["budgets"],c["errors"]) if y <= p["eps_abs"]), None)
    pred = p["models"]
    band = pred[path]["central_90_interval"]
    lo,hi = band["lower"],band["upper"]
    inside = hi is None if crossing is None else lo <= crossing and (hi is None or crossing <= hi)
    rows[v].append((s,ratio,crossing,lo,inside,{k:pred[k]["achievability"] for k in models}))
assert len(ids) == 108 and all(len(t) == 36 for t in rows.values())
print("Acquisition, six training removals, order bridge (27 to 54 to 108), and common masks OK")
L = S["level1"]
assert L["adequate"] and not L["passed"]
event = collections.defaultdict(list)
for v in fields:
    items = rows[v]
    y = int(v != W)
    row = L["variables"][v]
    assert row["scored"] == 36 and row["positive_hits"] == 36*y and row["censored"] == 36*(1-y)
    assert all((a[2] is not None) == bool(y) for a in items)
    close(stats.mean(a[4] for a in items),row["interval_coverage"])
    for model in models:
        prob = [a[5][model] for a in items]
        ev = stats.mean(-math.log(p if y else 1-p) for p in prob)
        joint,brier = row["losses"][model]
        close(stats.mean((p-y)**2 for p in prob),brier)
        event[model].append(ev)
        if not y:
            close(ev,joint)
        print(v,model,"joint / event / budget contribution",*(round(a,6) for a in (joint,ev,joint-ev)))
for model in models:
    for j in (0,1):
        close(stats.mean(L["variables"][v]["losses"][model][j] for v in fields),L["macro"][model][j])
    ev = stats.mean(event[model])
    print("Macro",model,"event + budget contribution",round(ev,6),round(L["macro"][model][0]-ev,6))
pr = [i for i in rows[P] if i[1] == .25]
assert len(pr) == 18 and all(i[2] < i[3] for i in pr)
print("Pressure at 0.25, crossings / interval lower bounds",*[dict(collections.Counter(a[j] for a in pr)) for j in (2,3)])
for service in ("physical","equal_site_standardized"):
    p = [a[5][path] for a in rows[W] if a[:2] == (service,.5)]
    assert len(p) == 9
    print("Wind at 0.50",service,"mean achievability and share of wind Brier",stats.mean(p),
          sum(x*x for x in p)/sum(a[5][path]**2 for a in rows[W]))
extrap = [i for i in D["level1_predictions_compact"] if i["unseen_hazard_steps"]]
assert len(extrap) == 9 and all(
    (i["metric"],i["placement"],i["eps_ratio"],i["unseen_hazard_steps"]) ==
    ("physical","P2_phys",.5,2) for i in extrap)
for i in D["level1_predictions_compact"]:
    if i["metric"] == "physical" and i["variable"] == W and i["eps_ratio"] == .5 and i["rotation"] == 0:
        print("Wind physical 0.50, placement / unseen steps / forecast",
              i["placement"], i["unseen_hazard_steps"], i["models"][path]["achievability"])
u = S["uncertainty"]
assert u["bootstrap"]["usable"] == 1000
deleted = [d["macro"] for d in u["spatial_deletions"] if d["effective_deletion"]]
assert len(deleted) == 41 and all(z[path][0] > z[m][0] for z in deleted for m in (const,size))
for m in (const,size):
    print("Path A minus",m,"log loss, archived limits",L["macro"][path][0]-L["macro"][m][0],
          [a[0] for a in u["bootstrap"]["path_a_minus_null"][m]])

for name,expected in (("raw",5),("anomalies",6)):
    q = S["directions"][name]
    dv = q["variables"]
    tests = (lambda v:dv[v]["d_eff_std"], lambda v:dv[v]["fixed_nrmse"],
             lambda v:dv[v]["rewired"]-dv[v]["physical"])
    assert sum(h(W)>h(v) for h in tests for v in [P,T]) == sum(q["predictions"].values()) == expected
    print(name,"temperature excess",dv[T]["physical"]-dv[T]["rewired"])
for gate in ("g1","g2","g4"):
    assert not S[gate]["passed"]
for v in fields:
    q = S["g1"]["variables"][v]
    gap = q["physical"] - q["rewired"]
    close(gap,q["rewired_gap"]-q["physical_gap"])
    print("G1",v,"physical minus rewired",round(gap,6))
for service,z in S["g2"]["services"].items():
    own = "P2_phys" if service == "physical" else "P2_std"
    loss = {m:stats.mean(y) for m,y in z["losses"].items()}
    best = min((m for m in loss if m != own), key=loss.get)
    assert best == z["strongest"]
    print("G2",service,own,loss[own],best,loss[best],"relative gain",1-loss[own]/loss[best])
count = 0
for old,new,g in zip(D["g3_frozen_policies_compact"], X["g3_true_frozen_declaration_counts"], S["g3"]):
    assert min(z["ff_rate"] for z in g["risk_coverage_frontier"]) > .05
    assert old["rotation"] == new["rotation"] == g["rotation"] and not g["passed"]
    for front in g["risk_coverage_frontier"]:
        method = front["method"]
        assert not front["all_variables_feasible"]
        totals = []
        for v in fields:
            a = new["fields"][v][method]
            b = old["policies"][v]
            assert b["graph_weight"] == 0
            non = b["policy_summary"][method]["declared"]
            assert non == a["non_escalated_declared"]
            actual = non + a["escalated_declared"]
            assert actual == a["real_declared_effective_b_not_none"]
            y = g["variables"][v]["full"][method]
            assert y["declarations"] == actual*36
            close(y["ff_rate"], y["false_feasible"]/y["declarations"])
            totals.append(y)
            count += 1
        for rate in ("ff_rate","fa_rate","success_coverage"):
            close(front[rate],stats.mean(z[rate] for z in totals))
        assert sum(z["declarations"] for z in totals) == front["declarations"]
        if g["rotation"] == 0:
            print("G3",method,"FF/declared",sum(z["false_feasible"] for z in totals),front["declarations"],
                  "equal-field FF and success coverage",front["ff_rate"],front["success_coverage"])
assert count == 63
main = S["g3"][0]["variables"]
for v in fields:
    q = main[v]
    y = q["full"][B]
    windows = list(q["by_lead_year"].values())
    for label in ("declarations","false_feasible","achievable","successes"):
        assert y[label] == sum(w[label] for w in windows)
    print("Option B",v,"2022 / 2023 / 2024 / partial / shift",
          [(z["false_feasible"],z["declarations"]) for z in windows + [q["partial"],q["shift"]]])
wind = main[W]
assert wind["by_lead_year"]["2022"]["false_feasible"] == 11
assert wind["full"][B]["declarations"] == 216 and 11/216 > .05
a = data["tier1c_monthly_availability_diagnostic"]
assert a["evaluation_sha256"] == result
monthly = a["monthly_availability_2022_2024"]
keys = sorted(monthly)
assert len(keys) == 36 and keys[-3:] == ["2024-10","2024-11","2024-12"]
for v in fields:
    rates = [monthly[k][v] for k in keys]
    obs = [calendar.monthrange(*map(int,k.split("-")))[1]*monthly[k][v] for k in keys]
    assert sum(calendar.monthrange(*map(int,k.split("-")))[1] for k in keys) == 1096
    assert abs(sum(obs)/1096 - S["native_availability_summary"][v]["mean_frac"]) < 1e-6
    print("Availability",v,min(rates[:33]),max(rates[:33]),rates[-3:],"Q4 network share",sum(obs[-3:])/sum(obs))
print("PASS for compact consistency. Remote originals and absence of unlogged access cannot be attested here.")

