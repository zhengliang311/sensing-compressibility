"""Scheduleurm: training-only SimBench L0 degree and fixed-K physical QR controls."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np
import scipy
import scipy.sparse as sp


NAME = 'stage2_simbench_l0_placement_worker_20261213_r1'
ALGORITHM = 'stage2_simbench_l0_training_placement_20261213_r1'
STATE = 'SIMBENCH_L0_TRAINING_PLACEMENTS_PUBLISHED_PENDING_ACCEPTANCE'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent/'conda_envs/scomp-py310/bin/python'
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
CASE = 'simbench_l0'
SNAPSHOT, OUTPUT = ROOT/'code_snapshots'/NAME, ROOT/'data'/NAME
RUNTIME = dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
RESOURCES = dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600)
# Original installation receipts, not sizes inferred from the local working tree.
SOURCE_BYTES = dict(europe_source=14294, epa_source=14131, rank_source=23488)
ARTIFACTS = ('placement_orders.json', 'physical_eigenvalues.npy', 'physical_basis.npy')


def _module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sim = _module(Path(__file__).resolve().with_name(ALGORITHM+'.py'))


def source_inputs():
    return sim.source_inputs()


def load_modules():
    """Check only the three installed algorithm files; no access to scientific arrays."""
    sources = source_inputs()
    paths = {key: Path(sources[key]['path']) for key in SOURCE_BYTES}
    for key, path in paths.items():
        if not path.is_file() or path.resolve() != path or path.stat().st_size != SOURCE_BYTES[key]:
            raise ValueError('original placement source differs: '+key)
    europe = _module(paths['europe_source'])
    if (europe.ROOT != ROOT or europe.PYTHON != PYTHON or europe.NODES != NODES
            or Path(europe.EPA_SOURCE) != paths['epa_source'] or Path(europe.RANK_SOURCE) != paths['rank_source']
            or not callable(europe.complete_physical_order)):
        raise ValueError('original fixed-K physical ordering interface differs')
    epa, core = europe.modules()
    if (Path(epa.__file__).resolve() != paths['epa_source'] or Path(core.__file__).resolve() != paths['rank_source']
            or epa.RANK_CORE != europe.RANK_SOURCE or core.INDEPENDENCE_TOL != 1e-12
            or not all(map(callable, (epa.physical_order, core._rank_revealing_seed, core._stable_descending_nodes)))):
        raise ValueError('original physical seed or full ranking interface differs')
    return europe, epa, core


def expected(task, node):
    if (node not in NODES or not re.fullmatch(r't[0-9]+', task) or task in ('t30930', 't30949', 't30954')):
        raise ValueError('new SimBench placement task and approved CPU node required')
    return dict(schema=NAME, state=STATE, case=CASE, scheduler_task_id=task, node=node, uid=1004, gid=1008,
                runtime=RUNTIME, output=str(OUTPUT/CASE), N=sim.N, K=sim.K, candidate_count=sim.CAPACITY,
                sentinel_count=sim.SENTINELS, budgets=list(sim.BUDGETS), partition_task='t30949',
                partition_node='node003', physical_graph='physical_topology.npz', nonzeros=17402,
                degree='unweighted_full_affinity_degree_descending_then_original_row_ascending',
                primary_order_reused=True, primary_order_recomputed=False, fixed_sentinels_redrawn=False,
                random_replicates=0, electrical_coverage_computed=False, outputs=list(ARTIFACTS),
                voltages_read=False, validation_or_future_read=False, score_or_fit_read=False,
                service_acceptance=False, scientific_acceptance=False)


def read_inputs():
    sources = source_inputs()
    def read(key):
        item = sources[key]
        path = Path(item['path'])
        if not path.is_file() or not 0 < path.stat().st_size <= item['max_bytes']:
            raise ValueError('missing or oversized training member: '+key)
        return path.read_bytes()
    training, partition = json.loads(read('training')), json.loads(read('partition'))
    arrays = {key: np.load(io.BytesIO(read(key)), allow_pickle=False) for key in ('bus_ids', *sim.SIZES)}
    graph = sp.load_npz(io.BytesIO(read('weights')))
    if (training['physical_topology']['format'] != 'scipy_csr_npz' or graph.format != 'csr'
            or graph.shape != (sim.N, sim.N) or graph.dtype != np.float64 or graph.nnz != 17402):
        raise ValueError('SimBench training CSR layout differs')
    return training, partition, arrays, graph.toarray()


def run(task, node, modules):
    fixed = expected(task, node)
    training, partition, arrays, weights = read_inputs()
    orders, qr, held, values, basis = sim.make_orders(training, partition, arrays, weights, *modules)
    record = dict(schema=NAME, case=CASE, scheduler_task_id=task, node=node, partition_task='t30949',
                  physical_node_ids=arrays['bus_ids'].tolist(), candidate_rows=arrays['candidate_row_positions'].tolist(),
                  fixed_sentinel_rows=arrays['fixed_sentinel_row_positions'].tolist(), budgets=list(sim.BUDGETS),
                  orders=orders, physical_only_QR=qr, held=held, primary_order_recomputed=False,
                  validation_or_future_read=False)
    report = dict(fixed, order_count=len(orders), order_names=list(orders), physical_only_QR=qr, held=held,
                  physical_qr_available='physical_only_QR' in orders)
    return report, record, values, basis


def publish(report, record, values, basis, *, started, peak_kib):
    """Write details on the node first, then the only compact collection target."""
    if (values.shape != (sim.N,) or basis.shape != (sim.N, sim.N)
            or values.dtype != np.float64 or basis.dtype != np.float64):
        raise ValueError('unexpected full physical eigensystem layout')
    output = Path(OUTPUT/CASE)
    output.mkdir(parents=True, exist_ok=False)
    with (output/ARTIFACTS[0]).open('xb') as stream:
        stream.write(json.dumps(record, separators=(',', ':'), allow_nan=False).encode())
    for name, array in zip(ARTIFACTS[1:], (values, basis), strict=True):
        with (output/name).open('xb') as stream:
            np.save(stream, array, allow_pickle=False)
    report.update(elapsed_seconds=time.monotonic()-started, peak_rss_kib=peak_kib())
    body = (json.dumps(report, separators=(',', ':'), allow_nan=False)+'\n').encode()
    if len(body) > 32768:
        raise ValueError('placement report exceeds 32 KiB')
    with (output/'complete.json').open('xb') as stream:
        stream.write(body)
    return len(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', required=True)
    parser.parse_args()
    task = os.environ.get('SCHEDULEURM_TASK_ID', '')
    node = socket.gethostname().split('.', 1)[0]
    expected(task, node)
    if (not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or (os.getuid(), os.getgid()) != (1004, 1008)
            or Path.cwd().resolve() != Path(ROOT) or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+'.py'))
            or Path(sim.__file__).resolve() != Path(SNAPSHOT/(ALGORITHM+'.py'))
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__) != RUNTIME
            or any(os.environ.get(k) != '1' for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))
            or Path(OUTPUT/CASE).exists()):
        raise RuntimeError('Scheduleurm node, source, runtime or output differs')
    import resource
    started = time.monotonic()
    available = next(int(s.split()[1]) for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))
    if available < RESOURCES['ram_mib']*1024 or not os.sched_getaffinity(0):
        raise RuntimeError('insufficient memory or CPU')
    resource.setrlimit(resource.RLIMIT_AS, (RESOURCES['ram_mib']*1024**2,)*2)
    result = run(task, node, load_modules())
    size = publish(*result, started=started, peak_kib=lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print(json.dumps(dict(state=STATE, scheduler_task_id=task, complete_bytes=size)), flush=True)


if __name__ == '__main__':
    main()
