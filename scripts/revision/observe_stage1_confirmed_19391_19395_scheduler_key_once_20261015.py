"""One-shot, key-authenticated normal observation of the two confirmed jobs.

This is a scheduler control task, not a scientific submitter. It reuses the
accepted normal sources and the original transport's pins, Result and command
execution. The exclusive intent is consumed before any Session is constructed.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path
import sys
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport


targets = (
    ('logs/stage1_v10k_seq15_job19391_small_observation_scope_preparation_20261011_r1.json', '19391', 'node004', 15),
    ('logs/stage1_v10k_seq17_job19395_small_observation_scope_preparation_20261011_r1.json', '19395', 'node005', 17),
)
PASSWORD_ENVIRONMENTS = ('GPU2_PASSWORD', 'GPU1_PASSWORD', 'LINUX311_PASSWORD', 'HPC_PASSWORD')
KEY_LABELS = ('GPU2', 'GPU1', '311linux', 'HPC')


def connect_key_client(host, port, user, identity_file, *, label, sock=None):
    """Use the original negotiated-host pin before explicit key authentication."""
    try:
        identity_key = transport.paramiko.PKey.from_path(identity_file)
    except Exception as exc:
        # A local missing/encrypted/unusable key is an access prerequisite,
        # never a reason to try another gateway as a transport fallback.
        raise transport.paramiko.AuthenticationException(
            'explicit IdentityFile is unavailable or unusable'
        ) from exc
    client = transport.paramiko.SSHClient()
    client.set_missing_host_key_policy(transport.PinnedHostKeyPolicy(label))
    try:
        client.connect(
            host, port=port, username=user, pkey=identity_key,
            password=None, timeout=45, banner_timeout=45, auth_timeout=45,
            look_for_keys=False, allow_agent=False, sock=sock,
        )
    except Exception:
        client.close()
        raise
    return client


class KeyObservationSession(transport.Session):
    """Only authentication differs from the original fixed gateway Session."""

    def __init__(self, identity_files):
        if set(identity_files) != set(KEY_LABELS):
            raise ValueError('all four explicit IdentityFile paths are required')
        keys = {label: Path(identity_files[label]) for label in KEY_LABELS}
        for path in keys.values():
            if not path.is_absolute() or not path.is_file():
                raise ValueError('an explicit IdentityFile is absent or not absolute')
        hpc_host, hpc_port, hpc_user, _hpc_env = transport.HPC
        self.connection_attempts = []
        self.hpc = None
        for name, label, host, port, user, _password_env in transport.JUMP_GATEWAYS:
            gateway = None
            tunnel = None
            hpc = None
            phase = 'gateway_connection'
            try:
                gateway = connect_key_client(host, port, user, keys[name], label=label)
                gateway_transport = gateway.get_transport()
                if gateway_transport is None or not gateway_transport.is_active():
                    raise transport.paramiko.SSHException(f'{name} transport is inactive')
                gateway_transport.set_keepalive(30)
                phase = 'tunnel_open'
                tunnel = gateway_transport.open_channel(
                    'direct-tcpip', (hpc_host, hpc_port), ('127.0.0.1', 0), timeout=45,
                )
                phase = 'hpc_connection'
                hpc = connect_key_client(
                    hpc_host, hpc_port, hpc_user, keys['HPC'], label='hpc', sock=tunnel,
                )
                hpc_transport = hpc.get_transport()
                if hpc_transport is None or not hpc_transport.is_active():
                    raise transport.paramiko.SSHException('HPC transport is inactive')
                hpc_transport.set_keepalive(30)
            except Exception as exc:
                if hpc is not None:
                    hpc.close()
                if tunnel is not None:
                    tunnel.close()
                if gateway is not None:
                    gateway.close()
                terminal = isinstance(exc, (
                    transport.paramiko.AuthenticationException,
                    transport.paramiko.BadHostKeyException,
                    transport.TransportHostKeyMismatch,
                    transport.paramiko.ChannelException,
                ))
                unavailable = isinstance(exc, (OSError, EOFError, transport.paramiko.SSHException))
                self.connection_attempts.append({
                    'gateway': name, 'phase': phase, 'error_type': type(exc).__name__,
                    'outcome': 'STOP' if terminal or not unavailable else 'UNAVAILABLE',
                })
                if terminal or not unavailable:
                    raise
                continue
            self.gateway = gateway
            self.hpc = hpc
            self.selected_gateway = name
            self.connection_attempts.append({
                'gateway': name, 'phase': 'connected', 'error_type': '', 'outcome': 'CONNECTED',
            })
            return
        raise transport.JumpChainUnavailable(self.connection_attempts)


def observe_normal(session_factory: Callable):
    # The accepted consumer body is unchanged except its Session constructor.
    report={'state':'CONFIRMED_STAGE1_NORMAL_OBSERVATIONS_PENDING','capture_complete':False,'jobs':[],'scientific_execution':False,'scientific_acceptance':False};code=2
    try:
        with session_factory() as session:
            report['selected_gateway']=session.selected_gateway
            for scope_path,job,node,sequence in targets:
                remote=json.loads(Path(scope_path).read_text(encoding='utf-8'))['remote_source']
                reply=session.login(transport.python_command(remote,'normal',environment={'PYTHONDONTWRITEBYTECODE':'1'}))
                item={'job_id':job,'source_scope':scope_path,'remote_returncode':reply.returncode,'remote_stdout':reply.stdout,'remote_stderr':reply.stderr}
                report['jobs'].append(item)
                if reply.returncode!=0: raise RuntimeError('normal observation incomplete for '+job)
                observed=json.loads(reply.stdout);item['observation']=observed
                if (observed.get('job_id'),observed.get('node'),observed.get('sequence'),observed.get('phase'),observed.get('capture_complete'))!=(job,node,sequence,'normal',True):
                    raise RuntimeError('normal capture identity or completeness differs for '+job)
            report.update(state='CONFIRMED_STAGE1_NORMAL_OBSERVATIONS_CAPTURED_NOT_SCIENTIFIC_ACCEPTANCE',capture_complete=True)
            code=0
    except Exception as exc:
        report.update(state='HOLD_INCOMPLETE_NORMAL_OBSERVATION_NO_RECONNECT',error_type=type(exc).__name__,error=str(exc))
    report['local_finished_at_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    return report, code


def run_once(intent_path: Path, output_path: Path, identity_files, *, session_factory=None):
    """Consume this exact control-task identity before constructing any Session."""
    if not intent_path.is_absolute() or not output_path.is_absolute():
        raise ValueError('explicit absolute intent and output paths are required')
    if intent_path == output_path:
        raise ValueError('intent and output paths must differ')
    try:
        with intent_path.open('x', encoding='utf-8') as stream:
            json.dump({
                'state': 'CONSUMED_BEFORE_SESSION',
                'scope': 'CONFIRMED_19391_19395_NORMAL_OBSERVATION_ONLY',
                'created_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'output_path': str(output_path),
                'job_order': ['19391', '19395'],
                'scientific_execution': False,
            }, stream, sort_keys=True)
            stream.write('\n')
    except FileExistsError:
        return {
            'state': 'HOLD_ALREADY_CONSUMED_NO_SESSION',
            'intent_path': str(intent_path),
            'scientific_execution': False,
            'scientific_acceptance': False,
        }, 2
    # Exclusive output is opened before authentication; an existing file holds.
    with output_path.open('x', encoding='utf-8') as stream:
        factory = session_factory or (lambda: KeyObservationSession(identity_files))
        report, code = observe_normal(factory)
        json.dump(report, stream, sort_keys=True, ensure_ascii=True)
        stream.write('\n')
    return report, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intent-path', type=Path, required=True)
    parser.add_argument('--output-path', type=Path, required=True)
    parser.add_argument('--gpu2-identity-file', type=Path, required=True)
    parser.add_argument('--gpu1-identity-file', type=Path, required=True)
    parser.add_argument('--linux311-identity-file', type=Path, required=True)
    parser.add_argument('--hpc-identity-file', type=Path, required=True)
    code = 2
    try:
        args = parser.parse_args(argv)
        report, code = run_once(args.intent_path, args.output_path, {
            'GPU2': args.gpu2_identity_file, 'GPU1': args.gpu1_identity_file,
            '311linux': args.linux311_identity_file, 'HPC': args.hpc_identity_file,
        })
        print(json.dumps(report, sort_keys=True, ensure_ascii=True))
    except Exception as exc:
        print(json.dumps({
            'state': 'HOLD_LOCAL_CONTROL_TASK_ERROR_NO_REPLAY',
            'error_type': type(exc).__name__, 'error': str(exc),
            'scientific_execution': False, 'scientific_acceptance': False,
        }, sort_keys=True))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
