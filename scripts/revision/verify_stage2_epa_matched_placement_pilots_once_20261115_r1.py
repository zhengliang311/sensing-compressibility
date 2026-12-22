"""Verify both existing EPA pilots on one compute node; retain only scalars."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_matched_placement_pilots_once_20261115_r1 as pilot


NAME = 'stage2_epa_matched_placement_pilot_verification_20261115_r1'
LOCAL, access, protocol = pilot.LOCAL, pilot.access, pilot.protocol
BASE = LOCAL / ('logs/' + NAME)
SNAPSHOT = pilot.worker.ROOT / 'code_snapshots' / NAME
OUTPUT = pilot.worker.ROOT / 'data' / NAME
MEMBERS = (NAME + '.py', 'stage2_epa_88101_matched_placement_merge_20261115_r1.py')
REVIEW = 'logs/' + NAME + '_independent_review.json'
CASE_TASKS = {'L1__full_training': 't30957', 'L2__full_training': 't30958'}
COMPUTED = {'L1__full_training': 30, 'L2__full_training': 20}
SERVER_PASS = 'EPA_MATCHED_PLACEMENT_PILOT_SERVER_VERIFICATION_PASSED'
ACCEPTED = 'EPA_MATCHED_PLACEMENT_BOTH_PILOTS_ACCEPTED_FOR_RANDOM_SCORING_ONLY'
NODE = 'node004'


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def retain(label, result, gateway, limit=8192):
    save(label, dict(selected_gateway=gateway, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode()) > limit:
        raise RuntimeError('bounded selected request incomplete; no further request or retry')
    return json.loads(result.stdout)


def bundle():
    review = pilot.read(REVIEW)
    if (review.get('independent') != 'PASS_BOTH_ORIGINAL_PILOTS_SERVER_SCALARS_ONLY'
            or review.get('reviewed') != ['scripts/revision/' + Path(__file__).name,
                                          *('scripts/revision/' + name for name in MEMBERS)]):
        raise RuntimeError('actual independent verification review missing')
    files = []
    for name in MEMBERS:
        body = (LOCAL / 'scripts/revision' / name).read_bytes()
        ast.parse(body, filename=name, feature_version=(3, 10))
        files.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(files).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new verifier sources exceed approved installer bound')
    return files, wire


def original_evidence():
    queue = pilot.records.exact_queue_records(CASE_TASKS.values())
    terminal = {}
    for case, task in CASE_TASKS.items():
        stem = str(pilot.BASE.relative_to(LOCAL)) + '.' + case
        copy = pilot.read(stem + '.first_copy.json')
        receipt = pilot.read(stem + '.receipt.json')
        row = queue[task]
        if (copy.get('task_id') != task or copy.get('first_copy_bytes_compared') is not True
                or copy.get('original_exit_code') != 0 or copy.get('original_exit_token_matches') is not True
                or copy.get('summary_status_counts', {}).get('computed') != COMPUTED[case]
                or receipt.get('task_id') != task or receipt.get('case') != case or receipt.get('shard') != 'deterministic'
                or row.get('status') != 'done' or row.get('exit_code') != 0 or row.get('node') != receipt.get('node')):
            raise RuntimeError('both exact original exits and small first-copies are required')
        elapsed = row['finished_at'] - row['started_at']
        if not 0 < elapsed < 3600:
            raise RuntimeError('original elapsed time disagrees with successful pilot')
        terminal[case] = dict(elapsed_s=elapsed, node=row['node'], task_id=task,
                              sampled_peak_ram_mib=row.get('peak_ram_mb') or None,
                              first_copy=stem + '.first_copy.json')
    return terminal


def validate_report(report):
    if (report.get('state') != SERVER_PASS or report.get('case_tasks') != CASE_TASKS
            or report.get('computed_counts') != COMPUTED or report.get('common_raw_mask_verified') is not True
            or report.get('alias_owners_verified') is not True or report.get('future_read') is not False
            or (report.get('node'), report.get('uid'), report.get('gid')) != (NODE, 1004, 1008)
            or report.get('original_primary_daily_task') != 't30919'
            or report.get('primary_source_metadata_bound') is not True
            or not all(report.get(flag) is False for flag in
                       ('prediction_recomputed', 'raw_truth_read', 'loss_values_returned', 'inference_or_selection'))):
        raise RuntimeError('server verification did not accept the two exact pilots')


def execute():
    files, wire = bundle()
    terminal = original_evidence()
    save('intent', dict(state='ONE_EXCLUSIVE_VERIFICATION_INSTALL_THEN_ONE_NODE_REQUEST', node=NODE,
                        case_tasks=CASE_TASKS, scientific_rescoring=False, terminal=terminal))
    inventory = [{k: r[k] for k in ('name', 'bytes')} for r in files]
    with access.KeyObservationSession(protocol.keys()) as session:
        install = access.transport.python_command(protocol.INSTALL, SNAPSHOT.as_posix(), json.dumps(MEMBERS),
                                                  OUTPUT.as_posix(), environment=pilot.ENV)
        stdin, stdout, stderr = session.hpc.exec_command(install, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(8193), 'verification install stdout'),
            access.transport.channel_text(stderr.read(8193), 'verification install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', result, session.selected_gateway)
        if installed != pilot.prepared(inventory):
            raise RuntimeError('verification source installation did not agree')
        command = 'cd ' + shlex.quote(pilot.worker.ROOT.as_posix()) + ' && exec ' + shlex.join(
            ['timeout', '90s', 'env', *[k + '=' + v for k, v in pilot.ENV.items()],
             pilot.worker.PYTHON.as_posix(), '-B', (SNAPSHOT / MEMBERS[0]).as_posix()])
        report = retain('server_result', session.node(NODE, command, timeout=100), session.selected_gateway)
    validate_report(report)
    final = dict(report, state=ACCEPTED, first_copy_bytes_verified=True,
                 terminal_resource_observations=terminal, verification_node=NODE,
                 pairwise_inference_performed=False, random_scoring_submitted=False)
    save('accepted', final)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true', required=True)
    parser.parse_args()
    try:
        print(json.dumps(execute(), sort_keys=True, allow_nan=False))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


if __name__ == '__main__':
    main()
