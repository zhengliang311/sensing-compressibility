"""Only the new 1496 family binding and one-shot adapter, no network or real arrays."""
import ast
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage2_epa_service_bounds_once_20261213_r1 as c

class BoundsSubmission(unittest.TestCase):
    def test_real_input_roles_do_not_point_to_previous_inference(self):
        accepted, body = c.accepted_bindings()
        self.assertEqual({r: v['task_id'] for r, v in accepted['inputs'].items()},
                         dict(normal='t30919', l1_fault='t39084', l2_fault='t44730'))
        self.assertEqual(json.loads(body), accepted)
        wrong = copy.deepcopy(accepted)
        wrong['inputs']['l2_fault']['task_id'] = 't44731'
        with self.assertRaisesRegex(ValueError, 'accepted service inputs'):
            c.accepted_bindings(lambda path: wrong if path == c.ACCEPTANCE else c.read(path))

    def test_members_and_production_reader(self):
        ast.parse((c.LOCAL/c.WORKER).read_text(encoding='utf-8'), feature_version=(3,10))
        self.assertEqual(c.worker.definition(), c.read(c.CONFIG))
        wire, inv = c.members(c.accepted_bindings()[1])
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([r['name'] for r in inv], [c.NAME+'.py',c.NAME+'.json','accepted_inputs.json'])
        self.assertEqual(set(c.worker.modules()), {'joint_reader', 'mathematical_core'})
        roles = c.required_inputs()
        self.assertEqual(len(roles),21)
        self.assertEqual(len({r['path'] for r in roles.values()}),21)
        self.assertEqual(sum(r['kind']=='array' for r in roles.values()),12)
        for k, path in c.worker.source_bindings_expected().items():
            self.assertEqual(roles[k]['path'], path)
        self.assertEqual(roles['accepted_binding']['path'], c.worker.definition()['accepted_inputs'])

    def test_single_task_separate_new_result(self):
        d = c.descriptor('node003')
        self.assertEqual((d['cpu_cores'],d['ram_mb'],d['max_auto_retry'],d['allowed_nodes']), (1,4096,0,['node003']))
        self.assertEqual(d['signature'], 'sensing-compressibility/'+c.NAME)
        self.assertNotIn('joint792', d['cmd'])
        self.assertEqual(d['output'], c.worker.specification()['output'])
        self.assertEqual(c.worker.definition()['joint_coordinates'],1496)
        with self.assertRaises(ValueError):
            c.descriptor('node007')

    def test_admission_objects(self):
        base = {
          'logs/'+c.NAME+'_independent_review.json': dict(independent='PASS', worker=c.WORKER, config=c.CONFIG),
          c.REVIEW: dict(independent='PASS',reviewed_controller=c.CONTROLLER),
          'logs/'+c.NAME+'_tests.json': dict(main='PASS',python_exit=0,test_module='tests.test_'+c.NAME),
          c.TESTS: dict(main='PASS',python_exit=0,test_module='tests.test_stage2_epa_service_bounds_controller_20261213_r1')
        }
        reader=lambda name: base[name] if name in base else c.read(name)
        c.require_reviews(reader)
        base[c.REVIEW]['reviewed_controller']='old.py'
        with self.assertRaisesRegex(RuntimeError, 'reviews'):
            c.require_reviews(reader)

if __name__ == '__main__':
    unittest.main()
