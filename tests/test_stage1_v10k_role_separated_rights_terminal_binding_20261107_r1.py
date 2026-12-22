"""One FIRST contract for just the two newly bound terminal identities."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import readback_stage1_v10k_role_separated_rights_terminal_once_20261107_r1 as collector


class NewTwoTerminalBinding(unittest.TestCase):
    def test_first_actual_manifests_receipts_and_fixed_original_token_scope(self):
        self.assertEqual(collector.SOURCE, collector.small.SOURCE)
        self.assertEqual(len(collector.NAMES), 7)
        for item in collector.TARGETS:
            with self.subTest(task=item['task']):
                c = collector.dispatch.context(item['key'])
                receipt = collector.dispatch.load(c, 'receipt'); manifest = collector.dispatch.load(c, 'manifest')
                task = dict(id=item['task'], signature=c['signature'], cmd=receipt['command'], cwd=collector.ROOT,
                    cpu_cores=12, ram_mb=65536, allowed_nodes=[item['node']], max_auto_retry=0,
                    status='done', exit_code=0, node=item['node'], exit_status_path=item['exit_path'],
                    exit_status_token=item['exit_token'], log_path='/tmp/sched_' + item['task'] + '.log')
                wanted = collector.bind_candidate(item, receipt, task, manifest)
                self.assertEqual(wanted['child_index'], 2)
                self.assertEqual(wanted['sequence'], 10 if item['key'] == 'seq10_right' else 12)
                self.assertEqual(wanted['preceding_comparison_task'], 't19720' if wanted['sequence'] == 10 else 't19721')
                self.assertFalse(wanted['scientific_binding']['reference_role']['old_modal_comparison_passed'])
                self.assertFalse(wanted['scientific_binding']['count_scope']['independent_of_nconv'])
                self.assertNotIn('allocated_logical_cpus', wanted)
                paths = collector.small.paths(item, manifest)
                self.assertEqual(list(paths), list(collector.NAMES))
                self.assertTrue(all(path.startswith(collector.ROOT + '/') and '\\' not in path for path in paths.values()))
                bad = copy.deepcopy(task); bad['exit_status_token'] = 'wrong-original-token'
                with self.assertRaisesRegex(ValueError, 'exit/token/node'):
                    collector.bind_candidate(item, receipt, bad, manifest)
                unfinished = copy.deepcopy(task); unfinished.update(status='running', exit_code=None)
                self.assertIsNone(collector.bind_candidate(item, receipt, unfinished, manifest))


if __name__ == '__main__': unittest.main()
