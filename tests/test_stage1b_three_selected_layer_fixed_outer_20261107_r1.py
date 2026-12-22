"""First contracts for the new selected-layer binding, not old mathematics."""
import ast
import base64
import importlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
W = importlib.import_module('stage1b_three_selected_layer_fixed_outer_20261107_r1')
C = importlib.import_module('prepare_submit_stage1b_three_selected_layer_fixed_outer_once_20261107_r1')
SINGLE = importlib.import_module('stage1b_all_single_layer_samek_20261020_r2')


def selection():
    return dict(schema=W.SELECTION_NAME, state='THREE_TRAIN_INNER_LAYER_FAMILY_SELECTIONS_PUBLISHED_ONLY',
        scheduler_task_id='t30638', case='three_cases', accepted_scalar_coordinates=35,
        outer_validation_or_future_read=False, main_K_or_ranking_changed=False, arrays_read=False,
        results=[dict(case=case, selected_layer=layer, state='TRAIN_INNER_LAYER_FAMILY_SELECTED_ONLY',
                      outer_validation_used=False, outer_full_training_N=W.CASES[case]['N'],
                      outer_full_training_K=W.CASES[case]['K']) for case, layer in W.SELECTED.items()])


class SelectedLayerContracts(unittest.TestCase):
    def test_fixed_real_selection_axes_web_schema_and_wire(self):
        self.assertEqual(json.loads((ROOT / 'configs' / (W.NAME + '.json')).read_text()), W.binding_definition())
        expected = {'eea_l0': (146, 103, 'W_layer5'), 'webtris_l0': (743, 123, 'W_corr'), 'tamu_load_l0': (1125, 951, 'W_mi')}
        self.assertEqual({case: (row['N'], row['K'], W.SELECTED[case]) for case, row in W.CASES.items()}, expected)
        self.assertEqual(W.CASES['webtris_l0']['graph_schema'], 'stage1b_webtris_traffic_training_graph_20261018_r1')
        W.validate_selection(selection())
        wrong = selection(); wrong['results'][1]['selected_layer'] = 'W_road'
        with self.assertRaises(RuntimeError): W.validate_selection(wrong)
        self.assertEqual(len(W.adjacency_files('eea_l0')), 48)
        self.assertEqual(W.adjacency_files('eea_l0')[0], 'W_layer5__2018-01.npz')
        self.assertEqual(W.adjacency_files('eea_l0')[-1], 'W_layer5__2021-12.npz')
        for case in W.CASES:
            item = W.specification(case); inputs = W.source_inputs(case)
            self.assertFalse(any('\\' in row['path'] for row in inputs.values()))
            self.assertFalse(any(name in inputs for name in ('full_basis', 'eigenvalues', 'raw_mask')))
            self.assertEqual(sum(role.startswith('selected_adjacency_') for role in inputs), len(W.adjacency_files(case)))
            graph = dict(schema=item['graph_schema'], state='TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY',
                scheduler_task_id=item['graph_task'], view='full_training', source_view=item['boundary_path'], source_unit=item['source_unit'],
                summary=dict(physical_node_count=item['N'], K_op=item['K'], complete_spectrum=True, resolved=True),
                held_block_read=False, validation_or_future_read=False)
            W.validate_graph(case, graph)
            if case == 'webtris_l0':
                graph['schema'] = item['graph_name']
                with self.assertRaises(RuntimeError): W.validate_graph(case, graph)
        wire = []
        for directory, suffix in (('scripts/revision', '.py'), ('configs', '.json')):
            body = (ROOT / directory / (W.NAME + suffix)).read_bytes()
            if suffix == '.py': ast.parse(body, feature_version=(3, 10))
            wire.append(dict(name=W.NAME + suffix, bytes=len(body), body_b64=base64.b64encode(body).decode()))
        self.assertLessEqual(len(json.dumps(wire).encode('ascii')), 65536)

    def test_new_bridge_calls_one_original_solve_and_preserves_unidentified_bounds(self):
        arrays = dict(validation_model=np.array([[3., 1., 0.], [0., 3., 1.]]), analysis_center=np.array([1., 1., 0.]))
        energy = dict(held_operational_input_energy=10., captured_operational_input_energy=8., captured_fraction_at_fixed_K=.8, fixed_K=2)
        calls = []
        def physical(signal, adjacency, rank, denominator, main):
            calls.append((signal.copy(), rank, denominator, main))
            return dict(exact_rank_K_status='not_identified', fixed_K=2, captured_fraction_at_fixed_K=None,
                captured_fraction_lower=.65, captured_fraction_upper=.75, delta_physical_at_fixed_K=None,
                delta_physical_bounds=[.05, .15], physical_edges=3)
        controls = SimpleNamespace(ENERGY_TOLERANCE=1e-8, physical_control=physical)
        result = W.score_selected(arrays, energy, sp.eye(3, format='csr'), controls=controls, single=SINGLE, np=np)
        self.assertEqual(len(calls), 1); np.testing.assert_array_equal(calls[0][0], [[2., 0., 0.], [-1., 2., 1.]])
        self.assertEqual(calls[0][1:], (2, 10., .8)); self.assertEqual(result['new_selected_layer_eigensolves'], 1)
        self.assertIsNone(result['selected_layer_result']['captured_fraction_at_fixed_K'])
        self.assertEqual(result['selected_layer_result']['delta_multilayer_minus_single_bounds'], [.05, .15])
        with self.assertRaisesRegex(RuntimeError, 'complete outer denominator'):
            W.score_selected(arrays, dict(energy, held_operational_input_energy=11.), sp.eye(3, format='csr'), controls=controls, single=SINGLE, np=np)
        self.assertEqual(len(calls), 1)

    def test_only_selected_temporal_family_consumes_48_original_slices(self):
        sentinel, calls = object(), []
        def stable(values, **kwargs): calls.append((values, kwargs)); return sentinel
        single = SimpleNamespace(stable_adjacency=stable)
        saved = [object() for _ in range(48)]
        self.assertIs(W.selected_adjacency('eea_l0', saved, single=single, node_math='node', sp='sp'), sentinel)
        self.assertIs(calls[0][0], saved); self.assertEqual(calls[0][1], dict(node_math='node', sp='sp'))
        for case in ('webtris_l0', 'tamu_load_l0'):
            value = object(); self.assertIs(W.selected_adjacency(case, [value], single=single, node_math=None, sp=None), value)
        self.assertEqual(len(calls), 1)
        with self.assertRaises(RuntimeError): W.selected_adjacency('eea_l0', saved[:-1], single=single, node_math=None, sp=None)

    def test_real_selection_acceptances_precede_session_and_fixed_descriptors(self):
        values = {
            C.REVIEW: dict(independent='PASS', reviewed_controller=C.CONTROLLER),
            C.SOURCE_REVIEW: dict(independent='PASS', reviewed_worker='scripts/revision/' + W.NAME + '.py', reviewed_config='configs/' + W.NAME + '.json'),
            C.AUTHORITY: dict(state='HUMAN_AUTHORIZED_SECTION70_THREE_SELECTED_LAYER_FIXED_OUTER', fixed_cases=W.SELECTED, max_auto_retry=0, result_sync=False),
            C.SELECTION_MAIN: dict(state='SCIENTIFICALLY_ACCEPTED_TRAIN_INNER_LAYER_FAMILIES_ONLY', task_id='t30638', selected_layers=W.SELECTED),
            C.SELECTION_INDEPENDENT: dict(independent='PASS_TRAIN_INNER_LAYER_FAMILY_SELECTION_ONLY', task_id='t30638', selected_layers=W.SELECTED),
            'configs/' + W.NAME + '.json': W.binding_definition()}
        with patch.object(C, 'read', side_effect=lambda path: values[str(path)]):
            self.assertEqual(C.require_reviews('selected').NAME, W.NAME)
            values[C.SELECTION_INDEPENDENT] = dict(values[C.SELECTION_INDEPENDENT], task_id='t00000')
            with self.assertRaisesRegex(RuntimeError, 'before any Session'): C.require_reviews('selected')
        for case in W.CASES:
            item = C.descriptor('selected', case, 'node003')
            self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 4096, 0, False))
            self.assertIn('--case ' + case + ' --write', item['command']); self.assertNotIn('\\', item['command'])
            self.assertEqual(item['output'], W.specification(case)['output'])
        ast.parse(C.NODE, feature_version=(3, 10))


if __name__ == '__main__': unittest.main()
