"""Exercise the new persisted-output verifier without any external IO."""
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

from tests.test_eea_webtris_matched_placement_scoring_20261117_r1 import (
    helper, kernel, memory_output, scoring, synthetic, w,
)

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
from verify_stage2_eea_webtris_matched_placement_pilot_once_20261117_r1 import REMOTE


class VerifyOriginalDailyArtifacts(unittest.TestCase):
    def test_persisted_source_accepts_valid_pair_and_holds_changed_count(self):
        load=np.load
        for case in w.CASES:
            with self.subTest(case=case),synthetic(case) as f:
                with memory_output() as published,contextlib.redirect_stdout(io.StringIO()):
                    summary=w.run(case,task='t42',node='node003',output='virtual_pilot',loaded=f.loaded,
                        placement_complete=f.complete,placement_orders=f.orders,primary_complete=f.primary,
                        kernel=kernel,scoring=scoring,helper=helper,truth_loader=lambda:f.truth,
                        primary_loader=f.predictions.__getitem__)
                arr=dict(validation_ids=f.loaded.binding.physical_ids,ranking=f.loaded.binding.complete_ranking,
                    sentinel_rows=f.loaded.binding.sentinel_rows,sentinel_ids=f.loaded.binding.physical_ids[f.loaded.binding.sentinel_rows],
                    mask=f.loaded.mask,timestamps=f.loaded.timestamps)
                sources={}
                for role,value in arr.items():
                    v=io.BytesIO();np.save(v,value,allow_pickle=False)
                    loc='virtual_input/'+role+'.npy';published[loc]=v.getvalue()
                    sources[role]=dict(path=loc,max_bytes=len(published[loc]),shape=list(value.shape),dtype=str(value.dtype))
                for role,value in [('placement_complete',f.complete),('placement_orders',f.orders),('primary_complete',f.primary)]:
                    loc='virtual_input/'+role+'.json';published[loc]=json.dumps(value).encode();sources[role]=dict(path=loc)
                spec=SimpleNamespace(name='pilot_record_verifier_worker',loader=SimpleNamespace(exec_module=lambda x:None))
                argv=['verify',case,'node003','t42','unchanged-source','virtual_pilot',json.dumps(summary)]
                with patch.dict(sys.modules,{}),patch.object(sys,'argv',argv),patch.object(socket,'gethostname',return_value='node003'),\
                        patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),\
                        patch.object(importlib.util,'spec_from_file_location',return_value=spec),\
                        patch.object(importlib.util,'module_from_spec',return_value=w),patch.object(w,'source_inputs',return_value=sources),\
                        patch.object(Path,'open',lambda p,*a,**k:io.BytesIO(published[p.as_posix()])),\
                        patch.object(Path,'stat',lambda p:SimpleNamespace(st_size=len(published[p.as_posix()]))),\
                        patch.object(np,'load',lambda p,**k:load(io.BytesIO(published[p.as_posix()]),allow_pickle=False)):
                    with contextlib.redirect_stdout(io.StringIO()) as result:
                        exec(compile(REMOTE,'<new-verifier>','exec'),{})
                    found=json.loads(result.getvalue())
                    self.assertEqual(found['state'],'DETERMINISTIC_PILOT_PERSISTED_DAILY_AND_OWNERS_VERIFIED')
                    self.assertEqual(found['primary_coordinates'],2)
                    key='virtual_pilot/valid_count.npy'
                    bad=load(io.BytesIO(published[key]),allow_pickle=False);bad[0,0]+=1
                    v=io.BytesIO();np.save(v,bad,allow_pickle=False);published[key]=v.getvalue()
                    with self.assertRaisesRegex(ValueError,'day-level raw-valid count'):
                        exec(compile(REMOTE,'<new-verifier>','exec'),{})
