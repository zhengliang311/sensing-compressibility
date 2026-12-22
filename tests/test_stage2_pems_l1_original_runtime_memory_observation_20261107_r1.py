"""FIRST new observer contracts: fake limits/status/topology, no actual observation."""
import ast
import base64
import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
W = importlib.import_module('stage2_pems_l1_original_runtime_memory_observation_20261107_r1')
C = importlib.import_module('prepare_submit_stage2_pems_l1_original_runtime_memory_observation_once_20261107_r1')


class FakeResource:
    RLIMIT_AS = 9
    RLIM_INFINITY = -1
    def __init__(self, values): self.values, self.writes = values, []
    def getrlimit(self, resource): return self.values
    def setrlimit(self, resource, values): self.writes.append(values); self.values = values


class RuntimeObservationContracts(unittest.TestCase):
    def test_fixed_original_soft160_preserves_inherited_hard_not_observer1GiB(self):
        for hard in (-1, 176 * 1024**3):
            fake = FakeResource((-1, hard)); result = W.apply_original_soft_limit(fake)
            self.assertEqual(fake.writes, [(160 * 1024**3, hard)])
            self.assertEqual(result['after']['soft_bytes'], 160 * 1024**3)
            self.assertEqual(result['after']['hard_unlimited'], hard == -1)
            self.assertEqual(result['after']['hard_bytes'], None if hard == -1 else hard)
        fake = FakeResource((1024, 1024))
        with self.assertRaisesRegex(RuntimeError, 'inherited hard'): W.apply_original_soft_limit(fake)
        self.assertEqual(fake.writes, [])

    def test_linux_status_and_cross_process_group_same_session_auxiliary_rss(self):
        values = W.status_fields('PPid:\t90\nUid:\t1004 1004 1004 1004\nGid:\t1008 1008 1008 1008\nVmSize:\t2000000 kB\nVmRSS:\t50000 kB\nVmPeak:\t2100000 kB\nVmHWM:\t51000 kB\nThreads:\t12\n')
        self.assertEqual(values['VmSize_bytes'], 2000000 * 1024); self.assertEqual(values['Threads'], 12)
        records = [dict(pid=90, name='bash', session=90, process_group=90, VmRSS_bytes=4 * 1024**2),
                   dict(pid=91, name='bash', session=90, process_group=90, VmRSS_bytes=4 * 1024**2),
                   dict(pid=92, name='timeout', session=90, process_group=92, VmRSS_bytes=2 * 1024**2),
                   dict(pid=93, name='python', session=90, process_group=92, VmRSS_bytes=50 * 1024**2)]
        result = W.summarize_tree(records, own_pid=93, session=90)
        self.assertEqual(result['auxiliary_rss_sum_bytes'], 10 * 1024**2)
        self.assertEqual(result['own_process_group'], 92); self.assertEqual(result['auxiliary_process_count'], 3)
        self.assertTrue(result['auxiliary_rss_is_sample_not_lifetime_max']); self.assertEqual(result['additional_python_processes'], [])
        with self.assertRaisesRegex(RuntimeError, 'unrelated launch session'):
            W.summarize_tree([*records, dict(pid=1, name='unrelated', session=1, process_group=1, VmRSS_bytes=1)], own_pid=93, session=90)

    def test_new_namespace_source_wire_authority_and_original_blas12_descriptor(self):
        config = W.binding_definition(); self.assertEqual(json.loads((ROOT / 'configs' / (W.NAME + '.json')).read_text()), config)
        self.assertEqual(W.source_inputs(), {}); self.assertEqual(config['execution']['ram_mib'], 1024)
        self.assertEqual(config['execution']['virtual_limit_bytes'], 160 * 1024**3)
        wire = []
        for directory, suffix in (('scripts/revision', '.py'), ('configs', '.json')):
            body = (ROOT / directory / (W.NAME + suffix)).read_bytes()
            if suffix == '.py': ast.parse(body, feature_version=(3, 10))
            wire.append(dict(name=W.NAME + suffix, bytes=len(body), body_b64=base64.b64encode(body).decode()))
        self.assertLessEqual(len(json.dumps(wire).encode('ascii')), 65536)
        values = {C.REVIEW: dict(independent='PASS', reviewed_controller=C.CONTROLLER),
            'logs/' + W.NAME + '_source_independent_review.json': dict(independent='PASS', reviewed_worker='scripts/revision/' + W.NAME + '.py', reviewed_config='configs/' + W.NAME + '.json'),
            C.AUTHORITY: dict(state='HUMAN_AUTHORIZED_SECTION73_PEMS_DATA_FREE_RUNTIME_MEMORY_OBSERVATION', fixed_tasks=1,
                families={'memory': W.NAME}, fixed_case='observation', production_resource_request_changed=False, max_auto_retry=0, result_sync=False),
            'configs/' + W.NAME + '.json': config}
        with patch.object(C, 'read', side_effect=lambda path: values[str(path)]):
            self.assertEqual(C.require_reviews('memory').NAME, W.NAME)
            values[C.AUTHORITY]['production_resource_request_changed'] = True
            with self.assertRaisesRegex(RuntimeError, 'no production allocation amendment'): C.require_reviews('memory')
        item = C.descriptor('memory', 'observation', 'node003')
        self.assertEqual((item['cpu_cores'], item['ram_mib']), (1, 1024))
        self.assertTrue(item['command'].startswith('timeout 300s ')); self.assertIn('OMP_NUM_THREADS=12', item['command'])
        self.assertIn('OPENBLAS_NUM_THREADS=12', item['command']); self.assertIn('MKL_NUM_THREADS=12', item['command'])
        self.assertIn('--case observation --write', item['command']); self.assertNotIn('\\', item['command'])
        ast.parse(C.NODE, feature_version=(3, 10))


if __name__ == '__main__': unittest.main()
