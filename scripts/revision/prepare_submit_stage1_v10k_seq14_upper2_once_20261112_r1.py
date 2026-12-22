"""One new fixed seq14 upper child, through unchanged measured Scheduleurm admission."""
import argparse
import ast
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
import prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1 as protocol
import stage1_v10k_seq14_upper2_20261112_r1 as worker

LOCAL, ROOT, PYTHON, NODES = protocol.LOCAL, worker.ROOT.as_posix(), worker.PYTHON.as_posix(), worker.NODES
access, records, admission = protocol.access, protocol.records, protocol.admission
ENV, NAME, WORKER = dict(protocol.ENV), worker.NAME, worker.WORKER_NAME
STARTUP_ORDER, RETAINED_UNKNOWN_NODES = worker.STARTUP_ORDER, protocol.RETAINED_UNKNOWN_NODES
ACCOUNT_SOURCE, ACCOUNT_STDOUT_LIMIT = protocol.ACCOUNT_SOURCE, protocol.ACCOUNT_STDOUT_LIMIT
TARGET_SOURCE, INSTALL_SOURCE, NODE_SOURCE = protocol.TARGET_SOURCE, protocol.INSTALL_SOURCE, protocol.NODE_SOURCE
save, load, request = protocol.save, protocol.load, protocol.request
reservation_snapshot, reserved_nodes = protocol.reservation_snapshot, protocol.reserved_nodes
AUTHORITY = 'logs/stage1_v10k_seq14_upper2_interface_continuation_authority_20261112_r1.json'
SOURCE_REVIEW = 'logs/' + NAME + '_source_independent_review.json'
CONTROLLER_REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage1_v10k_seq14_upper2_once_20261112_r1.py'

NODE_SOURCE=protocol.NODE_SOURCE
INSTALL_SOURCE=protocol.INSTALL_SOURCE.replace("NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY","NEW_UPPER_THREE_MEMBERS_INSTALLED_ONLY")



def context():
    return dict(key=worker.KEY, target=dict(worker.TARGET, run_prefix=worker.RUN_PREFIX),
        base=LOCAL / ('logs/' + NAME + '.dispatch'), config=LOCAL / ('configs/' + NAME + '.json'), snapshot=worker.SNAPSHOT,
        manifest=worker.SNAPSHOT + '/configs/target.json',
        signature='sensing-compressibility/v10k-seq14-upper2-20261112-r1', coordinate='09218750_09250000')


def read_record(path): return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def require_reviews():
    source, controller = read_record(SOURCE_REVIEW), read_record(CONTROLLER_REVIEW)
    if (source.get('independent') != 'PASS' or source.get('reviewed_worker') != 'scripts/revision/' + WORKER
            or source.get('reviewed_solver') != 'scripts/revision/' + worker.SOLVER_NAME
            or source.get('reviewed_config') != 'configs/' + NAME + '.json'
            or controller.get('independent') != 'PASS' or controller.get('reviewed_controller') != CONTROLLER):
        raise RuntimeError('actual new seq14 source/config/controller independent review required before Session')


def definition(c):
    config=read_record(c['config'].relative_to(LOCAL)); worker.validate_definition(config)
    previous=read_record('configs/stage1_v10k_role_separated_rights_20261106_r1__seq14_upper1.json')
    unchanged=('original_files','scientific_dependencies','admission','allocated_logical_cpus','scientific_physical_cores',
        'memory_gib','minimum_live_available_memory_gib','load_is_independent_veto','walltime_seconds',
        'watchdog_seconds','heartbeat_seconds','tol','residual_gate','cpu_resource_policy','max_parallel_jobs','max_jobs_per_node')
    if 'run_id' in config or any(config.get(k)!=previous.get(k) for k in unchanged):
        raise RuntimeError('unminted run and unchanged original numerical/resource contract required')
    authority=read_record(AUTHORITY)
    expected_authority=dict(state='HUMAN_ADOPTED_MINIMAL_INTERFACE_FIX_AND_NEW_ONCE_CONTINUATION',
        direct_user_message='下一步', failed_task='t30933', interval=[0.921875,0.925],
        prefix=worker.TARGET['prefix'], accepted_lower='t30918', diagnostic_cut='t30929',
        historical_comparison_scalar='t23151')
    if any(authority.get(k)!=v for k,v in expected_authority.items()):
        raise RuntimeError('new once-only interface continuation authority differs')
    retained_failure=read_record(worker.INTERFACE_FAILURE['interpretation'])
    status=read_record(worker.INTERFACE_FAILURE['round_status'])['seq14_upper']
    if (retained_failure.get('state')!=worker.INTERFACE_FAILURE['status']
            or any(retained_failure.get(k)!=worker.INTERFACE_FAILURE[k] for k in ('task_id','node','run_id','interval','exception'))
            or retained_failure.get('execution_order',{}).get('solver_launched_in_this_attempt') is not False
            or any(status.get(k)!=v for k,v in dict(task_id='t30933',node='node002',solver_launched=False,
                new_numerical_result=False,residual_failure=False,scientific_acceptance=False,scheduler_exit_code=1).items())):
        raise RuntimeError('t30933 exact pre-solver interface failure must remain preserved')
    left, cut, diagnostic = (worker.BINDING[k] for k in ('accepted_lower','real_cut','diagnostic_cut'))
    lower=read_record(left['main_record']); lower_independent=read_record(left['independent_record'])
    for record in (lower,lower_independent):
        if (any(record.get(k)!=left[k] for k in ('task_id','node','run_id','prefix','interval'))
                or record.get('state')!='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY'
                or record.get('scientific_acceptance') is not True
                or record.get('numerical',{}).get('eigenvalue_max')!=left['eigenvalue_max']
                or record.get('numerical',{}).get('n_eigenpairs')!=left['observed_count']):
            raise RuntimeError('new upper must bind the accepted t30918 child, not its diagnostic parent')
    if lower.get('main')!='PASS' or lower_independent.get('independent')!='PASS':
        raise RuntimeError('both recorded lower acceptances required')
    cut_main=read_record(diagnostic['main_record']).get('seq14_cut',{})
    cut_independent=read_record(diagnostic['independent_record'])
    expected=dict(main='PASS_DIAGNOSTIC_CUT_SCALAR_ONLY',task=diagnostic['task_id'],node=diagnostic['node'],
        original=diagnostic['original'],independent=diagnostic['independent_record'],
        cut=cut['boundary'],exclusion=1e-8,accepted_lower_max_reference=left['eigenvalue_max'],
        failed_parent_right_neighbor=cut['historical_right_min'],diagnostic_near_cut_count=0,
        diagnostic_geometry_passed=True,new_upper_expected_count=None,failed_parent_scientifically_accepted=False,
        independent_inertia_or_interval_completeness_proved=False,actual_new_lower_upper_join_observed=False)
    geometry=dict(cut=cut['boundary'],boundary_exclusion=1e-8,accepted_lower_task=left['task_id'],
        accepted_lower_max_referenced_not_reread=left['eigenvalue_max'],failed_diagnostic_parent_task=worker.FAILED['task_id'],
        failed_parent_right_neighbor=cut['historical_right_min'],failed_parent_near_cut_count=0,
        diagnostic_cut_geometry_passed=True)
    if (any(cut_main.get(k)!=v for k,v in expected.items())
            or cut_independent.get('independent')!='PASS_DIAGNOSTIC_CUT_SCALAR_ONLY'
            or any(cut_independent.get(k)!=diagnostic[k] for k in ('task_id','node','original'))
            or any(cut_independent.get('geometry',{}).get(k)!=v for k,v in geometry.items())
            or cut_independent.get('limits',{}).get('new_upper_expected_count','missing') is not None
            or cut_independent.get('limits',{}).get('actual_new_lower_upper_join_observed') is not False):
        raise RuntimeError('new t30929 diagnostic geometry required; it is not the actual new upper join or a count')
    if (any(worker.BINDING[k]!=previous['scientific_binding'][k] for k in ('count_scope','reference_role'))
            or worker.BINDING['historical_scalar']!=previous['scientific_binding']['scalar']
            or worker.BINDING['scalar']!=worker.BINDING['historical_scalar']):
        raise RuntimeError('original conditional-count and adverse historical reference roles must be retained')
    failure=read_record(worker.FAILED['main_record']); independent=read_record(worker.FAILED['independent_record'])
    if any(failure.get(k)!=worker.FAILED[k] or independent.get(k)!=worker.FAILED[k] for k in ('task_id','node','run_id','interval')):
        raise RuntimeError('fixed terminal parent identity differs')
    if (failure.get('state')!='CONFIRMED_NUMERICAL_QUALITY_FAILURE_NOT_SCIENTIFICALLY_ACCEPTED'
            or independent.get('independent')!='PASS_NEW_T30639_NUMERICAL_RESIDUAL_FAILURE_CLASSIFICATION_ONLY'
            or failure.get('scheduler_worker_solver_GNU_exits')!=[1,1,1,1]
            or failure.get('maximum_relative_residual')!=worker.FAILED['maximum_relative_residual']
            or failure.get('observed_diagnostic_eigenpairs')!=87
            or independent.get('disposition',{}).get('child_scientific_acceptance') is not False):
        raise RuntimeError('t30639 residual failure remains diagnostic, never accepted')
    return config


def require_unattempted(c):
    if any(Path(str(c['base'])+'.'+label+'.json').exists() for label in ('submission_intent','receipt')):
        raise RuntimeError('new continuation actual identity consumed; no replay')
    previous=read_record(worker.INTERFACE_FAILURE['receipt'])
    if (previous.get('task_id')!='t30933' or previous.get('run_id')!=worker.INTERFACE_FAILURE['run_id']
            or previous.get('prefix')!=worker.TARGET['prefix'] or previous.get('interval')!=worker.TARGET['interval']
            or previous.get('allowed_nodes')!=['node002']
            or previous.get('signature')!='sensing-compressibility/v10k-seq14-upper2-20261111-r1'):
        raise RuntimeError('original t30933 exclusive receipt identity differs')
    def matches(row):
        return row.get('signature')==c['signature'] or c['coordinate'] in (row.get('cmd') or '')
    rows=[row for row in records.queue_tasks() if matches(row)]
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            for line in stream:
                if c['coordinate'] in line or c['signature'] in line:
                    row=json.loads(line)
                    if matches(row):rows.append(row)
    if not rows:raise RuntimeError('original t30933 family record missing; no inferred absence')
    exact=dict(id='t30933',node='node002',status='failed',exit_code=1,signature=previous['signature'],
        cmd=previous['command'],cwd=ROOT,cpu_cores=12,ram_mb=65536,allowed_nodes=['node002'],max_auto_retry=0)
    for row in rows:
        if (any(row.get(k)!=v for k,v in exact.items())
                or not isinstance(row.get('backend_finished_at'),(int,float)) or row['backend_finished_at']<=0
                or not row.get('exit_status_path') or not row.get('exit_status_token')):
            raise RuntimeError('coordinate family is not solely the exact terminal pre-solver t30933')
    first=rows[0]
    if any(any(row.get(k)!=first[k] for k in ('exit_status_path','exit_status_token','backend_finished_at')) for row in rows):
        raise RuntimeError('original t30933 archived/current terminal binding disagrees')
    return first


def validate_failed_exit(prior, facts):
    items=[{k:prior[k] for k in ('id','exit_status_path','exit_status_token')}]
    if (not admission.exits_eligible('node002',items,facts)
            or facts.get('observed',[{}])[0].get('original_exit_code')!=1):
        raise RuntimeError('newly needed original t30933 exit/token not confirmed; stop before account/install')
    return dict(task_id='t30933',node='node002',original_exit_code=1,original_exit_token_matches=True,
        exit_status_path=prior['exit_status_path'],exit_status_token=prior['exit_status_token'],
        old_identity_consumed=True,solver_launched=False,scientific_acceptance=False)


def phase_command(c, run_id):
    return shlex.join(['timeout', '86400s', 'env', *[key + '=' + value for key, value in ENV.items()], PYTHON, '-B',
        ROOT + '/' + c['snapshot'] + '/' + WORKER, '--target', worker.KEY, '--manifest', ROOT + '/' + c['manifest'],
        '--run-id', run_id]) + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def require_fresh_account_window(started):
    # The remote clock is not the local clock. Keep the original 120-second
    # window measured from before its first account request on this process.
    if not 0 <= time.monotonic() - started <= 120:
        raise RuntimeError('local monotonic account window expired; no subsequent action')


def prepare(c):
    require_reviews(); manifest = definition(c); prior = require_unattempted(c)
    if Path(str(c['base']) + '.preparation_intent.json').exists(): raise RuntimeError('new seq14 preparation consumed; no replay')
    run_id = worker.RUN_PREFIX + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()); manifest['run_id'] = run_id
    source = (LOCAL / 'scripts/revision' / WORKER).read_bytes(); ast.parse(source, feature_version=(3, 10))
    body = (json.dumps(manifest, sort_keys=True, allow_nan=False) + '\n').encode()
    solver = (LOCAL / 'scripts/revision' / worker.SOLVER_NAME).read_bytes(); ast.parse(solver, feature_version=(3, 10))
    members = [dict(name=WORKER, bytes=len(source)), dict(name=worker.SOLVER_NAME,bytes=len(solver)), dict(name='configs/target.json', bytes=len(body))]
    wire = json.dumps([dict(row, body_base64=base64.b64encode(data).decode('ascii')) for row, data in zip(members, (source, solver, body))]).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new seq14 three source/manifest members exceed64KiB')
    save(c, 'preparation_intent', dict(state='CONSUMED_BEFORE_NEW_UPPER_CHILD_SESSION', target_key=worker.KEY, run_id=run_id,
        members=members, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), scientific_execution=False)); save(c, 'manifest', manifest)
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {key: Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        pre = request(c, session, 'preinstall_target', TARGET_SOURCE, ROOT, worker.TARGET['prefix'], c['snapshot'], '0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:
            raise RuntimeError('new seq14 coordinate-family occupied/incomplete')
        # Only this newly needed original exit is read; the old task log/science is not replayed.
        items=[{k:prior[k] for k in ('id','exit_status_path','exit_status_token')}]
        failure_exit=request(c,session,'prior_interface_original_exit',admission.EXIT_SOURCE,
            'node002',json.dumps(items),node='node002')
        reconciled=validate_failed_exit(prior,failure_exit)
        save(c,'prior_interface_failure_reconciled',reconciled)
        account_started = time.monotonic()
        for node in NODES:
            facts = request(c, session, 'account_' + node, ACCOUNT_SOURCE, node, '-1', node=node)
            access.passive_account_bound_summary(facts); accounts[node] = facts
        current = admission.current_records(); save(c, 'scheduler_after_account', current)
        reservations = reservation_snapshot(); save(c, 'long_spectrum_reservations_after_account', reservations); held = reserved_nodes(reservations)
        for node in NODES:
            decision = admission.classify_node(node, [row for row in current if row['node'] == node], accounts[node])
            if node in held or len(reservations) >= 6: decision.update(eligible=False, reason='NODE_RESERVED_OR_SIX_INTERVAL_LIMIT', exit_items=[])
            if decision['eligible'] and decision['exit_items']:
                items = [{key: row[key] for key in ('id', 'exit_status_path', 'exit_status_token')} for row in decision['exit_items']]
                facts = request(c, session, 'original_exits_' + node, admission.EXIT_SOURCE, node, json.dumps(items), node=node)
                if not admission.exits_eligible(node, items, facts): decision.update(eligible=False, reason='UNKNOWN_ORIGINAL_EXIT_EXCLUDED')
            decisions[node] = decision
        after = admission.current_records(); save(c, 'scheduler_after_exits', after)
        for node in admission.changed_nodes(current, after): decisions[node].update(eligible=False, reason='ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT')
        save(c, 'node_account_decisions', dict(nodes=decisions, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES)))
        if not any(row['eligible'] for row in decisions.values()): raise RuntimeError('no fresh account candidate; no installation/submit')
        require_fresh_account_window(account_started)
        command = access.transport.python_command(INSTALL_SOURCE, ROOT + '/' + c['snapshot'], json.dumps([WORKER, worker.SOLVER_NAME, 'configs/target.json']), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60); stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new seq14 install stdout'),
            access.transport.channel_text(stderr.read(65537), 'new seq14 install stderr'), stdout.channel.recv_exit_status())
        save(c, 'installation', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536: raise RuntimeError('new seq14 installation incomplete; no later request/replay')
        installed = json.loads(reply.stdout)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != ('NEW_UPPER_THREE_MEMBERS_INSTALLED_ONLY', members, True):
            raise RuntimeError('new seq14 installation unconfirmed')
        for node in NODES:
            facts = request(c, session, 'resources_' + node, NODE_SOURCE, ROOT, node, c['snapshot'], run_id, WORKER, worker.KEY,
                json.dumps(members), '1' if decisions[node]['eligible'] else '0', node=node)
            if facts.get('node') != node or facts.get('dependencies_visible') is not True or facts.get('scientific_execution') is not False or facts.get('accepted_assets_rehashed') is not False:
                raise RuntimeError('new seq14 node source/resource scope differs')
            if facts.get('state') == 'NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY' and decisions[node]['eligible']:
                ready.append(node); resources[node] = facts['facts']
            elif facts.get('state') not in ('NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED', 'NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY'):
                raise RuntimeError('new seq14 node disposition differs')
        post = request(c, session, 'postinstall_target', TARGET_SOURCE, ROOT, worker.TARGET['prefix'], c['snapshot'], '1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True: raise RuntimeError('new seq14 postinstall coordinate-family occupied/incomplete')
        final = admission.current_records(); save(c, 'scheduler_at_final', final)
        reserved = reservation_snapshot(); save(c, 'long_spectrum_reservations_at_final', reserved)
        blocked = admission.changed_nodes(current, final) | reserved_nodes(reserved); legacy = {'RUNNING', 'COMPLETING', 'CONFIGURING', 'RESIZING', 'SUSPENDED'}
        ready = [node for node in ready if node not in blocked and len(reserved) < 6 and not any(
            row['user'] in protocol.retained.OWN_LEGACY_USERS and row['state'] in legacy and access.legacy_contains_node(row['nodes'], node) for row in post['queue'])]
        save(c, 'legacy_overlap_decisions', dict(allowed_nodes=ready, blocked_nodes=sorted(blocked)))
        require_fresh_account_window(account_started)
    if not ready: raise RuntimeError('no measured12physical/24logical/96GiB/13lock candidate; actual unattempted')
    node = ready[0]
    prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=worker.KEY, run_id=run_id, prefix=worker.TARGET['prefix'],
        interval=worker.TARGET['interval'], signature=c['signature'], command=phase_command(c, run_id), allowed_nodes=[node],
        source_members=members, complete_account_nodes=list(NODES), candidate_node_accounts=decisions, resource_facts={node: resources[node]},
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER, prepared_at_epoch=time.time(), scientific_acceptance=False,
        preserved_pre_solver_failure=reconciled)
    save(c, 'prepared', prepared); return prepared


def submission_argv(c, prepared):
    protocol.retained.require_fields(prepared, dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=worker.KEY,
        signature=c['signature'], prefix=worker.TARGET['prefix'], interval=worker.TARGET['interval'], complete_account_nodes=list(NODES),
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER), 'fresh new seq14 upper preparation')
    nodes = prepared.get('allowed_nodes', [])
    if (re.fullmatch(worker.RUN_PREFIX + r'\d{8}T\d{6}Z', prepared.get('run_id', '')) is None or len(nodes) != 1 or nodes[0] not in NODES
            or nodes[0] in RETAINED_UNKNOWN_NODES or prepared.get('command') != phase_command(c, prepared['run_id'])
            or not 0 <= time.time() - prepared.get('prepared_at_epoch', 0) <= 120):
        raise RuntimeError('fresh new seq14 singleton command/node required')
    reservations = reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations) >= 6: raise RuntimeError('seq14 node reserved or six-interval limit')
    return [records.CLI, 'submit', '--description', 'V10k seq14 upper new interface continuation after pre-solver t30933', '--cmd', prepared['command'], '--cwd', ROOT,
        '--signature', c['signature'], '--project', 'sensing-compressibility', '--cpu', '12', '--ram-mb', '65536', '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', nodes[0]]


def submit(c):
    require_reviews(); definition(c); prior = require_unattempted(c); prepared = load(c, 'prepared')
    reconciled=load(c,'prior_interface_failure_reconciled')
    if (prepared.get('preserved_pre_solver_failure')!=reconciled
            or reconciled.get('task_id')!='t30933' or reconciled.get('original_exit_code')!=1
            or reconciled.get('original_exit_token_matches') is not True
            or any(reconciled.get(k)!=prior[k] for k in ('exit_status_path','exit_status_token'))):
        raise RuntimeError('new preparation original t30933 terminal reconciliation differs')
    argv = submission_argv(c, prepared)
    save(c, 'submission_intent', dict(state='SOLE_NEW_UPPER_CHILD_CONSUMED_BEFORE_CLI', argv=argv, prepared=prepared, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: environment.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(c, 'submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('new seq14 sole CLI uncertain; no replay') from exc
    save(c, 'submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr, uncertain=False))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1: raise RuntimeError('new seq14 sole CLI outcome unconfirmed; no replay')
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ('signature', 'cmd', 'cwd', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')) != (
            c['signature'], prepared['command'], ROOT, 12, 65536, prepared['allowed_nodes'], 0):
        raise RuntimeError('new seq14 actual queue identity/resources differ')
    receipt = dict(prepared, state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED', task_id=ids[0], cpu_cores=12,
        ram_mib=65536, max_auto_retry=0, result_sync=False)
    save(c, 'receipt', receipt); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit'))
    args = parser.parse_args(argv); c = context(); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        report = prepare(c) if args.phase == 'prepare' else submit(c); code = 0
    except Exception as error:
        report = dict(state='HOLD_NEW_UPPER_CHILD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', target_key=worker.KEY,
            error_type=type(error).__name__, error=str(error))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    save(c, args.phase + '_disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
