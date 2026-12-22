"""Prepared FIRST contracts; no compiler, remote session, EPS or real matrix."""
import ast
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
PATH=ROOT/'scripts/revision/prepare_submit_stage1_v10k_seq8_inner_true_residual_exclusive_build_once_20261108_r1.py'
spec=importlib.util.spec_from_file_location('new_exclusive_build_controller',PATH)
caller=importlib.util.module_from_spec(spec);spec.loader.exec_module(caller)
worker=caller.worker


class FirstExclusiveSLEPcBuild(unittest.TestCase):
    def test_unique_real_anchor_public_copy_and_inner_getter_order(self):
        original='void existing() {\n'+worker.ANCHOR+'\n  ierr = EPSSetInterval(ctx->eps,a,b);CHKERRQ(ierr);\n}\n'
        result=worker.patch_source(original)
        self.assertEqual(original.count(worker.MARKER),0)
        self.assertEqual(result.count(worker.MARKER),1)
        ordered=[worker.ANCHOR,'EPSGetTrueResidual(eps,&scomp_outer_true_residual)',
            'EPSSetTrueResidual(ctx->eps,scomp_outer_true_residual)',
            'EPSGetTrueResidual(ctx->eps,&scomp_inner_true_residual)',worker.MARKER,'EPSSetInterval(ctx->eps,a,b)']
        self.assertEqual([result.index(s) for s in ordered],sorted(result.index(s) for s in ordered))
        self.assertNotIn('eps->trueres',result)
        for invalid in ('no anchor',original+worker.ANCHOR,result):
            with self.assertRaises(RuntimeError):worker.patch_source(invalid)

    def test_source_copy_excludes_original_arch_and_generated_products(self):
        names=['test','src','include','configure','makefile','lib','.git','__pycache__','a.o','b.a','c.so','c.so.3.14.2','d.pyc']
        self.assertEqual(worker.ignored_source_entries(worker.ORIGINAL,names),
            {'test','.git','__pycache__','a.o','b.a','c.so','c.so.3.14.2','d.pyc'})
        self.assertNotIn('test',worker.ignored_source_entries(worker.ORIGINAL/'src',['test']))

    def test_fixed_config_local_environment_and_software_only_probe(self):
        config=json.loads((ROOT/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config,worker.binding_definition())
        original={'PATH':'/original/bin','LD_LIBRARY_PATH':'/old/libs','PYTHONPATH':'/original/bindings','OMP_NUM_THREADS':'1'}
        new=worker.build_environment(original)
        self.assertEqual(original['LD_LIBRARY_PATH'],'/old/libs')
        self.assertTrue(new['LD_LIBRARY_PATH'].startswith(worker.LIBRARY_DIRECTORY.as_posix()+':'))
        self.assertEqual(new['PYTHONPATH'],original['PYTHONPATH'])
        self.assertEqual(new['PETSC_DIR'],worker.PETSC.as_posix())
        self.assertEqual(config['execution']['cpu_cores'],4)
        self.assertEqual(config['execution']['ram_mib'],8192)
        self.assertEqual(config['execution']['timeout_kill_after_seconds'],30)
        self.assertTrue(worker.source_inputs()['timeout']['executable'])
        self.assertFalse(config['scientific_solve_released'])
        ast.parse(worker.BINDING_PROBE,feature_version=(3,10))
        self.assertNotIn('.create(',worker.BINDING_PROBE)
        self.assertNotIn('.solve(',worker.BINDING_PROBE)
        self.assertIn('inner_runtime_observed=False',worker.BINDING_PROBE)
        self.assertIn("petsc!=[str(old)]",worker.BINDING_PROBE)
        self.assertIn("pathlib.Path(libs[0]).parent!=new",worker.BINDING_PROBE)

    def test_new_review_first_authority_before_any_session(self):
        values={caller.REVIEW:dict(independent='PASS',reviewed_worker='scripts/revision/'+worker.NAME+'.py',
            reviewed_config='configs/'+worker.NAME+'.json',reviewed_controller=caller.CONTROLLER),
            caller.FIRST:dict(state='PASS_FIRST_NEW_BUILD_CONTRACTS_ONLY',python_exit=0),
            caller.WORKORDER:dict(state='DIRECT_HUMAN_METHOD_ROUTE_AUTHORIZED_LOCAL_BUILD_PLAN_ONLY',
                human_authority=dict(new_method_direction_authorized=True),baseline=dict(interval=[.9875,.990625])),
            caller.FACTS:dict(independent='PASS_NEW_SOFTWARE_BUILD_BINDING_FACTS_ONLY',new_observed_facts=dict(
                PETSC_DIR=worker.PETSC.as_posix(),PETSC_ARCH=worker.ARCH,actual_mapped_PETSc=worker.PETSC_LIBRARY.as_posix())),
            'configs/'+worker.NAME+'.json':worker.binding_definition()}
        with patch.object(caller,'read',side_effect=values.__getitem__),patch.object(caller.access,'KeyObservationSession') as session:
            caller.require_prepared()
            values[caller.FIRST]=dict(state='PREPARED_NOT_RUN',python_exit=None)
            with self.assertRaisesRegex(RuntimeError,'review and FIRST'):caller.require_prepared()
            session.assert_not_called()
        item=caller.descriptor('node003')
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(4,8192,0,False))
        self.assertIn(worker.NAME,item['signature'])
        self.assertNotIn('stage1_slepc_spectrum_slice.py',item['command'])
        self.assertTrue(item['command'].startswith('/usr/bin/timeout --kill-after=30s 7200s '))
        with self.assertRaises(ValueError):caller.descriptor('node007')


if __name__=='__main__':unittest.main()
