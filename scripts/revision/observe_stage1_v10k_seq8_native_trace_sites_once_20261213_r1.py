"""Locate native PETSc trace callbacks and their write/flush sites once, without loading PETSc."""
import argparse
import json
import os
from pathlib import Path

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as route


NAME = "stage1_v10k_seq8_native_trace_sites_20261213_r1"
SCRIPT = "scripts/revision/" + Path(__file__).name
ROOT = "/cm/shared/apps/petsc-3.14.0/src/sys/logging"
BUILD = "stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1"
NODE = "node003"
# Candidates, not assertions of availability in this build. Neither the previously
# queried petsclog.h nor any solver, matrix or numerical result is in scope.
TARGETS = ("plog.c", "utils/eventlog.c", "utils/logtrace.c")
SOURCE = r'''
import json,os,pathlib,re,socket
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node003",1004,1008):
 raise RuntimeError("wrong node or identity")
root=pathlib.Path(%r)
decl=re.compile(r'^\s*(?:\w+\s+)*PetscErrorCode\s+(\w+)\s*\(')
tracer=re.compile(r'\b(?:PetscLog(?:TraceBegin|Set|EventBeginTrace|EventEndTrace)|PetscLogTrace\w*|PetscLogPLB|PetscLogPLE)\b')
write=re.compile(r'\b(?:PetscTime\w*|PetscFPrintf|PetscPrintf|PetscFFlush|fflush|fprintf|fputs|fwrite|write|PetscLogEvent\w+)\s*\(')
result={}
for name in %r:
 p=root/name
 if not p.is_file():
  result[name]=dict(state="not_present")
  continue
 with p.open("rb") as stream:raw=stream.read(262145)
 if len(raw)>262144:
  result[name]=dict(state="over_bound")
  continue
 hits=[]; owner=None; count=0
 for number,line in enumerate(raw.decode("utf-8").splitlines(),1):
  s=line.strip()
  if not s or s.startswith(("//","/*","*","#")):continue
  if line.startswith("}"):owner=None
  d=decl.match(line)
  if d:owner=d.group(1)
  m=tracer.search(s)
  if not m and owner and tracer.fullmatch(owner):m=write.search(s)
  if not m:continue
  count+=1
  if len(hits)<36:
   start=max(m.start()-28,0)
   hits.append([number,owner,s[start:start+144]])
 result[name]=dict(state="observed",matched=count,rows=hits)
text=json.dumps(dict(state="STATIC_TRACE_LOCATIONS_ONLY",node="node003",uid=1004,gid=1008,
 root=str(root),items=result),sort_keys=True,separators=(",",":"))
if len(text.encode())>32768:raise RuntimeError("metadata exceeds bound")
print(text,flush=True)
''' % (ROOT,TARGETS)


def qualify(report):
    items=report["items"]
    if ((report["state"],report["node"],report["uid"],report["gid"],report["root"]) !=
            ("STATIC_TRACE_LOCATIONS_ONLY",NODE,1004,1008,ROOT) or set(items)!=set(TARGETS)):
        raise ValueError("trace location scope mismatch")
    incomplete=[]
    for name,item in items.items():
        if item["state"] in ("not_present","over_bound"):
            incomplete.append(name)
            continue
        if (item["state"]!="observed" or len(item["rows"])!=min(36,item["matched"])):
            raise ValueError("incomplete trace metadata")
        prev=0
        for n,owner,line in item["rows"]:
            if n<=prev or not 0<len(line)<=144:
                raise ValueError("wrong hit order or length")
            prev=n
        if item["matched"]>36:
            incomplete.append(name)
    return dict(report,missing_or_truncated=incomplete,
                fields=["line","nearest_declaration","excerpt"],runtime_verified=False,
                trace_delivery_verified=False,backend=None,solver_executed=False)


def save(suffix,data):
    with (route.LOCAL/"logs"/(NAME+"."+suffix+".json")).open("x",encoding="utf-8") as out:
        json.dump(data,out,sort_keys=True,allow_nan=False)
        out.write("\n")


def main():
    try:
        args=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
        args.add_argument("--observe",required=True,action="store_true")
        args.parse_args()
        if Path.cwd().resolve()!=route.LOCAL.resolve():
            raise RuntimeError("canonical repository required")
        def read(rel):
            return json.loads((route.LOCAL/rel).read_text(encoding="utf-8"))
        review=read("logs/"+NAME+"_independent_review.json")
        tests=read("logs/"+NAME+"_tests.json")
        if ((review["independent"],review["reviewed_script"],tests["main"],tests["python_exit"],tests["script"])
                !=("PASS",SCRIPT,"PASS",0,SCRIPT)):
            raise RuntimeError("distinct review and synthetic evidence required")
        if (read("configs/"+BUILD+".json")["PETSC_DIR"]+"/src/sys/logging"!=ROOT
                or read("logs/"+BUILD+"_software_acceptance.json")["task_id"]!="t30952"
                or read("logs/"+BUILD+"_software_independent_acceptance.json")["independent"]!="PASS"):
            raise RuntimeError("wrong installed PETSc source")
        command=route.access.transport.python_command(SOURCE)
        save("intent",dict(node=NODE,state="CONSUMED_BEFORE_SINGLE_REQUEST",root=ROOT,targets=TARGETS))
        with route.access.KeyObservationSession(route.keys()) as session:
            reply=session.node(NODE,command,timeout=45)
            save("result",dict(gateway=session.selected_gateway,returncode=reply.returncode,
                               stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:
            raise RuntimeError("incomplete; no further request or replay")
        report=qualify(json.loads(reply.stdout))
        save("observed",report)
        print(json.dumps(report,sort_keys=True))
        return 0
    finally:
        for name in route.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)


if __name__=="__main__":
    raise SystemExit(main())
