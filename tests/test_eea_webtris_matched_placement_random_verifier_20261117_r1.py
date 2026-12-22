"""Execute the new persisted random-block verifier entirely on synthetic bytes."""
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

from tests.test_stage2_eea_webtris_matched_placement_random_20261117_r1 import random_fixture, memory_output, run_synthetic, w

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
from verify_stage2_eea_webtris_matched_placement_random_once_20261117_r1 import REMOTE


@contextlib.contextmanager
def persisted(case):
    load=np.load
    with random_fixture(case) as f:
        with memory_output() as data,contextlib.redirect_stdout(io.StringIO()):
            summary=run_synthetic(case,f)
        sources={};loads=[]
        arrays=dict(validation_ids=f.loaded.binding.physical_ids,ranking=f.loaded.binding.complete_ranking,
            sentinel_rows=f.loaded.binding.sentinel_rows,sentinel_ids=f.loaded.binding.physical_ids[f.loaded.binding.sentinel_rows],
            mask=f.loaded.mask,timestamps=f.loaded.timestamps)
        for role,a in arrays.items():
            buf=io.BytesIO();np.save(buf,a,allow_pickle=False)
            path='memory/input/'+role+'.npy';data[path]=buf.getvalue()
            sources[role]=dict(path=path,max_bytes=len(data[path]),shape=list(a.shape),dtype=str(a.dtype))
        for role,record in [('placement_complete',f.complete),('placement_orders',f.orders)]:
            path='memory/input/'+role+'.json';data[path]=json.dumps(record).encode();sources[role]=dict(path=path)
        for name,record in f.predecessor.items():data[(w.output_for(case,'deterministic')/name).as_posix()]=json.dumps(record).encode()
        spec=SimpleNamespace(name='random_record_verifier_worker',loader=SimpleNamespace(exec_module=lambda x:None))
        argv=['verify',case,'node003','t999','unchanged-source','memory/random',json.dumps(summary)]
        def read_array(path,**kwargs):
            path=path.as_posix();loads.append(path)
            if '/deterministic/' in path:raise AssertionError('accepted old daily array must not be reopened')
            return load(io.BytesIO(data[path]),allow_pickle=False)
        with patch.dict(sys.modules,{}),patch.object(sys,'argv',argv),patch.object(socket,'gethostname',return_value='node003'),\
                patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),\
                patch.object(importlib.util,'spec_from_file_location',return_value=spec),\
                patch.object(importlib.util,'module_from_spec',return_value=w),patch.object(w,'source_inputs',return_value=sources),\
                patch.object(Path,'open',lambda p,*a,**k:io.BytesIO(data[p.as_posix()])),\
                patch.object(Path,'stat',lambda p:SimpleNamespace(st_size=len(data[p.as_posix()]))),\
                patch.object(np,'load',side_effect=read_array):
            yield SimpleNamespace(data=data,loads=loads,load=load)


class FirstRandomPersistedVerifier(unittest.TestCase):
    def test_both_cases_accept_new_daily_losses_and_only_small_external_owner_metadata(self):
        for case in w.CASES:
            with self.subTest(case=case),persisted(case) as p,contextlib.redirect_stdout(io.StringIO()) as captured:
                exec(compile(REMOTE,'<new-random-verifier>','exec'),{})
                result=json.loads(captured.getvalue())
                self.assertEqual(result['state'],'RANDOM_FIRST_PERSISTED_DAILY_AND_DIRECT_OWNERS_VERIFIED')
                self.assertEqual(result['status_counts'],dict(computed=3,exact_set_alias=19))
                self.assertEqual(result['random_range'],[0,11])
                self.assertEqual(result['daily_columns'],6)
                self.assertGreater(result['within_shard_aliases'],0)
                self.assertEqual(result['external_owner_sources'],[w.output_for(case,'deterministic').as_posix()])
                self.assertFalse(result['old_daily_arrays_read']);self.assertFalse(result['prediction_recomputed'])
                self.assertFalse(result['future_read']);self.assertFalse(result['inference'])
                self.assertFalse(any('/deterministic/' in path for path in p.loads))

    def test_changed_new_day_count_and_alias_source_each_hold(self):
        for case in w.CASES:
            with self.subTest(case=case),persisted(case) as p:
                path='memory/random/valid_count.npy';original=p.data[path]
                counts=p.load(io.BytesIO(original),allow_pickle=False);counts[0,0]+=1
                buf=io.BytesIO();np.save(buf,counts,allow_pickle=False);p.data[path]=buf.getvalue()
                with self.assertRaisesRegex(ValueError,'day-level raw-valid count'):
                    exec(compile(REMOTE,'<new-random-verifier>','exec'),{})
                p.data[path]=original
                ledger=json.loads(p.data['memory/random/ledger.json'])
                alias=next(row for row in ledger if row['status']=='exact_set_alias')
                alias['daily_source']='unrelated/random11_21'
                p.data['memory/random/ledger.json']=json.dumps(ledger).encode()
                with self.assertRaisesRegex(ValueError,'physical prefix or direct owner'):
                    exec(compile(REMOTE,'<new-random-verifier>','exec'),{})


if __name__=='__main__':unittest.main()
