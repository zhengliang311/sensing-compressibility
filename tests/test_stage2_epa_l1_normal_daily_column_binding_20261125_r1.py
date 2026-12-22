"""One new actual-metadata contract; no arrays, remote request or old consumer."""
import ast
import copy
import inspect
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import verify_stage2_epa_l1_first_three_stored_once_20261125_r2 as revised


def bind_normal_l1_columns(ledger_rows):
    # Execute the actual r2 binding statements, not a duplicated test selector;
    # all preceding file/array reads and every remote entry are excluded.
    statements = ast.parse(inspect.getsource(revised.verify_stored)).body[0].body
    environment = {'normal': {'ledger_rows': ledger_rows}}
    for statement in statements:
        if isinstance(statement, ast.Assign) and isinstance(statement.targets[0], ast.Name):
            name = statement.targets[0].id
            if name in ('budgets', 'methods', 'views'):
                environment[name] = ast.literal_eval(statement.value)
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    environment['require'] = require
    start = next(i for i,statement in enumerate(statements) if isinstance(statement, ast.Assign)
        and isinstance(statement.targets[0], ast.Name) and statement.targets[0].id == 'normal_columns')
    fragment = ast.Module(body=statements[start:start+4], type_ignores=[])
    exec(compile(fragment, 'actual-r2-normal-binding', 'exec'), environment)
    return environment['normal_columns']


class ActualNormalLedgerContract(unittest.TestCase):
    def test_real_t30919_mixed_ledger_selects_only_required44_and_does_not_hide_target_failures(self):
        path = ROOT / 'logs/stage2_epa_88101_validation_daily_statistics_20261110_r2_originals/complete.json'
        normal = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(normal['scheduler_task_id'], 't30919')
        rows = normal['ledger_rows']
        self.assertEqual(len(rows), 132)
        other = [r for r in rows if r[0] == 'L1__full_training' and r[1] == 'strict_bandlimited']
        self.assertEqual(len(other), 22)
        self.assertTrue(all(r[4] == 'unavailable' and r[5] is None for r in other))
        original_copy = copy.deepcopy(rows)
        result = bind_normal_l1_columns(rows)
        self.assertEqual(len(result), 44)
        self.assertEqual(set(result.values()), set(range(44)))
        self.assertEqual(rows, original_copy)
        target = next(i for i,r in enumerate(rows) if r[:4] == ['L1__full_training','sample_lmmse',2,'all_network'])
        missing = copy.deepcopy(rows)
        missing.pop(target)
        with self.assertRaisesRegex(ValueError, 'coordinates incomplete'):
            bind_normal_l1_columns(missing)
        unavailable = copy.deepcopy(rows)
        unavailable[target][4:6] = ['unavailable', None]
        with self.assertRaisesRegex(ValueError, 'normal L1 coordinate differs'):
            bind_normal_l1_columns(unavailable)
        repeated = copy.deepcopy(rows)
        repeated.append(copy.deepcopy(rows[target]))
        with self.assertRaisesRegex(ValueError, 'normal L1 coordinate differs'):
            bind_normal_l1_columns(repeated)


if __name__ == '__main__':
    unittest.main()
