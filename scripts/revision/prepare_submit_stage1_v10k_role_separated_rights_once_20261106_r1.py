"""Three new authorized role-separated right slices; original fresh admission only."""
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
import stage1_v10k_role_separated_rights_20261106_r1 as worker

LOCAL, ROOT, PYTHON, NODES = protocol.LOCAL, worker.ROOT.as_posix(), worker.PYTHON.as_posix(), worker.NODES
access, records, admission = protocol.access, protocol.records, protocol.admission
ENV, NAME, WORKER = dict(protocol.ENV), worker.NAME, worker.WORKER_NAME
STARTUP_ORDER, RETAINED_UNKNOWN_NODES = worker.STARTUP_ORDER, protocol.RETAINED_UNKNOWN_NODES
ACCOUNT_SOURCE, ACCOUNT_STDOUT_LIMIT = protocol.ACCOUNT_SOURCE, protocol.ACCOUNT_STDOUT_LIMIT
TARGET_SOURCE, INSTALL_SOURCE, NODE_SOURCE = protocol.TARGET_SOURCE, protocol.INSTALL_SOURCE, protocol.NODE_SOURCE
save, load, request = protocol.save, protocol.load, protocol.request
require_unattempted, reservation_snapshot, reserved_nodes = protocol.require_unattempted, protocol.reservation_snapshot, protocol.reserved_nodes
AUTHORITY = 'logs/' + NAME + '_human_authority.json'
SOURCE_REVIEW = 'logs/' + NAME + '_source_independent_review.json'
CONTROLLER_REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage1_v10k_role_separated_rights_once_20261106_r1.py'


def context(key):
    if key not in worker.TARGETS: raise ValueError('only three new right target keys are defined')
    target = worker.TARGETS[key]
    snapshot = 'code_snapshots/' + NAME + '__' + key
    return dict(key=key, target=target, base=LOCAL / ('logs/' + NAME + '__' + key + '.dispatch'),
        config=LOCAL / ('configs/' + NAME + '__' + key + '.json'), snapshot=snapshot,
        manifest=snapshot + '/configs/target.json',
        signature='sensing-compressibility/v10k-role-separated-rights-20261106-r1/' + key,
        coordinate=re.fullmatch(r'all4_w10_(\d+_\d+)_recert_r3', target['prefix']).group(1))


def read_record(path): return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def require_reviews(c):
    source, controller = read_record(SOURCE_REVIEW), read_record(CONTROLLER_REVIEW)
    if (source.get('independent') != 'PASS' or source.get('reviewed_worker') != 'scripts/revision/' + WORKER
            or source.get('reviewed_entry') != 'scripts/revision/' + worker.ENTRY_NAME
            or source.get('reused_reviewed_count_source') != 'scripts/revision/' + worker.COUNT_NAME
            or c['config'].relative_to(LOCAL).as_posix() not in source.get('reviewed_configs', [])
            or controller.get('independent') != 'PASS' or controller.get('reviewed_controller') != CONTROLLER):
        raise RuntimeError('actual new right worker/entry/config/controller independent reviews required before Session')


def definition(c):
    config = read_record(c['config'].relative_to(LOCAL)); worker.validate_definition(config)
    reference = read_record('configs/stage1_v10k_seq20_right_verifiedfirst_20261026_r1.json')
    unchanged = ('original_files', 'scientific_dependencies', 'admission', 'allocated_logical_cpus', 'scientific_physical_cores',
        'memory_gib', 'minimum_live_available_memory_gib', 'load_is_independent_veto', 'walltime_seconds', 'watchdog_seconds',
        'heartbeat_seconds', 'tol', 'residual_gate', 'cpu_resource_policy', 'max_parallel_jobs', 'max_jobs_per_node')
    if 'run_id' in config or any(config.get(key) != reference.get(key) for key in unchanged):
        raise RuntimeError('unminted new right run and unchanged original resources required')
    authority = read_record(AUTHORITY)
    protocol.retained.require_fields(authority, dict(state='HUMAN_AUTHORIZED_SECTION67_THREE_NEW_ROLE_SEPARATED_RIGHTS',
        worker=NAME, keys=list(worker.TARGETS), role_authority=worker.ROLE_AUTHORITY, workorder=worker.WORKORDER,
        new_seq8_recovery_authorized=False, old_actual_replayed=False, failed_parent_modal_disagreements_preserved=True,
        tol=1e-9, residual_gate=1e-7, boundary_spectral_atol=1e-8, max_auto_retry=0, result_sync=False,
        resource_and_complete_account_admission_unchanged=True, conditional_count_not_independent_of_nconv=True,
        scientific_acceptance=False), 'new explicit three-right continuation authority')
    role = read_record(worker.ROLE_AUTHORITY)
    protocol.retained.require_fields(role, dict(state='DIRECT_HUMAN_AUTHORIZED_REFERENCE_ROLE_SEPARATION_SEQ10_12_14',
        sequences=[10, 12, 14], retained_adverse_per_mode_atol=1e-6, old_modal_exceedances_relabelled_pass=False,
        historical_per_mode_reproducibility_claimed=False, new_child_residual_gate=1e-7,
        new_child_tol=1e-9, boundary_spectral_atol=1e-8), 'actual human diagnostic-reference role separation')
    workorder = read_record(worker.WORKORDER); binding = config['scientific_binding']
    left, cut, scalar = (binding[key] for key in ('accepted_lower', 'real_cut', 'scalar'))
    row = next(row for row in workorder['cases'] if row['sequence'] == config['sequence'])
    protocol.retained.require_fields(row, dict(sequence=config['sequence'], accepted_left=left['task_id'],
        accepted_left_interval=left['interval'], accepted_left_count=left['observed_count'],
        new_right_interval=config['interval'], new_right_expected_count=None,
        existing_boundary_record=scalar['main_record'], existing_boundary_task=scalar['task_id'],
        old_modal_atol_result='ADVERSE1e-6_PRESERVED'), 'own accepted left and actual boundary/count workorder')
    main, independent = read_record(scalar['main_record']), read_record(scalar['independent_record'])
    if config['sequence'] in (10, 12):
        one = main['pairs'][str(config['sequence'])]
        protocol.retained.require_fields(one, dict(task=scalar['task_id'], count=left['observed_count'],
            disposition='ADVERSE_MODAL_COMPARISON_HOLD_RIGHT', geometry_passed=True,
            spectral_max_abs=scalar['spectral_match_max_abs'], modal_max_abs=scalar['modal_match_max_abs'],
            historical_right_min=cut['historical_right_min']), 'original scalar main adverse disposition')
        one = next(row for row in independent['pairs'] if row['sequence'] == config['sequence'])
        protocol.retained.require_fields(one, dict(task_id=scalar['task_id'], accepted_left_count=left['observed_count'],
            spectral_max_abs=scalar['spectral_match_max_abs'], modal_max_abs=scalar['modal_match_max_abs'],
            geometry_passed=True, disposition='ADVERSE_MODAL_DISAGREEMENT_HOLD', right_dispatch_authorized=False),
            'original scalar independent adverse disposition')
        merged = read_record(independent['mechanical_merge'])
        geometry = next(row for row in merged['pairs'] if row['sequence'] == config['sequence'])['comparison']['midpoint']
        protocol.retained.require_fields(geometry, dict(boundary=cut['boundary'], accepted_left_max=cut['accepted_left_max'],
            historical_right_neighbor=cut['historical_right_min'], near_start_count=0, near_midpoint_count=0,
            geometry_passed=True), 'existing derived real-cut geometry; no original array read')
    else:
        one = next(row for row in main['results'] if row['case'] == 'seq14_midpoint')
        protocol.retained.require_fields(one, dict(task_id=scalar['task_id'], accepted_child=left['task_id'],
            disposition='MODAL_DISAGREEMENT_HOLD', comparison_passed=False,
            spectral_match_max_abs=scalar['spectral_match_max_abs'], modal_match_max_abs=scalar['modal_match_max_abs']),
            'original seq14 main adverse result')
        protocol.retained.require_fields(one['boundary'], dict(value=cut['boundary'], accepted_left_max=cut['accepted_left_max'],
            failed_parent_right_neighbor=cut['historical_right_min'], near_start_count=0, near_midpoint_count=0,
            geometry_passed=True), 'original seq14 real midpoint')
        one = next(row for row in independent['results'] if row['case'] == 'seq14_midpoint')
        protocol.retained.require_fields(one, dict(task_id=scalar['task_id'], accepted_child_task=left['task_id'],
            state='SCALAR_MODAL_DISAGREEMENT_HOLD', independent='PASS_ADVERSE_DISPOSITION', comparison_passed=False,
            spectral_match_max_abs=scalar['spectral_match_max_abs'], modal_match_max_abs=scalar['modal_match_max_abs'],
            boundary=cut['boundary'], accepted_left_max=cut['accepted_left_max'],
            failed_parent_right_neighbor=cut['historical_right_min'], boundary_geometry_passed=True),
            'original seq14 independent adverse geometry')
    count = read_record(worker.COUNT_REVIEW)
    protocol.retained.require_fields(count, dict(independent='PASS', state='PURE_SOURCE_PREPARATION_PASS',
        reviewed_source='scripts/revision/' + worker.COUNT_NAME), 'already reviewed same-solve count source')
    return config


def source_wire(manifest):
    assets = []
    for name in (WORKER, worker.ENTRY_NAME, worker.COUNT_NAME):
        body = (LOCAL / 'scripts/revision' / name).read_bytes(); ast.parse(body, feature_version=(3, 10))
        assets.append((name, body))
    assets.append(('configs/target.json', (json.dumps(manifest, sort_keys=True, allow_nan=False) + '\n').encode()))
    members = [dict(name=name, bytes=len(body)) for name, body in assets]
    wire = json.dumps([dict(row, body_base64=base64.b64encode(data).decode('ascii'))
        for row, (_, data) in zip(members, assets)]).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new four-member right-target wire exceeds64KiB')
    return members, wire


def phase_command(c, run_id):
    return shlex.join(['timeout', '86400s', 'env', *[key + '=' + value for key, value in ENV.items()], PYTHON, '-B',
        ROOT + '/' + c['snapshot'] + '/' + WORKER, '--target', c['key'], '--manifest', ROOT + '/' + c['manifest'],
        '--run-id', run_id]) + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def prepare(c):
    require_reviews(c); manifest = definition(c); require_unattempted(c)
    if Path(str(c['base']) + '.preparation_intent.json').exists(): raise RuntimeError('new right preparation consumed; no replay')
    run_id = c['target']['run_prefix'] + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()); manifest['run_id'] = run_id
    members, wire = source_wire(manifest)
    save(c, 'preparation_intent', dict(state='CONSUMED_BEFORE_NEW_ROLE_SEPARATED_RIGHT_SESSION', target_key=c['key'], run_id=run_id,
        members=members, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), scientific_execution=False)); save(c, 'manifest', manifest)
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {key: Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        pre = request(c, session, 'preinstall_target', TARGET_SOURCE, ROOT, c['target']['prefix'], c['snapshot'], '0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:
            raise RuntimeError('new right coordinate-family occupied/incomplete')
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
        command = access.transport.python_command(INSTALL_SOURCE, ROOT + '/' + c['snapshot'], json.dumps([row['name'] for row in members]), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60); stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new right install stdout'),
            access.transport.channel_text(stderr.read(65537), 'new right install stderr'), stdout.channel.recv_exit_status())
        save(c, 'installation', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536: raise RuntimeError('new right installation incomplete; no later request/replay')
        installed = json.loads(reply.stdout)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != ('NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY', members, True):
            raise RuntimeError('new right installation unconfirmed')
        for node in NODES:
            facts = request(c, session, 'resources_' + node, NODE_SOURCE, ROOT, node, c['snapshot'], run_id, WORKER, c['key'],
                json.dumps(members), '1' if decisions[node]['eligible'] else '0', node=node)
            if facts.get('node') != node or facts.get('dependencies_visible') is not True or facts.get('scientific_execution') is not False or facts.get('accepted_assets_rehashed') is not False:
                raise RuntimeError('new right node source/resource scope differs')
            if facts.get('state') == 'NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY' and decisions[node]['eligible']:
                ready.append(node); resources[node] = facts['facts']
            elif facts.get('state') not in ('NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED', 'NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY'):
                raise RuntimeError('new right node disposition differs')
        post = request(c, session, 'postinstall_target', TARGET_SOURCE, ROOT, c['target']['prefix'], c['snapshot'], '1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True: raise RuntimeError('new right postinstall coordinate-family occupied/incomplete')
        final = admission.current_records(); save(c, 'scheduler_at_final', final)
        reserved = reservation_snapshot(); save(c, 'long_spectrum_reservations_at_final', reserved)
        blocked = admission.changed_nodes(current, final) | reserved_nodes(reserved); legacy = {'RUNNING', 'COMPLETING', 'CONFIGURING', 'RESIZING', 'SUSPENDED'}
        ready = [node for node in ready if node not in blocked and len(reserved) < 6 and not any(
            row['user'] in protocol.retained.OWN_LEGACY_USERS and row['state'] in legacy and access.legacy_contains_node(row['nodes'], node) for row in post['queue'])]
        save(c, 'legacy_overlap_decisions', dict(allowed_nodes=ready, blocked_nodes=sorted(blocked)))
        if any(not 0 <= time.time() - row['captured_at_epoch'] <= 120 for row in accounts.values()): raise RuntimeError('account evidence expired before singleton preparation')
    if not ready: raise RuntimeError('no measured12physical/24logical/96GiB/13lock candidate; actual unattempted')
    node = ready[0]
    prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=c['key'], run_id=run_id, prefix=c['target']['prefix'],
        interval=c['target']['interval'], signature=c['signature'], command=phase_command(c, run_id), allowed_nodes=[node],
        source_members=members, complete_account_nodes=list(NODES), candidate_node_accounts=decisions, resource_facts={node: resources[node]},
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER, prepared_at_epoch=time.time(), scientific_acceptance=False)
    save(c, 'prepared', prepared); return prepared


def submission_argv(c, prepared):
    protocol.retained.require_fields(prepared, dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=c['key'],
        signature=c['signature'], prefix=c['target']['prefix'], interval=c['target']['interval'], complete_account_nodes=list(NODES),
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER), 'fresh new right lower preparation')
    nodes = prepared.get('allowed_nodes', [])
    if (re.fullmatch(c['target']['run_prefix'] + r'\d{8}T\d{6}Z', prepared.get('run_id', '')) is None or len(nodes) != 1 or nodes[0] not in NODES
            or nodes[0] in RETAINED_UNKNOWN_NODES or prepared.get('command') != phase_command(c, prepared['run_id'])
            or not 0 <= time.time() - prepared.get('prepared_at_epoch', 0) <= 120):
        raise RuntimeError('fresh new right singleton command/node required')
    reservations = reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations) >= 6: raise RuntimeError('right node reserved or six-interval limit')
    return [records.CLI, 'submit', '--description', 'V10k new role-separated right ' + c['key'], '--cmd', prepared['command'], '--cwd', ROOT,
        '--signature', c['signature'], '--project', 'sensing-compressibility', '--cpu', '12', '--ram-mb', '65536', '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', nodes[0]]


def submit(c):
    require_reviews(c); definition(c); require_unattempted(c); prepared = load(c, 'prepared'); argv = submission_argv(c, prepared)
    save(c, 'submission_intent', dict(state='SOLE_NEW_ROLE_SEPARATED_RIGHT_CONSUMED_BEFORE_CLI', argv=argv, prepared=prepared, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: environment.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(c, 'submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('new right sole CLI uncertain; no replay') from exc
    save(c, 'submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr, uncertain=False))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1: raise RuntimeError('new right sole CLI outcome unconfirmed; no replay')
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ('signature', 'cmd', 'cwd', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')) != (
            c['signature'], prepared['command'], ROOT, 12, 65536, prepared['allowed_nodes'], 0):
        raise RuntimeError('new right actual queue identity/resources differ')
    receipt = dict(prepared, state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED', task_id=ids[0], cpu_cores=12,
        ram_mib=65536, max_auto_retry=0, result_sync=False)
    save(c, 'receipt', receipt); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit'))
    parser.add_argument('--target', choices=tuple(worker.TARGETS), required=True)
    args = parser.parse_args(argv); c = context(args.target); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        report = prepare(c) if args.phase == 'prepare' else submit(c); code = 0
    except Exception as error:
        report = dict(state='HOLD_NEW_ROLE_SEPARATED_RIGHT_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', target_key=c['key'],
            error_type=type(error).__name__, error=str(error))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    save(c, args.phase + '_disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())


