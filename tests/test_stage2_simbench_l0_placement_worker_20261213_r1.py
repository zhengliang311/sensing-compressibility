"""Synthetic in-memory worker contracts, no archives, dataset, scheduler or eigensolver."""
import io
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_simbench_l0_placement_worker_20261213_r1 as w
from scripts.revision import stage2_eea_webtris_training_placement_ids_20261115_r1 as eu
from scripts.revision import stage2_epa_training_placement_ids_20261114_r1 as epa
from scripts.revision import stage2_stage1_guided_complete_ranking as core
from tests import test_stage2_simbench_l0_training_placement_20261213_r1 as fixture
from tests.test_stage2_webtris_weekly_worker_20261213_r1 import memory_path


def raw_np(array):
    stream = io.BytesIO()
    np.save(stream, array, allow_pickle=False)
    return stream.getvalue()


def synthetic(item):
    inputs = w.source_inputs()
    def path(role):
        return inputs[role]['path']
    data = {path(k):raw_np(v) for k, v in item.a.items()}
    item.t['physical_topology']['format'] = 'scipy_csr_npz'
    data[path('training')] = json.dumps(item.t).encode()
    data[path('partition')] = json.dumps(item.p).encode()
    buf = io.BytesIO()
    sp.save_npz(buf, sp.csr_matrix(item.weights))
    data[path('weights')] = buf.getvalue()
    return data


class Worker(TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.TrainingPlacement.setUpClass()

    def setUp(self):
        self.item = fixture.TrainingPlacement()
        self.item.setUp()

    def test_exact_source_only_import_and_bounds(self):
        refs = w.source_inputs()
        self.assertEqual(len(refs), 13)
        data = {refs[key]['path']: b'x'*size for key, size in w.SOURCE_BYTES.items()}
        self.assertEqual(refs['europe_source']['path'], str(eu.SNAPSHOT/(eu.NAME+'.py')))
        self.assertEqual(refs['epa_source']['path'], str(eu.EPA_SOURCE))
        self.assertEqual(refs['rank_source']['path'], str(eu.RANK_SOURCE))
        with patch.object(w, 'Path', memory_path(data)), patch.object(w, '_module', return_value=eu) as load, \
             patch.object(eu, 'modules', return_value=(epa, core)), \
             patch.object(epa, '__file__', str(eu.EPA_SOURCE)), patch.object(core, '__file__', str(eu.RANK_SOURCE)):
            self.assertEqual(w.load_modules(), (eu, epa, core))
            load.assert_called_once_with(PurePosixPath(refs['europe_source']['path']))
            data[str(eu.EPA_SOURCE)] += b'X'
            with self.assertRaisesRegex(ValueError, 'epa_source'):
                w.load_modules()
            self.assertEqual(load.call_count, 1)

    def test_stored_sparse_format_to_exclusive_publication(self):
        raw = synthetic(self.item)
        n = w.sim.N
        info = dict(self.item.status, complete_block_ends=list(range(1, n+1)),
                    maximum_residual=3e-12, candidate_complete_order_length=1747,
                    candidate_seed_minimum_singular_value=1e-5, isolated_nodes=0)
        self.item.eu.complete_physical_order.return_value = (self.item.qr, info, np.arange(n, dtype=float), np.eye(n))
        with patch.object(w, 'Path', memory_path(raw)):
            output = w.run('t55555', 'node004', (self.item.eu, epa, core))
            timers = dict(started=w.time.monotonic(), peak_kib=lambda: 12345)
            size = w.publish(*output, **timers)
            with self.assertRaises(FileExistsError):
                w.publish(*output, **timers)
        folder = w.OUTPUT/w.CASE
        report = json.loads(raw[str(folder/'complete.json')])
        self.assertEqual(next(reversed(raw)), str(folder/'complete.json'))
        self.assertLessEqual(size, 32768)
        self.assertEqual(report['peak_rss_kib'], 12345)
        self.assertEqual(report['order_names'], ['multilayer_informed_primary', 'physical_degree', 'physical_only_QR'])
        self.assertEqual(set(report['held']), {'uniform_random', 'electrical_coverage'})
        for key, value in w.expected('t55555', 'node004').items():
            self.assertEqual(report[key], value)
        detail = json.loads(raw[str(folder/'placement_orders.json')])
        self.assertEqual(detail['orders']['multilayer_informed_primary'], self.item.a['candidate_row_positions'].tolist())
        self.assertEqual(detail['fixed_sentinel_rows'], self.item.a['fixed_sentinel_row_positions'].tolist())
        self.assertEqual(detail['physical_only_QR'], report['physical_only_QR'])
        self.assertEqual(np.load(io.BytesIO(raw[str(folder/'physical_basis.npy')]), allow_pickle=False).shape, (n,n))

    def test_cut_eigenspace_yields_degree_only_and_explicit_hold(self):
        raw = synthetic(self.item)
        qr = dict(state='HOLD_K_CUTS_COMPLETE_EIGENSPACE', fixed_K=81, complete_block_ends=[80,82,w.sim.N])
        self.item.eu.complete_physical_order.return_value = (None, qr, None, None)
        with patch.object(w, 'Path', memory_path(raw)):
            report, detail, *_ = w.run('t55556', 'node001', (self.item.eu, epa, core))
        self.assertFalse(report['physical_qr_available'])
        self.assertEqual(report['held']['physical_only_QR'], qr['state'])
        self.assertEqual(set(detail['orders']), {'multilayer_informed_primary', 'physical_degree'})

    def test_mixed_archive_and_old_task_fail_before_solver(self):
        raw = synthetic(self.item)
        raw[w.source_inputs()['weights']['path']] = b''
        with patch.object(w, 'Path', memory_path(raw)):
            with self.assertRaisesRegex(ValueError, 'new SimBench'):
                w.run('t30949', 'node003', (self.item.eu, epa, core))
            with self.assertRaisesRegex(ValueError, 'weights'):
                w.run('t55556', 'node001', (self.item.eu, epa, core))
            self.item.eu.complete_physical_order.assert_not_called()
