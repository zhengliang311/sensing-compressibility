"""New remaining verifier body against real-shaped synthetic cross-block publications."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from tests.test_stage2_eea_webtris_matched_placement_random_remaining_20261117_r1 import remaining_fixture,run_remaining,fixtures,w

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
from verify_stage2_eea_webtris_matched_placement_random_remaining_once_20261117_r1 import REMOTE


@contextlib.contextmanager
def persisted(case):
    load=np.load;shard='random11_21';root=w.output_for(case,shard).as_posix()
    with remaining_fixture(case) as f:
        with fixtures.memory_output() as data,contextlib.redirect_stdout(io.StringIO()):report=run_remaining(case,f)
        sources={};loads=[]
        arrays=dict(validation_ids=f.loaded.binding.physical_ids,ranking=f.loaded.binding.complete_ranking,
            sentinel_rows=f.loaded.binding.sentinel_rows,sentinel_ids=f.loaded.binding.physical_ids[f.loaded.binding.sentinel_rows],
            mask=f.loaded.mask,timestamps=f.loaded.timestamps)
        for role,a in arrays.items():
            out=io.BytesIO();np.save(out,a,allow_pickle=False);path='memory/input/'+role+'.npy';data[path]=out.getvalue()
            sources[role]=dict(path=path,max_bytes=len(data[path]),shape=list(a.shape),dtype=str(a.dtype))
        for role,value in [('placement_complete',f.complete),('placement_orders',f.orders)]:
            path='memory/input/'+role+'.json';data[path]=json.dumps(value).encode();sources[role]=dict(path=path)
        for path,value in f.owner_documents.items():data[path]=json.dumps(value).encode()
        spec=SimpleNamespace(name='random_record_verifier_worker',loader=SimpleNamespace(exec_module=lambda m:None))
        argv=['verify',case,'node004','t1000',shard,'installed-remaining-worker',root,json.dumps(report),json.dumps(f.receipts)]
        def array(path,**kwargs):
            name=path.as_posix();loads.append(name)
            if '/deterministic/' in name or '/random00_10/' in name:raise AssertionError('old daily arrays are outside this verifier')
            return load(io.BytesIO(data[name]),allow_pickle=False)
        with patch.dict(sys.modules,{}),patch.object(sys,'argv',argv),patch.object(socket,'gethostname',return_value='node004'),\
                patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),\
                patch.object(importlib.util,'spec_from_file_location',return_value=spec),patch.object(importlib.util,'module_from_spec',return_value=w),\
                patch.object(w,'source_inputs',return_value=sources),patch.object(Path,'open',lambda p,*a,**k:io.BytesIO(data[p.as_posix()])),\
                patch.object(Path,'stat',lambda p:SimpleNamespace(st_size=len(data[p.as_posix()]))),patch.object(np,'load',side_effect=array):
            yield SimpleNamespace(data=data,root=root,load=load,loads=loads)


class RemainingPersistedVerifier(unittest.TestCase):
    def test_both_cases_accept_dynamic_range_with_actual_first_and_deterministic_owner_metadata(self):
        for case in w.CASES:
            with self.subTest(case=case),persisted(case) as p,contextlib.redirect_stdout(io.StringIO()) as capture:
                exec(compile(REMOTE,'<new-remaining-verifier>','exec'),{})
                result=json.loads(capture.getvalue())
                self.assertEqual(result['state'],'RANDOM_REMAINING_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED')
                self.assertEqual(result['random_range'],[11,22]);self.assertEqual(result['shard'],'random11_21')
                self.assertEqual(result['status_counts'],dict(computed=1,exact_set_alias=21))
                self.assertEqual(result['daily_columns'],2);self.assertEqual(result['within_shard_aliases'],1)
                self.assertEqual(set(result['external_owner_sources']),{w.output_for(case,s).as_posix() for s in ('deterministic','random00_10')})
                self.assertFalse(result['old_daily_arrays_read']);self.assertFalse(result['prediction_recomputed'])
                self.assertFalse(result['future_read']);self.assertFalse(result['inference'])

    def test_changed_new_count_and_previous_random_owner_chain_are_rejected(self):
        for case in w.CASES:
            with self.subTest(case=case),persisted(case) as p:
                path=p.root+'/valid_count.npy';original=p.data[path]
                counts=p.load(io.BytesIO(original),allow_pickle=False);counts[0,0]+=1
                buf=io.BytesIO();np.save(buf,counts,allow_pickle=False);p.data[path]=buf.getvalue()
                with self.assertRaisesRegex(ValueError,'day-level raw-valid count'):
                    exec(compile(REMOTE,'<new-remaining-verifier>','exec'),{})
                p.data[path]=original
                path=(w.output_for(case,'random00_10')/'ledger.json').as_posix()
                ledger=json.loads(p.data[path]);owner=next(r for r in ledger if r['coordinate_key']==case+'/uniform_random_01/k1')
                owner['status']='exact_set_alias';p.data[path]=json.dumps(ledger).encode()
                with self.assertRaisesRegex(ValueError,'not the original direct physical owner'):
                    exec(compile(REMOTE,'<new-remaining-verifier>','exec'),{})


if __name__=='__main__':unittest.main()
