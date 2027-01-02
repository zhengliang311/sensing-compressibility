#!/usr/bin/env python3
"""Offline Round 18 amendment and preflight checker. Python 3.10+, NumPy and Europe/London.
Run --help for options. The optional P1 tests need pandas 2+ and SciPy.
Only the frozen copy, DEV bytes and specified documents are read on the host.
Never makes a request, launches a task, creates an authorization or reads outcomes.
A zero exit indicates successful reproduction, not an automatic grant or portfolio pass.
The P1-02 counterexample is deliberately reported in the optional diagnostic output.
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

PIN = "2488d782ba51a87688de410568592d7155efa5b7"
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
    "phase3_tier3_webtris_custody.py": "9211170c87421953925c35d45a8d6f47da9753d76d0ad02e1655d2b549cf125c",
    "scaling_protocol.py": "746be4ffce1296f5e26469dfb143c80b2e3944d6c92bbfefbb2d4bfca52081eb",
    "acquire_stage3a_webtris_dev.py": "2270665cab0482100db328a9f103159ec14e79e0a5cec256d0e1e2992a1fea50",
    "materialize_stage3a_hpc.py": "8fabc17f05cb428c85d88ecea3ffa3e55c20773c970cd4d79bb49fc0c5dc8376",
    "phase3_tier3a_webtris_freeze_receipts.json": "77d5141da0eee2e70de856df961e8b2804decc0c855f74b2ea4754e74d464b94",
    "decoders.py": "a20000039e16bbcc03233929bb43ab88878692f3c71833c5adc4a2cf831c061e",
    "phase3_d4_scalable.py": "b4e7f5159a3cb5b74eb05078a5087aeb7861e89d10ea997ff0f7a5f4a4061582",
    "materialize_phase3_robustness_windows.py": "c4e4068b2ed6b950c1e964d2826d2c449b8811a4416a44943aeab214864f037c"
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
    ns = dict(DEV_FILES=("meta.npz","train.npz"),np=np,datetime=datetime,timedelta=timedelta,UTC=timezone.utc,LONDON=ZoneInfo("Europe/London"),
              STEP=timedelta(minutes=15),START=start,STOP=stop,WINDOW=window,SPEC=spec,SPEC_SHA256=SPEC,
              re=re,isfinite=isfinite,registry=registry,REGISTRY_PATH=reg_path,REGISTRY_SHA256=REG,
              SPEC_PATH=spec_path,_read=lambda p:load(p.read_bytes()),sc=sc,STAGE3B_FREEZE_SHA256=STAGE,
              a=SimpleNamespace(THRESHOLDS=literal(pin(src/"phase2a.py"),"THRESHOLDS")),
              PANELS=tuple(COUNTS),D1=spec["decoders"][0],D3=spec["decoders"][1],D4=spec["decoders"][2])
    w = pure(code,["check_spec","load_registry_entry","_iso_utc","operational_blocks","_eval_calendar",
                  "_check_authorization","london_to_utc","_interval","normalize_site","_decoder_paths","_overlap_audit","_local_ids"],ns)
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
            end = 900*slot + (0, 780, 840, 899, 900)[k%5]
            row = {"Site ID":"11","Report Date":str(date),"Time Interval":slot,
                   "Time Period Ending":clock(end),
                   "Total Volume":k,"Avg Speed":"marker"}
            yield Boundary(row) if k<4 else row
    mismatch={"Site ID":"22","site_id":"11","Report Date":"2024-04-01","Time Interval":4,"Total Volume":17}
    require("site mismatch" in rejected(lambda:w.normalize_site([mismatch],"11",Counter())),
            "strict identity guard")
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
    return dict(conflicting_provider_id_rejected=True,complete_wire=8736,dropped=4,retained=len(y),blocks=blocks,registry_archive=True,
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
    require(release.is_dir() and not release.is_symlink(), "separate clean root required")
    require({p.name for p in release.iterdir()}=={"tier3a_freeze","release_journal.json"},
            "fresh root must contain only the freeze and initial journal")
    root = release/"tier3a_freeze"
    def mode(path,expected):
        require(not path.is_symlink() and stat.S_IMODE(path.stat().st_mode)==expected,str(path))
        if expected==0o444:
            require(path.is_file() and path.stat().st_nlink==1,"expected separate copy")
        else:
            require(path.is_dir(),"expected directory")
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
    union=w._local_ids(f["panels"]["webtris_all_active_L2"]["station_ids"])
    require(union[0]=="7183","reported first site disagrees with frozen union order")
    for name,state in f["panels"].items():
        require(len(state["station_ids"])==COUNTS[name] and len(state["level1"]["predictions"])==36
                and state["arrays_sha256"]==receipt["decoder_sha256"][name]["D1_graph_reg_lmmse"][f"tier3a_{name}.npz"],
                "manifest panel")
        require(state["hazards"]["radius_unit"]=="km","wrong radius unit")
        covered = set()
        for which in ("design","evaluation"):
            disks = state["hazards"][which]
            require(len(disks)==packet["panel_summary"][name]["n_"+("eval" if which=="evaluation" else which)+"_disks"]
                    and all(t[1]==8 for t in disks),"8 km disks")
            for center,_,sites in disks:
                require(center in sites and covered.isdisjoint(sites) and len(sites)==len(set(sites))
                        and all(0<=v<COUNTS[name] for v in sites),"disk membership or intersection")
                covered.update(sites)
        for filename,h in receipt["dev_splits_sha256"][name].items():
            require(hashfile(dev/name/filename)==h,"DEV bytes")
        for family in receipt["decoder_sha256"][name].values():
            for filename,h in family.items():
                mode(root/filename,0o444)
                require(hashfile(root/filename)==h,"decoder bytes")
    return "manifest, initial head, receipt, 21 artifacts and 6 DEV inputs rehashed"

AUDIT = "8f26c9de0f22ccbdd7d0ea9184f003f3f9a6f61901977050fe105037b8c0885a"
OLD_REVIEW = "b742e4ca933b75fd5b8c38f8e9842fd75abb609ff3b2fcf038703316090e58d4"
SPENT = "9107f164b07f8df9e5ee56690cbc26b16b39957a3f1f5c3cbbf3b5a71b775b6b"
ABORT = "2309408c1a3c5c0f298f22ceaa64f50df7e14ad57c3c532e13b49587b3d18f88"


def clock(n):
    return f"{n//3600:02d}:{n//60%60:02d}:{n%60:02d}"


def rejected(call, error=ValueError):
    try:
        call()
    except error as exc:
        return str(exc)
    raise ValueError("Expected rejection")


def intervals(w):
    def slot(i,t):
        return w._interval({"Time Interval":i,"Time Period Ending":t})
    checked = adjacent = accepted = 0
    for i in range(96):
        for d in range(901):
            require(slot(i,clock(i*900+d)) == i,"offset containment")
            checked += 1
        for delta in (-1,901):
            ts = i*900+delta
            if 0 <= ts <= 86400:
                rejected(lambda:slot(i,clock(ts)))
                adjacent += 1
    for ts in range(86401):
        if ts%900==0:
            expected = (ts//900-1)%96
        elif ts%900 in (840,899):
            expected = ts//900
        else:
            rejected(lambda:slot(None,clock(ts)))
            continue
        require(slot(None,clock(ts))==expected,"ending only")
        accepted += 1
    require((checked,adjacent,accepted)==(86496,190,289),"counts")
    require(slot(95,"00:00")==95 and slot(0,"00:00")==0 and slot(None,"00:00")==95,"midnight")
    for i,t in [(-1,None),(96,None),(None,""),(95,"24:00:01"),(0,"00:60"),(0,"00:00:60")]:
        rejected(lambda:slot(i,t))
    return dict(slot_ending_accepted=checked,adjacent_rejected=adjacent,ending_only_total=86401,
                ending_only_accepted=accepted,ending_only_rejected=86401-accepted)


def offline_http(repo,spec):
    """Fake transport only. Pinned function imports resolve exclusively to local fixtures."""
    import csv, gzip, io, builtins, time
    from itertools import count
    from inspect import signature
    from urllib.parse import parse_qs,urlsplit
    source = pin(repo/"scripts/v2/acquire_stage3a_webtris_dev.py")
    constants = {n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(source).body
                 if isinstance(n,ast.Assign) and getattr(n.targets[0],"id",None) in {"COLUMNS","TRANSIENT"}}
    dev = pure(source,["_next_page"],dict(parse_qs=parse_qs,urlsplit=urlsplit))
    dev.COLUMNS,dev.TRANSIENT,dev.REPORT=constants["COLUMNS"],constants["TRANSIENT"],"offline"
    def response(status,body=b"json",page=1,nextpage=False,rows=None):
        links = [{"rel":"NextPage","href":"?page=2"}] if nextpage else []
        return SimpleNamespace(status_code=status,content=body,is_redirect=False,
            json=lambda:{"Header":{"page":page,"totalPages":2 if nextpage else page,"links":links},
                         "Rows":[] if rows is None else rows})
    events = iter([ConnectionError(),TimeoutError(),response(503),response(200,nextpage=True,rows=[1]),
                   response(200,page=2,rows=[2]),response(204),response(200,b" "),response(200)])
    requests_seen = []
    def get(url,params,timeout,allow_redirects):
        require(url=="offline" and not allow_redirects and timeout==120 and
                (params["start_date"],params["end_date"],params["page_size"])==("01042024","30062024",10000),
                "request shape")
        requests_seen.append((params["sites"],params["page"]))
        result = next(events)
        if isinstance(result,Exception):
            raise result
        return result
    fake = SimpleNamespace(get=get,ConnectionError=ConnectionError,Timeout=TimeoutError)
    imports = {"time":time,"requests":fake,"scripts.v2.acquire_stage3a_webtris_dev":dev}
    ns = dict(__builtins__=dict(vars(builtins),__import__=lambda name,*a:imports[name]),
              datetime=datetime,WINDOW=spec["eval_window"],count=count,time=SimpleNamespace(sleep=lambda _:None),
              signature=signature,gzip=gzip,csv=csv)
    functions = pure(pin(repo/"sensingcompress/v2/phase3_tier3_webtris_custody.py"),
                     ["_reports","_http_telemetry","_fetch_site"],ns)
    counters=functions._http_telemetry()
    require([list(functions._reports(str(i),counters)) for i in range(4)]==[[1,2],[],[],[]],"pages")
    require(requests_seen==[("0",1)]*4+[("0",2),("1",1),("2",1),("3",1)],"retry sequence")
    require(counters==dict(http_requests_total=8,http_retries_total=3,pages_fetched_total=3,
              empty_204_sites=3,http_status_counts={"503":1,"200":4,"204":1,"connection_or_timeout_error":2}),
            "telemetry")
    # Simulate the header and exception in memory. No interrupted file is read or written.
    buf=io.BytesIO()
    def header_only(path,mode,encoding,newline):
        require(mode=="xt","no overwrite")
        raw=gzip.GzipFile(filename=path,fileobj=buf,mode="wb",compresslevel=9,mtime=0)
        return io.TextIOWrapper(raw,encoding=encoding,newline=newline)
    def fail(*args):
        raise ValueError("synthetic abort")
    ns.update(gzip=SimpleNamespace(open=header_only),normalize_site=fail)
    require(rejected(lambda:functions._fetch_site("7183","site_7183.csv.gz",Counter(),counters))
            =="synthetic abort","header probe")
    return dict(telemetry=counters,synthetic_header_gzip_bytes=len(buf.getvalue()),
                gzip_runtime=gzip.zlib.ZLIB_RUNTIME_VERSION if hasattr(gzip,"zlib") else "unspecified")


def grant_links(spec,packet,w,grant,tier_l,review):
    receipt=dict(packet["tier3a_freeze_receipt"])
    freeze_id=receipt.pop("freeze_receipt_sha256")
    require(set(grant)==set(spec["release"]["required_fields"]) and
            grant["tier1_codex_audit_sha256"]==tier_l and grant["tier2_web_review_sha256"]==review,
            "grant schema or review pins")
    w._check_authorization(grant,receipt,freeze_id)
    return w._iso_utc(grant["authorization_issued_at_utc"])


def history(repo,packet,spec,w,aborted):
    batch=repo/BATCH
    old=(batch/"attachments/tier3a_web/Round18_TierW_Ruling.md").read_bytes()
    require(digest(old)==OLD_REVIEW,"previous review bytes")
    require(digest((batch/"02c_codex_tier3a_freeze_audit.md").read_bytes())==TIERL,"prior audit")
    grant=load((batch/"results/tier3b_release_authorization.json").read_bytes())
    require(digest(canon(grant))==SPENT,"spent grant")
    issued=grant_links(spec,packet,w,grant,TIERL,OLD_REVIEW)
    initial=packet["release_journal"]["events"][0]
    require(w._iso_utc(initial["committed_at"])<w._iso_utc("2027-01-02T11:32:54Z")<issued,
            "original chronology")
    result=dict(original_review=OLD_REVIEW,spent_grant=SPENT,grant_utc=issued.isoformat(),
                aborted_head_reported=ABORT,aborted_journal_checked=False)
    if aborted:
        journal=load(aborted.read_bytes())
        require(journal.pop("journal_sha256")==ABORT==digest(canon(journal)), "interrupted head")
        first,last=journal["events"]
        require(first==initial and journal["protocol_id"]==spec["protocol_id"] and
                journal["eval_authorized"] is True and last["event"]=="custodian_acquire_started"
                and last["release_authorization_sha256"]==SPENT and last["spec_sha256"]==SPEC
                and last["freeze_receipt_sha256"]==REC,"interrupted journal lineage")
        stamp=w._iso_utc(last["committed_at"])
        require(issued<stamp and stamp.replace(microsecond=0)==w._iso_utc("2027-01-02T11:45:12Z"),"abort time")
        result.update(aborted_journal_checked=True,started_utc=stamp.isoformat())
    return result


def check_new_grant(args,packet,spec,w):
    review=args.review.read_bytes()
    expected=args.review_sha256
    require(digest(review)==expected and expected!=OLD_REVIEW,"new ruling bytes")
    issued_review=re.search(rb"^Issued UTC[ ]+`([^`]+)`",review,re.M)
    require(issued_review and b"TIER3B_CLEAN_RESTART_AUTHORIZATION: AUTHORIZED" in review,"decision text")
    when=w._iso_utc(issued_review.group(1).decode())
    require(args.grant.suffix==".json" and not args.grant.is_symlink() and
            stat.S_IMODE(args.grant.stat().st_mode)==0o444,"external read-only JSON required")
    grant=load(args.grant.read_bytes())
    issued=grant_links(spec,packet,w,grant,AUDIT,expected)
    require(w._iso_utc("2027-01-02T11:45:13Z")<when<issued<=datetime.now(timezone.utc),"fresh UTC time")
    require(digest(canon(grant))!=SPENT,"spent grant")
    return dict(grant_sha256=digest(canon(grant)),issued_utc=issued.isoformat(),review_sha256=expected)

def p1_probes(repo):
    import csv, gzip, io, scipy, warnings, zipfile
    import pandas as pd
    from scipy import sparse
    from scipy.linalg import cho_factor, cho_solve
    from scipy.linalg.lapack import dposv
    from tempfile import TemporaryDirectory
    src=repo/"sensingcompress/v2"
    solver=pure(pin(src/"phase3_d4_scalable.py"),
        ["_slices","_tikhonov_components","_mask_groups","_prune_tikhonov","_tikhonov_gain",
         "_bounded_tikhonov","_tikhonov_per_mask_direct","_tikhonov_schur","_tikhonov"],
         dict(np=np,sparse=sparse))._tikhonov
    out=dict(numpy=np.__version__,scipy=scipy.__version__,pandas=pd.__version__,chains=[])
    for edges in ([1e-10,1e-12,1.],[1.,1e-14,1.]):
        graph=sparse.diags([edges,edges],[-1,1],format="csr")
        lap=sparse.csgraph.laplacian(graph,normed=True)
        ys=[]
        with warnings.catch_warnings(record=True) as notes:
            warnings.simplefilter("always")
            for later in (False,True):
                mask=np.array([[True,False],[True,later]])
                z=np.where(mask,np.ones((2,2)),0.)
                ys.append(solver(lap,.01,np.array([0,3]),z,mask,np.array([1,2]))[0])
        change=float(max(abs(ys[0]-ys[1])))
        require(change==0 and not notes and np.isfinite(ys).all() and np.max(np.abs(ys))<2,"D2 prefix")
        out["chains"].append(dict(edges=edges,first_row=ys[0].tolist(),max_change=change,warnings=len(notes)))
    # Compare the two-row P2 example to the actual frozen method on its connected component.
    tree=ast.parse(pin(src/"decoders.py"))
    cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=="Decoder")
    method=next(x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=="_tikhonov")
    complete=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="_complete")
    env=dict(np=np,dposv=dposv,cho_solve=cho_solve,cho_factor=cho_factor)
    exec(compile(ast.Module(body=[complete,method],type_ignores=[]),"<frozen>","exec"),env)
    e=np.linspace(.5,1.,11)
    lap=sparse.csgraph.laplacian(sparse.diags([e,e],[-1,1]),normed=True)
    sites=np.array([8,0,4,11,2])
    mask=np.array([[0,1,0,0,0],[1,1,1,1,1]],bool)
    z=np.array([[0.,1.2,0.,0.,0.],[1.,1.,1.,1.,1.]])
    frozen=SimpleNamespace(L=lap.toarray(),labels=np.zeros(12,int),components=[np.arange(12)],param=.01)
    ref=env["_tikhonov"](frozen,sites,z,mask)
    full=solver(lap,.01,sites,z,mask,np.arange(12))
    prefix=solver(lap,.01,sites,z[:1],mask[:1],np.arange(12))
    out["P2"]=dict(frozen=float(ref[0,10]),updated=float(full[0,10]),
                   absolute_difference=float(abs(full[0,10]-ref[0,10])),
                   max_prefix_change=float(np.max(abs(full[:1]-prefix))))
    ns=dict(np=np,pd=pd,csv=csv,gzip=gzip,io=io,zipfile=zipfile,re=re)
    pure(pin(repo/"scripts/v2/materialize_stage3a_hpc.py"),
         ["_add_hourly","_norm_col","_epa_plain_rows","_epa_chunks"],ns)
    reader=pure(pin(repo/"scripts/v2/materialize_phase3_robustness_windows.py"),
         ["_webtris_raw","_webtris_report","_record_sources","_epa_keys","_epa_rows","_epa","_require_sites"],ns)
    with TemporaryDirectory() as folder:
        base=Path(folder)
        dates=[datetime(2000,1,1)+timedelta(minutes=15*i) for i in range(192)]
        stations=["webtris::11","webtris::22"]
        path=base/"site_11_mock.csv"
        header="Site ID,Report Date,Time Interval,Total Volume\n"
        tests={}
        for name,row,msg,ids in [
                ("slot96","11,2000-01-01,96,8","Invalid WebTRIS interval",stations[:1]),
                ("negative_slot","11,2000-01-01,-1,8","Invalid WebTRIS interval",stations[:1]),
                ("wrong_window","11,1999-12-31,4,1","Missing in-window",stations[:1]),
                ("missing_site","11,2000-01-01,4,1","webtris::22",stations),
                ("wrong_id","22,2000-01-01,4,1","site mismatch",stations[:1])]:
            path.write_text(header+row+"\n")
            error=rejected(lambda:reader._webtris_raw(base,dates,ids))
            require(msg in error,"wrong rejection")
            tests[name]=error
        path.write_text(header+"11,2000-01-01,4,\n")
        prov={}
        y=reader._webtris_raw(base,dates,stations[:1],provenance=prov)
        rec=prov["per_site"][stations[0]]
        require(np.isnan(y).all() and rec["in_window_rows"]==1 and rec["valid_observations"]==0,"blank")
        (base/"site_11_other.csv").write_text(header+"11,2000-01-01,4,9\n")
        tests["ambiguous"]=rejected(lambda:reader._webtris_raw(base,dates,stations[:1]))
        require("Ambiguous" in tests["ambiguous"],"ambiguous files")
        path.write_text(header+"11,1999-12-31,4,7\n")
        require(reader._webtris_raw(base,dates,stations[:1])[4,0]==9,"wrong file selected")
        out["webtris"]=dict(rejections=tests,blank_observations=rec["valid_observations"],
                            matched_rows_of_192=rec["in_window_rows"],target_selected=True)
        # Independent, non-confirmatory check for conflicting requested and provider IDs.
        path.write_text("Site ID,Report Date,Time Interval,Total Volume,site_id\n22,2000-01-01,4,17,11\n")
        other=base/"site_11_other.csv"
        other.write_text(header+"11,1999-12-31,4,7\n")
        (base/"site_22_target.csv").write_text("Site ID,Report Date,Time Interval,Total Volume,site_id\n22,2000-01-01,4,17,22\n")
        info={}
        conflict=reader._webtris_raw(base,dates,stations,provenance=info)
        require(info["matched_sites"]==stations and not info["absent_sites"] and
                np.array_equal(conflict[4],[17.,17.]),"legacy identity exception changed")
        out["webtris"]["dual_id_counterexample"]=dict(provider_site_ids=[22,22],local_site_ids=[11,22],
                 matched=info["matched_sites"],absent=info["absent_sites"],slot4=conflict[4].tolist(),
                 incorrectly_accepted_both=bool(conflict[4,0]==17. and conflict[4,1]==17.))
        cal=pd.DatetimeIndex(["2000-01-01 00:00","2001-01-01 00:00"])
        ids=["epa::06-001-0011","epa::06-001-0022","epa::06-001-0033"]
        csvhead="State Code,County Code,Site Num,Date GMT,Time GMT,Parameter Code,Sample Measurement\n"
        (base/"hourly_88101_2000.csv").write_text(csvhead+"06,001,0011,2000-01-01,00:00,88101,2\n")
        rejected(lambda:reader._epa(base,cal,ids,require_complete_roster=False),FileNotFoundError)
        (base/"hourly_88101_2001.csv").write_text(csvhead+"06,001,0033,2001-01-01,00:00,88101,\n")
        require(ids[1] in rejected(lambda:reader._epa(base,cal,ids)),"EPA missing ID")
        prov={}
        y=reader._epa(base,cal,ids,require_complete_roster=False,provenance=prov)
        require(prov["absent_sites"]==[ids[1]] and ids[2] in prov["matched_sites"] and
                y[0,0]==2 and np.isnan(y[:,1:]).all(),"EPA provenance")
        out["epa"]=dict(missing_archive_rejected=True,strict_roster_rejected=True,
                        opt_in_absent=prov["absent_sites"],opt_in_matched=prov["matched_sites"])
    return out


def custody_delta(old_file,repo):
    old=old_file.read_bytes().replace(b"\r\n",b"\n")
    require(digest(old)=="77eb6499b8f7de81396e19e11b2daa48a91395f4a5bf2f217cbd67316dbe0bc3","old pin")
    new=pin(repo/"sensingcompress/v2/phase3_tier3_webtris_custody.py")
    def funcs(raw):
        lines=raw.splitlines(keepends=True)
        return {n.name:b"".join(lines[n.lineno-1:n.end_lineno]) for n in ast.parse(raw).body
                if isinstance(n,ast.FunctionDef)}
    a,b=funcs(old),funcs(new)
    changed=sorted(k for k in a if a[k]!=b[k])
    added=sorted(b.keys()-a.keys())
    require(len(a)==47 and changed==["_fetch_site","_interval","_reports","acquire"]
            and added==["_http_telemetry"], "custody source delta")
    parse=pure(old,["_interval"],dict(re=re))._interval
    prior_message=rejected(lambda:parse({"Time Interval":0,"Time Period Ending":"00:14:00"}))
    require(prior_message=="Off-grid Time Period Ending","original exception")
    return dict(changed=changed,added=added,unchanged=len(a)-len(changed),old_synthetic_error=prior_message)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("repo",type=Path)
    ap.add_argument("--prior-custody",type=Path,help="Optional exact 0b7b380e custody source for the diff")
    ap.add_argument("--audit",type=Path,help="Exact 02d audit from 4085edf2, required separately at 2488d782")
    ap.add_argument("--p1-probes",action="store_true",help="Optional synthetic solver and reader tests")
    ap.add_argument("--freeze-root",type=Path,help="Clean new release directory containing tier3a_freeze")
    ap.add_argument("--dev-root",type=Path,help="Parent of the three DEV split directories")
    ap.add_argument("--aborted-journal",type=Path,help="Read-only copy of the two-event journal, never the gzip")
    ap.add_argument("--grant",type=Path,help="Optional eventual fresh grant outside the release root")
    ap.add_argument("--review",type=Path,help="Exact new ruling Markdown")
    ap.add_argument("--review-sha256",help="Expected new ruling digest from the Tier-W decision")
    args=ap.parse_args()
    require(bool(args.freeze_root)==bool(args.dev_root),"specify both external roots or neither")
    require(not args.freeze_root or args.aborted_journal,"host mode needs the interrupted journal snapshot")
    if any([args.grant,args.review,args.review_sha256]):
        require(all([args.freeze_root,args.grant,args.review,args.review_sha256]),"incomplete host grant check")
    repo=args.repo
    folder=repo/BATCH
    audit=args.audit or folder/"02d_codex_v1_1_and_p1_closure_audit.md"
    require(digest(audit.read_bytes())==AUDIT,"amendment audit bytes")
    for f in ("sensingcompress/v2/phase3_d4_scalable.py","scripts/v2/materialize_phase3_robustness_windows.py"):
        pin(repo/f)
    packet=load(pin(folder/"results/phase3_tier3a_webtris_freeze_receipts.json"))
    spec,reg,catalog,entry,w,raw=bindings(repo)
    require(raw=="6d759dc8673383e4015a1adef835def1e447fdfeeb09c46eb0bb7be9903399b8","spec raw bytes")
    report=dict(execution_pin=PIN,amendment_audit=AUDIT,raw_spec_sha256=raw,
                custody_lf=PINS["phase3_tier3_webtris_custody.py"],
                original_freeze=verify_packet(spec,w,packet),
                history=history(repo,packet,spec,w,args.aborted_journal),
                interval_synthetic=intervals(w),bst_synthetic=probe(entry,reg,catalog,w,packet["overlap_audit"]),
                offline_http=offline_http(repo,spec),external="Host files not checked",
                new_grant="No grant checked or issued")
    if args.prior_custody:
        report["custody_diff"]=custody_delta(args.prior_custody,repo)
    if args.p1_probes:
        report["p1_synthetic"]=p1_probes(repo)
    if args.freeze_root:
        require(args.freeze_root.name=="phase3_tier3_webtris_release_v1_1","expected new release root")
        report["external"]=external(args.freeze_root,args.dev_root,packet,w,entry)
    if args.grant:
        require(not args.grant.resolve().is_relative_to(args.freeze_root.resolve()),"keep grant outside root")
        report["new_grant"]=check_new_grant(args,packet,spec,w)
    report["checked_at_utc"]=datetime.now(timezone.utc).isoformat()
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
