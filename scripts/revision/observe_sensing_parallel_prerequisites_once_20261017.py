"""One Session: three-family source metadata, then supported reference-count text."""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KeyObservationSession, PASSWORD_ENVIRONMENTS,
)
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
from stage1_reference_supported_count_scope_20261017_r2 import REMOTE_SOURCE as COUNT_SOURCE

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/sensing_parallel_prerequisites_observation_20261017_r1'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', PETSC_DIR='/cm/shared/apps/petsc-3.14.0', PETSC_ARCH='test',
    SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, ensure_ascii=True)
        stream.write('\n')


def capture(connection, label, source, *, node=None):
    command = transport.python_command(source, environment=ENV if node else {'PYTHONDONTWRITEBYTECODE':'1'})
    reply = connection.node(node, command, timeout=45) if node else connection.login(command, timeout=35)
    raw = dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
               stdout=reply.stdout, stderr=reply.stderr)
    save(label + '_result', raw)  # Retain the complete Result before parsing.
    if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
        raise RuntimeError(label + ' incomplete; no further remote action or replay')
    return json.loads(reply.stdout)


def main():
    report = dict(state='LOCAL_PREREQUISITES_PENDING', captures={}, scientific_execution=False,
                  submission=False, installation=False, scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical cwd required')
        source = (ROOT/'scripts/revision/stage1b_real_network_source_inventory_20261017.py').read_text(encoding='utf-8')
        save('intent', dict(state='CONSUMED_BEFORE_SESSION',
             order=['three_family_metadata','supported_count_semantics_node004'],
             created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        identities = {name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(identities) as connection:
            report['selected_gateway'] = connection.selected_gateway
            facts = capture(connection,'three_family_metadata',source)
            report['captures']['three_family_metadata'] = facts
            if (facts.get('schema'), facts.get('host'), facts.get('uid'), facts.get('gid'), facts.get('capture_complete')) != (
                    'stage1b_real_network_source_inventory_20261017_r1','zndx',1004,1008,True):
                raise RuntimeError('family source identity/completeness differs; stop before count query')
            counts = capture(connection,'supported_count_semantics',COUNT_SOURCE,node='node004')
            report['captures']['supported_count_semantics'] = counts
            if (counts.get('scope'),counts.get('node'),counts.get('uid'),counts.get('gid')) != (
                    'SUPPORTED_COUNT_SOURCE_AND_DOCSTRING_ONLY','node004',1004,1008):
                raise RuntimeError('supported count query identity differs')
        report['state'] = 'NEW_LOCAL_PREREQUISITES_OBSERVED_ONLY'
        code = 0
    except Exception as exc:
        report.update(state='HOLD_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
                      error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
    report['finished_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    save('disposition',report)
    print(json.dumps(dict(state=report['state'],capture_labels=list(report['captures']),
          selected_gateway=report.get('selected_gateway'),error=report.get('error'),
          scientific_execution=False,submission=False),sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
