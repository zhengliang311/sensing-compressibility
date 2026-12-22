"""Read only t4124's failed scalar archive on a scheduled CPU compute node."""
import json
import os
from pathlib import Path
import resource
import socket
import sys
import time

from stage1_failed_slice_scalar_diagnostic_20261017 import summarize_slice_scalars

ROOT = Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
RUN = 'seq17_09562500_09625000_r2_freshcore_20261016T064331Z'
PREFIX = 'all4_w10_09562500_09625000_recert_r2'
OUTPUT = ROOT / 'logs/stage1_t4124_scalar_diagnostic_20261017_r1.json'


def run():
    node = socket.gethostname().split('.', 1)[0]
    task = os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in tuple(f'node{i:03d}' for i in range(1, 7))
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith('t') and task[1:].isdigit())):
        raise RuntimeError('scheduled CPU compute-node context required')
    if OUTPUT.exists():
        raise RuntimeError('diagnostic output already exists; no replay')
    resource.setrlimit(resource.RLIMIT_AS, (1073741824, 1073741824))
    import numpy as np
    if (Path(sys.executable).resolve() != PYTHON.resolve()
            or sys.version.split()[0] != '3.10.14' or np.__version__ != '2.1.3'):
        raise RuntimeError('original scalar-analysis runtime unavailable')
    prefix = ROOT / '.scheduleurm_runs/stage1_v10k' / RUN / 'staging' / PREFIX
    metadata_path, array_path = prefix.with_suffix('.json'), prefix.with_suffix('.npz')
    if not 0 < metadata_path.stat().st_size <= 65536:
        raise RuntimeError('fixed small metadata unavailable')
    if not 0 < array_path.stat().st_size <= 262144:
        raise RuntimeError('fixed small scalar archive unavailable')
    metadata = json.loads(metadata_path.read_text())
    expected = dict(status='quality_gate_failed', interval=[.95625, .9625],
                    tol=1e-9, max_relative_residual_allowed=1e-7, n_eigenpairs=114,
                    scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', omega=10.0,
                    spectral_contract='parseval_full_lifted_projector_v2',
                    modal_energy_sum=114.99563753915194,
                    parseval_total_energy=15915.344416774478,
                    relative_residual_max=3.4260541076948427e-7)
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise RuntimeError('fixed failed-output metadata differs from retained evidence')
    with np.load(array_path, allow_pickle=False) as archive:
        if set(archive.files) != {'eigenvalues', 'relative_residual', 'modal_energy'}:
            raise RuntimeError('unexpected contents in failed scalar archive')
        arrays = {name: archive[name] for name in archive.files}
    if any(value.shape != (114,) for value in arrays.values()):
        raise RuntimeError('failed scalar count differs')
    result = summarize_slice_scalars(arrays['eigenvalues'], arrays['relative_residual'],
        arrays['modal_energy'], metadata['interval'], metadata['parseval_total_energy'])
    if (result['relative_residual_max'] != metadata['relative_residual_max']
            or float(arrays['eigenvalues'][0]) != metadata['eigenvalue_min']
            or float(arrays['eigenvalues'][-1]) != metadata['eigenvalue_max']
            or float(arrays['modal_energy'].sum()) != metadata['modal_energy_sum']):
        raise RuntimeError('failed scalar values disagree with original small summary')
    result.update(source_task='t4124', source_run=RUN, source_prefix=PREFIX,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, at_epoch=time.time(),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        source_metadata=str(metadata_path), source_archive=str(array_path),
        solver_invoked=False, accepted_results_read=False, raw_or_future_data_read=False,
        source_files_modified=False, new_threshold_or_scientific_acceptance=False)
    encoded = json.dumps(result, sort_keys=True, allow_nan=False)
    if len(encoded.encode()) > 65536:
        raise RuntimeError('diagnostic summary exceeds small-output bound')
    with OUTPUT.open('x', encoding='utf-8') as stream:
        stream.write(encoded + '\n')
    print(encoded, flush=True)


if __name__ == '__main__':
    run()
