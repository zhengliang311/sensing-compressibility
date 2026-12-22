import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
w=importlib.import_module('stage2_epa_88101_matched_decoder_contrast_20261116_r1')
s=importlib.import_module('stage2_epa_88101_paired_inference_math_20261110_r1')
c=importlib.import_module('prepare_submit_stage2_epa_matched_decoder_contrast_once_20261116_r1')


class NewDirectComparisonsOnly(unittest.TestCase):
    def test_unique_pairs_and_exact_daily_count(self):
        sse=np.ones((365,88))
        counts=np.ones((365,88),dtype=np.int64)
        ledger=[]
        for i,(case,k,view) in enumerate(w.KEYS):
            ledger.extend([[case,m,k,view,'available',j] for m,j in zip(w.METHODS,(i,87-i))])
            sse[:,i]+=i
        ledger.reverse()
        delta,n=w.pair(ledger,sse,counts)
        np.testing.assert_array_equal(delta[0],np.arange(44))
        self.assertEqual(n.shape,(365,44))
        counts[31,87]+=1
        with self.assertRaisesRegex(ValueError,'raw-valid counts differ'):
            w.pair(ledger,sse,counts)

    def test_full_common_two_sided_in_memory(self):
        i=np.arange(365,dtype='float64')
        values=np.zeros((365,44))
        values[:,0]=10+np.sin(i/7)
        values[:,1]=-values[:,0]
        values[:,2]=.25
        values[:,3]=np.cos(i/9)
        n=np.ones((365,44),dtype=np.int64)
        n[:,4]=0
        rows,critical=w.inference(values,n,s.day_indices)
        self.assertEqual([tuple(row[:3]) for row in rows],w.KEYS)
        self.assertTrue(0 < critical < 9)
        self.assertGreater(rows[0][5],0)
        self.assertLess(rows[1][6],0)
        self.assertAlmostEqual(rows[0][5],-rows[1][6])
        self.assertEqual(rows[2][3:], [.25,None,None,None,'undefined_draw_or_nonpositive_sd'])
        self.assertIsNone(rows[4][3])
        self.assertLess(len(json.dumps(rows,allow_nan=False).encode('utf-8')),20000)

    def test_unchanged_original_inputs_and_unaccepted_review_hold(self):
        wire,members=c.bundle()
        self.assertEqual(len(members),2)
        self.assertEqual(len(json.loads(wire)),2)
        source=w.source_inputs()
        self.assertEqual(set(source),{'daily_complete','day_start_us','model_sse','valid_count','reader','sampler'})
        self.assertTrue(str(w.SOURCE).endswith('20261110_r2/two_cases'))
        self.assertNotEqual(c.SIGNATURE,c.original.descriptor('node003')['signature'])
        with patch.object(c,'read',return_value={}),patch.object(c.access,'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError,'independent'):
                c.prepare()
            session.assert_not_called()

    def test_actual_remote_admission_calls_new_design_interface(self):
        env=dict(worker=w,binding=c.read(c.CONFIG))
        line=next(s for s in c.NODE.splitlines() if s.startswith('worker.validate_design'))
        exec(line,env)
        self.assertNotIn('worker.definition()',c.NODE)
        env['binding']['interval']['sides']='one-sided'
        with self.assertRaisesRegex(ValueError,'frozen comparison'):
            exec(line,env)
