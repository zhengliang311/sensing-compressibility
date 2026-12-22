"""New scalar-metadata-only seq8 continuation; t28708 is never replayed."""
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
import stage1_v10k_seq8_lower1_scalar_metadata_continuation_20261104_r1 as worker

LOCAL, ROOT, PYTHON, NODES = protocol.LOCAL, worker.ROOT.as_posix(), worker.PYTHON.as_posix(), worker.NODES
access, records, admission = protocol.access, protocol.records, protocol.admission
ENV, NAME, WORKER = dict(protocol.ENV), worker.NAME, worker.WORKER_NAME
STARTUP_ORDER, RETAINED_UNKNOWN_NODES = worker.STARTUP_ORDER, protocol.RETAINED_UNKNOWN_NODES
ACCOUNT_SOURCE, ACCOUNT_STDOUT_LIMIT = protocol.ACCOUNT_SOURCE, protocol.ACCOUNT_STDOUT_LIMIT
TARGET_SOURCE = protocol.TARGET_SOURCE
INSTALL_SOURCE, NODE_SOURCE = protocol.INSTALL_SOURCE, protocol.NODE_SOURCE
save, load, request = protocol.save, protocol.load, protocol.request
reservation_snapshot, reserved_nodes = protocol.reservation_snapshot, protocol.reserved_nodes
AUTHORITY = 'logs/stage1_v10k_seq8_scalar_metadata_continuation_human_authority_20261104_r1.json'
FAILURE = worker.PREVIOUS_ATTEMPT['failure_record']
FAILURE_INDEPENDENT = 'logs/stage1_v10k_seq8_t28708_pre_solver_metadata_failure_20261104_r1_independent_qualification.json'
OLD_RECEIPT = 'logs/stage1_v10k_seq8_lower1_verifiedfirst_20261104_r1.dispatch.receipt.json'
SOURCE_REVIEW = 'logs/' + NAME + '_source_independent_review.json'
CONTROLLER_REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage1_v10k_seq8_lower1_scalar_metadata_continuation_once_20261104_r1.py'


def context():
    return dict(key=worker.KEY, target=dict(worker.TARGET, run_prefix=worker.RUN_PREFIX),
        base=LOCAL / ('logs/' + NAME + '.dispatch'), config=LOCAL / ('configs/' + NAME + '.json'), snapshot=worker.SNAPSHOT,
        manifest=worker.SNAPSHOT + '/configs/target.json',
        signature='sensing-compressibility/v10k-seq8-lower1-scalar-metadata-continuation-20261104-r1', coordinate='09875000_09937500')


def read_record(path): return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def require_reviews():
    source, controller = read_record(SOURCE_REVIEW), read_record(CONTROLLER_REVIEW)
    if (source.get('independent') != 'PASS' or source.get('reviewed_worker') != 'scripts/revision/' + WORKER
            or source.get('reviewed_config') != 'configs/' + NAME + '.json'
            or controller.get('independent') != 'PASS' or controller.get('reviewed_controller') != CONTROLLER):
        raise RuntimeError('actual new seq8 source/config/controller independent review required before Session')


def definition(c):
    config = read_record(c['config'].relative_to(LOCAL)); worker.validate_definition(config)
    reference = read_record('configs/stage1_v10k_seq20_right_verifiedfirst_20261026_r1.json')
    unchanged = ('original_files', 'scientific_dependencies', 'admission', 'allocated_logical_cpus', 'scientific_physical_cores',
        'memory_gib', 'minimum_live_available_memory_gib', 'load_is_independent_veto', 'walltime_seconds', 'watchdog_seconds',
        'heartbeat_seconds', 'tol', 'residual_gate', 'cpu_resource_policy', 'max_parallel_jobs', 'max_jobs_per_node')
    if 'run_id' in config or any(config.get(key) != reference.get(key) for key in unchanged):
        raise RuntimeError('unminted seq8 run and unchanged numerical/resource settings required')
    authority = read_record(AUTHORITY); binding = worker.BINDING
    left, adjacent, scalar, cut, failed, split = (binding[key] for key in
        ('accepted_lower', 'adjacent_leaf', 'scalar', 'real_cut', 'failed_parent', 'bisection'))
    protocol.retained.require_fields(authority, dict(
        state='DIRECT_HUMAN_AUTHORIZED_NEW_SEQ8_SCALAR_METADATA_SINGLE_CONTINUATION',
        pre_solver_failed_task='t28708', failure_record=FAILURE, independent_failure_record=FAILURE_INDEPENDENT,
        lower_interval=config['interval'], prefix=config['prefix'], old_failed_task_or_actual_or_installation_replayed=False,
        existing_source_overwritten=False, numerical_or_resource_rules_changed=False, upper_released=False),
        'new direct human seq8 scalar-metadata authority')
    c['retired_previous_attempt'] = previous_attempt()
    release = read_record(worker.RELEASE)
    if release.get('state') != 'RELEASE_VERIFIED': raise RuntimeError('original seq7 release record required')
    original_cut = next(row for row in release['boundary_reviews'] if row['sequence'] == 7)
    protocol.retained.require_fields(original_cut, dict(sequence=7, accepted_count=left['observed_count'],
        accepted_leaf_prefixes=left['leaf_prefixes'], boundary=cut['boundary'], boundary_review_passed=True,
        left_max=cut['accepted_left_max'], right_min=cut['historical_diagnostic_right_min'], gap=cut['actual_shared_gap'],
        parent_prefix=scalar['historical_parent_prefix'], spectral_match_max_abs=scalar['spectral_match_max_abs'],
        modal_match_max_abs=scalar['modal_match_max_abs']), 'own original seq7 accepted replacement and start cut')
    leaves = [next(row for row in release['accepted_leaves'] if row['prefix'] == prefix) for prefix in left['leaf_prefixes']]
    if sum(row['count'] for row in leaves) != 267 or [leaves[0]['interval'][0], leaves[-1]['interval'][1]] != left['interval']:
        raise RuntimeError('original three-leaf seq7 replacement differs')
    protocol.retained.require_fields(leaves[-1], dict(job_id=adjacent['job_id'], run_id=adjacent['run_id'],
        prefix=adjacent['prefix'], interval=adjacent['interval'], count=adjacent['observed_count']), 'actual adjacent19194 leaf')
    main = read_record(failed['main_record'])
    protocol.retained.require_fields(main, dict(state='NEW_SEQ8_SCIENTIFIC_NUMERICAL_FAILURE_PEER_RUNNING',
        python_exit_code=0, scientific_acceptance=False), 'retained original19337 failure capture')
    protocol.retained.require_fields(main['main_readback'], dict(job_id='19337', node='node004', sequence=8,
        interval=failed['interval'], terminal_state='FAILED', scheduler_exit='1:0', solver_status='quality_gate_failed',
        eigenpair_count=326, relative_residual_max=failed['maximum_relative_residual'], unchanged_residual_gate=1e-7,
        accepted=False), 'retained original19337 main numerical disposition')
    observed = next(row for row in main['report']['jobs'] if row['job_id'] == '19337')
    if observed['remote_returncode'] != 0 or observed['remote_stderr']:
        raise RuntimeError('original19337 capture transport differs')
    protocol.retained.require_fields(observed['observation'], dict(job_id='19337', node='node004', sequence=8,
        run_id=failed['run_id'], prefix=failed['prefix']), 'original19337 observed run identity')
    protocol.retained.require_fields(observed['observation']['receipt'], dict(interval=failed['interval'],
        run_id=failed['run_id'], prefix=failed['prefix'], slurm_job_id='19337'), 'original19337 worker receipt')
    protocol.retained.require_fields(observed['observation']['exit'], dict(exit_code=1, solver_returncode=1,
        status='solver_failed'), 'original19337 worker/solver failure')
    independent = read_record(failed['independent_record'])
    protocol.retained.require_fields(independent, dict(state='PASS_NEW_NUMERICAL_FAILURE_QUALIFICATION_NOT_SCIENTIFIC_ACCEPTANCE',
        evidence=failed['main_record'], raw_report_and_embedded_results_agree_numerically=True,
        generated_capture_sufficient_for_immediate_failure_record=True, scientific_acceptance=False), 'original19337 independent failure qualification')
    protocol.retained.require_fields(independent['failed_job'], dict(job_id='19337', sequence=8, node='node004',
        interval=failed['interval'], scheduler_state='FAILED', scheduler_exit='1:0', solver_exit=1,
        status='quality_gate_failed', eigenpair_count=326, tol=1e-9,
        relative_residual_max=failed['maximum_relative_residual'], unchanged_residual_gate=1e-7), 'independent19337 numerical failure')
    return config


def previous_attempt():
    """Bind only the proved pre-solver failure, not its consumed actual route."""
    old = read_record(OLD_RECEIPT); main = read_record(FAILURE); other = read_record(FAILURE_INDEPENDENT)
    identity = dict(task_id='t28708', node='node002', run_id=worker.PREVIOUS_ATTEMPT['run_id'],
        prefix=worker.TARGET['prefix'], interval=worker.TARGET['interval'])
    protocol.retained.require_fields(main, dict(identity, state=worker.PREVIOUS_ATTEMPT['state'],
        capture_complete=True, original_scheduler_exit=1, original_exit_token_matches=True,
        worker_receipt=None, worker_exit=None, heartbeat_count=0, solver_stdout_stderr_time_present=False,
        task_and_first_observer_consumed_retired=True, runtime_initial_CPU_chain_or_scientific_acceptance_claimed=False),
        'original t28708 pre-solver failure')
    protocol.retained.require_fields(other, dict(identity, independent='PASS',
        disposition=worker.PREVIOUS_ATTEMPT['state'], scientific_or_initial_runtime_chain_acceptance=False),
        'independent t28708 pre-solver failure')
    protocol.retained.require_fields(other['observed'], dict(original_scheduler_exit_code=1,
        original_exit_token_matches=True, worker_receipt=None, worker_exit=None, heartbeat_count=0,
        solver_stdout_present=False, solver_stderr_present=False, solver_time_present=False),
        'independent t28708 no-solver disposition')
    protocol.retained.require_fields(old, dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',
        task_id='t28708', run_id=identity['run_id'], prefix=identity['prefix'], interval=identity['interval'],
        signature='sensing-compressibility/v10k-seq8-lower1-newdirection-20261104-r1',
        allowed_nodes=['node002'], cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False),
        'original failed t28708 receipt')
    capture = read_record(main['evidence'])
    protocol.retained.require_fields(capture, dict(identity, capture_complete=True, receipt=None,
        worker_exit=None, heartbeat_count=0), 'retained t28708 exact capture')
    exit_row = capture['original_scheduler_exit']
    if exit_row.get('exit_code') != 1 or exit_row.get('token_matches') is not True:
        raise RuntimeError('original failed t28708 exit/token required')
    fields = exit_row['original_exit'].strip().split('\t')
    if len(fields) != 3 or fields[0] != '1' or not fields[2]:
        raise RuntimeError('retained t28708 original exit format differs')
    return dict(id='t28708', signature=old['signature'], cmd=old['command'], cwd=ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=['node002'], max_auto_retry=0,
        node='node002', exit_status_token=fields[2])


def allow_retired_row(c, row):
    retired = c.get('retired_previous_attempt')
    return (retired is not None and row.get('status') == 'failed'
        and all(row.get(key) == value for key, value in retired.items()))


def require_unattempted(c):
    if any(Path(str(c['base']) + '.' + label + '.json').exists() for label in ('submission_intent', 'receipt')):
        raise RuntimeError('new continuation actual identity consumed; no replay')
    def examine(row):
        if row.get('signature') == c['signature'] or c['coordinate'] in (row.get('cmd') or ''):
            if not allow_retired_row(c, row):
                raise RuntimeError('same-coordinate task is not the exact proved retired t28708; hold')
    for row in records.queue_tasks(): examine(row)
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            for line in stream:
                if c['coordinate'] in line or c['signature'] in line: examine(json.loads(line))


def phase_command(c, run_id):
    return shlex.join(['timeout', '86400s', 'env', *[key + '=' + value for key, value in ENV.items()], PYTHON, '-B',
        ROOT + '/' + c['snapshot'] + '/' + WORKER, '--target', worker.KEY, '--manifest', ROOT + '/' + c['manifest'],
        '--run-id', run_id]) + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def prepare(c):
    require_reviews(); manifest = definition(c); require_unattempted(c)
    if Path(str(c['base']) + '.preparation_intent.json').exists(): raise RuntimeError('new seq8 preparation consumed; no replay')
    run_id = worker.RUN_PREFIX + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()); manifest['run_id'] = run_id
    source = (LOCAL / 'scripts/revision' / WORKER).read_bytes(); ast.parse(source, feature_version=(3, 10))
    body = (json.dumps(manifest, sort_keys=True, allow_nan=False) + '\n').encode()
    members = [dict(name=WORKER, bytes=len(source)), dict(name='configs/target.json', bytes=len(body))]
    wire = json.dumps([dict(row, body_base64=base64.b64encode(data).decode('ascii')) for row, data in zip(members, (source, body))]).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new seq8 source/manifest pair exceeds64KiB')
    save(c, 'preparation_intent', dict(state='CONSUMED_BEFORE_NEW_SEQ8_SCALAR_METADATA_CONTINUATION_SESSION', target_key=worker.KEY, run_id=run_id,
        members=members, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), scientific_execution=False)); save(c, 'manifest', manifest)
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {key: Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        pre = request(c, session, 'preinstall_target', TARGET_SOURCE, ROOT, worker.TARGET['prefix'], c['snapshot'], '0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:
            raise RuntimeError('new seq8 coordinate-family occupied/incomplete')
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
        if any(not 0 <= time.time() - row['captured_at_epoch'] <= 120 for row in accounts.values()): raise RuntimeError('account evidence expired before installation')
        command = access.transport.python_command(INSTALL_SOURCE, ROOT + '/' + c['snapshot'], json.dumps([WORKER, 'configs/target.json']), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60); stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new seq8 install stdout'),
            access.transport.channel_text(stderr.read(65537), 'new seq8 install stderr'), stdout.channel.recv_exit_status())
        save(c, 'installation', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536: raise RuntimeError('new seq8 installation incomplete; no later request/replay')
        installed = json.loads(reply.stdout)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != ('NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY', members, True):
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
        if any(not 0 <= time.time() - row['captured_at_epoch'] <= 120 for row in accounts.values()): raise RuntimeError('account evidence expired before singleton preparation')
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
    return [records.CLI, 'submit', '--description', 'V10k new seq8 lower1 scalar-metadata continuation after t28708', '--cmd', prepared['command'], '--cwd', ROOT,
        '--signature', c['signature'], '--project', 'sensing-compressibility', '--cpu', '12', '--ram-mb', '65536', '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', nodes[0]]


def submit(c):
    require_reviews(); definition(c); require_unattempted(c); prepared = load(c, 'prepared'); argv = submission_argv(c, prepared)
    save(c, 'submission_intent', dict(state='SOLE_NEW_SEQ8_SCALAR_METADATA_CONTINUATION_CONSUMED_BEFORE_CLI', argv=argv, prepared=prepared, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: environment.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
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
        report = dict(state='HOLD_NEW_SEQ8_SCALAR_METADATA_CONTINUATION_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', target_key=worker.KEY,
            error_type=type(error).__name__, error=str(error))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    save(c, args.phase + '_disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
