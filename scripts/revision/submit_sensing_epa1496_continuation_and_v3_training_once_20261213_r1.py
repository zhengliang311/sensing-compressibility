"""One pre-creation EPA CLI correction and independent training-only V3 cases."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_service_bounds_once_20261213_r1 as original

prior, records, access = original.prior, original.records, original.access
LOCAL, ENV, protocol = original.LOCAL, original.ENV, original.protocol
CONTROL = 'scripts/revision/' + Path(__file__).name
RECORD = 'logs/sensing_epa1496_continuation_and_v3_training_20261213_r1'
EPA = 'epa1496'
INSTALL = 'v3_source'
CASES = ('epa_88101_L1','epa_88101_L2','eea_germany_L0','webtris_m25_L0','tamu_load_N1125','simbench_power_L0')
SUBMITTED = 'SCHEDULEURM_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL = 'ORIGINAL_NOT_TERMINAL_NO_SESSION'
read = original.read


def base(case):
    if case == EPA:
        return LOCAL/'logs'/(original.NAME + '.continuation')
    if case not in (*CASES, INSTALL):
        raise ValueError('not one of the six V3 training cases')
    return LOCAL/'logs'/('sensing_v3_training_scalars_20261213_r1.' + case)


def save(case, label, value):
    with Path(f'{base(case)}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def check_rejection(intent, failure, disposition, occupied):
    if (occupied or intent != dict(original.descriptor('node003'), state='CONSUMED_BEFORE_ONE_SERVICE_BOUNDS_ADMISSION')
            or set(failure) != {'returncode','stdout','stderr'} or failure['returncode'] != 2 or failure['stdout']
            or failure['stderr'].splitlines()[-1:] != ['scheduler: error: unrecognized arguments: --max-auto-retry 0']
            or disposition != dict(error='new service bounds original submission unconfirmed; no replay',
                                   error_type='RuntimeError',state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY')):
        raise RuntimeError('only the proven EPA pre-creation argument rejection is eligible')


def require_reviews(case):
    review = read(RECORD + '_independent_review.json')
    tested = read(RECORD + '_tests.json')
    if (review.get('independent'),review.get('controller'),tested.get('main'),tested.get('test_module'),tested.get('python_exit')) != (
            'PASS', CONTROL, 'PASS', 'tests.test_sensing_epa1496_continuation_and_v3_training_20261213_r1', 0):
        raise RuntimeError('new independent controller review and focused tests required')
    if case == EPA:
        original.require_reviews()
        check_rejection(*(read(f'{original.BASE}.{key}.json') for key in
                           ('submission_intent','submission_result','submit.disposition')),
                        Path(f'{original.BASE}.receipt.json').exists() or original.DESTINATION.exists())
        return original.worker
    import sensing_v3_training_scalars_20261213_r1 as worker
    reviewed = read('logs/'+worker.NAME+'_independent_review.json')
    tests = read('logs/'+worker.NAME+'_tests.json')
    if (set(worker.CASES) != set(CASES)
            or (reviewed.get('independent'), reviewed.get('worker'), reviewed.get('config')) !=
               ('PASS','scripts/revision/'+worker.NAME+'.py','configs/'+worker.CONFIG_NAME)
            or (tests.get('main'), tests.get('python_exit'), tests.get('test_module')) !=
               ('PASS',0,'tests.test_'+worker.NAME)):
        raise RuntimeError('six training cases and their worker/config review and tests required')
    return worker


def v3_members(worker):
    members = []
    for path in (LOCAL/'scripts/revision'/(worker.NAME+'.py'), LOCAL/'configs'/worker.CONFIG_NAME):
        body = path.read_bytes()
        members.append(dict(name=path.name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(members,separators=(',',':')).encode('ascii')
    if len(wire) > 65536:
        raise ValueError('training worker and binding exceed installation limit')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in members]


def retain(case,label,reply,gateway):
    save(case,label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no further remote/CLI request or replay')
    return json.loads(reply.stdout)


def install_v3():
    worker = require_reviews(INSTALL)
    wire,inventory = v3_members(worker)
    save(INSTALL,'installation_intent',dict(members=inventory,scientific_execution=False))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,str(worker.SNAPSHOT),json.dumps([r['name'] for r in inventory]),
            str(worker.OUTPUT),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'training source install stdout'),
            access.transport.channel_text(stderr.read(65537),'training source install stderr'),stdout.channel.recv_exit_status())
        result=retain(INSTALL,'installation_result',reply,session.selected_gateway)
    if result != prior.retained.prepared(inventory):
        raise RuntimeError('training source installation not confirmed')
    save(INSTALL,'prepared',result)
    return result


def descriptor(case,worker,node):
    if case == EPA:
        item = original.descriptor(node)
        del item['max_auto_retry']
        return dict(item,no_auto_requeue=True)
    if case not in CASES or node not in worker.NODES:
        raise ValueError('one fixed V3 case and approved node required')
    spec = worker.specification(case)
    if spec['resources'] != dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600):
        raise ValueError('training resource scope differs')
    cmd = shlex.join(['timeout','3600s','env',*[k+'='+v for k,v in ENV.items()],str(worker.PYTHON),'-B',
                      str(worker.SNAPSHOT/(worker.NAME+'.py')),'--case',case,'--write'])
    return dict(case=case,node=node,output=spec['output'],cmd=cmd,cwd=str(worker.ROOT),
                signature='sensing-compressibility/'+worker.NAME+'/'+case,cpu_cores=1,ram_mb=4096,
                allowed_nodes=[node],no_auto_requeue=True)


def check_row(row,item,task,*,collection=False):
    fields = ('cmd','cwd','signature','cpu_cores','allowed_nodes')
    if (row.get('id') != task or any(row.get(k) != item[k] for k in fields)
            or row.get('no_auto_requeue') is not True or row.get('protect_from_auto_eviction') is not True
            or row.get('skip_launch_staging') is not True or row.get('est_vram_mb') != 0):
        raise RuntimeError('original queue identity, resources or no-requeue policy differs')
    if collection and task in ('t46045','t46046'):
        # Scheduleurm counts placement passes before "no fit". Bind the actual
        # launch and the recorded estimate, not a presumed single placement.
        evidence = read('logs/sensing_t46045_t46047_submission_observed_20261213_1149_r1.json')
        launch, = [r for r in evidence['items'] if r['id'] == task]
        change = launch['estimate_update']
        if (launch['match'] is not True or launch['admitted'] is not True
                or (launch['case'],launch['node'],launch['allocated_node']) != (item['case'],item['node'],row.get('node'))
                or row.get('node') != item['node'] or row.get('remote_pids') != launch['pids']
                or row.get('started_at') != launch['started'] or not launch['started'] or not launch['pids']
                or row.get('dispatch_attempt_count') != launch['placement_attempts']
                or row.get('ram_mb_explicit') is not True or row.get('last_resource_estimate_update') != change
                or (change['kind'],change['evidence_scope']) != ('ram_learned_project_lower','project')
                or (item['ram_mb'],change['old_ram_mb'],change['new_ram_mb'],row.get('ram_mb')) != (4096,4096,512,512)
                or not row['submitted_at'] <= change['ts'] <= row['started_at']):
            raise RuntimeError('power training launch differs from the recorded original')
        return
    if row.get('ram_mb') == item['ram_mb']:
        return
    # These five launches have an explicit pre-placement estimate update.
    # Keep submission strict and preserve both memory figures in the original observation.
    if not collection or task not in ('t46039','t46040','t46041','t46042','t46043'):
        raise RuntimeError('original requested RAM differs')
    observation = read('logs/sensing_t46039_t46043_launch_observation_20261213_1119_r1.json')
    launches = [entry for entry in observation['tasks'] if entry['id'] == task]
    update = row.get('last_resource_estimate_update') or {}
    if (len(launches) != 1 or launches[0]['match'] is not True
            or (launches[0]['case'], launches[0]['node'], launches[0]['complete_path']) !=
               (item['case'], item['node'], item['output']+'/complete.json')
            or row.get('node') != item['node'] or row.get('dispatch_attempt_count') != 1
            or row.get('ram_mb_explicit') is not True or update != launches[0]['estimate_update']
            or (update.get('kind'),update.get('evidence_scope')) != ('ram_learned_project_lower','project')
            or (item['ram_mb'],update.get('old_ram_mb'),update.get('new_ram_mb'),row.get('ram_mb')) !=
               (4096,4096,512,512)
            or not row['submitted_at'] <= update['ts'] <= row['started_at']):
        raise RuntimeError('original launch resource estimate lineage differs')


def arguments(case,item):
    title = ('EPA accepted two-case service bounds 1496 paired inference' if case==EPA
             else 'V3 training-only variation and effective rank '+case)
    return [records.CLI,'submit','--description',title,'--cmd',item['cmd'],'--cwd',item['cwd'],
            '--signature',item['signature'],'--project','sensing-compressibility','--cpu','1','--ram-mb','4096','--vram','0',
            '--no-auto-requeue','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none',
            '--allowed-node',item['node'],'--allow-cpu-training','--cpu-training-justification',
            ('Fixed service bounds 1496 inference from three accepted daily-statistic inputs only; no prediction, training or future.'
             if case==EPA else 'Training-only covariance spectral summary and physical units; no model update, validation or future.')]


def admit(case,worker,item):
    node = item['node']
    if case == EPA:
        _,body = original.accepted_bindings()
        _,inventory = original.members(body)
        prepared,inputs,source = original.BASE,original.required_inputs(),prior.retained.NODE
    else:
        _,inventory = v3_members(worker)
        prepared = base(INSTALL)
        inputs = dict(worker.source_inputs(case),runtime=dict(path=str(worker.PYTHON),kind='runtime'))
        source = protocol.NODE.replace('capacity_reserved=False)', 'capacity_reserved=False,installed_case=worker.CASES[case])')
    if read(f'{prepared}.prepared.json') != prior.retained.prepared(inventory):
        raise RuntimeError('original installed source members required')
    prior.no_existing(item)
    save(case,'submission_intent',dict(item,state='CONSUMED_BEFORE_FRESH_CASE_ADMISSION'))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(source,node,str(worker.SNAPSHOT),item['output'],str(worker.PYTHON),
            item['case'],json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain(case,'visibility',session.node(node,command,timeout=45),session.selected_gateway)
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))
        !=('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,item['case'],1004,1008)
        or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
        or (case==EPA and facts.get('source_bindings')!=worker.source_bindings_expected())
        or (case!=EPA and facts.get('installed_case')!=worker.CASES[case])
        or facts.get('resource_ready') is not True
        or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
        or len(facts.get('inputs',[]))!=len(inputs)
        or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}):
        raise RuntimeError('fixed case source/runtime/input/live-resource admission incomplete')
    prior.no_existing(item)
    if not 0<=time.monotonic()-started<=120:
        raise RuntimeError('fresh admission expired')
    save(case,'fresh_admission',dict(item,captured_epoch=facts['captured_epoch'],input_count=len(inputs),capacity_reserved=False,
        final_resource_admission='unchanged_Scheduleurm_live_claim_headroom_node_policy'))


def submit(case,node):
    worker = require_reviews(case)
    item = descriptor(case,worker,node)
    BASE = base(case)
    if any(Path(f'{BASE}.{key}.json').exists() for key in ('submission_intent','submission_result','receipt')):
        raise RuntimeError('one opportunity consumed; follow original only')
    admit(case,worker,item)
    argv=arguments(case,item)
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(case,'submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('Scheduleurm CLI uncertain; no later request/replay') from exc
    save(case,'submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    found=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(found)!=1:
        raise RuntimeError('Scheduleurm original submission unconfirmed; no replay')
    task=found[0];check_row(records.exact_queue_records([task])[task],item,task)
    result=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(case,'receipt',result);return result


def collect(case):
    worker = require_reviews(case)
    BASE = base(case)
    DESTINATION = original.DESTINATION if case==EPA else LOCAL/'logs'/(worker.NAME+'_originals')/case
    if Path(str(BASE)+'.readback_intent.json').exists() or DESTINATION.exists():raise RuntimeError('original small collection consumed')
    receipt=read(Path(str(BASE)+'.receipt.json').relative_to(LOCAL));task=receipt['task_id'];item=descriptor(case,worker,receipt['node'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):raise RuntimeError('original fixed case receipt differs')
    row=records.exact_queue_records([task])[task];check_row(row,item,task,collection=True)
    if not prior.retained.terminal_row(row):return dict(state=NOT_TERMINAL,task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
        or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
        or row.get('log_path')!='/tmp/sched_'+task+'.log'):raise RuntimeError('original fixed case terminal identity incomplete')
    spec = worker.specification() if case==EPA else worker.specification(case)
    wanted=dict(spec['expected_complete'],scheduler_task_id=task,node=item['node'],uid=1004,gid=1008)
    save(case,'readback_intent',dict(task_id=task,node=item['node'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],row['exit_status_token'],
            row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        value=retain(case,'readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if ((value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))
        !=(task,item['node'],row['exit_code'],True)):raise RuntimeError('original fixed case exit binding differs')
    if row['exit_code']:raise RuntimeError('original fixed case compute failure retained; no replay')
    if value.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original fixed case small-summary path differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('original fixed case small-summary size differs')
    summary=json.loads(body)
    if any(type(summary.get(k)) is not type(v) or summary[k]!=v for k,v in wanted.items()):raise RuntimeError('original fixed case summary identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);target=DESTINATION/'complete.json'
    with target.open('xb') as stream:stream.write(body)
    if target.read_bytes()!=body:raise RuntimeError('first original fixed case small-copy differs')
    result=dict(state='FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE',task_id=task,node=item['node'],
        original=target.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
        original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(case,'first_copy',result);return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('install_v3','submit','collect'))
    parser.add_argument('--case', choices=(EPA,*CASES))
    parser.add_argument('--node', choices=original.worker.NODES)
    args = parser.parse_args(argv)
    case = args.case or INSTALL
    if (Path.cwd().resolve()!=LOCAL.resolve() or (args.phase=='install_v3')!=(case==INSTALL)
            or (args.phase=='submit')!=(args.node is not None)):
        parser.error('canonical cwd; install_v3 takes no case or node; submit requires both; collect requires case only')
    try:
        if args.phase == 'install_v3':
            result=install_v3()
        elif args.phase == 'submit':
            result=submit(case,args.node)
        else:
            result=collect(case)
        code=0
    except Exception as exc:
        result=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    if result.get('state')!=NOT_TERMINAL:
        save(case,args.phase+'.disposition',result)
    print(json.dumps(result,sort_keys=True))
    return code


if __name__=='__main__':
    raise SystemExit(main())
