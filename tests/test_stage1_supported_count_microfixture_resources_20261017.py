"""New tiny fixture resource and one-shot CLI contracts; no numerical execution."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / 'scripts/revision/stage1_supported_count_microfixture_20261017_r2.py'
CONTROL = ROOT / 'scripts/revision/prepare_stage1_supported_count_microfixture_20261017_r2.py'


class TinyFixtureResources(unittest.TestCase):
    def resource_function(self, memory):
        tree = ast.parse(WORKER.read_text(encoding='utf-8'))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == 'prepare_resources')
        calls = []
        affinity = [2, 4]
        fake_os = SimpleNamespace(sched_getaffinity=lambda _: set(affinity),
            sched_setaffinity=lambda _, cpus: (calls.append(('affinity', cpus)), affinity.__setitem__(slice(None), cpus)))
        fake_resource = SimpleNamespace(RLIMIT_AS=9,
            setrlimit=lambda kind, limits: calls.append(('rlimit', kind, limits)),
            getrlimit=lambda _: (1073741824, 1073741824))
        namespace = dict(os=fake_os, resource=fake_resource,
            Path=lambda _: SimpleNamespace(read_text=lambda: f'MemAvailable: {memory} kB\n'))
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(WORKER), 'exec'), namespace)
        return namespace['prepare_resources'], calls

    def test_new_one_cpu_and_one_gib_worker_limit(self):
        function, calls = self.resource_function(1048576)
        result = function()
        self.assertEqual(result['affinity'], [2])
        self.assertEqual(result['address_space_limit_bytes'], 1073741824)
        self.assertEqual(calls, [('affinity', [2]), ('rlimit', 9, (1073741824, 1073741824))])

    def test_new_low_memory_stops_before_binding(self):
        function, calls = self.resource_function(1048575)
        with self.assertRaisesRegex(RuntimeError, '1GiB'):
            function()
        self.assertEqual(calls, [])

    def test_new_cpu_declaration_and_actual_cli_resources(self):
        tree = ast.parse(CONTROL.read_text(encoding='utf-8'))
        compile(tree, str(CONTROL), 'exec')
        constants = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                try:
                    constants[node.targets[0].id] = ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    pass
        for name in ('INSTALL_SOURCE', 'NODE_SOURCE'):
            compile(constants[name], name, 'exec')
        environment = next(node for node in tree.body if isinstance(node, ast.Assign)
                           and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'ENV')
        namespace = {}
        exec(compile(ast.Module(body=[environment], type_ignores=[]), str(CONTROL), 'exec'), namespace)
        self.assertEqual(namespace['ENV']['CUDA_VISIBLE_DEVICES'], '-1')
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == 'submit_once')
        assignment = next(node for node in function.body if isinstance(node, ast.Assign)
                          and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'args')
        loop = next(node for node in function.body if isinstance(node, ast.For))
        namespace.update(CLI=constants['CLI'], SIGNATURE=constants['SIGNATURE'],
            command='env CUDA_VISIBLE_DEVICES=-1 python tiny_fixture.py',
            access=SimpleNamespace(ROOT='/remote/root'), nodes=['node001', 'node006'])
        exec(compile(ast.Module(body=[assignment, loop], type_ignores=[]), str(CONTROL), 'exec'), namespace)
        args = namespace['args']
        for key, value in (('--cpu', '1'), ('--ram-mb', '1024'), ('--vram', '0'),
                           ('--max-auto-retry', '0'), ('--env-spec', 'none')):
            self.assertEqual(args[args.index(key) + 1], value)
        self.assertEqual(args.count('--allowed-node'), 2)
        self.assertNotIn('--require-node', args)
        self.assertIn('--skip-launch-staging', args)
        self.assertIn('--protect-from-auto-eviction', args)


if __name__ == '__main__':
    unittest.main()
