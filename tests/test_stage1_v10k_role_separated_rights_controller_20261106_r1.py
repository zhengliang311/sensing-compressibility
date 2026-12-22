"""FIRST3 for only the new three-target controller binding and four-member wire."""
import ast
import base64
import copy
import json
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import prepare_submit_stage1_v10k_role_separated_rights_once_20261106_r1 as control


def prepared_for(c):
    run_id = c['target']['run_prefix'] + '20261106T000000Z'
    return dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED', target_key=c['key'], signature=c['signature'],
        prefix=c['target']['prefix'], interval=c['target']['interval'], complete_account_nodes=list(control.NODES),
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True, expected_count=None,
        startup_order=control.STARTUP_ORDER, allowed_nodes=['node002'], run_id=run_id,
        command=control.phase_command(c, run_id), prepared_at_epoch=control.time.time())


class FirstThreeRightController(unittest.TestCase):
    def test_first_three_definitions_bind_actual_authorities_lefts_and_preserved_scalar_adversity(self):
        seen = set()
        for key, left, scalar in (('seq10_right', '19347', 't19720'), ('seq12_right', '19372', 't19721'),
                ('seq14_upper1', 't23093', 't23151')):
            with self.subTest(key=key):
                c = control.context(key); value = control.definition(c); binding = value['scientific_binding']
                self.assertEqual(binding['accepted_lower']['task_id'], left)
                self.assertEqual(binding['scalar']['task_id'], scalar)
                self.assertFalse(binding['scalar']['original_modal_comparison_passed'])
                self.assertGreater(binding['scalar']['modal_match_max_abs'], 1e-6)
                self.assertIsNone(value['expected_count'])
                self.assertNotIn('run_id', value)
                seen.add((c['signature'], c['base'].as_posix(), c['snapshot'], c['coordinate']))
        self.assertEqual(len(seen), 3)
        original = control.read_record
        def changed_authority(path):
            record = original(path)
            return {**record, 'keys': ['seq10_right']} if path == control.AUTHORITY else record
        with patch.object(control, 'read_record', side_effect=changed_authority):
            with self.assertRaisesRegex(RuntimeError, 'continuation authority'):
                control.definition(control.context('seq12_right'))

    def test_first_four_member_wire_new_POSIX_commands_and_original_node_protocol(self):
        self.assertEqual(control.NODE_SOURCE, control.protocol.NODE_SOURCE)
        self.assertEqual(control.INSTALL_SOURCE, control.protocol.INSTALL_SOURCE)
        self.assertEqual(control.ACCOUNT_SOURCE, control.protocol.ACCOUNT_SOURCE)
        self.assertEqual(set(control.RETAINED_UNKNOWN_NODES), {'node001', 'node004', 'node005'})
        for key in control.worker.TARGETS:
            with self.subTest(key=key):
                c = control.context(key); value = control.definition(c)
                value['run_id'] = c['target']['run_prefix'] + '20261106T000000Z'
                inventory, wire = control.source_wire(value)
                self.assertLessEqual(len(wire), 65536)
                self.assertEqual([row['name'] for row in inventory],
                    [control.WORKER, control.worker.ENTRY_NAME, control.worker.COUNT_NAME, 'configs/target.json'])
                for row, declared in zip(json.loads(wire), inventory):
                    body = base64.b64decode(row['body_base64'], validate=True)
                    self.assertEqual(len(body), declared['bytes'])
                    if row['name'].endswith('.py'): ast.parse(body, feature_version=(3, 10))
                    else: self.assertEqual(json.loads(body), value)
                command = control.phase_command(c, value['run_id']); self.assertNotIn('\\', command)
                tokens = shlex.split(command)
                self.assertEqual(tokens[tokens.index('--target') + 1], key)
                self.assertEqual(tokens[tokens.index('--manifest') + 1], control.ROOT + '/' + c['manifest'])
                self.assertIn(control.ROOT + '/' + c['snapshot'] + '/' + control.WORKER, tokens)
        tree = ast.parse(Path(control.__file__).read_text(), feature_version=(3, 10))
        self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == 'protocol'
            and node.func.attr in ('prepare', 'submit', 'main') for node in ast.walk(tree)))

    def test_first_per_target_argv_preserves_original_resources_unknown_nodes_and_six_limit(self):
        for key in control.worker.TARGETS:
            with self.subTest(key=key):
                c = control.context(key); prepared = prepared_for(c)
                with patch.object(control, 'reservation_snapshot', return_value=[]):
                    argv = control.submission_argv(c, prepared)
                for flag, expected in (('--cpu', '12'), ('--ram-mb', '65536'), ('--max-auto-retry', '0'),
                        ('--allowed-node', 'node002'), ('--signature', c['signature'])):
                    self.assertEqual(argv[argv.index(flag) + 1], expected)
                self.assertIn('--protect-from-auto-eviction', argv)
                self.assertIn('--skip-launch-staging', argv)
                bad = copy.deepcopy(prepared); bad['allowed_nodes'] = ['node001']
                with patch.object(control, 'reservation_snapshot', return_value=[]):
                    with self.assertRaisesRegex(RuntimeError, 'singleton command/node'):
                        control.submission_argv(c, bad)
                with patch.object(control, 'reservation_snapshot', return_value=[dict(node='node006')]*6):
                    with self.assertRaisesRegex(RuntimeError, 'six-interval limit'):
                        control.submission_argv(c, prepared)


if __name__ == '__main__': unittest.main()
