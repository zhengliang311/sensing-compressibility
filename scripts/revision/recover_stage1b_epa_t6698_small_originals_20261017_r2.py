"""Human-authorized recovery of the same five EPA JSONs, without replaying r1."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KeyObservationSession, PASSWORD_ENVIRONMENTS,
)
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import pull_hpc_files_nonoverwriting as pull

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/stage1b_epa_t6698_boundary_human_recovery_20261017_r2'
PRIOR = ROOT / 'logs/stage1b_epa_t6698_boundary_readback_20261017_r1.metadata_result.json'
REMOTE = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_epa_california_calendar_boundary_20261017_r1'
DESTINATION = 'logs/stage1b_epa_t6698_boundary_originals_20261017_r1'
RELATIVES = ('complete.json', 'full_training/manifest.json',
             'train2018_hold2019/manifest.json', 'train2018_2019_hold2020/manifest.json',
             'train2018_2020_hold2021/manifest.json')
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node005',1004,1008):
    raise RuntimeError('EPA recovery node/account differs')
records=json.loads(sys.argv[1]);result=[]
for record in records:
    path=pathlib.Path(record['remote_path'])
    if path.stat().st_size!=record['bytes'] or record['bytes']>65536:
        raise RuntimeError('EPA original byte size differs from retained metadata')
    raw=path.read_bytes()
    result.append(dict(relative=record['relative'],data_base64=base64.b64encode(raw).decode('ascii')))
print(json.dumps(dict(task_id='t6698',node='node005',uid=1004,gid=1008,
    files=result,arrays_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def specifications():
    prior = json.loads(PRIOR.read_text(encoding='utf-8'))
    if prior['returncode'] != 0 or prior['stderr']:
        raise RuntimeError('prior original metadata was not successful')
    observed = json.loads(prior['stdout'])
    if (observed['task_id'], observed['node'], observed['original_exit_code'],
        observed['original_exit_identity_matches']) != ('t6698', 'node005', 0, True):
        raise RuntimeError('prior original exit identity differs')
    records = observed['files']
    if tuple(record['relative'] for record in records) != RELATIVES:
        raise RuntimeError('fixed five-file scope differs')
    for record in records:
        if record['remote_path'] != REMOTE + '/' + record['relative']:
            raise RuntimeError('original source namespace differs')
    specs = [pull.make_spec(remote_path=record['remote_path'],
                           local_path=DESTINATION + '/' + record['relative'].replace('/', '__'),
                           expected_sha256=record['sha256'], expected_bytes=record['bytes'],
                           repo_root=ROOT, origin='human-authorized same-destination EPA recovery')
             for record in records]
    return records, specs


def decode_originals(observed, records):
    if (observed.get('task_id'), observed.get('node'), observed.get('uid'),
        observed.get('gid'), observed.get('arrays_read')) != ('t6698', 'node005', 1004, 1008, False):
        raise RuntimeError('recovered original node/task/scope differs')
    files = observed.get('files', [])
    if [item['relative'] for item in files] != [item['relative'] for item in records]:
        raise RuntimeError('recovered original file coverage differs')
    decoded = []
    for item, record in zip(files, records):
        raw = base64.b64decode(item['data_base64'], validate=True)
        if len(raw) != record['bytes'] or hashlib.sha256(raw).hexdigest() != record['sha256']:
            raise RuntimeError('recovered original bytes differ from retained original metadata')
        decoded.append(raw)
    return decoded


def main():
    report = dict(state='EPA_HUMAN_RECOVERY_PENDING', scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical cwd required')
        records, specs = specifications()
        pending = [(record, spec) for record, spec in zip(records, specs)
                   if pull.local_target_state(spec) == 'missing']
        save('intent', dict(state='HUMAN_AUTHORIZED_RECOVERY_CONSUMED_BEFORE_SESSION',
             authority='human explicitly requested re-collection after interruption',
             original_destination=DESTINATION, fixed_files=5, pending_files=len(pending),
             original_r1_readback_remains_consumed=True, scientific_rerun=False))
        if pending:
            keys = {label: Path(r'C:\Users\Liang\.ssh\id_ed25519')
                    for label in ('GPU2', 'GPU1', '311linux', 'HPC')}
            with KeyObservationSession(keys) as connection:
                reply = connection.node('node005', transport.python_command(SOURCE,
                    json.dumps([record for record, _ in pending]),
                    environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=45)
                save('result', dict(selected_gateway=connection.selected_gateway,
                     stdout=reply.stdout, stderr=reply.stderr, returncode=reply.returncode))
                if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
                    raise RuntimeError('EPA recovery incomplete; stop all remote action this run')
                raw_files = decode_originals(json.loads(reply.stdout), [record for record, _ in pending])
                for (_, spec), raw in zip(pending, raw_files):
                    temp = pull.create_owned_temp(spec.local_path, ROOT)
                    try:
                        with temp.open('wb') as stream:
                            stream.write(raw)
                        pull.verify_download(temp, spec, len(raw))
                        pull.install_exclusively(temp, spec, ROOT)
                    finally:
                        temp.unlink(missing_ok=True)
                report['selected_gateway'] = connection.selected_gateway
        report.update(state='EPA_ORIGINAL_FIVE_SMALL_JSONS_COPIED_BYTE_VERIFIED_ONLY',
                      task_id='t6698', files=5, bytes=sum(item['bytes'] for item in records),
                      destination=DESTINATION, scientific_rerun=False,
                      sftp_request=False, remote_requests=int(bool(pending)),
                      arrays_or_predictions_or_future_payloads_copied=False)
        code = 0
    except Exception as exc:
        report.update(state='HOLD_EPA_HUMAN_RECOVERY_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
