"""New sole seq14 preinstall continuation using one local monotonic clock."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_role_separated_rights_once_20261106_r1 as retained

worker, protocol = retained.worker, retained.protocol
LOCAL, ROOT, PYTHON, NODES = retained.LOCAL, retained.ROOT, retained.PYTHON, retained.NODES
access, records, admission, ENV = retained.access, retained.records, retained.admission, dict(retained.ENV)
WORKER, STARTUP_ORDER = retained.WORKER, retained.STARTUP_ORDER
RETAINED_UNKNOWN_NODES = retained.RETAINED_UNKNOWN_NODES
ACCOUNT_SOURCE, ACCOUNT_STDOUT_LIMIT = retained.ACCOUNT_SOURCE, retained.ACCOUNT_STDOUT_LIMIT
TARGET_SOURCE, INSTALL_SOURCE, NODE_SOURCE = retained.TARGET_SOURCE, retained.INSTALL_SOURCE, retained.NODE_SOURCE
save, load, request = retained.save, retained.load, retained.request
source_wire, phase_command = retained.source_wire, retained.phase_command
require_unattempted = retained.require_unattempted
reservation_snapshot, reserved_nodes = retained.reservation_snapshot, retained.reserved_nodes

NAME = 'stage1_v10k_seq14_local_monotonic_continuation_20261107_r1'
KEY = 'seq14_upper1'
SIGNATURE = 'sensing-compressibility/v10k-seq14-local-monotonic-20261107-r1'
CONTROLLER = 'scripts/revision/continue_stage1_v10k_seq14_local_monotonic_once_20261107_r1.py'
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
AUTHORITY = 'logs/stage1_v10k_seq14_local_monotonic_continuation_human_authority_20261107_r1.json'
CLOCK_FACT = 'logs/stage1_v10k_seq14_preinstall_clock_domain_hold_20261106_r1.json'
MAX_AGE_SECONDS = 120


def context(key=KEY):
    if key != KEY: raise ValueError('only the newly authorized seq14 continuation is in scope')
    c = dict(retained.context(KEY))
    c.update(base=LOCAL / ('logs/' + NAME + '.dispatch'), signature=SIGNATURE)
    return c


def require_reviews(c):
    retained.require_reviews(retained.context(KEY))
    review = retained.read_record(REVIEW)
    protocol.retained.require_fields(review, dict(independent='PASS', reviewed_controller=CONTROLLER),
        'new seq14 local-monotonic continuation independent review')
    if c != context(): raise RuntimeError('only the exact new singleton continuation context is supported')


def definition(c):
    if c != context(): raise RuntimeError('only the exact new seq14 context is supported')
    manifest = retained.definition(retained.context(KEY))
    authority = retained.read_record(AUTHORITY)
    protocol.retained.require_fields(authority, dict(
        state='HUMAN_AUTHORIZED_SECTION70_SEQ14_LOCAL_MONOTONIC_SINGLE_CONTINUATION',
        controller=CONTROLLER, target_key=KEY, worker=worker.NAME,
        original_hold=CLOCK_FACT, new_signature=SIGNATURE, interval=[.91875,.925],
        existing_worker_config_unchanged=True, old_preparation_consumed=True,
        first_install_only=True, maximum_age_seconds=120,
        freshness_clock='LOCAL_MONOTONIC_REQUEST_START_TO_CHECK',
        remote_epoch_provenance_only=True, resource_rules_unchanged=True,
        seq8_or_seq10_or_seq12_action_authorized=False, max_auto_retry=0, result_sync=False),
        'direct new seq14 continuation authority')
    fact = retained.read_record(CLOCK_FACT)
    protocol.retained.require_fields(fact, dict(
        state='CLOCK_DOMAIN_NEGATIVE_AGE_FALSE_STALE_HOLD_BEFORE_INSTALLATION', target=KEY,
        original_preparation_consumed=True, installation_or_submission_intent_created=False,
        solver_started=False), 'preserved original preinstall clock-domain hold')
    old = retained.context(KEY)
    original_hold = retained.load(old, 'prepare_disposition')
    protocol.retained.require_fields(original_hold, dict(
        state='HOLD_NEW_ROLE_SEPARATED_RIGHT_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', target_key=KEY,
        error_type='RuntimeError', error='account evidence expired before installation'),
        'original generic hold remains unchanged')
    original_intent = retained.load(old, 'preparation_intent')
    protocol.retained.require_fields(original_intent, dict(
        state='CONSUMED_BEFORE_NEW_ROLE_SEPARATED_RIGHT_SESSION', target_key=KEY,
        scientific_execution=False), 'old preparation remains consumed')
    if any(Path(str(old['base']) + '.' + label + '.json').exists()
            for label in ('installation', 'prepared', 'submission_intent', 'submission_result', 'receipt')):
        raise RuntimeError('old seq14 progressed beyond documented preinstall hold; no continuation')
    return manifest


def timed_account(c, session, node):
    started = time.monotonic()
    facts = request(c, session, 'account_' + node, ACCOUNT_SOURCE, node, '-1', node=node)
    finished = time.monotonic()
    save(c, 'account_' + node + '_local_clock', dict(
        clock='LOCAL_MONOTONIC', request_start_monotonic=started,
        response_retained_monotonic=finished, request_elapsed_seconds=finished-started,
        remote_capture_epoch_provenance_only=facts.get('captured_at_epoch')))
    return facts, started


def require_account_fresh(c, starts, label):
    now = time.monotonic()
    ages = {node: now-start for node, start in starts.items()}
    report = dict(clock='LOCAL_MONOTONIC_REQUEST_START_TO_CHECK', maximum_age_seconds=MAX_AGE_SECONDS,
        checked_monotonic=now, request_start_monotonic=starts, conservative_age_seconds=ages)
    save(c, label + '_local_freshness', report)
    if set(starts) != set(NODES) or any(not 0 <= age <= MAX_AGE_SECONDS for age in ages.values()):
        raise RuntimeError('local monotonic account evidence expired ' + label)
    return report


def prepare(c):
    require_reviews(c); manifest = definition(c); require_unattempted(c)
    if Path(str(c['base']) + '.preparation_intent.json').exists(): raise RuntimeError('new right preparation consumed; no replay')
    run_id = c['target']['run_prefix'] + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    if run_id == retained.load(retained.context(KEY), 'preparation_intent')['run_id']:
        raise RuntimeError('a new unique run is required, not the consumed old preparation run')
    manifest['run_id'] = run_id
    members, wire = source_wire(manifest)
    save(c, 'preparation_intent', dict(state='CONSUMED_BEFORE_NEW_SEQ14_LOCAL_MONOTONIC_SESSION', target_key=c['key'], run_id=run_id,
        members=members, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), scientific_execution=False)); save(c, 'manifest', manifest)
    accounts, decisions, resources, ready, account_starts = {}, {}, {}, [], {}
    keys = {key: Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        pre = request(c, session, 'preinstall_target', TARGET_SOURCE, ROOT, c['target']['prefix'], c['snapshot'], '0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:
            raise RuntimeError('new right coordinate-family occupied/incomplete')
        for node in NODES:
            facts, account_starts[node] = timed_account(c, session, node)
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
        require_account_fresh(c, account_starts, 'before_installation')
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
        require_account_fresh(c, account_starts, 'before_singleton_preparation')
    if not ready: raise RuntimeError('no measured12physical/24logical/96GiB/13lock candidate; actual unattempted')
    node = ready[0]
    prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=c['key'], run_id=run_id, prefix=c['target']['prefix'],
        interval=c['target']['interval'], signature=c['signature'], command=phase_command(c, run_id), allowed_nodes=[node],
        source_members=members, complete_account_nodes=list(NODES), candidate_node_accounts=decisions, resource_facts={node: resources[node]},
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER, prepared_at_epoch=time.time(), prepared_at_monotonic=time.monotonic(),
        account_request_start_monotonic=account_starts, freshness_clock='LOCAL_MONOTONIC_REQUEST_START_TO_CHECK',
        scientific_acceptance=False)
    save(c, 'prepared', prepared); return prepared



def submission_argv(c, prepared):
    protocol.retained.require_fields(prepared, dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=c['key'],
        signature=c['signature'], prefix=c['target']['prefix'], interval=c['target']['interval'], complete_account_nodes=list(NODES),
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=STARTUP_ORDER), 'fresh new right lower preparation')
    if c != context() or prepared.get('freshness_clock') != 'LOCAL_MONOTONIC_REQUEST_START_TO_CHECK':
        raise RuntimeError('new singleton local-monotonic preparation required')
    nodes = prepared.get('allowed_nodes', [])
    if (re.fullmatch(c['target']['run_prefix'] + r'\d{8}T\d{6}Z', prepared.get('run_id', '')) is None or len(nodes) != 1 or nodes[0] not in NODES
            or nodes[0] in RETAINED_UNKNOWN_NODES or prepared.get('command') != phase_command(c, prepared['run_id'])
            or not 0 <= time.monotonic() - prepared.get('prepared_at_monotonic', 0) <= MAX_AGE_SECONDS):
        raise RuntimeError('fresh new right singleton command/node required')
    reservations = reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations) >= 6: raise RuntimeError('right node reserved or six-interval limit')
    return [records.CLI, 'submit', '--description', 'V10k new seq14 local-monotonic continuation', '--cmd', prepared['command'], '--cwd', ROOT,
        '--signature', c['signature'], '--project', 'sensing-compressibility', '--cpu', '12', '--ram-mb', '65536', '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', nodes[0]]



def submit(c):
    require_reviews(c); definition(c); require_unattempted(c); prepared = load(c, 'prepared'); argv = submission_argv(c, prepared)
    save(c, 'submission_intent', dict(state='SOLE_NEW_SEQ14_LOCAL_MONOTONIC_CONSUMED_BEFORE_CLI', argv=argv, prepared=prepared, result_sync=False))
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
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare','submit'))
    args = parser.parse_args(argv); c = context(); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        report = prepare(c) if args.phase == 'prepare' else submit(c); code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_SEQ14_LOCAL_MONOTONIC_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',
            target_key=KEY, error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    save(c, args.phase + '_disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())

