"""Run the numerically unchanged midpoint worker using normal scheduler CPU budgeting."""
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
SNAPSHOT = "code_snapshots/stage1_seq17_half1_midpoint_compare_capacity_20261016_r3"
WORKER = "code_snapshots/stage1_seq17_midpoint_scheduler_pool_20261016_r2/scripts/revision/stage1_seq17_half1_midpoint_compare_pool_20261016.py"
BINDING = SNAPSHOT + "/configs/compare.json"
OUTPUT = ROOT + "/logs/stage1_seq17_half1_midpoint_compare_capacity_20261016_r3"
MEMBERS = [(WORKER, 15392), (BINDING, 4872)]
RESOURCE_SOURCE = "import fcntl,json,os,pathlib,socket,sys,time\nCANDIDATES=('node001', 'node002', 'node003', 'node004', 'node005', 'node006')\nEXPECTED_RUNTIME={'python_executable': '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python', 'python_version': '3.10.14', 'numpy_version': '2.1.3'}\ndef choose_core(pairs, occupied, busy, lock_available, frozen_pair=None):\n    \"\"\"Select an actual idle, disjoint, unlocked SMT pair, never another pair post-install.\"\"\"\n    candidates = [frozen_pair] if frozen_pair is not None else sorted(pairs, key=min)\n    for pair in candidates:\n        if (pair not in pairs or len(pair) != 2 or set(pair) & occupied\n                or busy[tuple(pair)] > .05):\n            continue\n        if lock_available(pair):\n            return pair\n    return None\ndef wait_for_visibility(observe, now, sleep):\n    \"\"\"Bounded metadata visibility wait, not a reconnect or scientific retry.\"\"\"\n    deadline = now() + 15\n    while True:\n        records = observe()\n        if any(item[\"exists\"] and not item[\"matches\"] for item in records):\n            raise RuntimeError(\"installed member metadata differs: \" + json.dumps(records))\n        if records and all(item[\"exists\"] for item in records):\n            return records\n        if now() >= deadline:\n            raise RuntimeError(\"installed members not visible within15s: \" + json.dumps(records))\n        sleep(.5)\n\nroot=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];output=pathlib.Path(sys.argv[3])\nnode=sys.argv[4];is_installed=sys.argv[5]=='installed';frozen=json.loads(sys.argv[6]);members=json.loads(sys.argv[7])\nif node not in CANDIDATES or (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):\n    raise RuntimeError('capacity target node/account differs')\nif output.exists():raise RuntimeError('new capacity comparison output occupied')\nvisible=[];wait_seconds=0\nif is_installed:\n    def observe():\n        rows=[]\n        for relative,size in members:\n            path=root/relative\n            try:\n                attrs=path.stat()\n                rows.append(dict(relative=relative,exists=True,size=attrs.st_size,inode=attrs.st_ino,\n                    matches=path.is_file() and attrs.st_size==size))\n            except FileNotFoundError:rows.append(dict(relative=relative,exists=False,matches=False))\n        return rows\n    start=time.monotonic();visible=wait_for_visibility(observe,time.monotonic,time.sleep);wait_seconds=time.monotonic()-start\nelif snapshot.exists():raise RuntimeError('new capacity comparison snapshot occupied')\nimport numpy\nruntime=dict(python_executable=sys.executable,python_version=sys.version.split()[0],numpy_version=numpy.__version__)\nif runtime!=EXPECTED_RUNTIME:raise RuntimeError('previously observed direct runtime differs')\nfor relative in ('figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices/all4_w10_0950_0975.npz',\n                 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/all4_w10_09500000_09562500_recert_r2.npz'):\n    if not 0<(root/relative).stat().st_size<=262144:raise RuntimeError('required small scalar input unavailable')\nmemory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))\nload=os.getloadavg()[0];allowed=set(os.sched_getaffinity(0));groups={}\nfor cpu in sorted(allowed):\n    directory=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'\n    key=tuple(int((directory/name).read_text()) for name in ('physical_package_id','core_id'))\n    groups.setdefault(key,[]).append(cpu)\npairs=[]\nfor pair in groups.values():\n    if len(pair)!=2:continue\n    for cpu in pair:\n        siblings=set()\n        for term in pathlib.Path('/sys/devices/system/cpu', 'cpu'+str(cpu),'topology/thread_siblings_list').read_text().strip().split(','):\n            ends=[int(value) for value in term.split('-')];siblings.update(range(ends[0],ends[-1]+1))\n        if siblings!=set(pair):raise RuntimeError('observed physical-core topology inconsistent')\n    pairs.append(pair)\nignored={os.getpid()};parent=os.getppid()\nwhile parent>1:\n    ignored.add(parent)\n    parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])\noccupied=set();competing=[];unbound_threads=0;pinned_threads=0\nfor directory in pathlib.Path('/proc').iterdir():\n    if not directory.name.isdigit() or int(directory.name) in ignored:continue\n    try:\n        if directory.stat().st_uid!=1004:continue\n        stat=(directory/'stat').read_text();fields=stat.rsplit(')',1)[1].split()\n        if fields[0]=='Z':continue\n        comm=stat.split('(',1)[1].rsplit(')',1)[0].lower()\n        seconds=(int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK')\n        if comm.startswith(('python','julia','rscript','java','matlab')) or (seconds>10 and comm not in {'sshd','bash','sh','sleep','tmux'}):\n            for thread in (directory/'task').iterdir():\n                mask=set(os.sched_getaffinity(int(thread.name)))\n                if allowed.issubset(mask):unbound_threads+=1\n                else:occupied.update(mask);pinned_threads+=1\n            competing.append(int(directory.name))\n    except (FileNotFoundError,ProcessLookupError):\n        if directory.exists():raise RuntimeError('own compute thread-affinity observation incomplete')\ndef ticks():\n    return {int(line.split()[0][3:]):list(map(int,line.split()[1:9])) for line in pathlib.Path('/proc/stat').read_text().splitlines()\n        if line.startswith('cpu') and line[3:4].isdigit()}\nfirst=ticks();time.sleep(.2);last=ticks();busy={}\nfor pair in pairs:\n    total=used=0\n    for cpu in pair:\n        delta=[b-a for a,b in zip(first[cpu],last[cpu])];subtotal=sum(delta)\n        if subtotal<=0:raise RuntimeError('physical-core kernel interval incomplete')\n        total+=subtotal;used+=subtotal-delta[3]-delta[4]\n    busy[tuple(pair)]=used/total\ndef lock_available(pair):\n    path=root/'.direct_locks/resources'/(node+'.cpu'+str(min(pair)).zfill(3)+'.lock')\n    with path.open('ab',buffering=0) as lock:\n        try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)\n        except BlockingIOError:return False\n    return True\nselected=choose_core(pairs,occupied,busy,lock_available,frozen) if memory>=2097152 else None\nblockers=[]\nif memory<2097152:blockers.append('MemAvailable_below_2GiB')\nelif selected is None:blockers.append('no_idle_disjoint_unlocked_frozen_core' if frozen is not None else 'no_idle_disjoint_unlocked_core')\nreport=dict(state='CAPACITY_RESOURCE_OBSERVATION_COMPLETE',node=node,uid=1004,gid=1008,observed_at_epoch=time.time(),\n    eligible=selected is not None,blockers=blockers,logical_cpus=selected,physical_cores=1,memory_mib=1024,minimum_available_mib=2048,\n    mem_available_kib=memory,load1m=load,load_is_independent_veto=False,full_affinity_is_not_reservation=True,available_logical_cpu_count=len(allowed),\n    complete_physical_core_count=len(pairs),own_compute_pids=competing,unbound_thread_count=unbound_threads,explicit_pinned_thread_count=pinned_threads,\n    explicit_pinned_occupied_logical_cpu_count=len(occupied&allowed),occupied_eligible_logical_cpu_count=len(occupied&allowed),\n    selected_core_busy_fraction=busy[tuple(selected)] if selected is not None else None,runtime=runtime,\n    installed_members=visible,visibility_wait_seconds=wait_seconds,scientific_scalar_contents_read=False)\nprint(json.dumps(report,sort_keys=True))\n"

def main():
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7))
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or not re.fullmatch(r"t\d+", task) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")):
        raise RuntimeError("actual Scheduleurm CPU task required")
    result = subprocess.run([sys.executable, "-c", RESOURCE_SOURCE, ROOT, SNAPSHOT,
        OUTPUT, node, "installed", "null", json.dumps(MEMBERS)], capture_output=True,
        text=True, timeout=60)
    if len(result.stdout.encode()) > 65536 or len(result.stderr.encode()) > 65536:
        raise RuntimeError("resource observation exceeds small-log limit")
    print(json.dumps(dict(phase="allocation_local_fresh_core_observation",
        returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)), flush=True)
    if result.returncode or result.stderr:
        raise RuntimeError("allocation-local resources incomplete; no science")
    observed = json.loads(result.stdout)
    if (observed.get("state") != "CAPACITY_RESOURCE_OBSERVATION_COMPLETE"
            or observed.get("node") != node or observed.get("eligible") is not True):
        raise RuntimeError("no currently eligible disjoint core; no science")
    body = (Path(ROOT) / BINDING).read_bytes()
    if not 0 < len(body) <= 65536:
        raise RuntimeError("original small binding required")
    binding = json.loads(body)
    binding.update(node=node, logical_cpus=observed["logical_cpus"])
    spec = importlib.util.spec_from_file_location("installed_midpoint_science", Path(ROOT) / WORKER)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    # Only execution placement changes; original t0264 provenance and all
    # scientific input/interval/comparison fields remain in the original binding.
    print(json.dumps(worker.run(binding, task), sort_keys=True, allow_nan=False))

if __name__ == "__main__":
    main()
