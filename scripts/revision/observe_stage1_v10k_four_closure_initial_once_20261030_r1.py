"""First saved-runtime observation of the confirmed new closure tasks only."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_four_closure_verifiedfirst_once_20261030_r1 as dispatch
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as pure

LOCAL=dispatch.LOCAL
BASE=LOCAL/'logs/stage1_v10k_four_closure_first_runtime_20261030_r1'
SOURCE=pure.SOURCE
WORKER_BYTES=14963
TARGETS=(
    dict(key='seq18_upper2',task='t23092',node='node002',
        run='seq18_upper2_verifiedfirst_09718750_09750000_r3_scheduleurm_20261030T010810Z',manifest_bytes=5475),
    dict(key='seq14_lower1',task='t23093',node='node003',
        run='seq14_lower1_verifiedfirst_09125000_09187500_r3_scheduleurm_20261030T010959Z',manifest_bytes=5545),
    dict(key='seq16_lower1',task='t23094',node='node006',
        run='seq16_lower1_verifiedfirst_08125000_08187500_r3_scheduleurm_20261030T011105Z',manifest_bytes=5538),
)


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def candidate(item,receipt,task):
    if item not in TARGETS:raise RuntimeError('only the frozen confirmed closure tuple is observable')
    c=dispatch.context(item['key']);target=c['target']
    expected=dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',target_key=item['key'],task_id=item['task'],run_id=item['run'],
        prefix=target['prefix'],interval=target['interval'],signature=c['signature'],allowed_nodes=[item['node']],cpu_cores=12,ram_mib=65536,
        max_auto_retry=0,result_sync=False,scientific_acceptance=False,expected_count=None,startup_order=dispatch.STARTUP_ORDER,
        source_members=[dict(name=dispatch.WORKER,bytes=WORKER_BYTES),dict(name='configs/target.json',bytes=item['manifest_bytes'])])
    if any(receipt.get(k)!=v for k,v in expected.items()) or receipt.get('command')!=dispatch.phase_command(c,item['run']):
        raise RuntimeError('confirmed new closure receipt/command differs')
    common=dict(id=item['task'],signature=c['signature'],cmd=receipt['command'],cwd=dispatch.ROOT,
        cpu_cores=12,ram_mb=65536,allowed_nodes=[item['node']],max_auto_retry=0)
    if any(task.get(k)!=v for k,v in common.items()):raise RuntimeError('confirmed new closure cached identity/resources differ')
    if task.get('status') not in ('running','done','failed'):return 'NOT_STARTED_NO_SESSION'
    if task.get('node')!=item['node'] or any(not isinstance(task.get(k),str) or not task[k]
            for k in ('exit_status_path','exit_status_token','log_path')):raise RuntimeError('actual closure node/exit/token/log binding absent')
    return 'STARTED_CANDIDATE'


def expected_metadata(item,manifest):
    if item not in TARGETS:raise RuntimeError('only the frozen confirmed closure tuple is observable')
    c=dispatch.context(item['key']);target=c['target']
    exact={key:target[key] for key in ('sequence','prefix','interval','parent_prefix','child_index','execution_role','scientific_binding')}
    exact.update(schema=dispatch.NAME,target_key=item['key'],run_id=item['run'],code_snapshot=c['snapshot'],expected_count=None,
        execution_protocol='scheduleurm_'+item['key']+'_verifiedfirst_20261030_r1',startup_order=dispatch.STARTUP_ORDER)
    if any(manifest.get(k)!=v for k,v in exact.items()):raise RuntimeError('installed new closure manifest differs')
    binding=manifest['scientific_binding']
    return dict(scheduler_task_id=item['task'],run_id=item['run'],node=item['node'],sequence=target['sequence'],child_index=target['child_index'],
        prefix=target['prefix'],interval=target['interval'],parent_prefix=target['parent_prefix'],dependency_role=target['execution_role'],
        execution_protocol=manifest['execution_protocol'],scientific_binding=binding,dependency_binding=binding,
        bisection=binding.get('bisection'),failed_parent=binding.get('failed_parent'),preceding_comparison_task=binding['scalar']['task_id'],
        real_boundary=binding['real_cut'],manifest=c['manifest'],heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
        virtual_address_limit_bytes=68719476736,resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1',parallel_interval_limit=6,
        startup_order=dispatch.STARTUP_ORDER)


def qualify(item,value):
    target=dispatch.TARGETS[item['key']]
    expected=dict(task_id=item['task'],node=item['node'],run_id=item['run'],prefix=target['prefix'],interval=target['interval'],
        sequence=target['sequence'],child_index=target['child_index'],uid=1004,gid=1008,phase='first_runtime',capture_complete=True,
        source_audit=False,arrays_read=False,new_hashes=False,saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False)
    if any(value.get(k)!=v for k,v in expected.items()):raise RuntimeError('new closure first-runtime identity/completeness differs')
    if value.get('worker_exit') is not None or value.get('original_scheduler_exit') is not None:
        return dict(state='TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE',scientific_acceptance=False)
    return pure.saved.saved_runtime_summary(value)


def observe():
    bindings=[];tasks=dispatch.records.exact_queue_records([item['task'] for item in TARGETS])
    for item in TARGETS:
        c=dispatch.context(item['key']);receipt=dispatch.load(c,'receipt');task=tasks[item['task']]
        if candidate(item,receipt,task)!='STARTED_CANDIDATE':
            return dict(state='CLOSURE_TASK_NOT_STARTED_NO_SESSION',not_started_task=item['task'],cached_status=task.get('status'),
                remote_requests=0,scientific_acceptance=False)
        bindings.append((item,task,expected_metadata(item,dispatch.load(c,'manifest'))))
    save('intent',dict(state='CONSUMED_BEFORE_FIXED_NEW_CLOSURE_FIRST_RUNTIME_REQUESTS',tasks=[item['task'] for item in TARGETS],
        order=[item['key'] for item in TARGETS],saved_worker_runtime_metadata_only=True,live_cpu_fd_chain_observed=False,
        scope='EXACT_WORKER_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN'))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')};captures=[]
    with dispatch.access.KeyObservationSession(keys) as session:
        for item,task,wanted in bindings:
            command=dispatch.access.transport.python_command(SOURCE,item['node'],task['exit_status_path'],task['exit_status_token'],
                task['log_path'],json.dumps(wanted),environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply=session.node(item['node'],command,timeout=45)
            save(item['task']+'_result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
                raise RuntimeError('new closure selected request incomplete; no later request/reconnect/replay')
            value=json.loads(reply.stdout);value['saved_runtime_qualification']=qualify(item,value)
            save(item['task']+'_capture',value);captures.append(value)
    return dict(state='NEW_CLOSURE_FIRST_RUNTIME_CAPTURES_COMPLETE_NOT_SCIENTIFIC_ACCEPTANCE',capture_complete=True,
        tasks=[value['task_id'] for value in captures],captures=captures,remote_requests=len(captures),scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--observe',action='store_true');args=parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state='NEW_CLOSURE_FIRST_RUNTIME_SCOPE_PREPARED_ONLY',tasks=[row['task'] for row in TARGETS],remote_requests=0)));return 0
    code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=observe()
        if report.get('state')=='CLOSURE_TASK_NOT_STARTED_NO_SESSION':print(json.dumps(report,sort_keys=True));return 0
        code=0
    except Exception as exc:
        report=dict(state='HOLD_NEW_CLOSURE_INITIAL_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report);print(json.dumps(report,sort_keys=True));return code

if __name__=='__main__':raise SystemExit(main())
