"""FIRST3 for new right-target binding, count publication and real launch boundary."""
import ast
import base64
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1_v10k_role_separated_rights_20261106_r1 as worker
import stage1_v10k_counted_slice_entry_20261106_r1 as entry


def manifest_for(key):
    path = ROOT / 'configs' / (worker.NAME + '__' + key + '.json')
    return json.loads(path.read_text(encoding='utf-8'))


def count_metadata(count):
    return dict(conditional_interval_count_witness=dict(kind='source_bound_conditional_postsolve_interval_count',
        partition=0, count=count, read_after_solve=True, independent_of_nconv=False,
        absolute_endpoint_inertias_observed=False, endpoint_perturbation_stability_observed=False,
        endpoint_factorization_nonsingularity_independently_observed=False,
        source_record='original-supported-api', semantics_review_record='original-source-review'),
        count_captured_after_solve_before_extraction=True, count_captured_before_solve=False,
        returned_count_vector_destroyed=True, final_nconv_is_not_an_independent_count_witness=True)


def synthetic_entry_inputs(manifest, residual=1e-9, count=2):
    lower, upper = manifest['interval']
    args = SimpleNamespace(scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', omega=10., tol=1e-9,
        max_relative_residual=1e-7, lower=lower, upper=upper, registry=Path('configs/fullscale_systems_registry.csv'),
        out_prefix=Path('/synthetic/staging') / manifest['prefix'])
    operator = SimpleNamespace(shape=(8, 8), nnz=16)
    vectors = np.ones((8, 2))
    original = SimpleNamespace(SPECTRAL_CONTRACT='parseval_full_lifted_projector_v2',
        load_scale=Mock(return_value=({'system': 'synthetic-only', 'cache_path': 'not-a-real-array'},
            {'X': np.array([[1., 2.], [3., 4.]])})), build_operator=Mock(return_value=operator),
        matrix_sha256=Mock(return_value='inherited-original-matrix-identity'),
        validate_checkpoint=Mock(return_value=(False, 'absent')), utc_timestamp=Mock(return_value='synthetic-time'),
        modal_energy=Mock(return_value=(np.array([.1, .2]), 1.)), atomic_save_npz=Mock(), atomic_write_json=Mock())
    counted = SimpleNamespace(solve_interval=Mock(return_value=(
        np.array([lower+(upper-lower)/3, lower+2*(upper-lower)/3]), vectors, np.array([residual, residual]),
        1., 2., 1, 3, count_metadata(count))))
    return args, original, counted, vectors


class BeforeScience(RuntimeError): pass
class Interrupted(RuntimeError): pass


class FirstRoleSeparatedRights(unittest.TestCase):
    def test_first_three_true_lefts_adverse_roles_unknown_counts_and_four_member_wire(self):
        expected = dict(seq10_right=('19347', 't19720', [1.01875, 1.025]),
            seq12_right=('19372', 't19721', [1.03125, 1.0375]),
            seq14_upper1=('t23093', 't23151', [.91875, .925]))
        old = json.loads((ROOT / 'configs/stage1_v10k_seq20_right_verifiedfirst_20261026_r1.json').read_text())
        for key, (left_id, scalar_id, interval) in expected.items():
            with self.subTest(key=key):
                value = manifest_for(key); worker.validate_definition(value)
                self.assertEqual(value['interval'], interval)
                self.assertEqual(value['scientific_binding']['accepted_lower']['task_id'], left_id)
                scalar = value['scientific_binding']['scalar']
                self.assertEqual(scalar['task_id'], scalar_id)
                self.assertGreater(scalar['modal_match_max_abs'], 1e-6)
                self.assertFalse(scalar['original_modal_comparison_passed'])
                self.assertIsNone(value['expected_count'])
                self.assertFalse(value['scientific_binding']['count_scope']['independent_of_nconv'])
                for field in ('original_files', 'scientific_dependencies', 'admission', 'allocated_logical_cpus',
                        'scientific_physical_cores', 'memory_gib', 'minimum_live_available_memory_gib',
                        'walltime_seconds', 'watchdog_seconds', 'heartbeat_seconds', 'tol', 'residual_gate',
                        'cpu_resource_policy', 'max_parallel_jobs', 'max_jobs_per_node'):
                    self.assertEqual(value[field], old[field])
                changed = copy.deepcopy(value); changed['expected_count'] = {10: 221, 12: 278, 14: 87}[value['sequence']]
                with self.assertRaises(RuntimeError): worker.validate_definition(changed)
                changed = copy.deepcopy(value); changed['scientific_binding']['scalar']['original_modal_comparison_passed'] = True
                with self.assertRaises(RuntimeError): worker.validate_definition(changed)
                value['run_id'] = worker.TARGETS[key]['run_prefix'] + '20261106T000000Z'
                members = [(name, (ROOT / 'scripts/revision' / name).read_bytes())
                    for name in (worker.WORKER_NAME, worker.ENTRY_NAME, worker.COUNT_NAME)]
                members.append(('configs/target.json', (json.dumps(value, sort_keys=True)+'\n').encode()))
                wire = json.dumps([dict(name=name, bytes=len(body), body_base64=base64.b64encode(body).decode('ascii'))
                    for name, body in members]).encode('ascii')
                self.assertLessEqual(len(wire), 65536)
                for name, body in members[:3]: ast.parse(body, feature_version=(3, 10))
                self.assertNotIn('\\', (worker.ROOT / worker.CORE_REL).as_posix())

    def test_first_eighth_return_is_published_with_true_join_and_rejections_do_not_pass(self):
        for key in worker.TARGETS:
            with self.subTest(key=key):
                manifest = manifest_for(key); args, original, counted, vectors = synthetic_entry_inputs(manifest)
                with redirect_stdout(io.StringIO()): result = entry.execute(args, manifest, original, counted)
                self.assertEqual(result['status'], 'complete')
                self.assertEqual(result['conditional_interval_count_witness']['count'], 2)
                self.assertFalse(result['conditional_interval_count_witness']['independent_of_nconv'])
                self.assertTrue(result['real_accepted_left_join']['passed'])
                self.assertEqual(result['real_accepted_left_join']['new_right_min'], counted.solve_interval.return_value[0][0])
                self.assertFalse(result['reference_role_separation']['old_modal_comparison_passed'])
                counted.solve_interval.assert_called_once()
                self.assertEqual(counted.solve_interval.call_args.kwargs, {'original': original})
                np.testing.assert_array_equal(original.modal_energy.call_args.args[0], np.array([[-1., -1.], [1., 1.]]))
                self.assertIs(original.modal_energy.call_args.args[1], vectors)
                self.assertEqual(original.modal_energy.call_args.args[2], 4)
                self.assertEqual(original.atomic_write_json.call_args.args[1], result)
                self.assertEqual(set(original.atomic_save_npz.call_args.kwargs), {'eigenvalues', 'modal_energy', 'relative_residual'})
        manifest = manifest_for('seq10_right')
        args, original, counted, _ = synthetic_entry_inputs(manifest, count=221)
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'conditional count'):
            entry.execute(args, manifest, original, counted)
        original.atomic_write_json.assert_not_called(); original.atomic_save_npz.assert_not_called()
        args, original, counted, _ = synthetic_entry_inputs(manifest, residual=3e-7)
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'residual quality gate'):
            entry.execute(args, manifest, original, counted)
        self.assertEqual(original.atomic_write_json.call_args.args[1]['status'], 'quality_gate_failed')
        args, original, counted, _ = synthetic_entry_inputs(manifest)
        result = list(counted.solve_interval.return_value); result[0] = np.array([args.lower, args.upper-1e-4])
        counted.solve_interval.return_value = tuple(result)
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError, 'boundary-excluded'):
            entry.execute(args, manifest, original, counted)
        self.assertEqual(original.atomic_write_json.call_args.args[1]['status'], 'boundary_gate_failed')

    def test_first_real_core_receipt_to_Popen_uses_new_entry_and_original_outer_publication(self):
        source = (ROOT / 'scripts/revision/stage1_v10k_released_targets_verifiedfirst_20261026_r1.py').read_text()
        tree = ast.parse(source)
        run_node, command_node = [next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            for name in ('run_science', 'solver_command')]
        # The existing full-record validator/publication remains the real worker path, not an entry-only acceptance.
        calls = [ast.unparse(n.func) for n in ast.walk(run_node) if isinstance(n, ast.Call)]
        self.assertIn('v3.validate_staged_result', calls); self.assertIn('engine.publish_with_signal_barrier', calls)
        self.assertIn('v3.atomic_json_no_replace', calls)
        worker_tree = ast.parse(Path(worker.__file__).read_text())
        self.assertTrue(any(isinstance(n, ast.Call) and ast.unparse(n.func) == 'core.run_science'
            for n in ast.walk(worker_tree)))
        for key in worker.TARGETS:
            with self.subTest(key=key):
                manifest = manifest_for(key); written = []; launched = Mock(side_effect=BeforeScience('mock Popen boundary'))
                env = dict(Path=Path, STARTUP_ORDER=worker.STARTUP_ORDER, MEMORY_LIMIT=worker.MEMORY_LIMIT,
                    RESOURCE_POLICY=manifest['cpu_resource_policy'],
                    v3=SimpleNamespace(RESULT_DIR_REL=Path('results'), PYTHON_BIN=Path('/retained/python'),
                        atomic_json_no_replace=Mock(side_effect=lambda path, value: written.append((path, copy.deepcopy(value))))),
                    engine=SimpleNamespace(utc_now=lambda: 'synthetic-time', ensure_absent=Mock(),
                        check_interrupted=Mock(), RunInterruptedError=Interrupted),
                    signal=SimpleNamespace(SIGTERM=15, SIGINT=2, getsignal=Mock(return_value=None), signal=Mock()),
                    terminate_science=Mock(), solver_environment=Mock(return_value={}),
                    subprocess=SimpleNamespace(Popen=launched, DEVNULL=-3))
                exec(compile(ast.Module(body=[command_node, run_node], type_ignores=[]), '<retained real core>', 'exec'), env)
                locks = SimpleNamespace(close=Mock(), fds=(10, 11, 12)); streams = [Mock(), Mock()]
                solver_path = Path('/synthetic') / manifest['code_snapshot'] / worker.ENTRY_NAME
                with patch.object(Path, 'mkdir'), patch.object(Path, 'open', side_effect=streams):
                    with self.assertRaises(BeforeScience):
                        env['run_science'](Path('/synthetic'), solver_path, manifest,
                            worker.TARGETS[key]['run_prefix']+'20261106T000000Z', 't99001', 'node002',
                            list(range(12)), list(range(24)), locks)
                command = launched.call_args.args[0]
                self.assertEqual(command[9], str(solver_path))
                self.assertEqual(float(next(x.split('=', 1)[1] for x in command if x.startswith('--lower='))), manifest['interval'][0])
                self.assertEqual(float(next(x.split('=', 1)[1] for x in command if x.startswith('--upper='))), manifest['interval'][1])
                self.assertEqual(launched.call_args.kwargs['pass_fds'], locks.fds)
                receipt = next(value for path, value in written if path.name == 'receipt.json')
                self.assertEqual(receipt['preceding_comparison_task'], manifest['scientific_binding']['scalar']['task_id'])
                self.assertFalse(receipt['scientific_binding']['reference_role']['old_modal_comparison_passed'])
                self.assertEqual(receipt['virtual_address_limit_bytes'], 68719476736)
                locks.close.assert_called_once()


if __name__ == '__main__': unittest.main()
