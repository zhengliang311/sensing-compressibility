"""Verify the three exact second-wave EPA originals on one compute node."""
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
import readback_stage2_epa_matched_placement_random_second_wave_once_20261115_r1 as originals


NAME = 'stage2_epa_matched_placement_random_second_wave_verification_20261115_r1'
LOCAL, access, protocol = pilot.LOCAL, pilot.access, pilot.protocol
BASE = LOCAL / ('logs/' + NAME)
SOURCE = NAME + '.py'
SNAPSHOT = pilot.worker.ROOT / 'code_snapshots' / NAME
TASKS = ['t30963', 't30964', 't30965']
NODE = 'node003'
REVIEW = 'logs/' + NAME + '_independent_review.json'
FIRST_ACCEPTANCE = 'logs/stage2_epa_matched_placement_random_first_wave_verification_20261115_r1.accepted.json'
SERVER_PASS = 'EPA_MATCHED_PLACEMENT_RANDOM_SECOND_WAVE_SERVER_VERIFICATION_PASSED'
ACCEPTED = 'EPA_MATCHED_PLACEMENT_RANDOM_SECOND_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY'


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def retain(label, result, gateway):
    save(label, dict(selected_gateway=gateway, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode()) > 8192:
        raise RuntimeError('bounded selected request incomplete; stop without retry')
    return json.loads(result.stdout)


def bundle():
    review = pilot.read(REVIEW)
    if (review.get('independent') != 'PASS_THREE_SECOND_WAVE_ORIGINALS_SERVER_SCALARS_ONLY'
            or review.get('reviewed') != ['scripts/revision/' + Path(__file__).name, 'scripts/revision/' + SOURCE]
            or review.get('task_ids') != TASKS):
        raise RuntimeError('independent verification review missing')
    body = (LOCAL / 'scripts/revision' / SOURCE).read_bytes()
    ast.parse(body, filename=SOURCE, feature_version=(3, 10))
    inventory = [dict(name=SOURCE, bytes=len(body))]
    wire = json.dumps([dict(inventory[0], body_b64=base64.b64encode(body).decode('ascii'))]).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('verification source exceeds the existing installer bound')
    return inventory, wire


def original_evidence():
    first = pilot.read(FIRST_ACCEPTANCE)
    if (first.get('state') != 'EPA_MATCHED_PLACEMENT_RANDOM_FIRST_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY'
            or first.get('task_ids') != ['t30959', 't30960', 't30961', 't30962']
            or first.get('alias_owners_verified') is not True or first.get('common_raw_mask_verified') is not True):
        raise RuntimeError('original first-wave owner closure is required')
    terminal, expected = {}, {}
    for task in TASKS:
        path = originals.first_copy_path(task)
        value = json.loads(path.read_text(encoding='utf-8'))
        if (value.get('task_id') != task or value.get('first_copy_bytes_compared') is not True
                or value.get('original_exit_token_matches') is not True or value.get('original_exit_code') != 0
                or value.get('daily_arrays_or_ledger_bodies_read') is not False
                or value.get('scientific_acceptance') is not False
                or (value.get('case'), value.get('shard'), value.get('node')) != originals.TARGETS[task]):
            raise RuntimeError('all three exact original terminal/small copies are required')
        counts = value['summary_status_counts']
        if (set(counts) != {'computed', 'primary_reuse', 'exact_set_alias', 'unavailable'}
                or sum(counts.values()) != 121 or counts['primary_reuse'] != 0 or counts['unavailable'] != 0):
            raise RuntimeError('original random summary counts do not close')
        expected[task] = counts
        resource = value['resource_observations']
        elapsed = resource.get('original_backend_elapsed_s')
        if type(elapsed) not in (int, float) or not 0 < elapsed < 3600:
            raise RuntimeError('original backend duration not available or outside the allocation')
        terminal[task] = dict(resource, first_copy=path.relative_to(LOCAL).as_posix())
    return terminal, expected


def validate_report(report, counts):
    if (report.get('state') != SERVER_PASS or report.get('task_ids') != TASKS
            or report.get('summary_counts_by_task') != counts
            or (report.get('node'), report.get('uid'), report.get('gid')) != (NODE, 1004, 1008)
            or report.get('common_raw_mask_verified') is not True or report.get('alias_owners_verified') is not True
            or not all(report.get(flag) is False for flag in ('settled_loss_arrays_read', 'future_read', 'loss_values_returned'))):
        raise RuntimeError('server report does not close the three exact originals')


def execute():
    inventory, wire = bundle()
    terminal, counts = original_evidence()
    save('intent', dict(state='ONE_NEW_VERIFIER_INSTALL_THEN_ONE_NODE_REQUEST', node=NODE,
                        task_ids=TASKS, original_terminal=terminal, original_counts=counts))
    with access.KeyObservationSession(protocol.keys()) as session:
        install = access.transport.python_command(protocol.INSTALL, SNAPSHOT.as_posix(), json.dumps([SOURCE]),
            (pilot.worker.ROOT / 'data' / NAME).as_posix(), environment=pilot.ENV)
        stdin, stdout, stderr = session.hpc.exec_command(install, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(8193), 'random verifier install stdout'),
            access.transport.channel_text(stderr.read(8193), 'random verifier install stderr'), stdout.channel.recv_exit_status())
        if retain('installation_result', result, session.selected_gateway) != pilot.prepared(inventory):
            raise RuntimeError('new verifier installation response differs')
        command = 'cd ' + shlex.quote(pilot.worker.ROOT.as_posix()) + ' && exec ' + shlex.join(
            ['timeout', '90s', 'env', *[k + '=' + v for k, v in pilot.ENV.items()],
             pilot.worker.PYTHON.as_posix(), '-B', (SNAPSHOT / SOURCE).as_posix()])
        report = retain('server_result', session.node(NODE, command, timeout=100), session.selected_gateway)
    validate_report(report, counts)
    final = dict(report, state=ACCEPTED, first_copy_bytes_verified=True, original_terminal=terminal,
                 verification_node=NODE, scientific_inference_performed=False)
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
