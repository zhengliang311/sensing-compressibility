"""Recover only the nine original small terminal files of Stage1 job 19391.

This fixed scheduler controller performs audit readback, not scientific result
analysis or acceptance. Its consumed identity and destinations cannot be changed
from the CLI. Authentication and copied-byte verification reuse existing code.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path, PurePosixPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KeyObservationSession, PASSWORD_ENVIRONMENTS,
)
import pull_hpc_files_nonoverwriting as pull


ROOT = Path(__file__).resolve().parents[2]
SCOPE = 'logs/stage1_v10k_seq15_19391_terminal_readback_scope_20261015_r1.json'
INTENT = 'logs/stage1_v10k_seq15_19391_terminal_readback_20261015_r1.intent.json'
REPORT = 'logs/sensing_stage1_seq15_19391_terminal_readback_20261015_r1.json'
METADATA = 'logs/sensing_stage1_seq15_19391_terminal_readback_metadata_result_20261015_r1.json'
DESTINATION = 'logs/stage1_v10k_seq15_19391_terminal_20261015_r1'
JOB = '19391'
NODE = 'node004'
RUN = 'seq15_08000000_08125000_r2_slurm_20261010T170942Z'
PREFIX = 'all4_w10_08000000_08125000_recert_r2'
INTERVAL = [0.8, 0.8125]
REMOTE_ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
RUN_DIRECTORY = REMOTE_ROOT / '.slurm_runs/stage1_v10k' / RUN
CANONICAL = REMOTE_ROOT / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2' / PREFIX
FILES = (
    (str(RUN_DIRECTORY / 'exit.json'), 'run_exit.json'),
    (str(RUN_DIRECTORY / 'published.json'), 'run_published.json'),
    (str(RUN_DIRECTORY / 'solver.stdout.log'), 'run_solver.stdout.log'),
    (str(RUN_DIRECTORY / 'solver.stderr.log'), 'run_solver.stderr.log'),
    (str(REMOTE_ROOT / '.slurm_claims/stage1_v10k' / PREFIX / 'complete.json'), 'claim_complete.json'),
    (str(CANONICAL) + '.json', PREFIX + '.json'),
    (str(CANONICAL) + '.time.txt', PREFIX + '.time.txt'),
    (str(REMOTE_ROOT / 'logs' / f'{RUN}_{JOB}.out'), 'slurm_stdout.log'),
    (str(REMOTE_ROOT / 'logs' / f'{RUN}_{JOB}.err'), 'slurm_stderr.log'),
)


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def validate_inventory(inventory):
    identity = (inventory.get('job_id'), inventory.get('node'), inventory.get('sequence'),
                inventory.get('run_id'), inventory.get('prefix'), inventory.get('interval'))
    if identity != (JOB, NODE, 15, RUN, PREFIX, INTERVAL):
        raise RuntimeError('new19391 terminal inventory identity differs')
    if (inventory.get('host'), inventory.get('uid'), inventory.get('gid')) != ('zndx', 1004, 1008):
        raise RuntimeError('new19391 terminal host/account differs')
    files = inventory['files']
    if tuple((item['remote_path'], item['local_name']) for item in files) != FILES:
        raise RuntimeError('new19391 terminal nine-file scope differs')
    sizes = [item['expected_bytes'] for item in files]
    if any(type(size) is not int or not 0 <= size <= 65536 for size in sizes):
        raise RuntimeError('new19391 terminal per-file size limit exceeded')
    if sum(sizes) > 262144 or inventory.get('total_bytes') != sum(sizes):
        raise RuntimeError('new19391 terminal aggregate size differs or exceeds limit')
    if inventory.get('scientific_execution') is not False or inventory.get('payload_or_npz_content_reads') is not False:
        raise RuntimeError('new19391 terminal inventory exceeds readback-only scope')


def run_once(identity_files, *, session_factory=None):
    """Consume the sole fixed identity before opening any authenticated Session."""
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError('run this fixed controller from the project root')
    try:
        with (ROOT / INTENT).open('x', encoding='utf-8') as stream:
            json.dump({
                'state': 'CONSUMED_BEFORE_SESSION', 'job_id': JOB, 'node': NODE,
                'sequence': 15, 'run_id': RUN, 'prefix': PREFIX, 'interval': INTERVAL,
                'scope': SCOPE, 'destination': DESTINATION, 'created_at_utc': utc_now(),
                'scientific_execution': False, 'scientific_acceptance': False,
            }, stream, sort_keys=True)
            stream.write('\n')
    except FileExistsError:
        return {'state': 'HOLD_ALREADY_CONSUMED_NO_SESSION', 'intent_path': INTENT,
                'scientific_execution': False, 'scientific_acceptance': False}, 2

    report = dict(state='NEW19391_TERMINAL_READBACK_PENDING', capture_complete=False,
                  job_id=JOB, node=NODE, sequence=15, run_id=RUN, prefix=PREFIX,
                  interval=INTERVAL, scientific_execution=False, scientific_acceptance=False,
                  payload_or_npz_content_reads=False, local_overwrite_performed=False)
    code = 2
    # Both output identities are exclusive and reserved before authentication.
    with (ROOT / REPORT).open('x', encoding='utf-8') as report_stream:
        try:
            if (ROOT / DESTINATION).exists():
                raise RuntimeError('new19391 terminal destination is occupied')
            scope = json.loads((ROOT / SCOPE).read_text(encoding='utf-8'))
            if (scope['job_id'], scope['node'], scope['sequence'], scope['run_id'],
                    scope['prefix'], scope['interval'], scope['per_file_limit'], scope['aggregate_limit']) != (
                    JOB, NODE, 15, RUN, PREFIX, INTERVAL, 65536, 262144):
                raise RuntimeError('new19391 terminal preparation identity differs')
            with (ROOT / METADATA).open('x', encoding='utf-8') as metadata_stream:
                factory = session_factory or (lambda: KeyObservationSession(identity_files))
                with factory() as session:
                    report['selected_gateway'] = session.selected_gateway
                    reply = session.login(transport.python_command(
                        scope['remote_source'], environment={'PYTHONDONTWRITEBYTECODE': '1'},
                    ))
                    retained = dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr)
                    json.dump(retained, metadata_stream, sort_keys=True, ensure_ascii=True)
                    metadata_stream.write('\n')
                    metadata_stream.flush()
                    report['metadata_result_path'] = METADATA
                    if reply.returncode != 0 or reply.stderr:
                        raise RuntimeError('new19391 terminal metadata capture incomplete')
                    inventory = json.loads(reply.stdout)
                    validate_inventory(inventory)
                    report['copy_inventory'] = dict(inventory, local_directory=DESTINATION)
                    specs = [pull.make_spec(
                        remote_path=item['remote_path'], local_path=DESTINATION + '/' + item['local_name'],
                        expected_sha256=item['expected_sha256'], expected_bytes=item['expected_bytes'],
                        repo_root=ROOT, origin='new19391terminal',
                    ) for item in inventory['files']]
                    sftp = session.hpc.open_sftp()
                    try:
                        observed = pull.remote_preflight(sftp, specs)
                        pull.pull_pending(sftp, specs, observed, ROOT)
                    finally:
                        sftp.close()
                    report['copy_inventory'].update(copied_byte_verified=True, local_overwrite_performed=False)
                    report.update(state='NEW19391_NINE_SMALL_FILES_COPIED_BYTE_VERIFIED_NOT_ACCEPTED',
                                  capture_complete=True)
                    code = 0
        except Exception as exc:
            report.update(state='HOLD_NEW19391_TERMINAL_READBACK_INCOMPLETE_NO_RECONNECT',
                          error_type=type(exc).__name__, error=str(exc))
        report['local_finished_at_utc'] = utc_now()
        json.dump(report, report_stream, sort_keys=True, ensure_ascii=True)
        report_stream.write('\n')
    return report, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu2-identity-file', type=Path, required=True)
    parser.add_argument('--gpu1-identity-file', type=Path, required=True)
    parser.add_argument('--linux311-identity-file', type=Path, required=True)
    parser.add_argument('--hpc-identity-file', type=Path, required=True)
    code = 2
    try:
        args = parser.parse_args(argv)
        report, code = run_once({
            'GPU2': args.gpu2_identity_file, 'GPU1': args.gpu1_identity_file,
            '311linux': args.linux311_identity_file, 'HPC': args.hpc_identity_file,
        })
        print(json.dumps(report, sort_keys=True, ensure_ascii=True))
    except Exception as exc:
        print(json.dumps({'state': 'HOLD_LOCAL_CONTROL_TASK_ERROR_NO_REPLAY',
                          'error_type': type(exc).__name__, 'error': str(exc),
                          'scientific_execution': False, 'scientific_acceptance': False}, sort_keys=True))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
