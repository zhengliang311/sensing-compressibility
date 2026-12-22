"""Read-only server verification of the two original deterministic EPA pilots.

No prediction, fitting, raw-truth loading or inference. Rebuild only the expected
coordinate ledger and day counts; all loss arrays remain on the compute node.
"""
from __future__ import annotations
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import socket
import sys
from types import SimpleNamespace

import numpy as np

NAME = 'stage2_epa_matched_placement_pilot_verification_20261115_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT = ROOT/'code_snapshots'/NAME
WORKER_NAME = 'stage2_epa_matched_placement_scoring_20261115_r1'
WORKER_PATH = ROOT/'code_snapshots'/WORKER_NAME/(WORKER_NAME+'.py')
MERGE_NAME = 'stage2_epa_88101_matched_placement_merge_20261115_r1'
READER_NAME = 'stage2_epa_88101_paired_inference_20261110_r1'
READER_PATH = ROOT/'code_snapshots'/READER_NAME/(READER_NAME+'.py')
INPUT_NAME = 'stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1'
IDS_NAME = 'stage2_epa_88101_baseline_sentinel_ids_20261107_r1'
PLACEMENT_NAME = 'stage2_epa_training_placement_ids_20261114_r1'
DAILY_NAME = 'stage2_epa_88101_validation_daily_statistics_20261110_r2'
CASES = ('L1__full_training', 'L2__full_training')
TASKS = {CASES[0]: 't30957', CASES[1]: 't30958'}
NODES = {CASES[0]: 'node004', CASES[1]: 'node002'}
SIZE = {CASES[0]: 76, CASES[1]: 312}
OBSERVED = {CASES[0]: 628980, CASES[1]: 2561885}
COMPUTED = {CASES[0]: 30, CASES[1]: 20}


def source_inputs():
    """Exact existing files only; no evaluation truth or prediction path."""
    inputs = dict(ids=dict(path=(ROOT/'data'/IDS_NAME/'two_cases/complete.json').as_posix(), max_bytes=32768),
        input_complete=dict(path=(ROOT/'data'/INPUT_NAME/'complete.json').as_posix(), max_bytes=32768))
    primary = ROOT/'data'/DAILY_NAME/'two_cases'
    inputs['primary_complete'] = dict(path=(primary/'complete.json').as_posix(), max_bytes=32768)
    for name in ('day_start_us', 'model_sse', 'matched_reference_sse', 'valid_count'):
        inputs['primary_'+name] = dict(path=(primary/(name+'.npy')).as_posix(),
            max_bytes=365*8*(1 if name=='day_start_us' else 88)+512)
    for case in CASES:
        base, n = ROOT/'data'/INPUT_NAME/case, SIZE[case]
        for name, filename, bound in (
            ('input_manifest', 'manifest.json', 32768), ('physical_ids', 'node_ids.npy', n*44+512),
            ('raw_mask', 'validation_observed.npy', 8760*n+512),
            ('timestamps', 'validation_timestamps_us.npy', 8760*8+512)):
            inputs[case+'/'+name] = dict(path=(base/filename).as_posix(), max_bytes=bound)
        for name, filename, bound in (('placement_complete','complete.json',32768),
                                      ('placement_orders','placement_orders.json',512*1024)):
            inputs[case+'/'+name] = dict(path=(ROOT/'data'/PLACEMENT_NAME/case/filename).as_posix(), max_bytes=bound)
        output = ROOT/'data'/WORKER_NAME/case/'deterministic'
        for name, bound in (('complete',32768),('ledger',256*1024),('columns',32768),('point_totals',32768)):
            inputs[case+'/'+name] = dict(path=(output/(name+'.json')).as_posix(), max_bytes=bound)
        for name in ('day_start_us','model_sse','matched_reference_sse','valid_count'):
            inputs[case+'/'+name] = dict(path=(output/(name+'.npy')).as_posix(),
                max_bytes=365*8*(1 if name=='day_start_us' else 2*COMPUTED[case])+512)
    return inputs


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, Path(path))
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def declared_array(value, artifacts, filename, shape, dtype):
    if (value.shape != shape or value.dtype != np.dtype(dtype)
            or artifacts.get(filename) != dict(shape=list(shape), dtype=str(np.dtype(dtype)))):
        raise ValueError('new join array declaration differs: '+filename)


def bind_input(case, source, manifest, physical_ids, raw_mask, timestamps, ids, identity, worker):
    n, k = SIZE[case], worker.CASES[case]['K']
    entries = [r for r in source.get('cases', []) if r.get('case') == case]
    if ((source.get('schema'),source.get('scheduler_task_id'),source.get('state')) !=
            (INPUT_NAME,'t28622','FIXED_PRIMARY88101_2022_INPUTS_PUBLISHED_ONLY')
            or len(entries) != 1 or len(source.get('cases',[])) != 2
            or source.get('future_archives_opened') is not False or source.get('selection_or_parameters_refitted') is not False
            or source.get('same_key_hour_overwrites') != 0):
        raise ValueError('original raw-mask source identity differs')
    own = entries[0]
    if ((own.get('N'), own.get('K_op'), own.get('validation_rows'), own.get('raw_observed_count')) !=
            (n,k,8760,OBSERVED[case]) or manifest.get('schema') != INPUT_NAME
            or manifest.get('summary') != own or manifest.get('raw_mask_is_scoring_truth') is not True
            or manifest.get('fitting_parameters_reused') is not True
            or manifest.get('validation_station_or_POC_screening') is not False):
        raise ValueError('original raw-mask metadata differs')
    for value, filename, shape, dtype in (
        (physical_ids,'node_ids.npy',(n,),'U11'), (raw_mask,'validation_observed.npy',(8760,n),'bool'),
        (timestamps,'validation_timestamps_us.npy',(8760,),'int64')):
        declared_array(value,own['artifacts'],filename,shape,dtype)
    expected = worker.START_US+np.arange(8760,dtype=np.int64)*3600*1000000
    if not np.array_equal(timestamps,expected) or int(raw_mask.sum()) != OBSERVED[case]:
        raise ValueError('original raw-mask calendar or total differs')
    ranking = identity.bind_IDs(case,ids,physical_ids,np=np)
    binding = SimpleNamespace(physical_ids=physical_ids,complete_ranking=ranking,sentinel_rows=ranking[k:])
    counts = {view: raw_mask[:,rows].reshape(365,24,-1).sum(axis=(1,2),dtype=np.int64)
        for view,rows in zip(worker.VIEWS,(np.arange(n),binding.sentinel_rows))}
    return binding,counts


def check_complete(case, value, worker):
    expected = dict(schema=WORKER_NAME,state=worker.STATE,case=case,shard='deterministic',
        scheduler_task_id=TASKS[case],node=NODES[case],uid=1004,gid=1008,
        output=(ROOT/'data'/WORKER_NAME/case/'deterministic').as_posix(),
        placement_task=worker.CASES[case]['placement_task'],order_names=list(worker.DETERMINISTIC),
        budgets=worker.CASES[case]['budgets'],ledger_rows=44,daily_columns=2*COMPUTED[case],
        views=list(worker.VIEWS),primary_daily_task='t30919',primary_metadata_unchanged=True,
        fitted_again=False,future_read=False,predictions_archived=False,inference_or_selection=False,
        scientific_acceptance=False,json_outputs=['ledger.json','columns.json','point_totals.json'])
    if any(type(value.get(key)) is not type(wanted) or value[key] != wanted for key,wanted in expected.items()):
        raise ValueError('original deterministic complete identity/scope differs')
    expected_counts = dict(computed=COMPUTED[case],primary_reuse=11,
        exact_set_alias=3 if case==CASES[0] else 2,unavailable=0 if case==CASES[0] else 11)
    if value.get('status_counts') != expected_counts:
        raise ValueError('original deterministic summary counts differ')


def verify_payloads(worker, merge, identity, primary_ledger, primary_arrays, ids, input_complete, payloads):
    """Pure verification after original daily-source metadata has been bound."""
    if set(payloads) != set(CASES):
        raise ValueError('both exact original pilots required')
    primary = merge.accepted_primary_columns(primary_ledger,primary_arrays)
    cases = {}
    for case in CASES:
        item = payloads[case]
        binding,common = bind_input(case,input_complete,item['input_manifest'],item['physical_ids'],
            item['raw_mask'],item['timestamps'],ids,identity,worker)
        orders = worker.bind_orders(case,item['placement_complete'],item['placement_orders'],binding)
        all_expected = worker.build_ledger(case,orders)
        expected = [row for row in all_expected if row['order_name'] in worker.DETERMINISTIC]
        rows = item['ledger']; check_complete(case,item['complete'],worker)
        fields = ('coordinate_key','case','order_name','replicate_id','budget','status','owner_key','selected_rows')
        if len(rows) != 44 or any(any(row.get(field) != wanted[field] for field in fields)
                for row,wanted in zip(rows,expected)):
            raise ValueError('original scored rows differ from canonical training-derived ledger')
        by_key = {row['coordinate_key']:row for row in rows}
        for row in rows:
            if row['status'] == 'exact_set_alias':
                owner = by_key.get(row['owner_key'])
                if (not owner or owner['status'] not in ('computed','primary_reuse')
                        or owner['budget'] != row['budget'] or owner['case'] != row['case']
                        or sorted(owner['selected_rows']) != sorted(row['selected_rows'])):
                    raise ValueError('noncanonical exact-set alias owner')
            if row['status'] == 'computed':
                diagnostic = row.get('numerical_diagnostics',{})
                for name,limit in (('maximum_normalized_backward_error',1e-10),
                                   ('maximum_conservative_forward_error_bound',1e-4)):
                    value = diagnostic.get(name)
                    if not isinstance(value,(int,float)) or not np.isfinite(value) or not 0 <= value <= limit:
                        raise ValueError('original solve quality summary differs')
                if (diagnostic.get('fixed_time_block_rows') != 256 or diagnostic.get('original_fit_reused') is not True
                        or diagnostic.get('original_primary_binding_mutated') is not False):
                    raise ValueError('original numerical path differs')
        for name,value in item['arrays'].items():
            shape = (365,) if name=='day_start_us' else (365,2*COMPUTED[case])
            dtype = 'int64' if name in ('day_start_us','valid_count') else 'float64'
            declared_array(value,item['complete']['artifacts'],name+'.npy',shape,dtype)
        scores = merge.new_score_block(rows,item['columns'],item['point_totals'],item['arrays'])
        for budget in worker.CASES[case]['budgets']:
            for view in worker.VIEWS:
                key = (worker.coordinate_key(case,worker.PRIMARY,budget),view)
                model,ref,count = primary[key]
                if (model.dtype != np.float64 or ref.dtype != np.float64 or count.dtype != np.int64
                        or not np.isfinite(model).all() or not np.isfinite(ref).all()
                        or np.any(model<0) or np.any(ref<0) or np.any((count==0)&((model!=0)|(ref!=0)))
                        or not np.array_equal(count,common[view])):
                    raise ValueError('accepted primary loss/count does not match original common raw-mask view')
        for (key,view),(model,ref,count) in scores.items():
            if not np.array_equal(count,common[view]):
                raise ValueError('new loss column count differs from original raw-valid mask')
        cases[case] = dict(task_id=TASKS[case],ledger_coordinates=44,computed_coordinates=COMPUTED[case],
            reused_primary_coordinates=11,exact_set_aliases=3 if case==CASES[0] else 2,
            unavailable_coordinates=0 if case==CASES[0] else 11,computed_daily_columns=len(scores),
            primary_daily_columns=22,calendar_days=365,point_totals_close=True,
            common_mask_counts_verified=True,training_ledger_and_aliases_verified=True,
            original_numerical_diagnostics_pass=True)
    return dict(state='EPA_MATCHED_PLACEMENT_PILOT_SERVER_VERIFICATION_PASSED',
        case_tasks=TASKS,computed_counts=COMPUTED,common_raw_mask_verified=True,alias_owners_verified=True,
        original_primary_daily_task='t30919',cases=cases,prediction_recomputed=False,
        raw_truth_read=False,future_read=False,loss_values_returned=False,inference_or_selection=False,
        full_placement_panel_complete=False)


def run():
    node = socket.gethostname().split('.',1)[0]
    if node not in tuple('node%03d'%i for i in range(1,7)) or (os.getuid(),os.getgid()) != (1004,1008):
        raise RuntimeError('server-only array verification requires approved compute account')
    if (Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+'.py')).resolve()
            or Path(sys.executable).resolve()!=Path(ROOT.parent/'conda_envs/scomp-py310/bin/python').resolve()
            or sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3'):
        raise RuntimeError('bound verification source/runtime differs')
    worker = import_file('epa_installed_placement_worker',WORKER_PATH)
    merge = import_file('epa_installed_placement_merge',SNAPSHOT/(MERGE_NAME+'.py'))
    reader = import_file('epa_accepted_primary_daily_reader',READER_PATH)
    identity = worker.modules(production=True)['files'].training
    # This accepted reader only binds the original small publication and maps
    # its four existing daily arrays. It does not run old inference.
    primary_ledger,primary_arrays = reader.read_daily()
    sources = source_inputs()
    def path(role):
        entry=sources[role]; p=Path(entry['path'])
        if not 0 < p.stat().st_size <= entry['max_bytes']:
            raise ValueError('new verification input absent/oversized: '+role)
        return p
    def read(role): return json.loads(path(role).read_text(encoding='utf-8'))
    ids,input_complete = read('ids'),read('input_complete')
    payloads = {}
    for case in CASES:
        own = {role:read(case+'/'+role) for role in ('input_manifest','placement_complete','placement_orders',
            'complete','ledger','columns','point_totals')}
        for role in ('physical_ids','raw_mask','timestamps'):
            own[role] = np.load(path(case+'/'+role),mmap_mode='r',allow_pickle=False)
        own['arrays'] = {role:np.load(path(case+'/'+role),mmap_mode='r',allow_pickle=False)
            for role in ('day_start_us','model_sse','matched_reference_sse','valid_count')}
        payloads[case] = own
    result = verify_payloads(worker,merge,identity,primary_ledger,primary_arrays,ids,input_complete,payloads)
    result.update(node=node,uid=1004,gid=1008,primary_source_metadata_bound=True)
    return result


def main():
    if sys.argv[1:]: raise ValueError('fixed original deterministic pair takes no path or task arguments')
    print(json.dumps(run(),sort_keys=True,allow_nan=False))


if __name__=='__main__': main()
