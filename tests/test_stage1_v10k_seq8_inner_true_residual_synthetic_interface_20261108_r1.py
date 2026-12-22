"""FIRST new pure parser/AST contracts; never import PETSc or execute the toy solver."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
NAME='stage1_v10k_seq8_inner_true_residual_synthetic_interface_20261108_r1'
spec=importlib.util.spec_from_file_location('new_synthetic_interface_worker',ROOT/'scripts/revision'/(NAME+'.py'))
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)


def fixture_report():
    return dict(kind='synthetic_interface_result',binding=dict(new_slepc_mapped=worker.SLEPC_LIBRARY.as_posix(),
        original_petsc_mapped=worker.PETSC_LIBRARY.as_posix(),numpy='2.1.3',petsc=[3,14,0],slepc=[3,14,2],
        numpy_imported_first=True,actual_maps_checked_before_matrix=True),outer_getter=True,
        matrix_shape=[64,64],diagonal_definition='1..64',interval=[20.5,24.5],converged_reason=1,
        eigenpair_count=4,eigenvalues=[21.,22.,23.,24.],relative_residuals=[1e-12]*4,
        EPS_PC_matrix_constructed=True,synthetic_only=True,synthetic_solve_executed=True,
        scientific_arrays_read=False,scientific_solve_executed=False)


def fixture_capture(report=None,marker=None):
    # Fabricated protocol text is a parser fixture, never actual inner evidence.
    lines=[json.dumps(dict(synthetic_phase='setup_started')),marker or worker.MARKER+' outer=1 inner=1',
        json.dumps(dict(synthetic_phase='setup_complete')),json.dumps(dict(synthetic_phase='solve_started')),
        json.dumps(dict(synthetic_phase='solve_complete')),json.dumps(report or fixture_report())]
    return dict(returncode=0,stdout='\n'.join(lines)+'\n',stderr='')


class FirstSyntheticInterface(unittest.TestCase):
    def test_fixed_config_runtime_and_known_synthetic_scope(self):
        config=json.loads((ROOT/'configs'/(NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config,worker.binding_definition())
        self.assertEqual((worker.CPU,worker.RAM_MIB,worker.TIMEOUT),(1,4096,300))
        self.assertEqual(config['execution']['address_space_bytes'],4294967296)
        self.assertEqual(config['synthetic']['fixed_call_sequence'],['setUp','solve'])
        self.assertEqual(set(worker.source_inputs()),{'new_slepc_library','original_petsc_library','python','timeout'})
        inherited={'LD_LIBRARY_PATH':'/original/libs','PYTHONPATH':'/original/bindings'}
        environment=worker.probe_environment(inherited)
        self.assertTrue(environment['LD_LIBRARY_PATH'].startswith(worker.LIBRARY_DIRECTORY.as_posix()+':'))
        self.assertEqual(inherited['LD_LIBRARY_PATH'],'/original/libs')
        self.assertEqual(environment['PYTHONPATH'],inherited['PYTHONPATH'])

    def test_actual_marker_is_not_generated_by_child_and_order_is_fixed(self):
        ast.parse(worker.PROBE,feature_version=(3,10))
        self.assertNotIn(worker.MARKER,worker.PROBE)
        ordered=['import numpy','import slepc4py','actual_maps_checked_before_matrix=True','createAIJ(',
            'eps.setFromOptions()','eps.setTrueResidual(True)','eps.getTrueResidual()',
            'eps.setUp()','eps.solve()','eps.getEigenpair(']
        self.assertEqual([worker.PROBE.index(x) for x in ordered],sorted(worker.PROBE.index(x) for x in ordered))
        self.assertEqual(worker.PROBE.count('eps.solve()'),1)
        self.assertNotIn('setFactorSolver',worker.PROBE)
        self.assertNotIn('setFactorSolverType',worker.PROBE)
        self.assertNotIn('np.load',worker.PROBE)
        self.assertNotIn('scipy',worker.PROBE)

    def test_new_capture_requires_real_inner_marker_in_actual_call_phase(self):
        report,marker=worker.qualify_probe(fixture_capture())
        self.assertTrue(report['synthetic_only'])
        self.assertFalse(marker['scientific_process_inner_state_observed'])
        absent=fixture_capture();absent['stdout']=absent['stdout'].replace(worker.MARKER+' outer=1 inner=1','')
        with self.assertRaisesRegex(RuntimeError,'inner marker absent'):worker.qualify_probe(absent)
        with self.assertRaisesRegex(RuntimeError,'inner getter marker differs'):
            worker.qualify_probe(fixture_capture(marker=worker.MARKER+' outer=1 inner=0'))
        misplaced=fixture_capture();misplaced['stdout']=misplaced['stdout'].replace(worker.MARKER+' outer=1 inner=1\n','')+worker.MARKER+' outer=1 inner=1\n'
        with self.assertRaisesRegex(RuntimeError,'inner marker absent'):worker.qualify_probe(misplaced)

    def test_known_outputs_mapping_and_failures_never_publish_success(self):
        cases=[]
        wrong=fixture_report();wrong['eigenvalues'][0]=20.;cases.append(wrong)
        wrong=fixture_report();wrong['relative_residuals'][0]=2e-7;cases.append(wrong)
        wrong=fixture_report();wrong['binding']['new_slepc_mapped']='/old/libslepc.so.3.14.2';cases.append(wrong)
        wrong=fixture_report();wrong['scientific_arrays_read']=True;cases.append(wrong)
        for report in cases:
            with self.assertRaises(RuntimeError):worker.qualify_probe(fixture_capture(report=report))
        for key,value in [('returncode',1),('stderr','actual child error')]:
            failed=copy.deepcopy(fixture_capture());failed[key]=value
            with self.assertRaisesRegex(RuntimeError,'synthetic child failed'):worker.qualify_probe(failed)


if __name__=='__main__':unittest.main()
