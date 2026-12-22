"""Synthetic contracts only: no real bus IDs, remote data, eigenproblem or RNG."""
import unittest
from unittest.mock import Mock

import numpy as np

from scripts.revision import stage2_simbench_l0_training_placement_20261213_r1 as sim


class TrainingPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        n = sim.N
        matrix = np.zeros((n, n), dtype=np.float64)
        for offset in range(1, 6):
            i = np.arange(n if offset < 5 else 933)
            j = (i + offset) % n
            matrix[i, j] = matrix[j, i] = 1.
        cls.weights = matrix

    def setUp(self):
        n = sim.N
        ids = np.arange(n, dtype=np.int64)*3 + 10
        sentinels = np.arange(1, 196, dtype=np.int64)
        candidates = np.setdiff1d(np.arange(n, dtype=np.int64), sentinels)[::-1]
        ranking = np.concatenate((candidates, sentinels[::-1]))
        self.a = dict(bus_ids=ids, candidate_row_positions=candidates, candidate_physical_ids=ids[candidates],
                      fixed_sentinel_row_positions=sentinels, fixed_sentinel_physical_ids=ids[sentinels],
                      constrained_ranking_rows=ranking, constrained_ranked_physical_ids=ids[ranking])
        self.p = dict(schema=sim.PARTITION, scheduler_task_id='t30949', node='node003', case='simbench_l0',
                      state='ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY',
                      validation_or_future_read=False,
                      artifacts={key+'.npy': dict(shape=[length], dtype='int64') for key, length in sim.SIZES.items()},
                      summary=dict(N=n, K_op=81, sentinel_count=195, candidate_capacity=1747,
                                   fixed_sentinel_row_positions=sentinels.tolist(),
                                   fixed_sentinel_physical_ids=ids[sentinels].tolist(), budgets=list(sim.BUDGETS),
                                   seed_sequence=[20261112,104,0], draws=1, candidate_relative_order_preserved=True,
                                   baseline_extra_mandatory_physical_ids=[]))
        self.t = dict(schema=sim.BOUNDARY+'_training_graph_input', scale_id='simbench_power_L0',
                      retained_bus_count=n, split=dict(training=dict(half_open_rows=[0, 21082])),
                      preprocessing=dict(fit_partition='training_only', source_signal='bus_voltage_magnitude_pu'),
                      artifacts={'bus_ids.npy': dict(shape=[n], dtype='<i8')},
                      physical_topology=dict(path='training_graph_input/physical_topology.npz',
                                             shape=[n, n], nnz=17402))
        self.eu = Mock()
        self.qr = np.sort(candidates)
        self.status = dict(fixed_K=81, complete_block_ends=[81, n], state='FIXED_K_PHYSICAL_ORDER_CREATED')
        self.eu.complete_physical_order.return_value = (self.qr, self.status, 'values', 'basis')

    def run_orders(self):
        return sim.make_orders(self.t, self.p, self.a, self.weights, self.eu, 'epa', 'core')

    def test_all_budgets_and_fixed_partition(self):
        orders, status, held, values, basis = self.run_orders()
        self.assertEqual((status, values, basis), (self.status, 'values', 'basis'))
        self.eu.complete_physical_order.assert_called_once_with(
            self.weights, self.a['candidate_row_positions'], 81, 'epa', 'core', np)
        self.assertEqual(set(orders), {'multilayer_informed_primary', 'physical_degree', 'physical_only_QR'})
        self.assertEqual(set(held), {'uniform_random', 'electrical_coverage'})
        self.assertEqual(orders['multilayer_informed_primary'], self.a['candidate_row_positions'].tolist())
        # Row 196 owes several edges to sentinels. Candidate-only degrees would reverse this tie.
        self.assertEqual(orders['physical_degree'][:2], [196, 197])
        for order in orders.values():
            self.assertEqual(sorted(order), self.qr.tolist())
            self.assertEqual([len(order[:k]) for k in sim.BUDGETS], list(sim.BUDGETS))

    def test_hold_qr_alone_on_cut_or_deficient_seed(self):
        for reason in sim.HOLD_QR:
            self.eu.complete_physical_order.return_value = (None, dict(fixed_K=81, state=reason), None, None)
            orders, _, held, *_ = self.run_orders()
            self.assertEqual(set(orders), {'multilayer_informed_primary', 'physical_degree'})
            self.assertEqual(held['physical_only_QR'], reason)

    def test_original_d_optimal_extension_after_a_synthetic_physical_seed(self):
        from scripts.revision import stage2_eea_webtris_training_placement_ids_20261115_r1 as europe
        from scripts.revision import stage2_stage1_guided_complete_ranking as core
        seed = self.qr[-81:]
        basis = np.zeros((sim.N, 81))
        basis[seed] = np.eye(81)
        epa = Mock()
        epa.physical_order.return_value = seed, self.status, None, basis
        orders, status, _, _, _ = sim.make_orders(self.t, self.p, self.a, self.weights, europe, epa, core)
        self.assertEqual(status['candidate_complete_order_length'], 1747)
        self.assertEqual(orders['physical_only_QR'], seed.tolist() + self.qr[:-81].tolist())

    def test_qr_cannot_include_a_test_bus(self):
        self.qr[0] = 1
        with self.assertRaisesRegex(ValueError, 'population or block'):
            self.run_orders()

    def test_prevent_mixed_bus_axis_or_budget(self):
        self.a['candidate_physical_ids'][0] += 1
        with self.assertRaisesRegex(ValueError, 'bus IDs'):
            self.run_orders()
        self.p['summary']['budgets'][-1] -= 1
        with self.assertRaisesRegex(ValueError, 'budget'):
            self.run_orders()
        self.eu.complete_physical_order.assert_not_called()

    def test_asymmetric_affinity_is_not_repaired(self):
        self.weights = self.weights.copy()
        self.weights[0,1] = .4
        with self.assertRaisesRegex(ValueError, 'affinity'):
            self.run_orders()
        self.eu.complete_physical_order.assert_not_called()

    def test_sources_are_only_training_partition_and_algorithms(self):
        sources = sim.source_inputs()
        self.assertEqual(set(sources), set(sim.SIZES) | {'partition', 'training', 'weights', 'bus_ids',
                                                       'europe_source', 'epa_source', 'rank_source'})
        self.assertTrue(sources['weights']['path'].endswith('/training_graph_input/physical_topology.npz'))
        self.assertFalse(any('validation' in item['path'] or 'future' in item['path'] for item in sources.values()))
