"""First aggregation of five missing canonical energy fields, not child revalidation."""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1_v10k_seq16_seq18_missing_energy_fields_20261103_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT = ROOT / 'code_snapshots' / NAME
OUTPUT = ROOT / 'logs' / NAME
BINDING = SNAPSHOT / (NAME + '.json')
NODES = tuple('node%03d' % i for i in range(1, 7))
MEMORY_BYTES = 1024**3
TOTAL = 15915.344416774478
COMMON = dict(scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', omega=10.0,
    spectral_contract='parseval_full_lifted_projector_v2')
BASE = ROOT / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
NEW_FIELDS = {
    '19391': dict(parent='seq16', prefix='all4_w10_08000000_08125000_recert_r2', interval=[0.8, 0.8125]),
    't23094': dict(parent='seq16', prefix='all4_w10_08125000_08187500_recert_r3', interval=[0.8125, 0.81875]),
    't23168': dict(parent='seq16', prefix='all4_w10_08187500_08250000_recert_r3', interval=[0.81875, 0.825]),
    't18549': dict(parent='seq18', prefix='all4_w10_09625000_09687500_recert_r2', interval=[0.9625, 0.96875]),
    't23092': dict(parent='seq18', prefix='all4_w10_09718750_09750000_recert_r3', interval=[0.971875, 0.975])}
EXISTING = {
    't0264': dict(parent='seq18', prefix='all4_w10_09500000_09562500_recert_r2', interval=[0.95, 0.95625],
        modal_energy_sum=106.27360362719769, parseval_total_energy=TOTAL,
        reference='logs/stage1_v10k_seq16_seq18_parent_scalar_packages_20261101_r1.json#/parents/seq18/active_leaves/0'),
    't8405': dict(parent='seq18', prefix='all4_w10_09562500_09593750_recert_r3', interval=[0.95625, 0.959375],
        modal_energy_sum=55.46356855219978, parseval_total_energy=TOTAL,
        reference='logs/stage1_v10k_seq16_seq18_new_existing_energy_links_20261103_r1.json#/new_links/0'),
    't10575': dict(parent='seq18', prefix='all4_w10_09593750_09625000_recert_r3', interval=[0.959375, 0.9625],
        modal_energy_sum=59.532069162067195, parseval_total_energy=TOTAL,
        reference='logs/stage1_v10k_seq16_seq18_new_existing_energy_links_20261103_r1.json#/new_links/1'),
    't21122': dict(parent='seq18', prefix='all4_w10_09687500_09718750_recert_r2', interval=[0.96875, 0.971875],
        modal_energy_sum=62.45735969711961, parseval_total_energy=TOTAL,
        reference='logs/stage1_v10k_seq16_seq18_existing_energy_reference_supplement_20261101_r1.json#/new_existing_energy_link')}
PARENTS = dict(seq16=[0.8, 0.825], seq18=[0.95, 0.975])


def source_inputs():
    return {task: dict(path=(BASE / (item['prefix'] + '.json')).as_posix(), max_bytes=65536)
        for task, item in NEW_FIELDS.items()}


def binding_definition():
    return dict(schema=NAME, root=ROOT.as_posix(), scientific_identity=COMMON, new_fields=NEW_FIELDS,
        inputs=source_inputs(), existing_energy_references=EXISTING, parent_intervals=PARENTS,
        common_parseval_total_energy=TOTAL,
        accepted_scalar_lineage_reference='logs/stage1_v10k_seq16_seq18_parent_scalar_packages_20261101_r1.json',
        seq20_already_accepted_reference='logs/stage1ab_two_posix_successors_main_scientific_acceptance_20261103_r1.json#/seq20',
        runtime=dict(python_executable=PYTHON.as_posix(), python_version='3.10.14'),
        execution=dict(cpu_cores=1, ram_mib=1024, timeout_seconds=300, allowed_nodes=list(NODES),
            blas_threads=1, max_auto_retry=0, result_sync=False),
        scope='Five previously unaggregated energy-field links plus mechanical unique-leaf sums. No old acceptance or original-file-copy consumer is replayed.')


def scalar(record, key):
    value = record.get(key)
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('new energy field is absent or nonfinite: ' + key)
    return float(value)


def extract_new_fields(records):
    if set(records) != set(NEW_FIELDS): raise ValueError('exactly the five missing field sources required')
    rows = []
    for task, item in NEW_FIELDS.items():
        record = records[task]
        if any(record.get(key) != value for key, value in dict(COMMON, interval=item['interval']).items()):
            raise ValueError('existing source join identity differs: ' + task)
        numerator, denominator = scalar(record, 'modal_energy_sum'), scalar(record, 'parseval_total_energy')
        if abs(denominator - TOTAL) > 1e-9 or not 0 <= numerator <= denominator + 1e-9:
            raise ValueError('new scalar field is incompatible with the recorded common denominator: ' + task)
        rows.append(dict(task_id=task, **item, modal_energy_sum=numerator, parseval_total_energy=denominator,
            source=source_inputs()[task]['path'], new_fields_consumed=['modal_energy_sum', 'parseval_total_energy']))
    return rows


def aggregate_unique_leaves(new_rows):
    keyed = {row.get('task_id'): row for row in new_rows}
    if len(new_rows) != 5 or len(keyed) != 5 or set(keyed) != set(NEW_FIELDS):
        raise ValueError('missing, duplicate or extra new field coordinate')
    leaves = []
    for task, expected in NEW_FIELDS.items():
        row = keyed[task]
        if any(row.get(key) != value for key, value in expected.items()):
            raise ValueError('new leaf parent/prefix/interval join differs')
        numerator, denominator = scalar(row, 'modal_energy_sum'), scalar(row, 'parseval_total_energy')
        if abs(denominator - TOTAL) > 1e-9 or not 0 <= numerator <= denominator + 1e-9:
            raise ValueError('new field common denominator differs')
        leaves.append(dict(task_id=task, **expected, modal_energy_sum=numerator, parseval_total_energy=denominator,
            source=row['source'], previously_accepted=True))
    leaves += [dict(task_id=task, **item, previously_accepted=True) for task, item in EXISTING.items()]
    if len({row['task_id'] for row in leaves}) != 9 or len({row['prefix'] for row in leaves}) != 9:
        raise ValueError('active leaves must occur exactly once')
    parents = {}
    for parent, interval in PARENTS.items():
        active = sorted((row for row in leaves if row['parent'] == parent), key=lambda row: row['interval'][0])
        if (active[0]['interval'][0] != interval[0] or active[-1]['interval'][1] != interval[1]
                or any(left['interval'][1] != right['interval'][0] for left, right in zip(active, active[1:]))):
            raise ValueError('accepted leaf interval ledger has a gap or overlap')
        numerator = sum(row['modal_energy_sum'] for row in active)
        parents[parent] = dict(parent_interval=interval, unique_active_leaves=active,
            unique_leaf_count=len(active), modal_energy_sum=numerator, parseval_total_energy=TOTAL,
            captured_energy_fraction=numerator / TOTAL, intervals_tile_parent_once=True,
            failed_parent_or_subtree_energy_included=False,
            existing_scalar_comparisons_reused_not_recomputed=True)
    return dict(parents=parents, unique_active_leaf_count=9, common_parseval_total_energy=TOTAL,
        all_five_missing_energy_links_supplied=True, parent_interval_ledger_and_energy_only=True,
        new_spectral_complete_count_modal_comparison_or_residual_validation=False,
        full_spectrum_or_global_energy_or_static_stage1a_promoted=False,
        remaining='seq8 new direction;seq10/12/14 unresolved method/completeness;remaining parent ledger and complete global unique spectral coverage/common-denominator aggregation.')


def read_fields(read=None):
    records = {}
    for task, record in source_inputs().items():
        if read is None:
            with Path(record['path']).open('rb') as stream: body = stream.read(record['max_bytes'] + 1)
        else: body = read(record)
        if not 0 < len(body) <= record['max_bytes']: raise RuntimeError('bounded canonical energy JSON required')
        records[task] = json.loads(body)
    return extract_new_fields(records)


def write_new(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + '\n').encode()
    if len(body) > 32768: raise RuntimeError('small new energy-field JSON required')
    with path.open('xb') as stream: stream.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--write', action='store_true')
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state='NEW_ENERGY_FIELDS_NOT_CONSUMED', output=OUTPUT.as_posix()))); return 0
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve()
            or sys.version.split()[0] != '3.10.14'
            or any(os.environ.get(key) != '1' for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('fixed new Scheduleurm compute-node/source/runtime context required')
    binding = json.loads(Path(BINDING).read_text(encoding='utf-8'))
    if binding != binding_definition(): raise RuntimeError('fixed five-field binding differs')
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
    affinity = len(os.sched_getaffinity(0))
    if available < 1048576 or affinity < 1: raise RuntimeError('one CPU/1GiB actual field resources required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    output = Path(OUTPUT); output.mkdir()
    identity = dict(schema=NAME, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0]), source_inputs=source_inputs(),
        start_resources=dict(cpu=1, affinity_cpu_count=affinity, mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    write_new(output / 'intent.json', dict(identity, state='CONSUMED_BEFORE_FIRST_FIVE_ENERGY_FIELD_AGGREGATION'))
    rows = read_fields(); ledger = aggregate_unique_leaves(rows)
    report = dict(identity, state='FIVE_NEW_ENERGY_LINKS_AND_TWO_PARENT_UNIQUE_LEDGER_SUMS_PUBLISHED_ONLY',
        new_energy_rows=rows, unique_leaf_energy_ledger=ledger, previous_acceptance_modified=False,
        canonical_files_copied_or_republished=False, original_fields_consumed=['modal_energy_sum', 'parseval_total_energy'],
        unchanged_identity_fields_joined=list(COMMON) + ['interval'],
        count_residual_spectrum_modal_arrays_or_old_scientific_acceptance_revalidated=False,
        NPZ_arrays_eigensolve_log_checkpoint_prediction_future_or_hash_read=False,
        seq20_already_accepted_reference=binding['seq20_already_accepted_reference'], seq20_recomputed_or_energy_added=False,
        scientific_acceptance=False, full_stage1_or_global_energy_promoted=False)
    write_new(output / 'complete.json', report); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == '__main__': raise SystemExit(main())
