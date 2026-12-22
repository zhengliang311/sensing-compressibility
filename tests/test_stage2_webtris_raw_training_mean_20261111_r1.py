"""FIRST3 raw-training reference contracts; only original small metadata and memory."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from scripts.revision import stage2_webtris_raw_training_mean_20261111_r1 as worker
from scripts.revision import prepare_submit_stage2_webtris_raw_training_mean_once_20261111_r1 as control

ROOT=Path(__file__).resolve().parents[1]


class RawTrainingReference(unittest.TestCase):
    def test_original_metadata_training_window_and_raw_declaration_binding(self):
        directory=ROOT/'logs/stage1b_webtris_boundary_originals_20261017_r1'
        manifest=json.loads((directory/'full_training__manifest.json').read_text(encoding='utf-8'))
        complete=json.loads((directory/'complete.json').read_text(encoding='utf-8'))
        self.assertEqual(worker.validate_metadata(manifest,complete)['training_observed_count'],2981017)
        for changed in ('window','raw_axis','raw_dtype'):
            m,c=copy.deepcopy(manifest),copy.deepcopy(complete)
            if changed=='window':m['summary']['train_last']='2024-03-03T23:45:00.000000'
            elif changed=='raw_axis':m['artifacts']['train_volume.npy']['shape'][1]-=1
            else:m['artifacts']['train_volume.npy']['dtype']='float32'
            with self.subTest(changed=changed),self.assertRaises(ValueError):worker.validate_metadata(m,c)

    def test_observed_raw_arithmetic_mean_missing_zero_and_zero_count(self):
        raw=np.array([[0.,np.nan,np.nan],[8.,10.,np.nan],[4.,14.,np.nan]],dtype=np.float64)
        mask=np.isfinite(raw);mean,count=worker.observed_mean(raw,mask)
        np.testing.assert_array_equal(count,[3,2,0]);np.testing.assert_array_equal(mean[:2],[4.,12.]);self.assertTrue(np.isnan(mean[2]))
        self.assertNotEqual(mean[0],np.expm1(np.log1p(raw[:,0]).mean()))
        wrong=mask.copy();wrong[0,1]=True
        with self.assertRaises(ValueError):worker.observed_mean(raw,wrong)
        wrong_raw=raw.copy();wrong_raw[0,0]=-1
        with self.assertRaises(ValueError):worker.observed_mean(wrong_raw,mask)

    def test_minimal_new_configuration_dispatch_authority_and_result_first(self):
        self.assertEqual(json.loads((ROOT/control.CONFIG).read_text(encoding='utf-8')),worker.binding_definition())
        self.assertEqual(set(worker.source_inputs()),{'boundary_manifest','boundary_complete','raw','mask','timestamps','ids'})
        self.assertEqual(len(control.inputs_for()),7)
        item=control.descriptor('node003')
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(1,1024,0,False))
        self.assertIn('timeout 300s env',item['command']);self.assertNotIn('\\',item['command'])
        self.assertEqual(control.AUTHORITY,'logs/sensing_stage1ab_parallel_continuation_20261111_r1.json')
        with patch.object(control,'read',return_value={}),patch.object(control.access,'KeyObservationSession') as session,patch.object(control,'save'):
            with self.assertRaisesRegex(RuntimeError,'independent review'):control.prepare()
            session.assert_not_called()
        events=[]
        with patch.object(control,'save',side_effect=lambda *args:events.append('saved')),patch.object(control.json,'loads',side_effect=lambda value:events.append('parsed') or {}):
            control.retain('ok',SimpleNamespace(returncode=0,stdout='{}',stderr=''),'GPU2')
            self.assertEqual(events,['saved','parsed']);events.clear()
            with self.assertRaisesRegex(RuntimeError,'no later remote/CLI/replay'):control.retain('failed',SimpleNamespace(returncode=1,stdout='bad',stderr='failed'),'GPU2')
            self.assertEqual(events,['saved'])


if __name__=='__main__':unittest.main()
