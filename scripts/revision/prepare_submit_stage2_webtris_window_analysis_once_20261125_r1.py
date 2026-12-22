"""Install, submit once and collect the accepted WebTRIS fixed-window summary."""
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
import stage2_webtris_matched_placement_window_analysis_20261125_r1 as worker


LOCAL, access, records, protocol = original.LOCAL, original.access, original.records, original.protocol
NAME = worker.NAME
BASE = LOCAL / 'logs' / (NAME + '.dispatch')
CONFIG = 'configs/' + NAME + '.json'
WORKER = 'scripts/revision/' + NAME + '.py'
REVIEW = 'logs/' + NAME + '_independent_review.json'
COVERAGE = 'logs/stage2_webtris_matched_placement_random_99_coverage_acceptance_20261125_r1.json'
PILOT = 'logs/stage2_eea_webtris_matched_placement_pilots_20261117_r1.accepted.json'
SUBMITTED = 'WEBTRIS_FIXED_WINDOW_ANALYSIS_SUBMITTED_NOT_ACCEPTED'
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
    design, review = read(CONFIG), read(REVIEW)
    if design != worker.definition() or design.get('confidence_intervals') is not False:
        raise RuntimeError('frozen fixed-window WebTRIS analysis required')
    if (review.get('independent'), review.get('worker'), review.get('config'), review.get('controller'), review.get('synthetic_tests_exit')) != (
            'PASS_WEBTRIS_FIXED_WINDOW_WORKER_CONTROLLER', WORKER, CONFIG, 'scripts/revision/' + Path(__file__).name, 0):
        raise RuntimeError('new WebTRIS worker/controller independent review required')
    if review.get('resource_accounting_delta_review') != 'PASS_PARENT_REVIEW':
        raise RuntimeError('new queue-accounting correction still requires parent review')
    coverage, pilot = read(COVERAGE), read(PILOT)
    expected = [(g[2], [i*11,(i+1)*11]) for i,g in enumerate(worker.GROUPS[1:])]
    if (coverage.get('state'), coverage.get('case'), coverage.get('future_read')) != (
            'WEBTRIS_ORIGINAL_99_RANDOM_PLACEMENT_COVERAGE_CLOSED_FROM_ACCEPTED_BLOCKS', worker.CASE, False
    ) or [(r['task_id'],r['random_range']) for r in coverage['blocks']] != expected:
        raise RuntimeError('original accepted99 WebTRIS range closure required')
    if pilot.get('independent') != 'PASS_DETERMINISTIC_PILOTS_PERSISTED_DAILY_ONLY' or not any(
            (r.get('case'),r.get('task_id'),r.get('original_exit_code'),r.get('original_exit_token_matches')) ==
            (worker.CASE,'t30982',0,True) for r in pilot['cases']):
        raise RuntimeError('accepted WebTRIS deterministic block required')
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
    save('installation_intent', dict(state='CONSUMED_BEFORE_WEBTRIS_WINDOW_INSTALL', members=inventory))
    names = json.dumps([x['name'] for x in inventory])
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(), names,
                                              worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(cmd, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'WebTRIS install stdout'),
            access.transport.channel_text(stderr.read(65537), 'WebTRIS install stderr'), stdout.channel.recv_exit_status())
        report = retain('installation_result', result, session.selected_gateway)
    if report != original.prepared(inventory):
        raise RuntimeError('exclusive WebTRIS worker/config installation differs')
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


def queue_snapshot(item, rows):
    """Audit declared queue demand; Scheduleurm alone admits concurrent placement."""
    if any(row.get('signature') == item['signature'] for row in rows):
        raise RuntimeError('original WebTRIS analysis identity already exists')
    assigned = [row for row in rows if row.get('status') in ('running','launching')
                and (row.get('node') or row.get('assigned_node')) == item['node']]
    queued = [row for row in rows if row.get('status') == 'queued'
              and not (row.get('node') or row.get('assigned_node'))
              and item['node'] in (row.get('allowed_nodes') or [])]
    def summary(group):
        return dict(task_ids=[row.get('id') for row in group], count=len(group),
            declared_cpu=sum(row.get('cpu_cores') or 0 for row in group),
            declared_ram_mib=sum(row.get('ram_mb') or 0 for row in group))
    return dict(assigned_running_or_launching=summary(assigned),
        unassigned_eligible_queued=summary(queued), used_as_capacity_reservation=False,
        admission_authority='unchanged Scheduleurm live placement CPU/RAM/headroom/claims gates')


def submit(node):
    _, inventory = checked_bundle()
    item = descriptor(node)
    if Path(f'{BASE}.submission_intent.json').exists():
        raise RuntimeError('original WebTRIS analysis submission already consumed')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('original WebTRIS analysis already archived')
    before = queue_snapshot(item, records.queue_tasks())
    if original.read(Path(f'{BASE}.prepared.json').relative_to(LOCAL)) != original.prepared(inventory):
        raise RuntimeError('exclusive WebTRIS analysis installation not confirmed')
    required = dict(worker.source_inputs(), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_WEBTRIS_WINDOW_ADMISSION', queue_before=before))
    start = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'], worker.PYTHON.as_posix(),
                                              worker.CASE, json.dumps(inventory), json.dumps(required), '4096', environment=ENV)
        facts = retain('visibility', session.node(node, cmd, timeout=45), session.selected_gateway)
    after = queue_snapshot(item, records.queue_tasks())
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, worker.CASE, 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != {'numpy': '2.1.3'} or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or not 0 <= time.monotonic()-start <= 120 or len(facts.get('inputs', [])) != len(required)
            or {x['role']: x['path'] for x in facts['inputs'] if x.get('ready') is True} != {k:v['path'] for k,v in required.items()}):
        raise RuntimeError('fresh WebTRIS analysis resources or input/runtime binding incomplete')
    save('fresh_admission', dict(item, queue_before=before, queue_after=after, input_roles=len(required),
         scope='exact input/runtime binding and basic fresh-node readiness only; not reserved capacity',
         final_capacity_authority='unchanged Scheduleurm live dispatch gates including existing10% RAM headroom',
         **{k:facts[k] for k in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    argv = [records.CLI, 'submit', '--description', 'WebTRIS fixed21-day 128 contrasts from99 accepted placements',
            '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
            '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
            '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node, '--allow-cpu-training',
            '--cpu-training-justification', 'One accepted-daily-statistics fixed21-day merge;128 conditional point contrasts; no temporal CI, training or future data.']
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:
        env.pop(key, None)
    try:
        r = subprocess.run(argv, cwd=LOCAL, env=env, capture_output=True, text=True, encoding='utf-8', timeout=60,
                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as error:
        save('submission_result', dict(uncertain=True, stdout=repr(error.stdout), stderr=repr(error.stderr)))
        raise RuntimeError('sole WebTRIS analysis CLI uncertain; no replay') from error
    save('submission_result', dict(returncode=r.returncode, stdout=r.stdout, stderr=r.stderr))
    matches = re.findall(r'submitted (t\d+)', r.stdout, re.I)
    if r.returncode or r.stderr or len(matches) != 1:
        raise RuntimeError('sole WebTRIS analysis submission unconfirmed; no replay')
    original.first.check_row(records.exact_queue_records(matches)[matches[0]], item)
    receipt = dict(item, state=SUBMITTED, task_id=matches[0], result_sync=False, scientific_acceptance=False)
    save('receipt', receipt)
    return receipt


def collect():
    checked_bundle()
    dest = LOCAL/'logs'/(NAME+'_originals')
    if Path(f'{BASE}.readback_intent.json').exists() or dest.exists():
        raise RuntimeError('original WebTRIS analysis collection consumed')
    receipt = original.read(Path(f'{BASE}.receipt.json').relative_to(LOCAL))
    item, task = descriptor(receipt['node']), receipt['task_id']
    if receipt != dict(item, state=SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original WebTRIS analysis receipt differs')
    row = records.exact_queue_records([task])[task]
    original.first.check_row(row, item)
    if row.get('status') not in ('done','failed'):
        return dict(state='NOT_TERMINAL_NO_SESSION', task_id=task, status=row.get('status'))
    exit_code, exit_basis = row.get('exit_code'), 'scheduler_terminal'
    if (row.get('node') != item['node'] or type(exit_code) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path') != '/tmp/sched_'+task+'.log'):
        raise RuntimeError('original WebTRIS analysis terminal identity incomplete')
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
        raise RuntimeError('original WebTRIS task did not exit 0; retained bounded result; no replay')
    if value.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path') != item['output']+'/complete.json':
        raise RuntimeError('original small report path differs')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'):
        raise RuntimeError('original WebTRIS small report byte count differs')
    published = json.loads(body)
    if any(published.get(k)!=v for k,v in expected.items()):
        raise RuntimeError('original WebTRIS small report identity differs')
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


