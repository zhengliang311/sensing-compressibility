"""New hook text and mocked build contracts; not a C compile/runtime result."""
import ast
import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import mock_open, patch

from scripts.revision import stage1_v10k_seq8_inner_progress_exclusive_build_20261112_r1 as worker

ROOT = Path(__file__).resolve().parents[1]


class BoundedInnerProgressBuild(unittest.TestCase):
    def test_recorded_call_is_preserved_once_and_patch_is_reversible(self):
        capture = json.loads((ROOT/'logs/sensing_missing_seq8_simbench_metadata_20261111_r1.seq8.capture.json').read_text(encoding='utf-8'))
        observed = next(line.partition(': ')[2] for line in capture['files'][1]['body'].splitlines()
                        if line.startswith('1026: '))
        self.assertEqual(worker.ANCHOR, observed)
        original = '/* '+worker.PREVIOUS_MARKER+' */\nvoid f(void) {\n'+observed+'\n}\n'
        new = worker.patch_source(original)
        self.assertEqual(new.count(observed), 1)
        self.assertEqual(new.removeprefix(worker.PRELUDE+'\n').replace(worker.PATCH,observed,1), original)
        self.assertEqual(new.count(worker.PREVIOUS_MARKER), 1)
        for invalid in ('missing', original+observed, new, original.replace(worker.PREVIOUS_MARKER,'absent')):
            with self.assertRaises(RuntimeError):
                worker.patch_source(invalid)

    def test_existing_error_range_returned_marker_and_bounded_scalar_formats(self):
        capture = json.loads((ROOT/'logs/sensing_missing_seq8_simbench_metadata_20261111_r1.seq8.capture.json').read_text(encoding='utf-8'))
        function = capture['files'][0]['body']
        self.assertIn('for (k=kini;k<kini+nits;k++)', function)
        self.assertIn('if (marker!=-1 && !getall) break;', function)
        self.assertIn('*kout = k;', function)
        self.assertIn('scomp_ip_begin=eps->nconv,scomp_ip_stop=nv', worker.PATCH)
        self.assertIn('scomp_ip_j<scomp_ip_stop', worker.PATCH)
        self.assertIn('returned_k=%lld', worker.PATCH)
        self.assertIn('scomp_ip_samples<280', worker.PATCH)
        self.assertIn('scomp_ip_enter-scomp_ip_last_emit>=300.0', worker.PATCH)
        self.assertNotIn('EPSComputeResidual', worker.PATCH)
        self.assertNotIn('EPSSet', worker.PATCH)
        self.assertNotRegex(worker.PATCH, r'eps->\w+\s*=(?!=)')
        self.assertNotRegex(worker.PATCH, r'eps->errest\[[^]]+\]\s*=')
        self.assertIn('solver_success_not_inferred=1', worker.PRELUDE)
        formats = re.findall(r'fprintf\(stdout,"([^"]+)"', worker.PRELUDE+worker.PATCH)
        self.assertEqual(len(formats), 3)
        for fmt in formats:
            maximum = fmt.replace('%.17g','-1.7976931348623157e+308').replace('%lld','-9223372036854775808')
            maximum = maximum.replace('%lu','18446744073709551615').replace('%s','-'*31)
            self.assertLessEqual(len(maximum.encode()), 1024)
        self.assertLess(worker.PATCH.index(worker.ANCHOR),worker.PATCH.index('scomp_ip_completed++'))

    def test_exact_new_binding_and_source_exclusion_without_environment_mutation(self):
        config = json.loads((ROOT/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config, worker.binding_definition())
        self.assertNotEqual(worker.BUILD,worker.ORIGINAL)
        self.assertIn('inner-true-residual-20261108-r1/src',worker.ORIGINAL.as_posix())
        self.assertIn('inner-progress-20261112-r1',worker.BUILD.as_posix())
        self.assertEqual(worker.source_inputs()['patch_source']['expected_derived_size'],61673)
        self.assertNotIn('existing_observed_size',worker.source_inputs()['patch_source'])
        self.assertIn('test',worker.ignored_source_entries(worker.ORIGINAL,['test','src']))
        self.assertNotIn('test',worker.ignored_source_entries(worker.ORIGINAL/'src',['test']))
        inherited = dict(PATH='/old/bin',LD_LIBRARY_PATH='/old/lib',PYTHONPATH='/old/python')
        changed = worker.build_environment(inherited)
        self.assertEqual(inherited,dict(PATH='/old/bin',LD_LIBRARY_PATH='/old/lib',PYTHONPATH='/old/python'))
        self.assertEqual(changed['PETSC_DIR'],worker.PETSC.as_posix())
        self.assertEqual(changed['PYTHONPATH'],'/old/python')
        self.assertTrue(changed['LD_LIBRARY_PATH'].startswith(worker.LIBRARY_DIRECTORY.as_posix()+':'))
        ast.parse(worker.BINDING_PROBE,feature_version=(3,10))
        self.assertNotIn('.create(',worker.BINDING_PROBE)
        self.assertNotIn('.solve(',worker.BINDING_PROBE)

    def test_mocked_new_copy_build_path_never_writes_preserved_source(self):
        original = worker.PREVIOUS_MARKER+'\n'+worker.ANCHOR+'\n'
        original += ' '*(worker.ORIGINAL_PATCH_BYTES-len(original.encode()))
        writer = mock_open()
        with patch.object(Path,'mkdir') as mkdir, patch.object(worker.shutil,'copytree') as copy, \
                patch.object(Path,'read_text',return_value=original), patch.object(Path,'write_text') as write, \
                patch.object(Path,'open',writer), patch.object(Path,'is_file',return_value=True), \
                patch.object(worker,'run_logged',side_effect=lambda argv,**kw:dict(phase=kw['label'],returncode=0)) as phase, \
                patch.object(worker.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='{}',stderr='')) as process:
            result = worker.run_build('t900002','node002')
        copy.assert_called_once_with(worker.ORIGINAL,worker.SOURCE,ignore=worker.ignored_source_entries)
        self.assertEqual(mkdir.call_count,2)
        self.assertEqual(phase.call_count,2)
        self.assertEqual([call.args[0] for call in phase.call_args_list],[['./configure'],['/usr/bin/make','-j4']])
        self.assertEqual(write.call_count,1)
        self.assertIn(worker.MARKER,write.call_args.args[0])
        process.assert_called_once()
        self.assertIn(worker.BINDING_PROBE,process.call_args.args[0])
        self.assertFalse(result['original_environment_modified'])
        self.assertFalse(result['PETSc_rebuilt'])
        self.assertFalse(result['progress_runtime_observed'])
        self.assertFalse(result['scientific_solve_released'])


if __name__ == '__main__':
    unittest.main()
