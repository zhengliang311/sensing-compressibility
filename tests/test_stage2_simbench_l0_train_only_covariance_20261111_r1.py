"""FIRST5: new SimBench file/coordinate and sole-controller integration only."""
import ast
import base64
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts.revision import stage2_simbench_l0_train_only_covariance_20261111_r1 as worker
from scripts.revision import prepare_submit_stage2_simbench_l0_train_only_covariance_once_20261111_r1 as control

ROOT=Path(__file__).resolve().parents[1]
CAPTURE='logs/sensing_missing_seq8_simbench_metadata_20261111_r1.simbench.capture.json'


def original_metadata():
    capture=json.loads((ROOT/CAPTURE).read_text(encoding='utf-8'))
    if not capture['capture_complete'] or capture['scientific_arrays_read']:
        raise AssertionError('actual complete metadata-only capture required')
    entries={row['path']:row['value'] for row in capture['files']}
    inputs=worker.source_inputs()
    return [entries[inputs[k]['path']] for k in ('training_manifest','boundary_complete')]


class SimBenchOwnTraining(unittest.TestCase):
    def test_original_metadata_and_fixed_own_configuration(self):
        manifest,complete=original_metadata()
        self.assertEqual(worker.validate_metadata(manifest,complete),manifest['split']['training'])
        self.assertEqual(json.loads((ROOT/control.CONFIG_PATH).read_text(encoding='utf-8')),worker.binding_definition())
        self.assertEqual((worker.SPEC['rows'],worker.SPEC['N'],worker.SPEC['K_op']),(21082,1942,81))
        self.assertEqual(manifest['preprocessing']['missing_value_imputation'],'none_all_source_values_finite')
        self.assertEqual(manifest['artifacts']['train_model_input_z.npy']['shape'],[21082,1942])

    def test_wrong_original_view_normalization_or_shape_cannot_join(self):
        manifest,complete=original_metadata()
        altered=copy.deepcopy(manifest); altered['split']['training']['half_open_rows']=[21082,24596]
        with self.assertRaises(ValueError): worker.validate_metadata(altered,complete)
        altered=copy.deepcopy(manifest); altered['preprocessing']['fit_partition']='full_window'
        with self.assertRaises(ValueError): worker.validate_metadata(altered,complete)
        altered=copy.deepcopy(manifest); altered['artifacts']['train_model_input_z.npy']['shape']=[3514,1942]
        with self.assertRaises(ValueError): worker.validate_metadata(altered,complete)
        altered=copy.deepcopy(complete); altered['training_graph_input_manifest_sha256']='another_training_view'
        with self.assertRaises(ValueError): worker.validate_metadata(manifest,altered)

    def test_own_training_axes_inverse_and_direct_math_receive_only_supplied_matrix(self):
        target=dict(worker.SPEC,N=2,rows=3,first_timestamp_us=0,last_timestamp_us=1800000000)
        arrays=dict(model=np.array([[1.,2.],[2.,0.],[4.,3.]],dtype=np.float64),ids=np.array([9,17],dtype=np.int64),
            timestamps=np.array([0,900000000,1800000000],dtype=np.int64),
            center=np.array([1.,1.]),scale=np.array([.01,.02]))
        self.assertIs(worker.validate_training_arrays(arrays,target),arrays['model'])
        for role,value in [('ids',np.array([9,9],dtype=np.int64)),('timestamps',arrays['timestamps']+1),
                ('scale',np.array([0.,.02])),('model',np.full((3,2),np.nan))]:
            with self.subTest(role=role),self.assertRaises(ValueError):
                worker.validate_training_arrays(dict(arrays,**{role:value}),target)
        numerical=Mock(); expected=object(); numerical.fit_training_covariance.return_value=expected
        numerical.read_inputs.side_effect=AssertionError('case-specific old input reader must not run')
        numerical.publish.side_effect=AssertionError('old case publisher must not run')
        self.assertIs(worker.fit_bound_training(arrays['model'],numerical),expected)
        numerical.fit_training_covariance.assert_called_once_with(arrays['model'],np=worker.np)
        numerical.read_inputs.assert_not_called(); numerical.publish.assert_not_called()

    def test_new_source_pair_posix_command_and_only_bound_training_inputs(self):
        wire,inventory=control.members(); members=json.loads(wire)
        self.assertEqual([r['name'] for r in inventory],[worker.NAME+'.py',worker.NAME+'.json'])
        self.assertEqual(json.loads(base64.b64decode(members[1]['body_b64'])),worker.binding_definition())
        item=control.descriptor('node003')
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(1,4096,0,False))
        self.assertIn('timeout 3600s env',item['command']); self.assertNotIn('\\',item['command'])
        self.assertIn(worker.NAME+'.py --write',item['command'])
        inputs=control.inputs_for()
        self.assertEqual(set(inputs),{'math_source','training_manifest','boundary_complete','model','ids','timestamps','center','scale','runtime'})
        for role,entry in inputs.items():
            self.assertNotIn('\\',entry['path'])
            self.assertFalse(any(token in entry['path'] for token in ('validation_visible','sealed_future','train_voltage_pu.npy','guidance.npz','ranking.npy')))
            if role not in ('math_source','runtime'): self.assertTrue(entry['path'].startswith(worker.BOUNDARY.as_posix()+'/'))
        ast.parse(control.NODE,feature_version=(3,10))
        self.assertIn('source_bindings=worker.load_math()',control.NODE)

    def test_review_before_session_and_failed_result_retained_before_stop(self):
        with patch.object(control,'read',return_value={}),patch.object(control.access,'KeyObservationSession') as session,patch.object(control,'save') as save:
            with self.assertRaisesRegex(RuntimeError,'independent review'): control.prepare()
            session.assert_not_called(); save.assert_not_called()
        events=[]
        with patch.object(control,'save',side_effect=lambda *args:events.append('retained')),patch.object(control.json,'loads',side_effect=lambda value:events.append('parsed') or {'ok':True}):
            self.assertEqual(control.retain('new',SimpleNamespace(returncode=0,stdout='{}',stderr=''),'GPU2'),{'ok':True})
            self.assertEqual(events,['retained','parsed']); events.clear()
            with self.assertRaisesRegex(RuntimeError,'no later remote/CLI/replay'):
                control.retain('failed',SimpleNamespace(returncode=1,stdout='unparsed',stderr='error'),'GPU2')
            self.assertEqual(events,['retained'])


if __name__=='__main__': unittest.main()
