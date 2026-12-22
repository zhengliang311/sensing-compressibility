"""New pre-creation continuation only; no scheduler, Session, or science."""
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts' / 'revision'))
c = importlib.import_module('prepare_submit_stage2_pems_l1_original_runtime_memory_observation_once_20261107_r1')


class UncreatedMemoryContinuation(unittest.TestCase):
    def test_requires_confirmed_zero_creation_not_uncertain_result(self):
        item = c.descriptor('memory', 'observation', 'node006')
        values = {
            'submission_intent': dict(item, state='CONSUMED_BEFORE_ONE_DATA_FREE_MEMORY_OBSERVATION_NODE_ADMISSION'),
            'submission_result': dict(returncode=1, stdout='', stderr='with deps.state_lock()\npath.touch()\nPermissionError: [Errno 13] Permission denied: state/.lock'),
        }
        def read(path):
            return values['submission_intent' if 'submission_intent' in str(path) else 'submission_result']
        with patch.object(c, 'read', side_effect=read), patch.object(c.Path, 'exists', return_value=False):
            c.require_original_uncreated()
            values['submission_result']['uncertain'] = True
            with self.assertRaisesRegex(RuntimeError, 'confirmed pre-creation'):
                c.require_original_uncreated()
        values['submission_result'].pop('uncertain')
        with patch.object(c, 'read', side_effect=read), patch.object(c.Path, 'exists', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'has a receipt'):
                c.require_original_uncreated()

    def test_new_mode_reuses_installed_descriptor_with_separate_records(self):
        with patch.object(c, 'require_continuation_review') as review, patch.object(c, 'require_original_uncreated') as zero, \
                patch.object(c, 'submit', return_value={'state': 'fake'}) as submit, patch.object(c, 'prepare') as prepare:
            self.assertEqual(c.continue_uncreated_once('memory', 'observation', 'node002'), {'state': 'fake'})
            review.assert_called_once(); zero.assert_called_once()
            submit.assert_called_once_with('memory', 'observation', 'node002', c.CONTINUATION_BASE)
            prepare.assert_not_called()
        self.assertNotEqual(c.BASE, c.CONTINUATION_BASE)
        item = c.descriptor('memory', 'observation', 'node002')
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 1024, 0, False))
        self.assertIn('timeout 300s', item['command'])
        self.assertIn('OPENBLAS_NUM_THREADS=12', item['command'])

    def test_old_intent_stays_consumed_and_new_intent_cannot_replay(self):
        item = c.descriptor('memory', 'observation', 'node006')
        old = str(c.BASE) + '.memory.observation.submission_intent.json'
        new = str(c.CONTINUATION_BASE) + '.memory.observation.submission_intent.json'
        existing = {old}
        with patch.object(c.Path, 'exists', lambda path: str(path) in existing), \
                patch.object(c.records, 'queue_tasks', return_value=[]):
            with self.assertRaisesRegex(RuntimeError, 'already consumed'):
                c.require_unattempted(item)
            c.require_unattempted(item, c.CONTINUATION_BASE)
            existing.add(new)
            with self.assertRaisesRegex(RuntimeError, 'already consumed'):
                c.require_unattempted(item, c.CONTINUATION_BASE)


if __name__ == '__main__':
    unittest.main()
