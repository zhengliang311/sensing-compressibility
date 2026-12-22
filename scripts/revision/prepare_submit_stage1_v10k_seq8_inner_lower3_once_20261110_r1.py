"""One new fixed seq8 lower child, through unchanged measured Scheduleurm admission."""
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
import stage1_v10k_seq8_inner_lower3_20261110_r1 as worker

LOCAL, ROOT, PYTHON, NODES = protocol.LOCAL, worker.ROOT.as_posix(), worker.PYTHON.as_posix(), worker.NODES
access, records, admission = protocol.access, protocol.records, protocol.admission
ENV, NAME, WORKER = dict(protocol.ENV), worker.NAME, worker.WORKER_NAME
STARTUP_ORDER, RETAINED_UNKNOWN_NODES = worker.STARTUP_ORDER, protocol.RETAINED_UNKNOWN_NODES
ACCOUNT_SOURCE, ACCOUNT_STDOUT_LIMIT = protocol.ACCOUNT_SOURCE, protocol.ACCOUNT_STDOUT_LIMIT
TARGET_SOURCE, INSTALL_SOURCE, NODE_SOURCE = protocol.TARGET_SOURCE, protocol.INSTALL_SOURCE, protocol.NODE_SOURCE
save, load, request = protocol.save, protocol.load, protocol.request
reservation_snapshot, reserved_nodes = protocol.reservation_snapshot, protocol.reserved_nodes
AUTHORITY = 'logs/sensing_stage1ab_parallel_continuation_20261110_r2.json'
SOURCE_REVIEW = 'logs/' + NAME + '_source_independent_review.json'
CONTROLLER_REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage1_v10k_seq8_inner_lower3_once_20261110_r1.py'

NODE_SOURCE=r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,run_id,worker,key=sys.argv[2:7];members=json.loads(sys.argv[7]);eligible=sys.argv[8]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new closure node/account differs')
if not(root/snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('new source-ready metadata absent')
for row in members:
 path=root/snapshot/row['name']
 if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=row['bytes']:raise RuntimeError('new source visibility differs')
spec=importlib.util.spec_from_file_location('new_closure_science',root/snapshot/worker);w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/snapshot/'configs/target.json').read_text())
if manifest.get('target_key')!=key or w.validate_work_order(manifest)!=run_id:raise RuntimeError('new manifest/run differs')
core=w.core_module();solver=w.imported_source_paths();v3=core.v3
files=[w.NEW_LIBRARY,w.PETSC_LIBRARY,root/w.CORE_REL,solver,root/core.RESOURCE_SNAPSHOT/'scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py',v3.PYTHON_BIN]
files += [root/path for path in v3.EXPECTED_HASHES]
if not all(path.is_file() and os.access(path,os.R_OK) for path in files):raise RuntimeError('retained numerical/input dependencies absent')
if (root/v3.CACHE_REL).stat().st_size!=2231800531:raise RuntimeError('original V10k cache size differs')
if pathlib.Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve() or sys.version.split()[0]!='3.10.14' or v3.np.__version__!='2.1.3':raise RuntimeError('original numerical runtime differs')
report=dict(state='NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED',node=node,scientific_execution=False,accepted_assets_rehashed=False,capacity_reserved=False,dependencies_visible=True)
if eligible:
 try:report.update(state='NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY',facts=w.prepare_cpu_selection(root,node,manifest))
 except v3.DirectRunError as exc:report.update(state='NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY',reason=str(exc))
print(json.dumps(report,sort_keys=True))'''
INSTALL_SOURCE=protocol.INSTALL_SOURCE.replace("NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY","NEW_LOWER_THREE_MEMBERS_INSTALLED_ONLY")
ENV.update(SLEPC_DIR=worker.NEW_SOURCE.as_posix(),
    LD_LIBRARY_PATH=worker.NEW_LIBRARY.parent.as_posix()+":"+worker.PETSC_LIBRARY.parent.as_posix())


def context():
    return dict(key=worker.KEY, target=dict(worker.TARGET, run_prefix=worker.RUN_PREFIX),
        base=LOCAL / ('logs/' + NAME + '.dispatch'), config=LOCAL / ('configs/' + NAME + '.json'), snapshot=worker.SNAPSHOT,
        manifest=worker.SNAPSHOT + '/configs/target.json',
        signature='sensing-compressibility/v10k-seq8-inner-lower3-20261110-r1', coordinate='09875000_09890625')


def read_record(path): return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def require_reviews():
    source, controller = read_record(SOURCE_REVIEW), read_record(CONTROLLER_REVIEW)
    if (source.get('independent') != 'PASS' or source.get('reviewed_worker') != 'scripts/revision/' + WORKER
            or source.get('reviewed_solver') != 'scripts/revision/' + worker.SOLVER_NAME
            or source.get('reviewed_config') != 'configs/' + NAME + '.json'
            or controller.get('independent') != 'PASS' or controller.get('reviewed_controller') != CONTROLLER):
        raise RuntimeError('actual new seq8 source/config/controller independent review required before Session')


def definition(c):
    config=read_record(c['config'].relative_to(LOCAL)); worker.validate_definition(config)
    previous=read_record('configs/stage1_v10k_seq8_inner_true_residual_leaf_20261109_r1.json')
    unchanged=('original_files','scientific_dependencies','admission','allocated_logical_cpus','scientific_physical_cores',
        'memory_gib','minimum_live_available_memory_gib','load_is_independent_veto','walltime_seconds',
        'watchdog_seconds','heartbeat_seconds','tol','residual_gate','cpu_resource_policy','max_parallel_jobs','max_jobs_per_node')
    if 'run_id' in config or any(config.get(k)!=previous.get(k) for k in unchanged):
        raise RuntimeError('unminted run and unchanged original numerical/resource contract required')
    authority=read_record(AUTHORITY)
    directions=authority.get('new_lower_leaf_directions',{})
    if (authority.get('state')!='HUMAN_ADOPTED_PARALLEL_ROUTE_IMPLEMENTATION_IN_PROGRESS'
            or directions.get('seq8',{}).get('interval')!=worker.TARGET['interval']
            or directions.get('seq8',{}).get('numerical_environment')!='existing independently installed inner-true-residual environment'):
        raise RuntimeError('this new lower-only direction is not bound to the user-adopted workplan97')
    failure=read_record(worker.FAILED['main_record']); independent=read_record(worker.FAILED['independent_record'])
    if any(failure.get(k)!=worker.FAILED[k] or independent.get(k)!=worker.FAILED[k] for k in ('task_id','node','run_id','interval')):
        raise RuntimeError('fixed terminal parent identity differs')

    old=previous['scientific_binding']
    for key,value in old.items():
        destination={'failed_parent':'retained_failed_parent','bisection':'retained_parent_bisection'}.get(key,key)
        if worker.BINDING.get(destination)!=value: raise RuntimeError('retained seq8 boundary/failed ancestor differs')
    if (failure.get('state')!='CONFIRMED_TERMINATED_BY_23H_WATCHDOG_NO_COMPLETE_NUMERICAL_RESULT'
            or independent.get('independent')!='PASS_NEW_WATCHDOG_TERMINATION_CLASSIFICATION_ONLY'
            or failure.get('scientific_acceptance') is not False
            or independent.get('scientific_acceptance') is not False
            or failure.get('terminal',{}).get('worker_reason')!='watchdog_timeout'
            or failure.get('terminal',{}).get('worker_exit_code')!=124
            or failure.get('logs',{}).get('final_residual_observed') is not False):
        raise RuntimeError('t30819 is a retired watchdog failure, not an accepted or residual-rejected parent')
    for part,task,main_state in (
        ('build','t30790','PASS_NEW_EXCLUSIVE_SLEPC_BUILD_AND_IMPORT_BINDING_SOFTWARE_ONLY'),
        ('synthetic_interface','t30793','ACCEPTED_FIXED_SYNTHETIC_INNER_INTERFACE_SOFTWARE_ONLY')):
        stem='logs/stage1_v10k_seq8_inner_true_residual_'+part+'_'+task
        accepted=read_record(stem+'_software_main_acceptance_20261108_r1.json')
        other=read_record(stem+'_terminal_independent_qualification_20261108_r1.json')
        if accepted.get('task_id')!=task or accepted.get('state')!=main_state or other.get('independent')!='PASS':
            raise RuntimeError('accepted separate software prerequisite missing: '+part)
    return config


require_unattempted = protocol.require_unattempted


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
    require_reviews(); manifest = definition(c); require_unattempted(c)
    if Path(str(c['base']) + '.preparation_intent.json').exists(): raise RuntimeError('new seq8 preparation consumed; no replay')
    run_id = worker.RUN_PREFIX + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()); manifest['run_id'] = run_id
    source = (LOCAL / 'scripts/revision' / WORKER).read_bytes(); ast.parse(source, feature_version=(3, 10))
    body = (json.dumps(manifest, sort_keys=True, allow_nan=False) + '\n').encode()
    solver = (LOCAL / 'scripts/revision' / worker.SOLVER_NAME).read_bytes(); ast.parse(solver, feature_version=(3, 10))
    members = [dict(name=WORKER, bytes=len(source)), dict(name=worker.SOLVER_NAME,bytes=len(solver)), dict(name='configs/target.json', bytes=len(body))]
    wire = json.dumps([dict(row, body_base64=base64.b64encode(data).decode('ascii')) for row, data in zip(members, (source, solver, body))]).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new seq8 source/manifest pair exceeds64KiB')
    save(c, 'preparation_intent', dict(state='CONSUMED_BEFORE_NEW_LOWER_CHILD_SESSION', target_key=worker.KEY, run_id=run_id,
        members=members, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), scientific_execution=False)); save(c, 'manifest', manifest)
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {key: Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        pre = request(c, session, 'preinstall_target', TARGET_SOURCE, ROOT, worker.TARGET['prefix'], c['snapshot'], '0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:
            raise RuntimeError('new seq8 coordinate-family occupied/incomplete')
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
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new seq8 install stdout'),
            access.transport.channel_text(stderr.read(65537), 'new seq8 install stderr'), stdout.channel.recv_exit_status())
        save(c, 'installation', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536: raise RuntimeError('new seq8 installation incomplete; no later request/replay')
        installed = json.loads(reply.stdout)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != ('NEW_LOWER_THREE_MEMBERS_INSTALLED_ONLY', members, True):
            raise RuntimeError('new seq8 installation unconfirmed')
        for node in NODES:
            facts = request(c, session, 'resources_' + node, NODE_SOURCE, ROOT, node, c['snapshot'], run_id, WORKER, worker.KEY,
                json.dumps(members), '1' if decisions[node]['eligible'] else '0', node=node)
            if facts.get('node') != node or facts.get('dependencies_visible') is not True or facts.get('scientific_execution') is not False or facts.get('accepted_assets_rehashed') is not False:
                raise RuntimeError('new seq8 node source/resource scope differs')
            if facts.get('state') == 'NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY' and decisions[node]['eligible']:
                ready.append(node); resources[node] = facts['facts']
            elif facts.get('state') not in ('NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED', 'NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY'):
                raise RuntimeError('new seq8 node disposition differs')
        post = request(c, session, 'postinstall_target', TARGET_SOURCE, ROOT, worker.TARGET['prefix'], c['snapshot'], '1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True: raise RuntimeError('new seq8 postinstall coordinate-family occupied/incomplete')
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
        startup_order=STARTUP_ORDER, prepared_at_epoch=time.time(), scientific_acceptance=False)
    save(c, 'prepared', prepared); return prepared


def submission_argv(c, prepared):
    protocol.retained.require_fields(prepared, dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=worker.KEY,
        signature=c['signature'], prefix=worker.TARGET['prefix'], interval=worker.TARGET['interval'], complete_account_nodes=list(NODES),
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER), 'fresh new seq8 lower preparation')
    nodes = prepared.get('allowed_nodes', [])
    if (re.fullmatch(worker.RUN_PREFIX + r'\d{8}T\d{6}Z', prepared.get('run_id', '')) is None or len(nodes) != 1 or nodes[0] not in NODES
            or nodes[0] in RETAINED_UNKNOWN_NODES or prepared.get('command') != phase_command(c, prepared['run_id'])
            or not 0 <= time.time() - prepared.get('prepared_at_epoch', 0) <= 120):
        raise RuntimeError('fresh new seq8 singleton command/node required')
    reservations = reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations) >= 6: raise RuntimeError('seq8 node reserved or six-interval limit')
    return [records.CLI, 'submit', '--description', 'V10k new seq8 lower-only child of watchdog t30819', '--cmd', prepared['command'], '--cwd', ROOT,
        '--signature', c['signature'], '--project', 'sensing-compressibility', '--cpu', '12', '--ram-mb', '65536', '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', nodes[0]]


def submit(c):
    require_reviews(); definition(c); require_unattempted(c); prepared = load(c, 'prepared'); argv = submission_argv(c, prepared)
    save(c, 'submission_intent', dict(state='SOLE_NEW_LOWER_CHILD_CONSUMED_BEFORE_CLI', argv=argv, prepared=prepared, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: environment.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(c, 'submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('new seq8 sole CLI uncertain; no replay') from exc
    save(c, 'submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr, uncertain=False))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1: raise RuntimeError('new seq8 sole CLI outcome unconfirmed; no replay')
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ('signature', 'cmd', 'cwd', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')) != (
            c['signature'], prepared['command'], ROOT, 12, 65536, prepared['allowed_nodes'], 0):
        raise RuntimeError('new seq8 actual queue identity/resources differ')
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
        report = dict(state='HOLD_NEW_LOWER_CHILD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', target_key=worker.KEY,
            error_type=type(error).__name__, error=str(error))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    save(c, args.phase + '_disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
