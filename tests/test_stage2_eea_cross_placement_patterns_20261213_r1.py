"""Synthetic 146-site orders and masks; no scientific inputs or worker entry points."""
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_cross_placement_patterns_20261213_r1 as x
from scripts.revision import stage2_eea_remaining_availability_20261125_r1 as avail
from scripts.revision import stage2_eea_webtris_matched_placement_scoring_20261117_r1 as binder


class EEAControlPatterns(unittest.TestCase):
    def setUp(self):
        self.ids = np.asarray(['X%06d' % i for i in range(146)])
        self.sentinels = np.arange(131, 146, dtype=np.int64)
        self.primary = np.arange(131, dtype=np.int64)
        self.original = np.concatenate((self.primary, self.sentinels[::-1]))
        qr = dict(state='FIXED_K_PHYSICAL_ORDER_CREATED')
        self.complete = dict(schema=x.PLACEMENT, state='TRAINING_GEOGRAPHIC_PLACEMENT_IDS_CREATED_ONLY',
            case=x.CASE, scheduler_task_id='t30979', node='node005', uid=1004, gid=1008, N=146, K=103,
            candidate_count=131, sentinel_count=15, budgets=list(x.BUDGETS), graph_task='t7273',
            partition_task='t30932', order_count=103, random_replicates=99, primary_order_reused=True,
            five_arm_family_complete=True, validation_or_future_read=False, score_or_fit_read=False,
            physical_only_QR=qr)
        self.record = dict(schema=x.PLACEMENT, case=x.CASE, budgets=list(x.BUDGETS),
            physical_node_ids=self.ids.tolist(), candidate_rows=self.primary.tolist(),
            fixed_sentinel_rows=self.sentinels.tolist(), primary_order_recomputed=False,
            validation_or_future_read=False, physical_only_QR=qr, orders={
                name: np.roll(self.primary, i).tolist() for i, name in enumerate(binder.ALL_ORDERS)})

    def bind(self):
        return x.bind_rankings(binder, self.original, self.ids, self.sentinels, self.complete, self.record)

    def test_all_controls_use_original_binding_without_primary(self):
        ranks = self.bind()
        self.assertEqual(tuple(ranks), x.CONTROLS)
        self.assertNotIn(x.PRIMARY, ranks)
        for name, ranking in ranks.items():
            self.assertEqual(ranking[:131].tolist(), self.record['orders'][name])
            self.assertEqual(ranking[131:].tolist(), self.sentinels[::-1].tolist())
        mask = np.ones((8, 146), dtype=np.bool_)
        mask[0, :131] = False
        blocks = tuple((label, i*2, i*2+2) for i, (label, _, _) in enumerate(x.BLOCKS))
        rows, costs, summary = x._profile(avail, mask, ranks, x.CONTROLS, blocks, (161, 292, 292, 292))
        self.assertEqual((len(rows), len(costs), summary['within_mask_limits']), (4896, 1224, 1224))
        self.assertEqual((rows[0]['budget'], rows[0]['empty_input_rows']), (3, 1))
        self.assertEqual(costs[-1]['pooled_unretained_scored_count'], 15 + 7*(146-129))
        self.assertEqual(summary['eligible_seven_lambda_factorizations'], 1224*7*4)

    def test_full_calendar_permits_a_control_shard_without_original_data(self):
        # Match the year marginals only; this synthetic mask packs all observations first.
        mask = np.zeros((35064, 146), dtype=np.bool_)
        for (_, start, end), count in zip(x.BLOCKS, x.YEAR_COUNTS):
            mask[start:end].reshape(-1)[:count] = True
        rows, costs, summary = x.profile_controls(avail, mask, self.bind(), ('uniform_random_98',))
        self.assertEqual((len(rows), len(costs)), (48, 12))
        self.assertEqual(summary['orders'], ['uniform_random_98'])
        self.assertEqual(sum(r['unretained_scored_count'] + r['selected_observed_count']
                             for r in rows if r['budget'] == 129), 4949852)
        mask[0, 0] = False
        with self.assertRaisesRegex(ValueError, 'year counts'):
            x.profile_controls(avail, mask, self.bind(), ('physical_degree',))

    def test_limit_includes_empty_pattern_but_factorization_does_not(self):
        name = 'physical_only_QR'
        ranks = self.bind()
        mask = np.zeros((4097+3, 146), dtype=np.bool_)
        mask[:, 145] = True
        mask[:4097, ranks[name][:13]] = ((np.arange(4097)[:, None] >> np.arange(13)) & 1).astype(bool)
        blocks = tuple((str(i), a, b) for i, (a, b) in enumerate([(0,4097),(4097,4098),(4098,4099),(4099,4100)]))
        rows, costs, summary = x._profile(avail, mask, ranks, (name,), blocks,
                                          (int(mask[:4097].sum()), 1, 1, 1))
        self.assertEqual((rows[8]['availability_patterns'], costs[2]['blocked_years']), (4097, ['0']))
        self.assertEqual(costs[2]['seven_lambda_factorization_coordinates'], 4096*7)
        self.assertEqual((summary['within_mask_limits'], summary['blocked']), (2, 10))
        self.assertEqual(summary['eligible_seven_lambda_factorizations'], 7*(7+127))

    def test_exclude_primary_repeated_shards_and_unexpected_alias(self):
        ranks = self.bind()
        for names in ((x.PRIMARY,), ('physical_degree', 'physical_degree')):
            with self.assertRaisesRegex(ValueError, 'distinct'):
                x._profile(avail, None, ranks, names, x.BLOCKS, x.YEAR_COUNTS)
        self.record['orders']['physical_degree'] = self.primary.tolist()
        with self.assertRaisesRegex(ValueError, 'exact-set'):
            self.bind()

    def test_sentinel_not_available_as_candidate(self):
        self.record['orders']['uniform_random_00'][0] = 131
        with self.assertRaisesRegex(ValueError, 'permutation'):
            self.bind()

    def test_read_inputs_uses_mask_only_axes_and_order_json(self):
        sources = x.source_inputs(avail)
        self.assertEqual(set(sources)-set(avail.source_inputs()),
                         {'availability_source', 'order_binder_source', 'placement_complete', 'placement_orders'})
        self.assertFalse(any('prediction' in v['path'] or 'validation_visible' in v['path'] for v in sources.values()))
        with patch.object(avail, 'load_modules', return_value=(object(), object(), object())), \
             patch.object(avail, 'read_mask_axes', return_value=('mask', self.original)), \
             patch.object(binder, 'source_inputs', side_effect=AssertionError('scoring inputs forbidden')), \
             patch.object(binder, 'read_json', side_effect=[self.complete, self.record]), \
             patch.object(np, 'load', side_effect=[self.ids, self.sentinels]) as reader:
            mask, ranks = x.read_inputs(avail, binder)
        self.assertEqual((mask, len(ranks)), ('mask', 102))
        self.assertEqual([c.args[0].name for c in reader.call_args_list],
                         ['node_ids.npy', 'fixed_sentinel_row_positions.npy'])
