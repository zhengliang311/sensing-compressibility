"""One fixed, read-only normal observation of the still-unobserved peer 19395.

The earlier two-job observation is consumed. Only its reviewed key Session and
original transport are reused; its observation functions are never called.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KeyObservationSession,
    transport,
)

ROOT = Path(__file__).resolve().parents[2]
SCOPE_PATH = ROOT / 'logs/stage1_v10k_seq17_job19395_small_observation_scope_preparation_20261011_r1.json'
INTENT_PATH = ROOT / 'logs/sensing_stage1_scheduler_key_peer19395_normal_20261015_r1.intent.json'
OUTPUT_PATH = ROOT / 'logs/sensing_stage1_scheduler_key_peer19395_normal_20261015_r1.json'
RUN_ID = 'seq17_09500000_09625000_r2_slurm_20261010T180931Z'
PREFIX = 'all4_w10_09500000_09625000_recert_r2'
PASSWORD_ENVIRONMENTS = ('GPU2_PASSWORD', 'GPU1_PASSWORD', 'LINUX311_PASSWORD', 'HPC_PASSWORD')


def observe_peer(session_factory):
    report = dict(
        state='CONFIRMED_19395_NORMAL_OBSERVATION_PENDING', capture_complete=False,
        jobs=[], scientific_execution=False, scientific_acceptance=False,
    )
    code = 2
    try:
        remote = json.loads(SCOPE_PATH.read_text(encoding='utf-8'))['remote_source']
        with session_factory() as session:
            report['selected_gateway'] = session.selected_gateway
            reply = session.login(transport.python_command(
                remote, 'normal', environment={'PYTHONDONTWRITEBYTECODE': '1'},
            ))
            item = dict(
                job_id='19395', source_scope=str(SCOPE_PATH.relative_to(ROOT)),
                remote_returncode=reply.returncode, remote_stdout=reply.stdout,
                remote_stderr=reply.stderr,
            )
            report['jobs'].append(item)
            if reply.returncode != 0:
                raise RuntimeError('19395 normal remote request failed')
            observed = json.loads(reply.stdout)
            item['observation'] = observed
            expected = dict(
                job_id='19395', node='node005', sequence=17, phase='normal',
                run_id=RUN_ID, prefix=PREFIX, host='zndx', user='zhengliang01',
                uid=1004, gid=1008, capture_complete=True,
            )
            if any(observed.get(name) != value for name, value in expected.items()):
                raise RuntimeError('19395 normal capture identity or completeness differs')
            receipt = observed.get('receipt') or {}
            if (receipt.get('slurm_job_id'), receipt.get('node'), receipt.get('sequence'),
                    receipt.get('run_id'), receipt.get('prefix'), receipt.get('interval')) != (
                    '19395', 'node005', 17, RUN_ID, PREFIX, [0.95, 0.9625]):
                raise RuntimeError('19395 receipt identity or interval differs')
            report.update(
                state='CONFIRMED_19395_NORMAL_CAPTURED_NOT_SCIENTIFIC_ACCEPTANCE',
                capture_complete=True,
            )
            code = 0
    except Exception as exc:
        report.update(
            state='HOLD_19395_INCOMPLETE_NORMAL_OBSERVATION_NO_RECONNECT',
            error_type=type(exc).__name__, error=str(exc),
        )
    report['local_finished_at_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return report, code


def run_once(identity_files, *, session_factory=None):
    """The fixed intent/output pair cannot be changed by the command line."""
    if Path.cwd().resolve() != ROOT:
        raise RuntimeError('fixed project cwd differs')
    try:
        with INTENT_PATH.open('x', encoding='utf-8') as stream:
            json.dump(dict(
                state='CONSUMED_BEFORE_SESSION',
                scope='CONFIRMED_19395_PEER_NORMAL_OBSERVATION_ONLY',
                job_order=['19395'], output_path=str(OUTPUT_PATH),
                created_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                scientific_execution=False,
            ), stream, sort_keys=True)
            stream.write('\n')
    except FileExistsError:
        return dict(
            state='HOLD_ALREADY_CONSUMED_NO_SESSION', intent_path=str(INTENT_PATH),
            scientific_execution=False, scientific_acceptance=False,
        ), 2
    # Reserve both fixed files before authentication, including an occupied output.
    with OUTPUT_PATH.open('x', encoding='utf-8') as stream:
        factory = session_factory or (lambda: KeyObservationSession(identity_files))
        report, code = observe_peer(factory)
        json.dump(report, stream, sort_keys=True, ensure_ascii=True)
        stream.write('\n')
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
        print(json.dumps(dict(
            state='HOLD_LOCAL_PEER_CONTROL_TASK_ERROR_NO_REPLAY',
            error_type=type(exc).__name__, error=str(exc),
            scientific_execution=False, scientific_acceptance=False,
        ), sort_keys=True))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
