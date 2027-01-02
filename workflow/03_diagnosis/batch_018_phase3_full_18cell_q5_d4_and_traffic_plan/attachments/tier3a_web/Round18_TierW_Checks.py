#!/usr/bin/env python3
"""Offline Round 18 checker. Python 3.10+, NumPy and IANA Europe/London.
python Round18_TierW_Checks.py REPO [--packet FILE] [--portfolio] [--p1-probes] (SciPy for probes)
Optional on the custodian host only: --freeze-root RELEASE_DIR --dev-root DEV_DIR
No network, dispatch, scoring, grant writing or evaluation-path inspection.
Uses the reviewed code's pure functions selected from hash-pinned source.
"""
import argparse
import ast
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re
import stat
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np

PIN = "0b7b380efc1ca39dbb26ca6e2617edd9c3a6438b"
BATCH = "workflow/03_diagnosis/batch_018_phase3_full_18cell_q5_d4_and_traffic_plan"
SPEC = "027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224"
REG = "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977"
MAN = "8feeac59433d21525e5b071487482a2b4e797484e2ec77a7bf2257e3ed435028"
REC = "74edf3e4a48b05ba71e2e85ae673c6145ef30dde7a373d0f93c3358dc5485248"
HEAD = "4ecb3d3997387e2184c2d5b2f8ed4d3677b0e04f758327afd90e96591015d2d0"
TIERL = "e4bbb4a5d3fb43161abcfa8a80812d6790cd4fce81a4b3b52bab3d68ac8426ac"
STAGE = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
COUNTS = {"webtris_m25_L0":728,"webtris_major_motorways_L1":3105,"webtris_all_active_L2":6080}
PINS = {
    "phase2a.py": "93fcb925c6eb8bc2d8def894965a2371611f4ca447d77ac7152e0c3eb47c77fb",
    "phase2d_adapter.py": "0f894804faacfe36f8d23ed9e1ef799cb3de0316349ce5c94e000a93d449a023",
    "phase2d_registry.py": "9ceacf141014f76ce63956d019a4f58ca8877f8363bfa9ecc76af252bb304050",
    "phase2d_tier2_hydrology_spec.py": "1c8b41999b5098fe8721bb2af235cdcde075bfb1c0be430323fa36afe3774809",
    "phase3_tier3_webtris_custody.py": "77eb6499b8f7de81396e19e11b2daa48a91395f4a5bf2f217cbd67316dbe0bc3",
    "scaling_protocol.py": "746be4ffce1296f5e26469dfb143c80b2e3944d6c92bbfefbb2d4bfca52081eb",
    "l2_5primary_stage1_stage2_compact_summary.json": "213409e5f85524c794c47789901779f7de950729c220e8997bed562d319e229e",
    "l2_retro_epa_stage1_stage2_compact_summary.json": "3231453074df087cca7c72b940c63438dcadd335eebd5f48685ae513db657e48",
    "phase3_d4_portfolio_compact.json": "d68a26978ebe9dc36075f05d24cb18811902eb769d66476dd518609cd1e122b2",
    "phase3_pems_l2_mechanistic_compact.json": "96cdadb4b5f38290ba34fdf17639e94cc016b26037f86a3a9ab395eef131523e",
    "phase3_q5_portfolio_compact.json": "9e368154e9d2874bf8cc76a17492811af371858b3d59c240749935ce15b6f06d",
    "phase3_robustness_18cell_compact.json": "0631842586e66a6112a7c6b9d2c047ec9b474e108f3e2deacb9e6f99014a7a26",
    "phase3_tier3a_webtris_freeze_receipts.json": "77d5141da0eee2e70de856df961e8b2804decc0c855f74b2ea4754e74d464b94",
    "decoders.py": "a20000039e16bbcc03233929bb43ab88878692f3c71833c5adc4a2cf831c061e",
    "phase3_d4_scalable.py": "96f71c6eb1d9cf2355eb2e4124a4d346352312675551ec336cacd0a75f242f17",
    "materialize_phase3_robustness_windows.py": "71c57aa6409bb8792bd4c24bba7e1d83a52583c37b453415672b0dc6de4feda4"
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def unique(items):
    obj = dict(items)
    require(len(obj)==len(items), "Duplicate key")
    return obj


def load(raw):
    return json.loads(raw, object_pairs_hook=unique)


def canon(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def digest(raw):
    return sha256(raw).hexdigest()


def pin(path):
    data = path.read_bytes().replace(b"\r\n",b"\n")
    require(digest(data)==PINS[path.name], f"Git LF digest mismatch for {path.name}")
    return data


def pure(source, names, ns):
    body = [node for node in ast.parse(source).body
            if isinstance(node,ast.FunctionDef) and node.name in names]
    require({x.name for x in body}==set(names),"missing function")
    exec(compile(ast.Module(body=body,type_ignores=[]),"<reviewed functions>","exec"),ns)
    return SimpleNamespace(**{k:ns[k] for k in names})


def bindings(repo):
    src = repo/"sensingcompress/v2"
    code = pin(src/"phase3_tier3_webtris_custody.py")
    reg = {}
    exec(compile(pin(src/"phase2d_registry.py"),"phase2d_registry.py","exec"),reg)
    registry = SimpleNamespace(**reg)
    sc = pure(pin(src/"scaling_protocol.py"),["_canonical_json","canonical_sha256"],
              dict(np=np,json=json,sha256=sha256))
    spec_path = repo/"configs/phase3_tier3_webtris_spec.json"
    raw = spec_path.read_bytes()
    spec = load(raw)
    window = spec["eval_window"]
    start,stop = [datetime.fromisoformat(s.replace("Z","+00:00")) for s in window["utc_half_open_window"]]
    reg_path = repo/"configs/phase2d_exposure_registry.json"
    catalog = load(reg_path.read_bytes())
    require(digest(canon(catalog))==REG and digest(canon(spec))==SPEC==sc.canonical_sha256(spec),"canonical pins")
    require(spec["access"]=="sealed" and spec["protocol_id"]=="phase3_tier3_webtris_v1"
            and spec["panels"]==list(COUNTS) and spec["stage3b_primary_freeze_sha256"]==STAGE,"spec scope")
    def literal(text,key):
        decl = next(t for t in ast.parse(text).body if isinstance(t,ast.Assign) and
                    any(getattr(z,"id",None)==key for z in t.targets))
        return ast.literal_eval(decl.value)
    require(literal(code,"SPEC_SHA256")==SPEC and
            literal(pin(src/"phase2d_adapter.py"),"STAGE3B_FREEZE_SHA256")==STAGE and
            literal(pin(src/"phase2d_tier2_hydrology_spec.py"),"REGISTRY_SHA256")==REG,"code pins")
    ns = dict(np=np,datetime=datetime,timedelta=timedelta,UTC=timezone.utc,LONDON=ZoneInfo("Europe/London"),
              STEP=timedelta(minutes=15),START=start,STOP=stop,WINDOW=window,SPEC=spec,SPEC_SHA256=SPEC,
              re=re,isfinite=isfinite,registry=registry,REGISTRY_PATH=reg_path,REGISTRY_SHA256=REG,
              SPEC_PATH=spec_path,_read=lambda p:load(p.read_bytes()),sc=sc,STAGE3B_FREEZE_SHA256=STAGE,
              a=SimpleNamespace(THRESHOLDS=literal(pin(src/"phase2a.py"),"THRESHOLDS")),
              PANELS=tuple(COUNTS),D1=spec["decoders"][0],D3=spec["decoders"][1],D4=spec["decoders"][2])
    w = pure(code,["check_spec","load_registry_entry","_iso_utc","operational_blocks","_eval_calendar",
                  "london_to_utc","_interval","normalize_site","_decoder_paths","_overlap_audit","_local_ids"],ns)
    require(w.check_spec()==spec,"check_spec")
    entry = w.load_registry_entry(spec["registry_entry_id"])
    return spec,registry,catalog,entry,w,digest(raw)


def verify_packet(spec,w,packet):
    r = dict(packet["tier3a_freeze_receipt"])
    j = dict(packet["release_journal"])
    require(r.pop("freeze_receipt_sha256")==REC==digest(canon(r)),"receipt")
    require(j.pop("journal_sha256")==HEAD==digest(canon(j)),"journal")
    require(j["protocol_id"]==r["protocol_id"]==spec["protocol_id"] and r["spec_sha256"]==SPEC
            and r["freeze_manifest_sha256"]==MAN and r["forecasts_frozen"] is True
            and r["d4_epochs"]==spec["d4_training"]["epochs"]==80,"identity")
    event, = j["events"]
    require(event["event"]=="tier3a_freeze_committed" and event["freeze_receipt_sha256"]==REC and
            all(x["eval_authorized"] is False for x in (event,j,r)) and
            packet["tier3b_eval_raw_exists"] is False,"sealed state")
    require(packet["manifest_sha256_verified"] is True and packet["all_21_decoders_sha_verified"] is True,"flags")
    group = [r["decoder_sha256"],packet["decoder_verification"],r["dev_splits_sha256"],packet["panel_summary"]]
    require(all(set(x)==set(COUNTS) for x in group),"panel set")
    pins,dev = [],[]
    for p,n in COUNTS.items():
        files,marks,splits,s = [x[p] for x in group]
        expected = w._decoder_paths(p)
        require(files.keys()==marks.keys()==expected.keys(),"decoder families")
        for k,paths in expected.items():
            require(set(paths)==files[k].keys()==marks[k].keys() and
                    all(v is True for v in marks[k].values()),"decoder inventory")
            pins.extend(files[k].values())
        require(set(splits)=={"meta.npz","train.npz"},"DEV inventory")
        dev.extend(splits.values())
        require(s["n_sites"]==n and s["n_level1_predictions"]==36 and s["hazards_radius_unit"]=="km"
                and s["n_design_disks"]==s["n_eval_disks"]==(4 if n==728 else 6),"panel summary")
    require(len(pins)==21 and len(dev)==6 and len(set(dev+pins))==27 and
            all(re.fullmatch("[0-9a-f]{64}",h) for h in dev+pins),"artifact hash structure")
    audit = packet["overlap_audit"]
    require(audit["status"]=="passed" and audit["prior_exposure_through"]=="2024-03-24" and
            audit["overlap_count"]==0 and audit["shared_sites_with_l2"]==COUNTS,"reported overlap")
    return dict(spec=SPEC,receipt=REC,journal=HEAD,manifest_commitment=MAN,freeze_utc=event["committed_at"],
                decoder_commitments=len(pins),dev_commitments=len(dev),forecast_count_reported=108,
                reported_overlap=0,eval_authorized=False,raw_present_reported=False)


def probe(entry,reg,catalog,w,audit):
    class Boundary(dict):
        def __getitem__(self,k):
            require(k not in ("Total Volume","Avg Speed"),"pre-window payload lookup")
            return super().__getitem__(k)
        def get(self,k,default=None):
            require(k not in ("Total Volume","Avg Speed"),"pre-window payload get")
            return super().get(k,default)
    class Sink:
        def __init__(self):
            self.records = []
        def writerow(self,row):
            self.records.append(row)
    def stream():
        for k in range(8736):
            day,slot = divmod(k,96)
            date = (datetime(2024,4,1)+timedelta(days=day)).date()
            row = {"Site ID":"11","Report Date":str(date),"Time Interval":slot,
                   "Time Period Ending":f"{((slot+1)//4)%24:02d}:{(slot+1)%4*15:02d}:00",
                   "Total Volume":k,"Avg Speed":"marker"}
            yield Boundary(row) if k<4 else row
    sink,counts = Sink(),Counter()
    y = w.normalize_site(stream(),"11",counts,sink)
    require(np.array_equal(y,np.arange(4,8736)) and [r[5] for r in sink.records]==list(range(4,8736))
            and counts["discarded_pre_utc_bst_rows"]==counts["outside_utc_window"]==4,"wire filter")
    blocks = [s.stop-s.start for s in w.operational_blocks().values()]
    cal = w._eval_calendar().view("datetime64[ns]")
    require(blocks==[2880,2880,2972] and len(cal)==8732 and cal[0]==np.datetime64("2024-04-01T00:00")
            and cal[-1]==np.datetime64("2024-06-30T22:45") and (np.diff(cal)==np.timedelta64(15,"m")).all(),"calendar")
    request = dict(entry,purpose="strict_confirmation",station_ids=["webtris::11"],
                   overlap_audit_receipt=audit,overlap_audit_sha256=digest(canon(audit)),
                   min_ts="2024-04-01T00:00:00Z",max_ts="2024-06-30T22:45:00Z")
    def admit(req):
        return reg.authorize_phase2d_request(catalog,req,require_source_sha256=False,expected_registry_sha256=REG)
    require(admit(request)["entry_id"]==entry["entry_id"],"archive")
    for change in (dict(min_ts="2024-03-31T23:00:00Z"),dict(max_ts="2024-06-30T23:00:00Z")):
        try:
            admit(dict(request,**change))
        except ValueError as ex:
            require("window" in str(ex),"wrong registry rejection")
        else:
            raise ValueError("registry accepted illegal extent")
    for day,slot in (("2024-03-31",95),("2024-07-01",0),("2024-04-02",96)):
        try:
            w.normalize_site([{"Report Date":day,"Time Interval":slot,"Total Volume":1}],"11",Counter())
        except ValueError:
            continue
        raise ValueError("invalid interval accepted")
    for t in [datetime(2024,3,31,1,15),datetime(2024,10,27,1,15)]:
        try:
            w.london_to_utc(t)
        except ValueError:
            continue
        raise ValueError("DST gap or fold accepted")
    return dict(complete_wire=8736,dropped=4,retained=len(y),blocks=blocks,registry_archive=True,
                registry_wire=False,synthetic_in_window_speed_persisted=sink.records[0][4]=="marker",
                scheduled_union_cells=len(y)*6080)


def hashfile(path):
    h = sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(8<<20),b""):
            h.update(block)
    return h.hexdigest()


def external(release,dev,packet,w,entry):
    """Optional pre-access check. Hash named frozen files, never load model objects."""
    root = release/"tier3a_freeze"
    def mode(path,expected):
        require(not path.is_symlink() and stat.S_IMODE(path.stat().st_mode)==expected,str(path))
    for folder in (root,root/"decoders"):
        mode(folder,0o555)
    receipt = packet["tier3a_freeze_receipt"]
    for path,value in [(root/"tier3a_freeze_receipt.json",receipt),
                       (release/"release_journal.json",packet["release_journal"])]:
        mode(path,0o444)
        require(path.read_bytes()==canon(value),"external receipt or head changed")
    path = root/"tier3a_freeze_manifest.json"
    mode(path,0o444)
    raw = path.read_bytes()
    require(digest(raw)==MAN,"manifest bytes")
    f = load(raw)
    for k in ("protocol_id","spec_sha256","decoder_sha256","dev_splits_sha256","d4_epochs"):
        require(f[k]==receipt[k],"manifest links")
    require(f["registry_sha256"]==REG and f["stage3b_primary_freeze_sha256"]==STAGE and
            set(f["panels"])==set(COUNTS),"manifest bindings")
    require(w._overlap_audit(f["panels"],entry)==f["overlap_audit"]==packet["overlap_audit"],"registered overlap")
    for name,state in f["panels"].items():
        require(len(state["station_ids"])==COUNTS[name] and len(state["level1"]["predictions"])==36
                and state["arrays_sha256"]==receipt["decoder_sha256"][name]["D1_graph_reg_lmmse"][f"tier3a_{name}.npz"],
                "manifest panel")
        for which in ("design","evaluation"):
            disks = state["hazards"][which]
            require(len(disks)==packet["panel_summary"][name]["n_"+("eval" if which=="evaluation" else which)+"_disks"]
                    and all(t[1]==8 for t in disks),"8 km disks")
        for filename,h in receipt["dev_splits_sha256"][name].items():
            require(hashfile(dev/name/filename)==h,"DEV bytes")
        for family in receipt["decoder_sha256"][name].values():
            for filename,h in family.items():
                mode(root/filename,0o444)
                require(hashfile(root/filename)==h,"decoder bytes")
    return "manifest, initial head, receipt, 21 artifacts and 6 DEV inputs rehashed"

def p1_probes(repo):
    """Two synthetic regressions for the non-confirmatory paths. Only scratch inputs."""
    import csv
    import gzip
    from tempfile import TemporaryDirectory
    from scipy import sparse
    from scipy.linalg.lapack import dposv
    import scipy
    import warnings

    src = repo/"sensingcompress/v2"
    linear = pure(pin(src/"decoders.py"),["_complete"],dict(np=np,dposv=dposv))
    solver = pure(pin(src/"phase3_d4_scalable.py"),
                  ["_slices","_sparse_solve","_complete_tikhonov_fallback","_tikhonov"],
                  dict(np=np,sparse=sparse,linear=linear))._tikhonov
    out = {"numpy":np.__version__,"scipy":scipy.__version__}
    for edges in ([1e-10,1e-12,1.],[1.,1e-14,1.]):
        graph = sparse.diags([edges,edges],[-1,1],format="csr")
        lap = sparse.csgraph.laplacian(graph,normed=True)
        ys = []
        with warnings.catch_warnings(record=True) as notes:
            for later in (False,True):
                mask = np.array([[True,False],[True,later]])
                z = np.where(mask,np.ones((2,2)),0.)
                ys.append(solver(lap,.01,np.array([0,3]),z,mask,np.array([1,2]))[0])
        out[str(edges)] = dict(first_row=[v.tolist() for v in ys],
                               max_change=float(max(abs(ys[0]-ys[1]))),warnings=len(notes))
    reader = pure(pin(repo/"scripts/v2/materialize_phase3_robustness_windows.py"),
                  ["_webtris_raw"],dict(np=np,csv=csv,gzip=gzip))._webtris_raw
    with TemporaryDirectory() as folder:
        base = Path(folder)
        dates = [datetime(2000,1,1)+timedelta(minutes=15*i) for i in range(192)]
        stations = ["webtris::11","webtris::22"]
        path = base/"site_11_mock.csv"
        header = "Site ID,Report Date,Time Interval,Total Volume\n"
        path.write_text(header+"11,2000-01-01,96,8\n")
        y = reader(base,dates,stations)
        out["slot96_moved_to_next_day"] = bool(y[96,0]==8.)
        out["missing_second_report_accepted"] = bool(np.isnan(y[:,1]).all())
        path.write_text(header+"11,1999-12-31,4,1\n")
        out["wrong_window_all_missing_accepted"] = bool(np.isnan(reader(base,dates,stations)).all())
    return out

def portfolio(folder):
    def stats(obj):
        counts = Counter()
        def walk(x):
            if isinstance(x,dict):
                if "sha_ok" in x:
                    require(x["sha_ok"] is True,"failed flag")
                    counts["reported_sha_ok"]+=1
                for v in x.values():
                    walk(v)
            elif isinstance(x,list):
                for v in x:
                    walk(v)
            elif type(x) in (int,float):
                require(isfinite(x),"nonfinite field")
                counts["finite_numbers"]+=1
        walk(obj)
        return dict(counts)
    data = [load(pin(folder/("phase3_"+name+".json"))) for name in
            ["pems_l2_mechanistic_compact","q5_portfolio_compact","d4_portfolio_compact","robustness_18cell_compact"]]
    m,q,d,a = data
    p = m["data"]
    require(p["alters_frozen_stage3b_5l2_score"] is False and p["historical_5l2_freeze_sha256"]==STAGE
            and len({(x["rotation"],x["placement"]) for x in p["canonical_curves"]})==15,"PeMS")
    prior = load(pin(folder/"l2_5primary_stage1_stage2_compact_summary.json"))
    prior.update(load(pin(folder/"l2_retro_epa_stage1_stage2_compact_summary.json")))
    require(len(prior)==6 and all(y["n_canonical_curves"]==15 for y in prior.values()),"extractions")
    rewire = p["matched_rewiring"]
    require(rewire["n_seeds"]==25 and rewire["empirical_p_value"]==1/26,"reported rank")
    out = dict(scan=dict(zip(("PeMS","Q5","decoder","temporal"),map(stats,data))),
               pems=dict(n=p["n_supported"],d_eff=p["d_eff"],retention=rewire["physical_only_retention"],
                         null_mean=rewire["rewired_1layer_mean"],rank_reported=rewire["empirical_p_value"]))
    win = q["portfolio"]["win_matrices"]
    require(len(set(q["portfolio"]["panels"]))==28 and set(q["status"]["receipts"])==set(q["portfolio"]["panels"]),"Q5")
    out["Q5"] = {}
    for metric,table in win.items():
        records = {}
        for regime,mat in table.items():
            for name,others in mat.items():
                for ref,t in others.items():
                    rev = mat[ref][name]
                    require(t["wins"]==rev["losses"] and t["ties"]==rev["ties"] and
                            t["wins"]+t["ties"]+t["losses"]==t["n_panels"],"win identity")
            pp,rob = "P2_phys","P4_020"
            records[regime] = {"P2_over_MI":mat[pp]["MI"]["wins"],"P4_over_P2":mat[rob][pp]["wins"]}
            if regime in ("leverage_10","leverage_20","block_eval_worst"):
                for f in ("mean","median"):
                    key = f+"_relative_delta"
                    points = {k:(table["normal"][k][pp][key],v[pp][key]) for k,v in mat.items()
                              if k!=pp and v[pp]["n_relative"]==28 and table["normal"][k][pp]["n_relative"]==28}
                    points[pp] = (0.,0.)
                    require(len(points)==10,"balanced frontier")
                    def beats(a,b):
                        return a!=b and a[0]<=b[0] and a[1]<=b[1]
                    front = [k for k,v in points.items() if not any(beats(z,v) for z in points.values())]
                    records[regime][f] = dict(front=sorted(front),P4=points[rob],P5=points["P5_block_a_opt"])
        out["Q5"][metric] = records
    rotations = d["rotations"]
    require(len(rotations)==54 and len({v["panel"] for v in rotations.values()})==22,"decoder coverage")
    nonlinear = [v for v in rotations.values() if v["summary"]]
    require(all(len(v["summary"])==21 and all(x["n_seeds"]==3 for x in v["summary"]) for v in nonlinear),"nonlinear coverage")
    out["C"] = dict(rotations=len(rotations),nonlinear_rotations=len(nonlinear),
                    nonlinear_panels=len({v["panel"] for v in nonlinear}),
                    pending=sorted(set(q["portfolio"]["panels"])-set(d["panels"])),examples={})
    gross = []
    for name,v in rotations.items():
        vals = {}
        for row in v["baselines"]+v["summary"]:
            x = row.get("rmse",row.get("mean_rmse"))
            vals.setdefault(row["model"],{})[row["b"]] = x
        def series(k):
            return [vals[k][b] for b in v["budgets"]]
        if any(x>1e4 for x in series("D2")):
            gross.append(name)
        if name in ("eea_europe_L2__r2","simbench_L0__r0","simbench_L0__r1","tamu_load_N1125__r0",
                    "webtris_major_motorways_L1__r0","webtris_all_active_L2__r0","webtris_m25_L0__r0",
                    "pems_04050607_mainline_L2__r0"):
            rec = {k:series(k) for k in ("D1","D2","D3_graph","D4_signed_readout","D4_temporal_only")}
            for k in ("D1","D3_graph"):
                rec["signed_gain_pct_vs_"+k] = [100*(1-x/y) for x,y in zip(rec["D4_signed_readout"],rec[k])]
            out["C"]["examples"][name] = rec
    out["C"]["D2_physical_over_1e4"] = gross
    out["D2_temporal"] = {}
    for panel,v in a["results"].items():
        require(v["strict_confirmation_eligible"] is False and
                v["evidence_tier"]=="robustness_only_legacy_v1_overlap","classification")
        s = v["q3_summary"]
        t = s["policies"]["option_b_regime_envelope"]
        ff = t["false_feasible"]/t["declarations"] if t["declarations"] else None
        passed = ff<=.05 if ff is not None and s["scored_rotation_blocks"]==s["scheduled_rotation_blocks"] else None
        require(ff==t["ff_rate_given_declared"] and passed is s["option_b_passed"],"temporal decision")
        out["D2_temporal"][panel] = dict(passed=passed,ff=ff,false_feasible=t["false_feasible"],
            declarations=t["declarations"],false_abstain=t["false_abstain"],achievable=t["achievable"])
    out["temporal_decisions"] = dict(Counter(str(r["passed"]) for r in out["D2_temporal"].values()))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo",type=Path)
    ap.add_argument("--packet",type=Path)
    ap.add_argument("--p1-probes",action="store_true")
    ap.add_argument("--portfolio",action="store_true")
    ap.add_argument("--freeze-root",type=Path)
    ap.add_argument("--dev-root",type=Path)
    args = ap.parse_args()
    require(bool(args.freeze_root)==bool(args.dev_root),"supply both external roots or neither")
    repo = args.repo
    folder = repo/BATCH/"results"
    require(digest((repo/BATCH/"02c_codex_tier3a_freeze_audit.md").read_bytes())==TIERL,
            "use the original LF bytes of the Tier-L audit")
    f = folder/"phase3_tier3a_webtris_freeze_receipts.json"
    git = pin(f)
    packet = load(git)
    if args.packet:
        require(args.packet.read_bytes().replace(b"\r\n",b"\n")==git,"packet differs beyond line endings")
    spec,registry,catalog,entry,w,raw = bindings(repo)
    report = dict(review_pin=PIN,raw_spec_sha256=raw,receipt_chain=verify_packet(spec,w,packet),
                  synthetic=probe(entry,registry,catalog,w,packet["overlap_audit"]),
                  external="HPC bytes not checked in this invocation")
    if args.p1_probes:
        report["synthetic_P1_findings"] = p1_probes(repo)
    if args.portfolio:
        report["portfolio"] = portfolio(folder)
    if args.freeze_root:
        report["external"] = external(args.freeze_root,args.dev_root,packet,w,entry)
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()

