"""New stored-check contracts using generated daily arrays, never production arrays."""
import copy
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys
import unittest
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import verify_stage2_eea_k3_stored_once_20261127_r1 as check


@contextmanager
def synthetic_directory():
    # Plain mkdir avoids Windows tempfile's restricted 0700 ACL in this workspace.
    path = ROOT/'logs'/('eea_k3_stored_plain_'+uuid.uuid4().hex)
    path.mkdir()
    try:
        yield path
    finally:
        if path.resolve().parent != (ROOT/'logs').resolve():
            raise RuntimeError('synthetic fixture escaped its workspace')
        shutil.rmtree(path)


class StoredK3Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_spec = check.bindings()  # Only original small local records.

    def fixture(self, temporary):
        spec = copy.deepcopy(self.original_spec)
        new, old = Path(temporary) / 'new', Path(temporary) / 'sample'
        new.mkdir();old.mkdir()
        spec.update(output=str(new), sample=str(old))
        report = spec['expected']
        report['output'] = str(new);report['sample_daily_source'] = str(old)
        sample = dict(spec['sample_expected'], output=str(old))
        spec['sample_expected'] = dict(sample)
        sample['artifacts'] = {}
        new_arrays = dict(day_start_us=np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64),
                          model_sse=np.zeros((365, 2)), matched_reference_sse=np.zeros((365, 2)),
                          valid_count=np.zeros((365, 2), dtype=np.int64))
        old_arrays = dict(day_start_us=new_arrays['day_start_us'].copy(),
                          model_sse=np.full((365, 96), np.nan), matched_reference_sse=np.full((365, 96), np.nan),
                          valid_count=np.full((365, 96), -1, dtype=np.int64))
        for j, view in enumerate(('all_network', 'fixed_sentinel')):
            value = report['views'][view]
            count = np.full(365, value['valid_count'] // 365, dtype=np.int64)
            count[:value['valid_count'] % 365] += 1
            new_arrays['valid_count'][:, j] = count;old_arrays['valid_count'][:, j] = count
            new_arrays['model_sse'][:, j] = value['tikhonov_sse'] / 365
            old_arrays['model_sse'][:, j] = value['sample_lmmse_sse'] / 365
            new_arrays['matched_reference_sse'][:, j] = value['matched_reference_sse'] / 365
            old_arrays['matched_reference_sse'][:, j] = value['matched_reference_sse'] / 365
        for name, values in new_arrays.items():
            np.save(new / (name+'.npy'), values, allow_pickle=False)
        for name, values in old_arrays.items():
            np.save(old / (name+'.npy'), values, allow_pickle=False)
            sample['artifacts'][name+'.npy'] = dict(shape=list(values.shape), dtype=str(values.dtype))
        columns = [dict(coordinate_key='eea_l0/multilayer_informed_primary/k3', view=v)
                   for v in ('all_network', 'fixed_sentinel')] + [dict(uninspected=True) for _ in range(94)]
        (new/'complete.json').write_text(json.dumps(report), encoding='utf-8')
        (old/'complete.json').write_text(json.dumps(sample), encoding='utf-8')
        (old/'columns.json').write_text(json.dumps(columns), encoding='utf-8')
        return spec, new_arrays

    def test_actual_summary_binding_wire_and_only_required_sample_columns(self):
        wire = check.command_for(self.original_spec)
        self.assertLessEqual(len(wire.encode()), 65536)
        self.assertTrue(wire.startswith('timeout 40s '))
        print('actual_fixed_request_bytes=' + str(len(wire.encode())))
        with synthetic_directory() as temporary:
            spec, _ = self.fixture(temporary)
            result = check.verify_stored(spec)
        self.assertEqual(result['state'], 'PASS_T39083_FIXED_K3_STORED_DAILY_ARTIFACTS_ONLY')
        self.assertEqual(result['original_sample_columns'], [0, 1])
        self.assertTrue(result['daily_counts_exact'])
        self.assertFalse(result['other_budget_columns_inspected'])
        for view in ('all_network', 'fixed_sentinel'):
            self.assertLess(result['views'][view]['mse_sample_minus_tikhonov'], 0)

    def test_new_stored_count_change_is_rejected(self):
        with synthetic_directory() as temporary:
            spec, arrays = self.fixture(temporary)
            arrays['valid_count'][0, 0] += 1
            np.save(Path(spec['output'])/'valid_count.npy', arrays['valid_count'], allow_pickle=False)
            with self.assertRaisesRegex(ValueError, 'stored paired daily valid counts differ'):
                check.verify_stored(spec)


if __name__ == '__main__':unittest.main()
