"""Focused new fixed-pair contracts; in-memory only, no queue or remote writes."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_epa_l2_two_original_ids_once_20261205_r1 as c


def fixtures():
    before = json.loads(c.observed.SNAPSHOT.read_text(encoding='utf-8'))['rows']
    items, evidence = [], {}
    for task, node, batch, token, exit_path in c.FIXED:
        row = before[task]
        desc = {k: row[k] for k in ('cmd', 'cwd', 'signature', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')}
        desc['case'] = c.worker.CASE
        inputs = dict(c.worker.source_inputs(batch), runtime=dict(path=c.worker.PYTHON.as_posix(), kind='runtime'))
        item = dict(task_id=task, node=node, batch=batch, token=token, exit_path=exit_path,
            descriptor=desc, inputs=inputs, command='OBSERVATION', admission_command='ADMISSION')
        items.append(item)
        absent = dict(task_id=task, node=node, batch=batch, uid=1004, gid=1008, expected_launch_token=token,
            exit_path=exit_path, process_scan_complete=True, remote_writes=False, arrays_read=False,
            future_read=False, no_new_computation_or_queue_write=True, processes=[], exit_record=None,
            output_directory_exists=False)
        absent.update({k: dict(exists=False) for k in ('original_log_tail', 'original_complete_observation',
            'original_manifest_observation', 'original_launch_receipt')})
        admission = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node=node, case=c.worker.CASE,
            uid=1004, gid=1008, runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
            source_bindings=c.worker.source_bindings_expected(), resource_ready=True,
            arrays_read=False, scientific_execution=False, capacity_reserved=False,
            inputs=[dict(role=k, path=v['path'], ready=True) for k, v in inputs.items()])
        evidence[task] = dict(observation=absent, admission=admission)
    state = dict(next_id=99999, tasks=[copy.deepcopy(r) for r in before.values()] + [dict(id='t999', status='running', cmd='peer')])
    return before, items, evidence, state


class FixedPairContinuationTests(unittest.TestCase):
    def test_success_preserves_original_specs_history_and_all_peers(self):
        before, items, evidence, state = fixtures()
        retained = copy.deepcopy(state)
        changed = c.proposed_state(state, before, items, evidence, 100, 110, 200)
        self.assertEqual(state, retained)
        self.assertEqual(changed['next_id'], 99999)
        self.assertEqual(changed['tasks'][-1], retained['tasks'][-1])
        allowed = set(c.OLD_LEASE_FIELDS) | {'status', 'last_block_reason', 'continuation_history', 'original_id_continuation'}
        for row in changed['tasks'][:2]:
            old = before[row['id']]
            self.assertEqual(row['status'], 'queued')
            self.assertEqual(row['max_auto_retry'], 0)
            self.assertEqual({k: v for k, v in row.items() if k not in allowed}, {k: v for k, v in old.items() if k not in allowed})
            self.assertEqual(row['continuation_history'][0]['original_launch_token'], old['launch_token'])
            self.assertEqual(row['continuation_history'][0]['original_outcome'], 'UNRESOLVED_NO_EXIT_OR_RESULT_OBSERVED')

    def test_process_exit_log_output_and_launch_receipt_each_stop(self):
        _, items, evidence, _ = fixtures()
        item = items[0]
        for key, value in (('processes', [dict(pid=10)]), ('exit_record', dict(exit_code=0)),
                ('output_directory_exists', True), ('original_log_tail', dict(exists=True)),
                ('original_complete_observation', dict(exists=True)), ('original_manifest_observation', dict(exists=True)),
                ('original_launch_receipt', dict(exists=True)), ('process_scan_complete', False)):
            with self.subTest(key=key):
                facts = dict(evidence[item['task_id']]['observation'], **{key: value})
                with self.assertRaises(RuntimeError):
                    c.validate_absence(facts, item)

    def test_changed_row_consumed_marker_duplicate_and_old_evidence_stop(self):
        before, items, evidence, state = fixtures()
        for key, value in (('launch_token', 'new-token'), ('status', 'running'), ('original_id_continuation', c.NAME),
                ('last_block_reason', 'new watcher evidence'), ('max_auto_retry', 1)):
            altered = copy.deepcopy(state)
            altered['tasks'][0][key] = value
            with self.subTest(key=key), self.assertRaises(RuntimeError):
                c.proposed_state(altered, before, items, evidence, 100, 110, 200)
        duplicate = copy.deepcopy(state)
        duplicate['tasks'].append(dict(before['t44461'], id='tduplicate'))
        with self.assertRaises(RuntimeError):
            c.proposed_state(duplicate, before, items, evidence, 100, 110, 200)
        with self.assertRaises(RuntimeError):
            c.proposed_state(state, before, items, evidence, 100, 221, 200)

    def test_consumed_intent_prevents_remote_and_state_api(self):
        _, items, _, _ = fixtures()
        with patch.object(Path, 'exists', return_value=True), patch.object(c, 'fresh_evidence') as fresh, \
                patch.object(c, 'commit_release') as commit:
            with self.assertRaises(RuntimeError):
                c.execute(items)
        fresh.assert_not_called()
        commit.assert_not_called()

    def test_first_request_failure_retained_and_stops_all_later_requests(self):
        _, items, _, _ = fixtures()
        reply = SimpleNamespace(returncode=1, stdout='partial original observation', stderr='selected failure')
        saved = []
        session = SimpleNamespace(selected_gateway='GPU1', node=lambda *a, **k: reply)
        with patch.object(c.access, 'KeyObservationSession') as factory, \
                patch.object(c.original.protocol, 'keys', return_value={}), \
                patch.object(c, 'save', side_effect=lambda k, v: saved.append((k, v))):
            factory.return_value.__enter__.return_value = session
            with self.assertRaises(RuntimeError):
                c.fresh_evidence(items)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0][0], 't44461.observation_result')
        self.assertEqual(saved[0][1]['stdout'], reply.stdout)

    def test_new_query_contains_bounded_original_launch_receipt(self):
        items = c.observed.prepare()
        commands = [c.observation_command(i) for i in items]
        self.assertTrue(all(isinstance(v, str) and len(v) > 100 for v in commands))
        # Inspect only constructed local source; never execute the remote source.
        captured = []
        with patch.object(c.access.transport, 'python_command', side_effect=lambda source, **kw: captured.append(source) or 'fixed'):
            c.observation_command(items[0])
        self.assertIn("small_original(Path(str(exit_path) + '.launch'), 4096)", captured[0])
        self.assertEqual(captured[0].count(c.PRINT), 1)


if __name__ == '__main__':
    unittest.main()
