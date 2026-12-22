"""FIRST3: new scalar input binding and synthetic-only family-selection rules."""
import base64
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1b_three_case_train_inner_layer_selection_20261106_r1 as worker


def synthetic():
    layers = ['first', 'second', 'third', 'fourth', 'fifth']
    definition = dict(N=10, K=2, outer_training=['2018-01-01', '2020-01-01'], candidate_order=layers,
        folds=[dict(case='a', task_id='synthetic1', N=12, K=3, held=['2018-03-01', '2018-05-01']),
               dict(case='b', task_id='synthetic2', N=11, K=2, held=['2019-03-01', '2019-05-01'])])
    points = {fold['case']: dict(task_id=fold['task_id'], N=fold['N'], K=fold['K'],
        full_held_denominator=1.0 if fold['case'] == 'a' else 1000.0, all_points_identified=True,
        fractions={layer: .1 for layer in layers}) for fold in definition['folds']}
    return definition, points


class FirstTrainingInnerSelection(unittest.TestCase):
    def test_first_fixed35_scalar_binding_without_real_selection_or_arrays(self):
        merged = json.loads((ROOT / worker.SCALAR_SOURCE).read_text(encoding='utf-8'))
        old = {row['case']: row for row in merged['folds']}
        self.assertEqual(set(worker.POINTS), {fold['case'] for case in worker.DEFINITIONS.values() for fold in case['folds']})
        count = 0
        for fold, bound in worker.POINTS.items():
            source = old[fold]
            self.assertEqual({key: bound[key] for key in ('N', 'K', 'full_held_denominator')},
                             {key: source[key] for key in ('N', 'K', 'full_held_denominator')})
            self.assertEqual(bound['task_id'], source['task_id'])
            self.assertEqual(bound['all_points_identified'], all(point['identified'] for point in source['layers']))
            self.assertEqual(bound['fractions'], {point['layer']: point['fraction'] for point in source['layers']})
            count += len(bound['fractions'])
        self.assertEqual(count, 35)
        self.assertEqual(json.loads((ROOT / 'configs' / (worker.NAME + '.json')).read_text(encoding='utf-8')), worker.binding_definition())
        self.assertEqual(worker.CASES, ('three_cases',)); self.assertEqual(worker.source_inputs(), {})
        self.assertEqual(worker.DEFINITIONS['webtris_l0']['candidate_order'][0], 'W_road')
        self.assertNotIn('W_dist', worker.DEFINITIONS['webtris_l0']['candidate_order'])
        paths = [ROOT / 'scripts/revision' / (worker.NAME + '.py'), ROOT / 'configs' / (worker.NAME + '.json')]
        wire = json.dumps([dict(name=path.name, bytes=path.stat().st_size,
            body_b64=base64.b64encode(path.read_bytes()).decode('ascii')) for path in paths])
        self.assertLessEqual(len(wire.encode('ascii')), 65536)

    def test_first_equal_fold_not_energy_pool_and_declared_near_tie_order(self):
        definition, points = synthetic()
        points['a']['fractions'].update(first=.9, second=.49)
        points['b']['fractions'].update(first=.1, second=.49)
        result = worker.select_case('synthetic', definition, points)
        self.assertEqual(result['selected_layer'], 'first')
        self.assertEqual(result['all_family_scores']['first'], .5)
        self.assertEqual(result['all_family_scores']['second'], .49)
        self.assertEqual(result['each_fold_weight'], .5)
        self.assertFalse(result['old_basis_cohort_K_or_denominator_transferred'])
        for record in points.values(): record['fractions'].update(first=.5, second=.5 + 5e-9)
        result = worker.select_case('synthetic', definition, points)
        self.assertEqual(result['selected_layer'], 'first')
        self.assertEqual(result['tied_layers_in_original_order'], ['first', 'second'])
        for record in points.values(): record['fractions']['second'] = .5 + 2e-8
        self.assertEqual(worker.select_case('synthetic', definition, points)['selected_layer'], 'second')

    def test_first_missing_unidentified_and_outer_calendar_never_select_a_winner(self):
        definition, original = synthetic()
        missing = copy.deepcopy(original); del missing['b']
        no_point = copy.deepcopy(original); del no_point['a']['fractions']['third']
        unidentified = copy.deepcopy(original); unidentified['a']['all_points_identified'] = False
        for points in (missing, no_point, unidentified):
            result = worker.select_case('synthetic', definition, points)
            self.assertEqual(result['state'], 'SELECTION_NOT_IDENTIFIED')
            self.assertIsNone(result['selected_layer']); self.assertFalse(result['outer_validation_used'])
        outside = copy.deepcopy(definition); outside['folds'][1]['held'] = ['2020-01-01', '2020-02-01']
        with self.assertRaisesRegex(ValueError, 'inside outer training'):
            worker.select_case('synthetic', outside, original)
        overlap = copy.deepcopy(definition); overlap['folds'][1]['held'] = ['2018-04-01', '2018-06-01']
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            worker.select_case('synthetic', overlap, original)


if __name__ == '__main__': unittest.main()
