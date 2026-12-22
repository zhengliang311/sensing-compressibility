"""Install, submit once, and collect the EEA-only frozen inference through Scheduleurm."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time

import prepare_submit_stage2_eea_webtris_matched_placement_random_remaining_once_20261117_r1 as original
import stage2_eea_matched_placement_inference_20261120_r1 as worker


LOCAL, access, records, protocol = original.LOCAL, original.access, original.records, original.protocol
NAME = worker.NAME
BASE = LOCAL / 'logs' / (NAME + '.dispatch')
CONFIG = 'configs/' + NAME + '.json'
WORKER = 'scripts/revision/' + NAME + '.py'
DESIGN_REVIEW = 'logs/' + NAME + '_design_independent_review.json'
SOURCE_REVIEW = 'logs/' + NAME + '_source_independent_review.json'
EEA_COVERAGE = 'logs/stage2_eea_matched_placement_random_99_coverage_acceptance_20261120_r1.json'
EEA_PILOT = 'logs/stage2_eea_webtris_matched_placement_pilots_20261117_r1.accepted.json'
SUBMITTED = 'EEA_FROZEN_PAIRED_INFERENCE_SUBMITTED_NOT_ACCEPTED'
ENV, NODE = original.ENV, original.NODE


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, allow_nan=False, sort_keys=True)
        stream.write('\n')


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stderr=reply.stderr, stdout=reply.stdout))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected pinned request incomplete; stop, no reconnect or replay')
    return json.loads(reply.stdout)


def checked_bundle():
    read = original.read
    design, review, source = read(CONFIG), read(DESIGN_REVIEW), read(SOURCE_REVIEW)
    if design != worker.definition() or (design.get('state'), design.get('case'), design.get('random_coverage_acceptance'), design.get('deterministic_acceptance')) != (
            'FROZEN_BEFORE_NEW_EEA_CONTRAST_READ_OR_INFERENCE', worker.CASE, EEA_COVERAGE, EEA_PILOT):
        raise RuntimeError('frozen EEA-only inference design required')
    if (review.get('independent'), review.get('config')) != ('PASS_FROZEN_EEA_PAIRED_DESIGN_ONLY', CONFIG):
        raise RuntimeError('independent frozen design review missing')
    if (source.get('independent'), source.get('worker'), source.get('config'), source.get('controller'), source.get('synthetic_tests_exit')) != (
            'PASS_EEA_INFERENCE_WORKER_CONTROLLER_AND_NEW_SYNTHETIC_ONLY', WORKER, CONFIG,
            'scripts/revision/' + Path(__file__).name, 0):
        raise RuntimeError('independent worker/controller review and new synthetic checks required')
    coverage, pilot = read(EEA_COVERAGE), read(EEA_PILOT)
    wanted = ['t30983', 't30985', 't30987', 't30989', 't30991', 't30993', 't30995', 't30997', 't30999']
    if (coverage.get('state'), coverage.get('case'), coverage.get('future_read')) != (
            'EEA_ORIGINAL_99_RANDOM_PLACEMENT_COVERAGE_CLOSED_FROM_ACCEPTED_BLOCKS', worker.CASE, False
    ) or [(row['task_id'], row['random_range']) for row in coverage['blocks']] != [
            (t, [j*11, (j+1)*11]) for j, t in enumerate(wanted)]:
        raise RuntimeError('all nine accepted EEA random blocks required')
    if pilot.get('independent') != 'PASS_DETERMINISTIC_PILOTS_PERSISTED_DAILY_ONLY' or not any(
            (x.get('case'), x.get('task_id'), x.get('original_exit_code'), x.get('original_exit_token_matches')) ==
            (worker.CASE, 't30981', 0, True) for x in pilot['cases']):
        raise RuntimeError('accepted EEA deterministic comparator block required')
    members = []
    for name in (WORKER, CONFIG):
        body = (LOCAL / name).read_bytes()
        if name == WORKER:
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=Path(name).name, bytes=len(body), body_b64=base64.b64encode(body).decode()))
    wire = json.dumps(members, separators=(',', ':')).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('worker/config exceed existing installer bound')
    return wire, [dict(name=m['name'], bytes=m['bytes']) for m in members]


def prepare():
    wire, inventory = checked_bundle()
    save('installation_intent', dict(state='CONSUMED_BEFORE_EEA_INFERENCE_INSTALL', members=inventory))
    names = json.dumps([x['name'] for x in inventory])
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(), names,
                                              worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(cmd, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EEA install stdout'),
            access.transport.channel_text(stderr.read(65537), 'EEA install stderr'), stdout.channel.recv_exit_status())
        report = retain('installation_result', result, session.selected_gateway)
    if report != original.prepared(inventory):
        raise RuntimeError('exclusive EEA worker/config installation differs')
    save('prepared', report)
    return report


def descriptor(node):
    if node not in worker.NODES:
        raise ValueError('only approved compute nodes')
    command = shlex.join(['timeout', '3600s', 'env', *[k+'='+v for k,v in ENV.items()], worker.PYTHON.as_posix(),
                         '-B', (worker.SNAPSHOT/(NAME+'.py')).as_posix(), '--write'])
    return dict(node=node, case=worker.CASE, cmd=command, cwd=worker.ROOT.as_posix(),
                output=worker.specification()['output'], signature='sensing-compressibility/'+NAME+'/'+worker.CASE,
                cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)


def submit(node):
    _, inventory = checked_bundle()
    item = descriptor(node)
    if Path(f'{BASE}.submission_intent.json').exists():
        raise RuntimeError('original EEA inference submission already consumed')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('original EEA inference already archived')
    before = original.first.pending_reservations(item, records.queue_tasks())
    if original.read(Path(f'{BASE}.prepared.json').relative_to(LOCAL)) != original.prepared(inventory):
        raise RuntimeError('exclusive EEA inference installation not confirmed')
    required = dict(worker.source_inputs(), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_EEA_INFERENCE_ADMISSION', queue_before=before))
    start = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'], worker.PYTHON.as_posix(),
                                              worker.CASE, json.dumps(inventory), json.dumps(required), '4096', environment=ENV)
        facts = retain('visibility', session.node(node, cmd, timeout=45), session.selected_gateway)
    after = original.first.pending_reservations(item, records.queue_tasks())
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, worker.CASE, 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != {'numpy': '2.1.3'} or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or not 0 <= time.monotonic()-start <= 120 or len(facts.get('inputs', [])) != len(required)
            or {x['role']: x['path'] for x in facts['inputs'] if x.get('ready') is True} != {k:v['path'] for k,v in required.items()}
            or facts['mem_available_kib'] < (after['pending_reserved_ram_mib']+4096)*1024
            or facts['affinity_cpu_count'] < after['pending_reserved_cpu']+1):
        raise RuntimeError('fresh EEA inference resources or input/runtime binding incomplete')
    save('fresh_admission', dict(item, queue_before=before, queue_after=after, input_roles=len(required),
         **{k:facts[k] for k in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EEA frozen 96 same-budget paired placement contrasts',
            '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
            '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
            '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node, '--allow-cpu-training',
            '--cpu-training-justification', 'One accepted-daily-statistics merge and paired temporal inference; no training or future data.']
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:
        env.pop(key, None)
    try:
        r = subprocess.run(argv, cwd=LOCAL, env=env, capture_output=True, text=True, encoding='utf-8', timeout=60,
                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as error:
        save('submission_result', dict(uncertain=True, stdout=repr(error.stdout), stderr=repr(error.stderr)))
        raise RuntimeError('sole EEA inference CLI uncertain; no replay') from error
    save('submission_result', dict(returncode=r.returncode, stdout=r.stdout, stderr=r.stderr))
    matches = re.findall(r'submitted (t\d+)', r.stdout, re.I)
    if r.returncode or r.stderr or len(matches) != 1:
        raise RuntimeError('sole EEA inference submission unconfirmed; no replay')
    original.first.check_row(records.exact_queue_records(matches)[matches[0]], item)
    receipt = dict(item, state=SUBMITTED, task_id=matches[0], result_sync=False, scientific_acceptance=False)
    save('receipt', receipt)
    return receipt


def collect():
    checked_bundle()
    dest = LOCAL/'logs'/(NAME+'_originals')
    if Path(f'{BASE}.readback_intent.json').exists() or dest.exists():
        raise RuntimeError('original EEA inference collection consumed')
    receipt = original.read(Path(f'{BASE}.receipt.json').relative_to(LOCAL))
    item, task = descriptor(receipt['node']), receipt['task_id']
    if receipt != dict(item, state=SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original EEA inference receipt differs')
    row = records.exact_queue_records([task])[task]
    original.first.check_row(row, item)
    terminal = row.get('status') in ('done','failed') or (row.get('status') == 'running'
                and row.get('terminal_transition_deferred') is True and (row.get('backend_finished_at') or 0) > 0)
    exit_code = row.get('exit_code')
    exit_basis = 'scheduler_terminal'
    if not terminal:
        # t34784 actually exited while this queue row remained stale. Only its retained,
        # exact original-node token observation can release this bounded collector.
        if (task, item['node'], row.get('node'), row.get('status'), row.get('dispatch_attempt_count')) != (
                't34784', 'node004', 'node004', 'running', 1):
            return dict(state='NOT_TERMINAL_NO_SESSION', task_id=task, status=row.get('status'))
        audit = original.read(Path(f'{BASE}.original_exit_observation_result.json').relative_to(LOCAL))
        evidence = json.loads(audit['stdout']); status = evidence.get('exit_status') or {}
        if (audit.get('returncode'), audit.get('stderr'), evidence.get('task_id'), evidence.get('node'),
                evidence.get('future_read'), evidence.get('mutated'), status.get('exit_code'), status.get('token_matches')) != (
                0, '', task, item['node'], False, False, 0, True) or not (status.get('finished_epoch',0)>=(row.get('started_at') or float('inf'))):
            raise RuntimeError('original token-qualified terminal observation differs')
        exit_code, exit_basis = 0, 'observed_original_node_exit_while_scheduler_stale'
    if (row.get('node') != item['node'] or type(exit_code) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path') != '/tmp/sched_'+task+'.log'):
        raise RuntimeError('original EEA inference terminal identity incomplete')
    expected = dict(schema=NAME,state=worker.STATE,case=worker.CASE,scheduler_task_id=task,node=item['node'],
                    uid=1004,gid=1008,output=item['output'],future_read=False)
    save('readback_intent', dict(task_id=task, node=item['node'], expected=expected, exit_basis=exit_basis))
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task, row['exit_status_path'],
              row['exit_status_token'], row['log_path'], item['output'], str(exit_code), json.dumps(expected), environment=ENV)
        value = retain('readback_result', session.node(item['node'], cmd, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (
            task, item['node'],exit_code,True):
        raise RuntimeError('original inference exit metadata differs')
    if exit_code:
        raise RuntimeError('original EEA task did not exit 0; retained bounded result; no replay')
    if value.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path') != item['output']+'/complete.json':
        raise RuntimeError('original small report path differs')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'):
        raise RuntimeError('original EEA small report byte count differs')
    published = json.loads(body)
    if any(published.get(k)!=v for k,v in expected.items()):
        raise RuntimeError('original EEA small report identity differs')
    dest.mkdir(parents=True,exist_ok=False)
    path = dest/'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first copy differs from original result bytes')
    info = dict(state='FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE', task_id=task, node=item['node'], original=path.relative_to(LOCAL).as_posix(),
                original_bytes=len(body), original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
                exit_basis=exit_basis)
    save('first_copy', info)
    return info


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase', choices=('prepare','submit','collect'))
    p.add_argument('--node', choices=worker.NODES)
    a = p.parse_args(argv)
    if (a.phase=='submit') != (a.node is not None):
        p.error('only submit requires a single explicit approved node')
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project root required')
        result = submit(a.node) if a.phase=='submit' else prepare() if a.phase=='prepare' else collect()
    except Exception as exc:
        print(json.dumps(dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error=str(exc))))
        return 2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
