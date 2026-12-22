"""One fixed initial runtime observation of the sole new sibling18 task."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_t13492_seq18_initial_observation_20261020_r6"
RECEIPT = LOCAL / "logs/stage1_v10k_seq18_scheduleurm_20261020_r6.dispatch.receipt.json"
TASK, NODE = "t13492", "node004"
RUN = "seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z"
PREFIX, INTERVAL = "all4_w10_09625000_09750000_recert_r2", [.9625, .975]
SIGNATURE = "sensing-compressibility/v10k-seq18-sibling-20261020-r6"
EXIT = "/tmp/scheduleurm_exit_t13492_c7b22911afc5bd4cd0ddf6c2.status"
TOKEN = "1792508366307878200:1644:24892"
LOG = "/tmp/sched_t13492.log"
GROUP = 640673

SOURCE = r'''
import json,math,os,pathlib,socket,sys,time
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
task,node,run_id='t13492','node004','seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z'
prefix='all4_w10_09625000_09750000_recert_r2'
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=dict(scheduler_task_id=task,run_id=run_id,node=node,sequence=18,child_index=2,
 prefix=prefix,interval=[.9625,.975],parent_prefix='all4_w10_0950_0975',
 execution_protocol='scheduleurm_fixed_sibling18_20261020_r5',
 preceding_comparison_task='t13261',dependency_role='accepted_seq17_replacement_tree_and_real_boundary',
 manifest='code_snapshots/stage1_v10k_seq18_scheduleurm_20261020_r5/configs/seq18.json',
 heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
 virtual_address_limit_bytes=68719476736,resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1')

def bounded(path,ceiling):
    with path.open('rb') as stream:body=stream.read(ceiling+1)
    if not 0<len(body)<=ceiling:raise RuntimeError('initial metadata absent/oversized: '+path.name)
    return body

def metadata(name,required=False):
    try:body=bounded(run/name,65536)
    except FileNotFoundError:
        if required:raise RuntimeError('initial worker metadata not present: '+name)
        return None
    value=json.loads(body)
    if not isinstance(value,dict) or any(value.get(k)!=v for k,v in expected.items()):
        raise RuntimeError('initial worker metadata identity differs: '+name)
    return value

def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(present=False,bytes=None,tail='')
    return dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))

def original_exit():
    path=pathlib.Path('/tmp/scheduleurm_exit_t13492_c7b22911afc5bd4cd0ddf6c2.status')
    try:body=bounded(path,4096)
    except FileNotFoundError:return None
    text=body.decode();fields=text.strip().split('\t')
    if len(fields)!=3 or fields[2]!='1792508366307878200:1644:24892' or not math.isfinite(float(fields[1])):
        raise RuntimeError('initial original Scheduleurm exit/token differs')
    return dict(original_exit=text,exit_code=int(fields[0]),finished_at_epoch=float(fields[1]),token_matches=True)

def process(pid):
    directory=pathlib.Path('/proc')/str(pid)
    if directory.stat().st_uid!=1004:raise RuntimeError('initial live process account differs')
    fields=bounded(directory/'stat',8192).decode().rsplit(')',1)[1].split()
    if len(fields)<20:raise RuntimeError('initial live process stat incomplete')
    limits=bounded(directory/'limits',32768).decode().splitlines()
    address=next(line.split()[3:5] for line in limits if line.startswith('Max address space'))
    if address!=['68719476736','68719476736']:raise RuntimeError('initial live64GiB AS differs')
    return dict(pid=pid,ppid=int(fields[1]),pgid=int(fields[2]),sid=int(fields[3]),start_ticks=int(fields[19]),
        affinity=sorted(os.sched_getaffinity(pid)),
        argv=[part.decode() for part in bounded(directory/'cmdline',32768).split(b'\0') if part],
        cpu_seconds=(int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK'),
        address_space_soft_bytes=int(address[0]),address_space_hard_bytes=int(address[1]))

def cpu_advance(solver):
    time.sleep(2)
    advanced=process(solver['pid'])
    if any(advanced[key]!=solver[key] for key in ('pid','ppid','pgid','sid','start_ticks','argv','affinity')):
        raise RuntimeError('initial solver identity changed during CPU advance sample')
    delta=advanced['cpu_seconds']-solver['cpu_seconds']
    if delta<=0:raise RuntimeError('initial solver CPU-time advance not observed')
    return advanced['cpu_seconds'],delta

def live_chain(first,solver_record):
    logical,selected=first['allocated_logical_cpus'],first['scientific_physical_cpus']
    if len(logical)!=24 or len(set(logical))!=24 or len(selected)!=12 or len(set(selected))!=12:
        raise RuntimeError('initial24logical/12physical lists differ')
    topology={};groups={}
    for cpu in logical:
        directory=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
        key=tuple(int((directory/name).read_text()) for name in ('physical_package_id','core_id'))
        topology[cpu]=key;groups.setdefault(key,[]).append(cpu)
    if (len(groups)!=12 or any(len(group)!=2 for group in groups.values()) or not set(selected).issubset(logical)
            or len({topology[cpu] for cpu in selected})!=12):
        raise RuntimeError('initial24logical do not map to12 complete distinct physical cores')
    recorded=first['compute_chain']
    wrapper=process(recorded['time_wrapper']['pid']);solver=process(recorded['python_solver']['pid'])
    supervisor=process(wrapper['ppid'])
    staged=run/'staging'/prefix
    python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
    snapshot=root/'code_snapshots/stage1_v10k_seq18_scheduleurm_20261020_r5'
    solver_path=root/'code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py'
    solver_argv=[python,'-u',str(solver_path),'--registry','configs/fullscale_systems_registry.csv',
        '--scale-id','tamu_voltage_N10000','--subset','L1+L2+L3+L4','--omega','10',
        '--lower=0.96250000000000002','--upper=0.97499999999999998','--tol','1e-9',
        '--max-relative-residual','1e-7','--out-prefix',str(staged.relative_to(root))]
    wrapper_argv=['/usr/bin/time','-v','-o',str(staged)+'.time.txt']+solver_argv
    supervisor_argv=[python,'-B',str(snapshot/'stage1_v10k_seq18_scheduleurm_20261020_r5.py'),
        '--manifest',str(snapshot/'configs/seq18.json'),'--run-id',run_id,'--scheduler-task-id',task]
    if (wrapper['pid']!=first['pid'] or wrapper['pid']!=solver_record['pid'] or solver['ppid']!=wrapper['pid']
            or supervisor['argv']!=supervisor_argv or wrapper['argv']!=wrapper_argv or solver['argv']!=solver_argv
            or solver_record['command']!=['taskset','-c',','.join(map(str,selected))]+wrapper_argv
            or supervisor['pgid']!=640673 or supervisor['affinity']!=logical):
        raise RuntimeError('initial exact supervisor/time/solver argv, group or affinity differs')
    for current,label in ((wrapper,'time_wrapper'),(solver,'python_solver')):
        if (any(current[key]!=recorded[label][key] for key in ('pid','ppid','pgid','sid','start_ticks','argv','affinity'))
                or current['affinity']!=selected or current['pgid']!=supervisor['pgid'] or current['sid']!=supervisor['sid']):
            raise RuntimeError('initial recorded/live process chain differs: '+label)
    if {item['pid'] for item in recorded['group_members']}!={wrapper['pid'],solver['pid']}:
        raise RuntimeError('initial recorded scientific subtree differs')
    paths={str(root/'.direct_locks/resources'/(node+'.v10k.lock'))}
    paths.update(str(root/'.direct_locks/resources'/(node+'.cpu'+format(cpu,'03d')+'.lock')) for cpu in selected)
    counts={}
    for current,label in ((wrapper,'time_wrapper'),(solver,'python_solver')):
        locks=recorded[label+'_lock_fds']
        if len(locks)!=13 or {item['path'] for item in locks}!=paths:
            raise RuntimeError('initial inherited13 resource lock paths differ')
        for item in locks:
            descriptor=os.stat('/proc/'+str(current['pid'])+'/fd/'+str(item['fd']));path=pathlib.Path(item['path']).stat()
            if ((descriptor.st_dev,descriptor.st_ino)!=(item['device'],item['inode'])
                    or (path.st_dev,path.st_ino)!=(item['path_device'],item['path_inode'])
                    or (descriptor.st_dev,descriptor.st_ino)!=(path.st_dev,path.st_ino)):
                raise RuntimeError('initial inherited resource descriptor/path identity differs')
        counts[label]=len(locks)
    second_cpu,delta=cpu_advance(solver)
    return dict(supervisor=supervisor,time_wrapper=wrapper,python_solver=solver,
        solver_second_cpu_seconds=second_cpu,solver_cpu_seconds_advance=delta,cpu_sample_seconds=2,
        allocated_logical_cpu_count=24,selected_distinct_physical_core_count=12,
        logical_topology={str(cpu):list(key) for cpu,key in topology.items()},matched_inherited_resource_lock_counts=counts)

report=dict(state='NEW_SEQ18_INITIAL_CAPTURE_INCOMPLETE',capture_complete=False,task_id=task,run_id=run_id,
 node=node,uid=os.getuid(),gid=os.getgid(),sequence=18,prefix=prefix,interval=[.9625,.975],phase='initial',
 source_audit=False,arrays_read=False,new_hashes=False,scientific_execution=False,scientific_acceptance=False,
 initial_chain_settled=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
        raise RuntimeError('fixed seq18 initial node/account differs')
    terminal=original_exit()
    report['original_scheduler_exit']=terminal
    report['receipt']=metadata('receipt.json');report['worker_exit']=metadata('exit.json')
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path('/tmp/sched_t13492.log')))}
    if terminal is not None or report['worker_exit'] is not None:
        report.update(state='NEW_SEQ18_TERMINAL_TRANSITION_ONLY_NOT_SCIENTIFIC_ACCEPTANCE',capture_complete=True)
    else:
        if report['receipt'] is None:raise RuntimeError('new seq18 worker receipt not present')
        report['solver_record']=metadata('solver.json',True)
        first=metadata('heartbeat_000000.json',True);report['first_heartbeat']=first
        heartbeats=sorted(run.glob('heartbeat_*.json'))
        latest=first if heartbeats[-1].name=='heartbeat_000000.json' else metadata(heartbeats[-1].name,True)
        report.update(heartbeat_count=len(heartbeats),latest_heartbeat_name=heartbeats[-1].name,
            latest_heartbeat_metadata={key:value for key,value in latest.items() if key!='compute_chain'})
        if any(report['receipt'][key]!=first[key] for key in ('allocated_logical_cpus','scientific_physical_cpus')):
            raise RuntimeError('initial receipt/heartbeat CPU binding differs')
        report['live_runtime_chain']=live_chain(first,report['solver_record'])
        report.update(state='PASS_NEW_SEQ18_INITIAL_RUNTIME_CHAIN_ONLY',capture_complete=True,initial_chain_settled=True)
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    encoded=json.dumps(dict(state='NEW_SEQ18_INITIAL_OVERSIZED_HOLD',capture_complete=False,task_id=task,node=node,
        run_id=run_id,initial_chain_settled=False,scientific_acceptance=False))
    report['capture_complete']=False
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def fixed_running_task(receipt, queue):
    expected = dict(state="SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=TASK, run_id=RUN,
        prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE, allowed_nodes=["node004", "node005", "node006"],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False)
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise RuntimeError("sole new seq18 local receipt differs")
    matches = [item for item in queue if item.get("id") == TASK]
    if len(matches) != 1 or any(matches[0].get(key) != value for key, value in {
            "signature": SIGNATURE, "cmd": receipt["command"], "cpu_cores": 12, "ram_mb": 65536}.items()):
        raise RuntimeError("sole seq18 native queue identity/resources differ")
    task = matches[0]
    if task.get("status") != "running":
        return None
    if any(task.get(key) != value for key, value in dict(node=NODE, process_group=GROUP,
            exit_status_path=EXIT, exit_status_token=TOKEN, log_path=LOG).items()):
        raise RuntimeError("sole seq18 current node/group/exit/log identity differs")
    return task


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError("canonical project cwd required")
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    task = fixed_running_task(receipt, records.queue_tasks())
    if task is None:
        return dict(state="LOCAL_SEQ18_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION", task_id=TASK, scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_FIXED_INITIAL_REQUEST", task_id=TASK, node=NODE, run_id=RUN,
        initial_chain_settled=False, source_audit=False, arrays_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(NODE, access.transport.python_command(SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("sole seq18 initial request incomplete; no further request or replay")
        value = json.loads(reply.stdout)
    expected = dict(task_id=TASK, node=NODE, run_id=RUN, prefix=PREFIX, interval=INTERVAL, sequence=18,
        uid=1004, gid=1008, phase="initial", capture_complete=True, source_audit=False, arrays_read=False,
        new_hashes=False, scientific_execution=False, scientific_acceptance=False)
    if any(value.get(key) != item for key, item in expected.items()):
        raise RuntimeError("sole seq18 initial response identity/completeness differs")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="SEQ18_NEW_INITIAL_SCOPE_ONLY", task_id=TASK, node=NODE, remote_requests=0)))
        return 0
    code = 2
    try:
        report = run_once(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ18_INITIAL_NO_FURTHER_REMOTE_ACTION_OR_REPLAY", error_type=type(exc).__name__,
            error=str(exc), initial_chain_settled=False, scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != "LOCAL_SEQ18_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
