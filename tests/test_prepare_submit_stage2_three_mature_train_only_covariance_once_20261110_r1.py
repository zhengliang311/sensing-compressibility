"""FIRST3 new controller contracts only; no Session, CLI or scientific arrays."""
import ast
import base64
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts.revision import prepare_submit_stage2_three_mature_train_only_covariance_once_20261110_r1 as control


class ThreeCaseController(unittest.TestCase):
    def test_two_source_members_and_three_separate_posix_admissions(self):
        wire, inventory = control.members(); rows = json.loads(wire)
        self.assertEqual([r['name'] for r in rows], [control.NAME + '.py', control.NAME + '.json'])
        self.assertEqual(inventory, [dict(name=r['name'], bytes=len(base64.b64decode(r['body_b64']))) for r in rows])
        self.assertEqual(json.loads(base64.b64decode(rows[1]['body_b64'])), control.worker.binding_definition())
        items = [control.descriptor(case, 'node003') for case in control.worker.CASES]
        self.assertEqual(len({r['signature'] for r in items}), 3); self.assertEqual(len({r['output'] for r in items}), 3)
        for item in items:
            self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1,4096,0,False))
            self.assertNotIn('\\', item['command']); self.assertIn('timeout 3600s env', item['command'])
            self.assertIn('--case ' + item['case'] + ' --write', item['command'])
            inputs = control.inputs_for(item['case'])
            self.assertEqual(len(inputs), 12 if item['case'] == 'eea_l0' else 11)
            self.assertEqual(inputs['runtime'], dict(path=control.worker.PYTHON.as_posix(), kind='runtime'))
        ast.parse(control.NODE, feature_version=(3,10))
        self.assertIn('source_bindings=worker.load_math()', control.NODE)
        self.assertIn('source_bindings=source_bindings', control.NODE)

    def test_missing_actual_reviews_stops_before_session(self):
        with patch.object(control, 'read', return_value={}), patch.object(control.access, 'KeyObservationSession') as session, patch.object(control, 'save') as save:
            with self.assertRaisesRegex(RuntimeError, 'independent reviews'): control.prepare()
            session.assert_not_called(); save.assert_not_called()

    def test_actual_result_is_retained_before_parsing_and_failure_stops(self):
        events = []
        with patch.object(control, 'save', side_effect=lambda *args: events.append(('saved', args))), patch.object(control.json, 'loads', side_effect=lambda value: events.append(('parsed', value)) or {'ok':True}):
            reply = SimpleNamespace(returncode=0, stdout='{"ok":true}', stderr='')
            self.assertEqual(control.retain('new', reply, 'GPU2'), {'ok':True})
            self.assertEqual([event[0] for event in events], ['saved','parsed'])
            events.clear()
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'):
                control.retain('failed', SimpleNamespace(returncode=1, stdout='not-json', stderr='failure'), 'GPU2')
            self.assertEqual([event[0] for event in events], ['saved'])


if __name__ == '__main__': unittest.main()
