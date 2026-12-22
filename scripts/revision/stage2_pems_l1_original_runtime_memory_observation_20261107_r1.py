"""One data-free observation of the original PeMS runtime and soft AS limit."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage2_pems_l1_original_runtime_memory_observation_20261107_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
NODES = tuple('node%03d' % i for i in range(1, 7))
CASE, CASES = 'observation', ('observation',)
ORIGINAL_SOFT_AS_BYTES = 160 * 1024**3


def specification(case=CASE):
    if case != CASE: raise ValueError('one fixed data-free observation only')
    return dict(case=case, output=(OUTPUT / case).as_posix(), original_soft_as_bytes=ORIGINAL_SOFT_AS_BYTES)


def binding_definition():
    return dict(schema=NAME, case=specification(),
        scope='Actual statistics interpreter/NumPy and stdlib only; no ordinary production source installation or scientific inputs',
        setter_source_reference='scripts/revision/stage2_pems_l1_validation_resample_file_worker.py:891-900',
        setter='Same fixed soft160GiB/inherited-hard semantics; not a call to an assumed installed ordinary module',
        original_blas_threads=12,
        execution=dict(cpu_cores=1, ram_mib=1024, timeout_seconds=300, blas_threads=12,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False,
            virtual_limit_bytes=ORIGINAL_SOFT_AS_BYTES,
            virtual_limit_meaning='Reproduce original160GiB soft AS, not a1GiB observer AS limit'),
        production_176GiB_request_or_numerical_implementation_changed=False,
        scientific_arrays_statistics_predictions_or_future_read=False)


def source_inputs(case=CASE):
    specification(case)
    return {}  # Runtime itself is checked by the existing selected-node admission.


def limit_record(values, *, infinity):
    return dict(soft_bytes=None if values[0] == infinity else values[0], hard_bytes=None if values[1] == infinity else values[1],
        soft_unlimited=values[0] == infinity, hard_unlimited=values[1] == infinity)


def apply_original_soft_limit(module=None):
    if module is None:
        import resource
        module = resource
    before = module.getrlimit(module.RLIMIT_AS); hard = before[1]
    if hard != module.RLIM_INFINITY and ORIGINAL_SOFT_AS_BYTES > hard:
        raise RuntimeError('original160GiB soft limit exceeds inherited hard limit')
    module.setrlimit(module.RLIMIT_AS, (ORIGINAL_SOFT_AS_BYTES, hard))
    after = module.getrlimit(module.RLIMIT_AS)
    if after != (ORIGINAL_SOFT_AS_BYTES, hard): raise RuntimeError('actual original soft/inherited-hard application differs')
    return dict(before=limit_record(before, infinity=module.RLIM_INFINITY), after=limit_record(after, infinity=module.RLIM_INFINITY))


def status_fields(text):
    values = {}
    for line in text.splitlines():
        key, _, raw = line.partition(':'); words = raw.split()
        if key in ('VmSize', 'VmRSS', 'VmPeak', 'VmHWM'):
            if len(words) != 2 or words[1] != 'kB': raise RuntimeError('Linux process memory units differ')
            values[key + '_bytes'] = int(words[0]) * 1024
        elif key in ('Threads', 'PPid'): values[key] = int(words[0])
        elif key in ('Uid', 'Gid'): values[key] = int(words[0])
    if not {'VmSize_bytes', 'VmRSS_bytes', 'Threads', 'PPid', 'Uid', 'Gid'} <= set(values):
        raise RuntimeError('own process status memory/topology incomplete')
    return values


def process_record(pid):
    directory = Path('/proc') / str(pid)
    status = status_fields((directory / 'status').read_text())
    return dict(pid=pid, ppid=status['PPid'], process_group=os.getpgid(pid), session=os.getsid(pid),
        name=(directory / 'comm').read_text().strip(), executable=os.readlink(directory / 'exe'), **status)


def summarize_tree(records, *, own_pid, session):
    if len({row['pid'] for row in records}) != len(records) or own_pid not in {row['pid'] for row in records}:
        raise RuntimeError('own unique process-group records incomplete')
    if any(row['session'] != session for row in records): raise RuntimeError('unrelated launch session was included')
    auxiliary = [row for row in records if row['pid'] != own_pid]
    return dict(session=session, own_process_group=next(row['process_group'] for row in records if row['pid'] == own_pid), own_pid=own_pid, processes=records,
        auxiliary_rss_sum_bytes=sum(row['VmRSS_bytes'] for row in auxiliary),
        auxiliary_process_count=len(auxiliary), auxiliary_rss_is_sample_not_lifetime_max=True,
        sum_RSS_may_double_count_shared_pages=True,
        additional_python_processes=[row['pid'] for row in auxiliary if 'python' in row['name'].lower()])


def observe_tree():
    own, session = os.getpid(), os.getsid(0); oldest = own
    # Only this task's ancestor/descendant tree; never scan all node processes.
    while True:
        row = process_record(oldest); parent = row['ppid']
        if parent <= 0 or os.getsid(parent) != session: break
        oldest = parent
    pending, records, seen = [oldest], [], set()
    while pending:
        pid = pending.pop()
        if pid in seen: continue
        seen.add(pid); row = process_record(pid)
        if row['session'] != session: continue
        records.append(row)
        for task in (Path('/proc') / str(pid) / 'task').iterdir():
            pending.extend(int(value) for value in (task / 'children').read_text().split())
    return summarize_tree(records, own_pid=own, session=session)


def publish(*, task, node, numpy_version, prelimit, limits, tree):
    import resource
    postlimit = process_record(os.getpid())
    report = dict(schema=NAME, state='DATA_FREE_ORIGINAL_RUNTIME_AS_AND_PROCESS_METADATA_OBSERVED_ONLY', case=CASE,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, target=specification(),
        runtime=dict(python=sys.version.split()[0], numpy=numpy_version, executable=sys.executable),
        original_blas_environment={key: os.environ[key] for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS')},
        import_scope='This fresh observer stdlib plus actual NumPy; not the uninstalled ordinary source closure',
        prelimit=prelimit, rlimit_as=limits, postlimit=postlimit, process_topology=tree,
        python_observer_maximum_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        prelimit_vm_under_original160GiB=prelimit['VmSize_bytes'] < ORIGINAL_SOFT_AS_BYTES,
        same_original_soft_limit_applied=True, inherited_hard_not_replaced_with160GiB=True,
        setter_matches_reviewed_original_semantics_not_imported_production_helper=True,
        full_ordinary_source_installed_or_imported=False, full_scientific_lifecycle_or_first_shard_peak_proved=False,
        kernel_file_cache_or_entire_node_RAM_bounded_by_process_AS=False,
        scientific_arrays_predictions_statistics_selector_or_future_read=False,
        observer_1GiB_AS_imposed=False, original_production_176GiB_request_changed=False,
        new_resource_allocation_selected=False, scientific_acceptance=False)
    body = json.dumps(report, sort_keys=True, allow_nan=False).encode() + b'\n'
    if len(body) > 32768: raise RuntimeError('data-free process summary exceeds32KiB')
    output = Path(specification()['output']); output.mkdir(parents=True, exist_ok=False)
    with (output / 'complete.json').open('xb') as stream: stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--case', choices=CASES, required=True); parser.add_argument('--write', action='store_true'); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state='PREPARED_NOT_OBSERVED', target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + '.json')).read_text()) != binding_definition(): raise RuntimeError('fixed data-free observation config differs')
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != '12' for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('actual original-interpreter Scheduleurm CPU/BLAS12 observation context required')
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ('3.10.14', '2.1.3'): raise RuntimeError('actual paired-statistics runtime differs')
    prelimit = process_record(os.getpid())
    print(json.dumps(dict(state='PRELIMIT_STDLIB_NUMPY_IMPORTS_OBSERVED', process=prelimit)), flush=True)
    limits = apply_original_soft_limit(); tree = observe_tree()
    report = publish(task=task, node=node, numpy_version=np.__version__, prelimit=prelimit, limits=limits, tree=tree)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == '__main__': raise SystemExit(main())
