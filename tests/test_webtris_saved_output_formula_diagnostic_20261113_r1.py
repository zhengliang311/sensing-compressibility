"""FIRST5 sparse formula contracts, synthetic arrays only, no real data I/O."""
from contextlib import redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, mock_open, patch

import numpy as np

from scripts.revision import stage2_webtris_saved_output_formula_diagnostic_20261113_r1 as worker


def fixture():
    n,t,target=743,2016,600
    ids=np.asarray(['%05d'%i for i in range(n)],dtype='<U5');ids[target]='5622'
    model=np.zeros((t,n),dtype=np.float64)
    model[500,400]=8.;model[501,400]=7.
    model[700,500]=20.;model[701,500]=18.
    center=np.full(n,np.log1p(10.),dtype=np.float64)
    truth=np.expm1(model+center)
    mask=np.zeros((t,n),dtype=bool);mask[:,[0,1,400,500]]=True;mask[192:,target]=True
    mean=np.full(n,.05,dtype=np.float64)
    covariance=np.eye(n,dtype=np.float64)
    observed=[0,1,400,500];weights=[.1,.2,.3,.4]
    for j,w in zip(observed,weights):covariance[j,target]=covariance[target,j]=w
    covariance[target,target]=1.+sum(w*w for w in weights)
    a=dict(ids=ids,fit_ids=ids.copy(),boundary_ids=ids.copy(),model=model,truth=truth,mask=mask,
        mean=mean,covariance=covariance,center=center,ranking=np.arange(n,dtype=np.int64),
        sentinel_rows=np.arange(668,743,dtype=np.int64),sentinel_ids=ids[668:].copy(),
        timestamps=np.arange(np.datetime64('2024-02-12','us'),np.datetime64('2024-03-04','us'),np.timedelta64(15,'m')).astype(np.int64))
    # Independent closed-form oracle: every selected coefficient submatrix is identity.
    for k in worker.BUDGETS:
        z=np.full(t,mean[target],dtype=np.float64)
        for j,w in zip(observed,weights):
            if j<k:z+=(model[:,j]-mean[j])*w
        column=np.expm1(z+center[target])
        a['prediction_'+str(k)]=np.broadcast_to(column[:,None],(t,n))
    return a


class SparseSavedFormula(unittest.TestCase):
    def test_bound_configuration_sources_and_no_full_prediction_call(self):
        config=json.loads(Path('configs/'+worker.NAME+'.json').read_text(encoding='utf-8'))
        self.assertEqual(config,worker.binding_definition())
        sources=worker.source_inputs()
        self.assertEqual(len(sources),20)
        self.assertEqual([sources['prediction_'+str(k)]['path'].split('/')[-2] for k in worker.BUDGETS],['k0372','k0492','k0520'])
        self.assertFalse(any('future' in row['path'] for row in sources.values()))
        self.assertEqual(worker.specification()['target_physical_id'],'5622')
        self.assertEqual(worker.load_math()['diagnostic_worker'],str(Path(worker.__file__).resolve()))

    def test_four_union_times_twelve_sparse_direct_formulas_match_independent_oracle(self):
        a=fixture();original=a['prediction_492'][:,600].copy();result=worker.diagnose(a)
        self.assertEqual(result['union_rows'],[500,501,700,701])
        self.assertEqual(result['diagnostic_coordinates'],12)
        self.assertEqual(result['target_observed_count'],1824)
        self.assertEqual([len(r['top2']) for r in result['selected_top_errors']],[2,2])
        self.assertLess(max(r['relative_difference'] for r in result['records']),1e-12)
        self.assertLess(max(r['saved_model_input_transform_max_abs_difference'] for r in result['records']),1e-12)
        self.assertLess(max(r['linear_solve_normalized_residual_inf'] for r in result['records']),1e-12)
        r=next(r for r in result['records'] if r['budget']==492 and r['row_index']==500)
        self.assertEqual(r['available_count'],3)
        self.assertEqual(r['top3_signed_contributions'][0]['physical_id'],'00400')
        self.assertTrue(r['top3_signed_contributions'][0]['added_after372'])
        self.assertTrue(np.array_equal(original,a['prediction_492'][:,600]))

    def test_input_transform_mismatch_is_reported_separately_from_saved_prediction_formula(self):
        a=fixture();a['model'][500,400]+=1.
        result=worker.diagnose(a)
        r=next(r for r in result['records'] if r['budget']==492 and r['row_index']==500)
        self.assertGreater(r['saved_model_input_transform_max_abs_difference'],.99)
        self.assertGreater(r['relative_difference'],.1)
        self.assertLess(r['target_model_input_transform_abs_difference'],1e-12)
        self.assertFalse(result['model_refit'])
        self.assertFalse(result['clipping_or_retuning'])

    def test_actual_metadata_declaration_loader_then_sparse_diagnostic_and_bad_dtype_stop(self):
        a=fixture();sources=worker.source_inputs()
        groups={
            'input_complete':('ids','timestamps','model','truth','mask'),
            'fit_complete':('mean','covariance','fit_ids'),
            'boundary_manifest':('boundary_ids','center'),
            'partition_case':('ranking','sentinel_rows','sentinel_ids')}
        declarations={name:{sources[r]['filename']:dict(shape=sources[r]['shape'],dtype=sources[r]['dtype']) for r in roles} for name,roles in groups.items()}
        part=dict(case='webtris_l0',N=743,fixed_sentinel_count=75,candidate_capacity=668,
            fixed_sentinel_row_positions=a['sentinel_rows'].tolist(),fixed_sentinel_physical_ids=a['sentinel_ids'].tolist(),artifacts=declarations['partition_case'])
        meta=dict(input_complete=dict(scheduler_task_id='t28705',case='webtris_l0',state='FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY',future_numeric_values_read=False,artifacts=declarations['input_complete']),
            fit_complete=dict(scheduler_task_id='t30921',case='webtris_l0',state='OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',training_rows=4032,
                shrinkage_policy='analytic_ledoit_wolf_spherical_tau_normalized_v1',target=dict(boundary_task='t7278'),validation_or_future_read=False,artifacts=declarations['fit_complete']),
            partition_complete=dict(scheduler_task_id='t30932',state='ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY',results=[part]),
            boundary_manifest=dict(schema='stage1b_webtris_m25_training_boundary_20261017_r1',artifacts=declarations['boundary_manifest']))
        mapped={Path(v['path']).as_posix():a[role] for role,v in sources.items() if role in a}
        with patch.object(worker,'_json',side_effect=lambda src,role:meta[role]), \
                patch.object(Path,'stat',return_value=SimpleNamespace(st_size=1)), \
                patch.object(np,'load',side_effect=lambda path,**kw:mapped[path.as_posix()]) as read:
            result=worker.diagnose(worker.load_inputs())
            self.assertEqual(result['diagnostic_coordinates'],12)
            self.assertEqual(read.call_count,16)
            for call in read.call_args_list:self.assertEqual(call.kwargs,dict(mmap_mode='r',allow_pickle=False))
            meta['input_complete']['artifacts']['validation_model_input_centered_log1p.npy']['dtype']='float32'
            with self.assertRaisesRegex(ValueError,'declaration differs'):worker.load_inputs()

    def test_actual_publication_path_serializes_widest_bound_under32KiB_exclusively(self):
        a=fixture();writer=mock_open();resource=SimpleNamespace(RLIMIT_AS=9,setrlimit=MagicMock())
        source_path=(worker.SNAPSHOT/(worker.NAME+'.py')).as_posix()
        def read_text(path,**kwargs):
            if path.as_posix()=='/proc/meminfo':return 'MemAvailable: 188000000 kB\n'
            return json.dumps(worker.binding_definition())
        with patch.object(worker,'load_inputs',return_value=a), patch.object(worker,'_compute_context',return_value='node004'), \
                patch.object(worker,'__file__',source_path), patch.object(worker.sys,'executable',worker.PYTHON.as_posix()), \
                patch.object(worker.sys,'version','3.10.14 synthetic'), patch.object(np,'__version__','2.1.3'), \
                patch.object(Path,'cwd',return_value=Path(worker.ROOT)), patch.object(Path,'read_text',read_text), \
                patch.object(Path,'mkdir') as mkdir, patch.object(Path,'open',writer), \
                patch('os.sched_getaffinity',return_value={0},create=True), \
                patch.dict(os.environ,dict(SCHEDULEURM_TASK_ID='t900202',SCHEDULEURM_LAUNCH_TOKEN='synthetic',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')), \
                patch.dict('sys.modules',{'resource':resource}),redirect_stdout(io.StringIO()):
            self.assertEqual(worker.main(['--write']),0)
        mkdir.assert_called_once_with(parents=True,exist_ok=False)
        writer.assert_called_once_with('xb')
        body=writer().write.call_args.args[0]
        report=json.loads(body)
        self.assertEqual(report['diagnostic_coordinates'],12)
        self.assertEqual(report['state'],worker.STATE)
        self.assertFalse(report['original_files_modified'])
        self.assertLessEqual(len(body),32768)
        resource.setrlimit.assert_called_once_with(9,(4294967296,4294967296))


if __name__=='__main__':unittest.main()
