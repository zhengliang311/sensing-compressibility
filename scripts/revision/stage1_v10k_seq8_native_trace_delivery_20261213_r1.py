"""Bounded trace-only software probe. No operators, solves or default PETSc counters."""
import json
import math
import os
import re
import socket
import subprocess
from threading import Timer

NAME = "stage1_v10k_seq8_native_trace_delivery_20261213_r1"
NODE = "node003"
WORK = "/home/zhengliang01/scheduleurm_work"
PYTHON = WORK + "/conda_envs/scomp-py310/bin/python"
PACKAGES = WORK + "/python_pkgs/slepc314-current"
PETSC = "/cm/shared/apps/petsc-3.14.0"
SLEPC = WORK + "/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1/src"
RUNTIME = dict(python=PYTHON+"3.10", version="3.10.14", numpy="2.1.3", petsc=[3,14,0],
               binding=PACKAGES+"/petsc4py/lib/test/PETSc.cpython-310-x86_64-linux-gnu.so",
               mapped=[PETSC+"/test/lib/libpetsc.so.3.14.0"])
OUTER, INNER = "S255_Delivery_Outer", "S255_Delivery_Inner"
ORDER = [("begin",OUTER), ("begin",INNER), ("end",INNER), ("end",OUTER)]
READY, DONE = "S255:WAITING", "S255:ACKNOWLEDGED"
ACK = b"both-begins-received\n"

# No filename: stdout delivery is tested, not presumed. Any other destination fails.
CHILD = r'''
import json, pathlib, re, resource, sys
soft, hard = resource.getrlimit(resource.RLIMIT_AS)
limit = 4*1024**3
resource.setrlimit(resource.RLIMIT_AS, (limit if soft < 0 else min(soft, limit), hard))
import numpy
import petsc4py
petsc4py.init([sys.argv[0], "-log_trace"])
from petsc4py import PETSc
with open("/proc/self/maps", "rb") as stream:
    data = stream.read(262145)
if len(data)>262144:
    raise RuntimeError("library map exceeds original bound")
paths = {line.split(None,5)[5] for line in data.decode().splitlines() if len(line.split(None,5))==6}
runtime = dict(python=str(pathlib.Path(sys.executable).resolve()), version=sys.version.split()[0],
               numpy=numpy.__version__, petsc=list(PETSc.Sys.getVersion()),
               binding=str(pathlib.Path(PETSc.__file__).resolve()),
               mapped=sorted(str(pathlib.Path(p).resolve()) for p in paths if re.search(r"/libpetsc[^/ ]*\.so",p)))
print("S255:RUNTIME "+json.dumps(runtime),flush=True)
if runtime != json.loads(sys.argv[1]):
    raise RuntimeError("different original runtime")
outer,inner = PETSc.Log.Event(sys.argv[2]), PETSc.Log.Event(sys.argv[3])
outer.begin()
inner.begin()
print("S255:WAITING",flush=True)
if sys.stdin.buffer.readline(64) != b"both-begins-received\n":
    raise RuntimeError("both native begins were not acknowledged")
inner.end()
outer.end()
print("S255:ACKNOWLEDGED",flush=True)
'''


def environment():
    env = dict(os.environ, PETSC_DIR=PETSC, PETSC_ARCH="test", SLEPC_DIR=SLEPC, PYTHONPATH=PACKAGES,
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               CUDA_VISIBLE_DEVICES="-1", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PETSC_OPTIONS", None)
    env["PATH"] = PETSC+"/test/bin:"+env.get("PATH","")
    env["LD_LIBRARY_PATH"] = SLEPC+"/test/lib:"+PETSC+"/test/lib:"+env.get("LD_LIBRARY_PATH","")
    return env


def observe(child):
    """The child cannot end either selected event until the parent sees both starts."""
    received = []
    runtime = problem = None
    live = done = False
    total = 0
    limit = Timer(90, child.kill)
    limit.start()
    try:
        for raw in iter(lambda: child.stdout.readline(4097), b""):
            total += len(raw)
            if len(raw)>4096 or total>32768 or not raw.endswith(b"\n"):
                raise ValueError("incomplete or oversized native output")
            text = raw.decode().strip()
            if text.startswith("S255:RUNTIME "):
                if runtime is not None or received:
                    raise ValueError("misplaced runtime")
                runtime = json.loads(text.split(" ",1)[1])
                if runtime != RUNTIME:
                    raise ValueError("runtime mismatch")
            elif text == READY:
                if live or len(received)!=2 or child.poll() is not None:
                    raise ValueError("two native begins not visible before wait")
                child.stdin.write(ACK)
                child.stdin.flush()
                live = True
            elif text == DONE:
                if done or not live or len(received)!=4:
                    raise ValueError("missing native returns after acknowledgement")
                done = True
            elif OUTER in text or INNER in text:
                m = re.fullmatch(r"\[0\]\s+(\S+)\s+Event (begin|end):\s+(\S+)", text)
                i = len(received)
                if (not m or runtime is None or i>=4 or live!=(i>=2)
                        or (m[2],m[3])!=ORDER[i]):
                    raise ValueError("unexpected selected trace line or order")
                seconds = float(m[1])
                if not math.isfinite(seconds) or seconds < (received[-1]["seconds"] if i else 0):
                    raise ValueError("invalid relative time")
                received.append(dict(line=text, seconds=seconds))
        if not done:
            raise ValueError("trace handshake incomplete")
    except (ValueError,OSError) as exc:
        problem = str(exc)[:256]
    finally:
        child.stdin.close()
        if problem and child.poll() is None:
            child.kill()
        rc = child.wait()
        limit.cancel()
    err = child.stderr.read(4097)
    ok = not problem and rc==0 and not err
    return dict(state="NATIVE_TRACE_DELIVERED_SOFTWARE_ONLY" if ok else "TRACE_UNCONFIRMED",
                child_exit=rc, stderr=err[:4096].decode(errors="replace"), stderr_truncated=len(err)>4096,
                problem=problem, observed_runtime=runtime, selected=received, stdout_bytes_read=total,
                both_begins_received_live=live, child_acknowledged=done, default_counts_requested=False,
                matrix_constructed=False, solver_executed=False, independent_inertia_verified=False,
                interrupted_delivery_verified=False, scientific_acceptance=False)


def main():
    if (socket.gethostname().split(".",1)[0], os.getuid(), os.getgid())!=(NODE,1004,1008):
        raise RuntimeError("original node/account required")
    argv = [PYTHON, "-B", "-c", CHILD, json.dumps(RUNTIME), OUTER, INNER]
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=environment()) as child:
        result = observe(child)
    result.update(schema=NAME, node=NODE, uid=1004, gid=1008)
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    return 0 if result["state"]=="NATIVE_TRACE_DELIVERED_SOFTWARE_ONLY" else 2


if __name__=="__main__":
    raise SystemExit(main())
