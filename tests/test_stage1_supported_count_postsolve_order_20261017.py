"""Only the new postsolve-getter ordering contract; never executes SLEPc."""
import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PostsolveCountOrder(unittest.TestCase):
    def test_getter_after_solve_before_vector_extraction(self):
        path = ROOT / 'scripts/revision/stage1_supported_count_microfixture_20261017_r3.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        compile(tree, str(path), 'exec')
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute)]
        line = lambda attr: next(node.lineno for node in calls if node.func.attr == attr)
        self.assertLess(line('solve'), line('getKrylovSchurSubcommInfo'))
        self.assertLess(line('getKrylovSchurSubcommInfo'), line('createVecRight'))
        self.assertLess(line('getKrylovSchurSubcommInfo'), line('getEigenpair'))
        destroyed = [node for node in calls if node.func.attr == 'destroy'
                     and isinstance(node.func.value, ast.Name) and node.func.value.id == 'count_vector']
        self.assertEqual(len(destroyed), 1)
        keywords = {keyword.arg: keyword.value for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == 'dict' for keyword in node.keywords}
        self.assertIs(ast.literal_eval(keywords['count_captured_before_solve']), False)
        self.assertIs(ast.literal_eval(keywords['count_captured_after_solve_before_extraction']), True)
        self.assertIs(ast.literal_eval(keywords['final_nconv_is_not_an_independent_count_witness']), True)


if __name__ == '__main__':
    unittest.main()
