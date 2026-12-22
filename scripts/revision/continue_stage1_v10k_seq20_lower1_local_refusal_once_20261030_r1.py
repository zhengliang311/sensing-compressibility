"""One human-authorized same-run continuation after the proven local state refusal.

The operator needs tool-approved write access to the original Scheduleurm state.
No ACL, configuration, source installation, numerical setting or route is changed.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_four_closure_verifiedfirst_once_20261030_r1 as original

BASE = original.LOCAL / 'logs/stage1_v10k_seq20_lower1_local_refusal_continuation_20261030_r1'
RUN = 'seq20_lower1_verifiedfirst_10062500_10093750_r3_scheduleurm_20261030T122828Z'
KEY = 'seq20_lower1'
MEMBERS = [dict(name=original.WORKER, bytes=14963), dict(name='configs/target.json', bytes=5462)]
PROOF = 'logs/stage1_v10k_seq20_lower1_local_refusal_independent_qualification_20261030_r1.json'


def path(label):
    return Path(str(BASE) + '.' + label + '.json')


def save(label, value):
    original.save(dict(base=BASE), label, value)


def validate_refusal(result, proof):
    trace = result.get('stderr', '')
    last = trace.splitlines()[-1] if trace else ''
    required = ('line 92, in cmd_submit', 'with deps.state_lock():', 'line 72, in _ensure_lock_file', 'path.touch()')
    evidence = proof.get('canonical_queue_and_archive_read_only_reconciliation', {})
    if (result.get('returncode') != 1 or result.get('uncertain') is not False or result.get('stdout') != ''
            or any(value not in trace for value in required)
            or not last.startswith('PermissionError: [Errno 13] Permission denied:')
            or str(original.records.STATE / '.lock') not in last.replace('\\\\', '\\')
            or proof.get('state') != 'PASS_CONFIRMED_LOCAL_STATE_ACCESS_REFUSAL_BEFORE_TASK_CREATION'
            or proof.get('independent') != 'PASS' or proof.get('target_key') != KEY or proof.get('run_id') != RUN
            or proof.get('canonical_state') != original.records.STATE.as_posix()
            or proof.get('signature') != original.context(KEY)['signature']
            or evidence.get('new_signature_matches') != 0 or evidence.get('new_run_id_matches') != 0
            or evidence.get('task_created_by_this_invocation') is not False):
        raise RuntimeError('only the confirmed original pre-creation .lock refusal may continue')


def require_no_task(c):
    if Path(str(c['base']) + '.receipt.json').exists():
        raise RuntimeError('original canonical receipt already exists; no continuation')
    def matches(row):
        return row.get('signature') == c['signature'] or c['coordinate'] in (row.get('cmd') or '')
    if any(matches(row) for row in original.records.queue_tasks()):
        raise RuntimeError('original target current queue identity exists')
    with (original.records.STATE / 'queue_archive.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            if (c['coordinate'] in line or c['signature'] in line) and matches(json.loads(line)):
                raise RuntimeError('original target archived queue identity exists')


def bound_original():
    c = original.context(KEY)
    config = original.validate_local_target(c)
    original.require_release_order(c)
    manifest, intent, installation, prepared, refused, disposition = [original.load(c, label) for label in
        ('manifest', 'preparation_intent', 'installation', 'prepared', 'submission_intent', 'submit_disposition')]
    proof = json.loads((original.LOCAL / PROOF).read_text(encoding='utf-8'))
    validate_refusal(original.load(c, 'submission_result'), proof)
    if (manifest != dict(config, run_id=RUN) or intent.get('target_key') != KEY or intent.get('run_id') != RUN
            or intent.get('members') != MEMBERS or installation.get('returncode') != 0 or installation.get('stderr') != ''
            or json.loads(installation['stdout']) != dict(state='NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY',
                members=MEMBERS, first_copy_bytes_compared=True, scientific_execution=False)
            or prepared.get('state') != 'NEW_TARGET_PREPARED_NOT_SUBMITTED' or prepared.get('run_id') != RUN
            or prepared.get('target_key') != KEY or prepared.get('source_members') != MEMBERS
            or prepared.get('command') != original.phase_command(c, RUN)
            or refused.get('state') != 'SOLE_NEW_TARGET_CONSUMED_BEFORE_CLI' or refused.get('prepared') != prepared
            or refused.get('argv', [])[:2] != [original.records.CLI, 'submit']
            or disposition.get('state') != 'HOLD_NEW_TARGET_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY'
            or disposition.get('target_key') != KEY):
        raise RuntimeError('original installed run, two members or refusal lineage differs')
    argv = refused['argv']
    for option, value in (('--signature', c['signature']), ('--cmd', prepared['command']),
            ('--cwd', original.ROOT), ('--allowed-node', prepared['allowed_nodes'][0])):
        if argv[argv.index(option) + 1] != value:
            raise RuntimeError('original refused CLI identity differs')
    require_no_task(c)
    return c


def held(reason):
    return dict(state='SEQ20_LOWER1_LINKED_ADMISSION_HOLD_ACTUAL_UNATTEMPTED', target_key=KEY, run_id=RUN,
        reason=reason, source_reinstalled_or_rehashed=False, scientific_execution=False,
        selected_requests_complete=True, no_later_remote_or_cli=True)


def fresh_prepare(c):
    linked = dict(c, base=BASE)
    save('preparation_intent', dict(state='SAME_RUN_FRESH_ADMISSION_CONSUMED_BEFORE_SESSION', target_key=KEY,
        run_id=RUN, original_refusal=PROOF, installed_members=MEMBERS, new_installation=False))
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    request = original.request
    with original.access.KeyObservationSession(keys) as session:
        pre = request(linked, session, 'target_before', original.TARGET_SOURCE,
            original.ROOT, c['target']['prefix'], c['snapshot'], '1')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:
            raise RuntimeError('same-run coordinate family occupied/incomplete')
        for node in original.NODES:
            facts = request(linked, session, 'account_' + node, original.ACCOUNT_SOURCE, node, '-1', node=node)
            original.access.passive_account_bound_summary(facts); accounts[node] = facts
        current = original.admission.current_records(); save('scheduler_after_account', current)
        reservations = original.reservation_snapshot(); save('long_spectrum_reservations_after_account', reservations)
        blocked = original.reserved_nodes(reservations)
        for node in original.NODES:
            decision = original.admission.classify_node(node, [row for row in current if row['node'] == node], accounts[node])
            if node in blocked or len(reservations) >= 6:
                decision.update(eligible=False, reason='NODE_RESERVED_OR_SIX_INTERVAL_LIMIT', exit_items=[])
            if decision['eligible'] and decision['exit_items']:
                items = [{key: row[key] for key in ('id', 'exit_status_path', 'exit_status_token')} for row in decision['exit_items']]
                exits = request(linked, session, 'original_exits_' + node, original.admission.EXIT_SOURCE, node, json.dumps(items), node=node)
                if not original.admission.exits_eligible(node, items, exits):
                    decision.update(eligible=False, reason='UNKNOWN_ORIGINAL_EXIT_EXCLUDED')
            decisions[node] = decision
        after = original.admission.current_records(); save('scheduler_after_exits', after)
        for node in original.admission.changed_nodes(current, after):
            decisions[node].update(eligible=False, reason='ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT')
        save('node_account_decisions', dict(nodes=decisions, retained_unknown_nodes=list(original.RETAINED_UNKNOWN_NODES)))
        if not any(row['eligible'] for row in decisions.values()):
            return held('No fresh complete-account/reservation candidate')
        if any(not 0 <= time.time() - row['captured_at_epoch'] <= 120 for row in accounts.values()):
            return held('Complete account evidence expired before fresh resources')
        for node in original.NODES:
            if not decisions[node]['eligible']:
                continue
            facts = request(linked, session, 'fresh_resources_' + node, original.NODE_SOURCE,
                original.ROOT, node, c['snapshot'], RUN, original.WORKER, KEY, json.dumps(MEMBERS), '1', node=node)
            if (facts.get('node') != node or facts.get('dependencies_visible') is not True
                    or facts.get('scientific_execution') is not False or facts.get('accepted_assets_rehashed') is not False):
                raise RuntimeError('same installed source/runtime visibility scope differs')
            if facts.get('state') == 'NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY':
                ready.append(node); resources[node] = facts['facts']
            elif facts.get('state') != 'NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY':
                raise RuntimeError('fresh measured resource disposition differs')
        post = request(linked, session, 'target_after', original.TARGET_SOURCE,
            original.ROOT, c['target']['prefix'], c['snapshot'], '1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True:
            raise RuntimeError('post-admission coordinate family occupied/incomplete')
        final = original.admission.current_records(); save('scheduler_at_final', final)
        reservations = original.reservation_snapshot(); save('long_spectrum_reservations_at_final', reservations)
        blocked = original.admission.changed_nodes(current, final) | original.reserved_nodes(reservations)
        legacy = {'RUNNING', 'COMPLETING', 'CONFIGURING', 'RESIZING', 'SUSPENDED'}
        ready = [node for node in ready if node not in blocked and len(reservations) < 6 and not any(
            row['user'] in original.OWN_LEGACY_USERS and row['state'] in legacy
            and original.access.legacy_contains_node(row['nodes'], node) for row in post['queue'])]
        save('final_node_decisions', dict(ready=ready, blocked_nodes=sorted(blocked)))
        if any(not 0 <= time.time() - row['captured_at_epoch'] <= 120 for row in accounts.values()):
            return held('Complete account evidence expired before singleton preparation')
    if not ready:
        return held('No original12physical/24logical/96GiB/13lock candidate')
    node = ready[0]
    prepared = dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=KEY, run_id=RUN,
        prefix=c['target']['prefix'], interval=c['target']['interval'], signature=c['signature'], command=original.phase_command(c, RUN),
        allowed_nodes=[node], source_members=MEMBERS, complete_account_nodes=list(original.NODES), candidate_node_accounts=decisions,
        resource_facts={node: resources[node]}, account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True,
        expected_count=None, startup_order=original.STARTUP_ORDER, prepared_at_epoch=time.time(), scientific_acceptance=False,
        linked_from_original_installed_manifest=True, original_refusal_preserved=True, source_reinstalled_or_rehashed=False)
    save('prepared', prepared)
    return prepared


def submit(c):
    bound_original()
    # Explicit new context: the mature sole-CLI implementation writes only new intent/results.
    receipt = original.submit(dict(c, base=BASE))
    original.save(c, 'receipt', receipt)
    return receipt


def run_once():
    c = bound_original()
    if any(path(label).exists() for label in ('run_intent', 'preparation_intent', 'submission_intent', 'receipt', 'disposition')):
        raise RuntimeError('this new same-run continuation identity is consumed; no replay')
    save('run_intent', dict(state='ONE_AUTHORIZED_SAME_RUN_CONTINUATION_CONSUMED_BEFORE_SESSION', target_key=KEY,
        run_id=RUN, original_refusal=PROOF, canonical_state=original.records.STATE.as_posix(), same_installed_members=MEMBERS,
        no_acl_config_state_route_or_science_change=True))
    prepared = fresh_prepare(c)
    return submit(c) if prepared.get('state') == 'NEW_TARGET_PREPARED_NOT_SUBMITTED' else prepared


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--execute', action='store_true'); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='SEQ20_LOWER1_CONTINUATION_PREPARED_ONLY', run_id=RUN, remote_requests=0))); return 0
    code = 2
    try:
        if Path.cwd().resolve() != original.LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        report = run_once(); code = 0
    except Exception as exc:
        report = dict(state='HOLD_SEQ20_LOWER1_CONTINUATION_NO_LATER_REMOTE_CLI_OR_REPLAY', target_key=KEY,
            run_id=RUN, error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__':
    raise SystemExit(main())
