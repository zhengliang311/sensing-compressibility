"""Only new eleven-budget stored-output contracts; generated arrays only."""
import copy
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys
import unittest
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts/revision'))
import verify_stage2_eea_remaining_stored_once_20261127_r1 as c


@contextmanager
def synthetic_directory():
    path = ROOT/'logs'/('eea_remaining_stored_contract_'+uuid.uuid4().hex)
    path.mkdir()
    try:yield path
    finally:
        if path.resolve().parent != (ROOT/'logs').resolve():raise RuntimeError('fixture escaped workspace')
        shutil.rmtree(path)


def local_records():
    records = {}
    for i,budget in enumerate(c.original.BUDGETS):
        task, node = 't999%02d'%i, 'node002'
        item = c.original.descriptor(budget,node)
        records[c.original.record_path(budget,'receipt').relative_to(ROOT).as_posix()] = dict(item,
            state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
        path = (c.original.destination(budget)/'complete.json').relative_to(ROOT).as_posix()
        records[c.original.record_path(budget,'first_copy').relative_to(ROOT).as_posix()] = dict(
            task_id=task,node=node,budget=budget,original=path,original_exit_code=0,original_exit_token_matches=True)
        complete = c.original.expected_complete(budget,task,node)
        complete.update(sample_daily_columns=dict(all_network=2+2*i,fixed_sentinel=3+2*i),
            selected_physical_ids=['SITE%04d'%j for j in range(budget)],
            fixed_sentinel_physical_ids=['SENT%04d'%j for j in range(15)],
            numerical_diagnostics=dict(lambda_value=.0001,maximum_solve_backward_error=1e-15),
            artifacts={n+'.npy':dict(shape=[365] if n=='day_start_us' else [365,2],
                dtype='int64' if n in ('valid_count','day_start_us') else 'float64')
                for n in ('day_start_us','model_sse','matched_reference_sse','valid_count')}, views={})
        for j,(view,count) in enumerate(zip(('all_network','fixed_sentinel'),(1259446,129892))):
            tik,sample,ref = 100000.+i*310+j*2,110000.+i*300+j*3,150000.+i*200+j
            complete['views'][view] = dict(valid_count=count,tikhonov_sse=tik,sample_lmmse_sse=sample,
                matched_reference_sse=ref,tikhonov_mse=tik/count,sample_lmmse_mse=sample/count,
                mse_sample_minus_tikhonov=(sample-tik)/count)
        records[path] = complete
    return records


def generate(spec,path):
    spec = copy.deepcopy(spec)
    sample_path = path/'sample';sample_path.mkdir()
    spec['sample'] = str(sample_path);spec['sample_expected']['output'] = str(sample_path)
    report = dict(spec['sample_expected'],artifacts={})
    days = np.arange(1640995200000000,1672531200000000,86400000000,dtype=np.int64)
    old = dict(day_start_us=days,model_sse=np.full((365,96),np.nan),matched_reference_sse=np.full((365,96),np.nan),
        valid_count=np.full((365,96),-1,dtype=np.int64))
    columns,ledger = [dict(uninspected=True) for _ in range(96)],[]
    for target in spec['targets']:
        budget = target['budget'];directory = path/('k%04d'%budget);directory.mkdir()
        target['output'] = str(directory);complete = target['expected']
        complete['output'] = str(directory);complete['sample_daily_source'] = str(sample_path)
        new = dict(day_start_us=days.copy(),model_sse=np.zeros((365,2)),matched_reference_sse=np.zeros((365,2)),
            valid_count=np.zeros((365,2),dtype=np.int64))
        key = 'eea_l0/multilayer_informed_primary/k%d'%budget
        ledger.append(dict(coordinate_key=key,case='eea_l0',budget=budget,order_name='multilayer_informed_primary',
            owner_key=key,status='primary_saved_prediction',selected_rows=list(range(budget)),daily_columns=complete['sample_daily_columns']))
        for j,view in enumerate(('all_network','fixed_sentinel')):
            value = complete['views'][view];column = complete['sample_daily_columns'][view]
            columns[column] = dict(coordinate_key=key,view=view)
            counts = np.full(365,value['valid_count']//365,dtype=np.int64)
            counts[:value['valid_count']%365] += 1
            new['valid_count'][:,j] = counts;old['valid_count'][:,column] = counts
            new['model_sse'][:,j] = value['tikhonov_sse']/365
            old['model_sse'][:,column] = value['sample_lmmse_sse']/365
            new['matched_reference_sse'][:,j] = value['matched_reference_sse']/365
            old['matched_reference_sse'][:,column] = value['matched_reference_sse']/365
        for name,array in new.items():np.save(directory/(name+'.npy'),array,allow_pickle=False)
        (directory/'complete.json').write_text(json.dumps(complete),encoding='utf-8')
    for name,array in old.items():
        np.save(sample_path/(name+'.npy'),array,allow_pickle=False)
        report['artifacts'][name+'.npy'] = dict(shape=list(array.shape),dtype=str(array.dtype))
    for name,value in (('complete',report),('columns',columns),('ledger',ledger)):
        (sample_path/(name+'.json')).write_text(json.dumps(value),encoding='utf-8')
    return spec


class ElevenStoredContracts(unittest.TestCase):
    def test_all_eleven_daily_pairs_and_k3_uninspected_with_bounded_actual_command(self):
        records = local_records();spec = c.bindings(lambda p:records[str(p).replace('\\','/')])
        wire = c.command_for(spec)
        self.assertLessEqual(len(wire.encode()),65536)
        print('synthetic_full_eleven_request_bytes='+str(len(wire.encode())))
        with synthetic_directory() as path:
            actual = generate(spec,path)
            result = c.verify_stored(actual)
        self.assertEqual(result['budgets'],list(c.original.BUDGETS))
        self.assertEqual(len(result['targets']),11)
        self.assertEqual(result['checked_new_daily_columns'],22)
        self.assertFalse(result['k3_arrays_or_exit_read'])
        self.assertTrue(result['daily_counts_exact'])
        self.assertTrue(result['original_column_ownership_equal'])

    def test_missing_local_copy_and_budget_ownership_mismatch_are_rejected(self):
        records = local_records()
        first = c.original.record_path(7,'first_copy').relative_to(ROOT).as_posix()
        missing = dict(records);del missing[first]
        with self.assertRaises(KeyError):c.bindings(lambda p:missing[str(p).replace('\\','/')])
        wrong = copy.deepcopy(records);wrong[first]['budget'] = 15
        with self.assertRaisesRegex(RuntimeError,'budget receipt/first summary identity'):
            c.bindings(lambda p:wrong[str(p).replace('\\','/')])
        spec = c.bindings(lambda p:records[str(p).replace('\\','/')])
        with synthetic_directory() as path:
            actual = generate(spec,path)
            ledger_path = Path(actual['sample'])/'ledger.json'
            ledger = json.loads(ledger_path.read_text(encoding='utf-8'))
            ledger[0]['budget'] = 15
            ledger_path.write_text(json.dumps(ledger),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'sample budget ownership differs'):c.verify_stored(actual)


if __name__=='__main__':unittest.main()
