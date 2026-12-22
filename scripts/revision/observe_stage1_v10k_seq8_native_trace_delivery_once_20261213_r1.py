"""One no-matrix observation of PETSc trace delivery in the original build."""
import argparse
import json
import os
from pathlib import Path

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as route
import stage1_v10k_seq8_native_trace_delivery_20261213_r1 as probe

STEM = "logs/" + probe.NAME
WORKER = "scripts/revision/" + probe.NAME + ".py"
SCRIPT = "scripts/revision/" + Path(__file__).name
TRACE = "logs/stage1_v10k_seq8_native_trace_sites_20261213_r1."
SOURCE = r'''
import json,os,pathlib,resource,socket,subprocess,sys,tempfile
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node003",1004,1008):
 raise RuntimeError("wrong original node or identity")
free=next(int(s.split()[1]) for s in pathlib.Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
if free<4194304 or not os.sched_getaffinity(0):
 raise RuntimeError("insufficient memory or processor for observation")
resource.setrlimit(resource.RLIMIT_AS,(4294967296,4294967296))
where=tempfile.mkdtemp(prefix="s255_native_trace_",dir="/tmp")
child=subprocess.run(["/usr/bin/timeout","--kill-after=5s","110s",
 "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python","-B","-c",sys.argv[1]],
 cwd=where,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
print(json.dumps(dict(directory=where,mem_available_kib=free,exit=child.returncode,
 stdout=child.stdout[:32768].decode(errors="replace"),stderr=child.stderr[:4096].decode(errors="replace"),
 truncated=len(child.stdout)>32768 or len(child.stderr)>4096)),flush=True)
raise SystemExit(0 if not child.returncode and not child.stderr else 2)
'''


def save(stage, data):
    with (route.LOCAL/(STEM+"."+stage+".json")).open("x",encoding="utf-8") as stream:
        json.dump(data,stream,sort_keys=True,allow_nan=False)
        stream.write("\n")


def ready():
    def read(path):
        return json.loads((route.LOCAL/path).read_text(encoding="utf-8"))
    if Path.cwd().resolve()!=route.LOCAL.resolve():
        raise ValueError("canonical repository required")
    if (read(TRACE+"main.json")["main"]!="PASS_STATIC_ONLY"
            or read(TRACE+"independent.json")["independent"]!="PASS_STATIC_ONLY"):
        raise ValueError("actual static sites required")
    for suffix,field,path in (("","worker",WORKER),("_controller","controller",SCRIPT)):
        opinion=read(STEM+suffix+"_independent_review.json")
        tests=read(STEM+suffix+"_tests.json")
        if (opinion["independent"],tests["main"],tests["python_exit"],opinion[field],tests[field])!=(
                "PASS","PASS",0,path,path):
            raise ValueError("distinct tests and review required for "+path)
    return (route.LOCAL/WORKER).read_text(encoding="utf-8")


def qualify(wrapper):
    if (wrapper["exit"] or wrapper["truncated"] or wrapper["stderr"]
            or not wrapper["directory"].startswith("/tmp/s255_native_trace_")
            or wrapper["mem_available_kib"]<4194304):
        raise ValueError("incomplete software observation")
    item=json.loads(wrapper["stdout"])
    fixed=dict(schema=probe.NAME,node=probe.NODE,uid=1004,gid=1008,child_exit=0,stderr="",
               state="NATIVE_TRACE_DELIVERED_SOFTWARE_ONLY",problem=None,stderr_truncated=False,
               observed_runtime=probe.RUNTIME,both_begins_received_live=True,child_acknowledged=True,
               default_counts_requested=False,matrix_constructed=False,solver_executed=False,
               independent_inertia_verified=False,interrupted_delivery_verified=False,scientific_acceptance=False)
    if (any(item[k]!=v for k,v in fixed.items()) or len(item["selected"])!=4
            or not 0<item["stdout_bytes_read"]<=32768):
        raise ValueError("unconfirmed marker delivery")
    return item


def main():
    try:
        parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
        parser.add_argument("--observe",required=True,action="store_true")
        parser.parse_args()
        command=route.access.transport.python_command(SOURCE,ready())
        save("intent",dict(node=probe.NODE,state="CONSUMED_BEFORE_SINGLE_OBSERVATION",
                           worker=WORKER,solver=False,build=False,default_logging=False))
        with route.access.KeyObservationSession(route.keys()) as session:
            reply=session.node(probe.NODE,command,timeout=150)
            save("result",dict(gateway=session.selected_gateway,returncode=reply.returncode,
                               stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
            raise RuntimeError("retain original result; no replay")
        record=qualify(json.loads(reply.stdout))
        save("observed",record)
        print(json.dumps(record,allow_nan=False))
        return 0
    finally:
        for key in route.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)


if __name__=="__main__":
    raise SystemExit(main())
