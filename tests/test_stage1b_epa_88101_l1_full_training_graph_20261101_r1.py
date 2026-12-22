"""FIRST two thin-binding contracts; headers/mocks only, no graph computation."""
import ast
import base64
import copy
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
import stage1b_epa_88101_l1_full_training_graph_20261101_r1 as worker
import prepare_submit_stage1b_epa_88101_l1_full_training_graph_once_20261101_r1 as control


class FirstOwnFitGraphBinding(unittest.TestCase):
    def test_actual_boundary_gate_and_only_single_four_cpu_training_shard(self):
        binding=control.definition();self.assertEqual(binding['boundary_acceptance']['main']['task_id'],'t26116')
        self.assertEqual(binding['case'],'L1__full_training');self.assertEqual(control.ROOT,worker.ROOT.as_posix())
        bad=copy.deepcopy(binding);bad['boundary_acceptance']['independent']['original_exit_code']=1
        arrays=SimpleNamespace(load=Mock(side_effect=AssertionError('unaccepted input must not open')))
        with self.assertRaisesRegex(RuntimeError,'acceptance is required'):worker.read_fitting_arrays(worker.BOUNDARY,bad,arrays)
        arrays.load.assert_not_called()
        with self.assertRaises(RuntimeError):worker.validate_binding(dict(binding,case='L2__full_training'))
        item=control.task(['node003']);self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(4,8192,0,False))
        self.assertIn('--jobs 4 --write',item['command']);self.assertIn('timeout 86400s',item['command'])
        self.assertTrue(all(control.ENV[key]=='1' for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')))
        inputs=control.source_inputs(binding);self.assertEqual(len(inputs),7)
        self.assertTrue(all(row['path'].startswith('/home/') and '\\' not in row['path'] and 'held' not in row['path'] for row in inputs.values()))

    def test_training_only_header_binding_jobs4_exclusive_output_and_ast(self):
        binding=json.loads(control.CONFIG.read_text(encoding='utf-8'))
        shapes={'train_model_input_z.npy':([worker.ROWS,worker.N],'float64'),'train_timestamps_us.npy':([worker.ROWS],'int64'),
            'coordinates_lat_lon.npy':([worker.N,2],'float64'),'node_ids.npy':([worker.N],'<U11'),'train_observed.npy':([worker.ROWS,worker.N],'bool')}
        headers={name:SimpleNamespace(shape=tuple(shape),dtype=dtype) for name,(shape,dtype) in shapes.items()}
        manifest=dict(schema=worker.BOUNDARY_SCHEMA,scale_id=worker.SCALE_ID,source_unit='Micrograms/cubic meter (LC)',source_task_id='t24652',
            summary=dict(case=worker.CASE,view=worker.VIEW,scale='L1',train_rows=worker.ROWS,retained_stations=worker.N),
            training_cohort_definition=dict(primary_parameter='88101',fitting_view=worker.VIEW,source_task_id='t24652',original_static_cohort_replaced=False),
            artifacts={name:dict(shape=shape,dtype=dtype) for name,(shape,dtype) in shapes.items()})
        loaded=[]
        def load(path,**kwargs):
            self.assertIsInstance(path,Path);self.assertEqual(kwargs,dict(mmap_mode='r',allow_pickle=False));loaded.append(path.name);return headers[path.name]
        with patch.object(worker.Path,'open',return_value=io.StringIO('{}')),patch.object(worker.json,'load',return_value=manifest):
            arrays,_=worker.read_fitting_arrays(worker.BOUNDARY,binding,SimpleNamespace(load=load))
        self.assertEqual(loaded,list(worker.TRAIN_FILES));self.assertTrue(all('held' not in name for name in loaded))
        adapter=SimpleNamespace(build_training_graph=Mock(return_value='synthetic_graph_result'))
        self.assertEqual(worker.fit_graph(arrays,Path('/synthetic_workspace'),adapter),'synthetic_graph_result')
        self.assertEqual(adapter.build_training_graph.call_args.kwargs,dict(workspace=Path('/synthetic_workspace'),jobs=4))
        occupied=Mock();occupied.mkdir.side_effect=FileExistsError('occupied')
        with self.assertRaises(FileExistsError):worker.prepare_workspace(occupied)
        occupied.mkdir.assert_called_once_with()
        wire=[]
        for name in control.NAMES:
            body=(control.LOCAL/('configs' if name.endswith('.json') else 'scripts/revision')/name).read_bytes()
            wire.append(dict(name=name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
            if name.endswith('.py'):ast.parse(body,feature_version=(3,10))
        self.assertLessEqual(len(json.dumps(wire).encode('ascii')),65536)
        ast.parse(Path(control.__file__).read_bytes(),feature_version=(3,10));ast.parse(control.NODE,feature_version=(3,10))


if __name__=='__main__':unittest.main()
