"""New reauthorized two-original path; all session requests and writes are memory-only."""
import base64
from contextlib import ExitStack
import copy
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts/revision'))
import readback_stage2_epa_matched_placement_final_two_reauthorized_once_20261116_r1 as reader


def fixtures():
    metadata = {name: json.loads((REPO / name).read_text(encoding='utf-8')) for name in
                (reader.AUTHORITY, reader.PRIOR_HOLD)}
    metadata[reader.REVIEW] = dict(independent='PASS_REAUTHORIZED_TWO_MISSING_ORIGINALS_ONLY',
        reviewed_reader=reader.READER, task_ids=list(reader.TARGETS))
    old_intent_path = reader.old_stem('t30975') + '.readback_intent.json'
    metadata[old_intent_path] = json.loads((REPO / old_intent_path).read_text(encoding='utf-8'))
    rows, answers, bodies = {}, {}, {}
    for task, (case, group, node) in reader.TARGETS.items():
        path = reader.old_stem(task) + '.receipt.json'
        receipt = json.loads((REPO / path).read_text(encoding='utf-8'))
        metadata[path] = receipt
        item = reader.control.descriptor(case, group, node)
        rows[task] = dict(item, id=task, status='done', exit_code=0, exit_status_token='memory-token',
            exit_status_path=(metadata[old_intent_path]['original_exit_path'] if task == 't30975'
                              else '/tmp/scheduleurm_exit_t30976_memory.status'),
            log_path='/tmp/sched_' + task + '.log', started_at=1000., backend_finished_at=1200.,
            finished_at=1230., peak_ram_mb=0)
        wanted = reader.first.wanted_summary(item, task)
        value = dict(wanted, status_counts=dict(computed=104, primary_reuse=0, exact_set_alias=17, unavailable=0),
            daily_columns=208, json_outputs=['ledger.json', 'columns.json', 'point_totals.json'],
            artifacts={name + '.npy': dict(shape=[365, 208], dtype=dtype) for name, dtype in
                       (('model_sse', 'float64'), ('matched_reference_sse', 'float64'), ('valid_count', 'int64'))})
        value['artifacts']['day_start_us.npy'] = dict(shape=[365], dtype='int64')
        body = json.dumps(value).encode()
        bodies[task] = body
        observed = dict(task_id=task, node=node, original_exit_code=0, original_exit_token_matches=True,
            original_exit='0\t1200\tmemory-token\n', state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',
            remote_path=item['output'] + '/complete.json', bytes=len(body), data_base64=base64.b64encode(body).decode())
        answers[task] = SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(observed))
    return metadata, rows, answers, bodies


class NewReauthorizedReadback(unittest.TestCase):
    def run_scope(self, *, mutate=None, occupied=None, establish_error=False):
        metadata, rows, answers, bodies = fixtures()
        if mutate:
            mutate(metadata, rows, answers)
        preserved = copy.deepcopy(metadata)
        files, events, read_paths = {}, [], []
        occupied = set(occupied or [])
        test = self
        class Session:
            selected_gateway = 'GPU2'
            def __init__(self, keys):
                events.append(('Session', keys))
                if establish_error:
                    raise RuntimeError('memory establishment failure')
            def __enter__(self): return self
            def __exit__(self, *args): events.append(('close',))
            def node(self, node, command, **kwargs):
                task = command
                events.append(('node', node, task, kwargs))
                answer = answers[task]
                if isinstance(answer, Exception):
                    raise answer
                return answer
        def read(path):
            key = str(path)
            read_paths.append(key)
            return copy.deepcopy(metadata[key])
        def open_memory(path, mode, *args, **kwargs):
            key = str(path)
            test.assertIn(mode, ('x', 'xb'))
            test.assertNotIn(key, files)
            test.assertNotIn(key, occupied)
            parent = io.BytesIO if mode == 'xb' else io.StringIO
            class MemoryFile(parent):
                def close(self):
                    if not self.closed:
                        files[key] = self.getvalue()
                        events.append(('write', key))
                    super().close()
            return MemoryFile()
        def command(source, node, task, *args, **kwargs):
            test.assertIs(source, reader.protocol.SMALL_SOURCE)
            test.assertEqual(node, reader.TARGETS[task][2])
            return task
        with ExitStack() as stack:
            stack.enter_context(patch.object(reader.control, 'read', side_effect=read))
            query = stack.enter_context(patch.object(reader.control.records, 'exact_queue_records', return_value=rows))
            stack.enter_context(patch.object(reader.control.access, 'KeyObservationSession', Session))
            stack.enter_context(patch.object(reader.protocol, 'keys', return_value={}))
            wire = stack.enter_context(patch.object(reader.control.access.transport, 'python_command', side_effect=command))
            stack.enter_context(patch.object(Path, 'exists', lambda path: str(path) in files or str(path) in occupied))
            stack.enter_context(patch.object(Path, 'mkdir'))
            stack.enter_context(patch.object(Path, 'open', open_memory))
            stack.enter_context(patch.object(Path, 'read_bytes', lambda path: files[str(path)]))
            try: report, error = reader.collect(), None
            except Exception as exc: report, error = None, exc
        self.assertEqual(metadata, preserved)
        self.assertTrue(all('t30974' not in key for key in read_paths))
        return report, error, files, events, query, wire, bodies

    def test_full_two_original_success_same_session_and_original_catalog(self):
        report, error, files, events, query, wire, bodies = self.run_scope()
        self.assertIsNone(error)
        query.assert_called_once_with(['t30975', 't30976'])
        self.assertEqual([v[1:3] for v in events if v[0] == 'node'], [('node003', 't30975'), ('node006', 't30976')])
        self.assertEqual(sum(v[0] == 'Session' for v in events), 1)
        self.assertEqual(wire.call_count, 2)
        established = str(reader.BASE) + '.session_established.json'
        self.assertLess(events.index(('write', established)), next(i for i, v in enumerate(events) if v[0] == 'node'))
        self.assertEqual(json.loads(files[established])['selected_gateway'], 'GPU2')
        for task, copied in zip(reader.TARGETS, report['originals']):
            self.assertEqual(files[str(REPO / copied['original'])], bodies[task])
            self.assertEqual(json.loads(files[str(reader.first_copy_path(task))]), copied)
            self.assertEqual(json.loads(files[str(reader.BASE) + '.' + task + '.first_copy.json']), copied)
            self.assertEqual(copied['resource_observations']['original_backend_elapsed_s'], 200.)
            self.assertIsNone(copied['resource_observations']['sampled_peak_ram_mib'])
            self.assertEqual(copied['summary_status_counts']['computed'], 104)
            self.assertFalse(copied['scientific_acceptance'])
            self.assertFalse(copied['daily_axis_counts_alias_owners_verified'])
        self.assertFalse(any(name.endswith('.readback_intent.json') for name in files))
        with self.assertRaises(ValueError): reader.first_copy_path('t30974')

    def test_first_remote_or_logical_failure_stops_before_second_intent(self):
        def remote(metadata, rows, answers):
            answers['t30975'] = SimpleNamespace(returncode=1, stderr='memory interruption', stdout='not JSON')
        def logical(metadata, rows, answers):
            observed = json.loads(answers['t30975'].stdout)
            observed['original_exit_token_matches'] = False
            answers['t30975'].stdout = json.dumps(observed)
        for mutate in (remote, logical):
            report, error, files, events, _, wire, _ = self.run_scope(mutate=mutate)
            self.assertIsInstance(error, RuntimeError)
            self.assertEqual(wire.call_count, 1)
            self.assertEqual(sum(v[0] == 'Session' for v in events), 1)
            self.assertIn(str(reader.BASE) + '.t30975.result.json', files)
            self.assertNotIn(str(reader.BASE) + '.t30976.request_intent.json', files)
            self.assertNotIn(str(reader.first_copy_path('t30975')), files)

    def test_second_failed_request_preserves_first_original_and_raw_results(self):
        def fail(metadata, rows, answers):
            answers['t30976'] = SimpleNamespace(returncode=2, stderr='', stdout='partial original')
        report, error, files, events, _, wire, _ = self.run_scope(mutate=fail)
        self.assertRegex(str(error), 'incomplete')
        self.assertEqual(wire.call_count, 2)
        self.assertEqual(sum(v[0] == 'Session' for v in events), 1)
        self.assertIn(str(reader.first_copy_path('t30975')), files)
        self.assertNotIn(str(reader.first_copy_path('t30976')), files)
        self.assertEqual(json.loads(files[str(reader.BASE) + '.t30976.result.json'])['stdout'], 'partial original')
        self.assertEqual(json.loads(files[str(reader.BASE) + '.stopped.json'])['completed_tasks'], ['t30975'])

    def test_scope_old_evidence_consumption_or_nonterminal_prevents_session(self):
        def old_issued(meta, rows, answers): meta[reader.PRIOR_HOLD]['t30975']['actual_original_command_issued'] = True
        def bad_authority(meta, rows, answers): meta[reader.AUTHORITY]['task_ids'] = ['t30974', 't30975']
        def unfinished(meta, rows, answers): rows['t30976'].update(status='running', exit_code=None)
        old_result = str(REPO / (reader.old_stem('t30975') + '.readback_result.json'))
        for arguments in (dict(mutate=old_issued), dict(mutate=bad_authority), dict(mutate=unfinished),
                          dict(occupied=[old_result]), dict(occupied=[str(reader.BASE) + '.intent.json'])):
            report, error, files, events, _, wire, _ = self.run_scope(**arguments)
            self.assertIsInstance(error, RuntimeError)
            self.assertEqual(events, [])
            self.assertEqual(files, {})
            self.assertEqual(wire.call_count, 0)

    def test_establishment_exception_consumes_new_scope_without_command(self):
        report, error, files, events, _, wire, _ = self.run_scope(establish_error=True)
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(sum(v[0] == 'Session' for v in events), 1)
        self.assertEqual(wire.call_count, 0)
        self.assertIn(str(reader.BASE) + '.intent.json', files)
        self.assertNotIn(str(reader.BASE) + '.session_established.json', files)
        stopped = json.loads(files[str(reader.BASE) + '.stopped.json'])
        self.assertFalse(stopped['session_established'])
        self.assertIsNone(stopped['current_task'])

    def test_main_propagates_failure_and_clears_four_environment_values(self):
        with patch.dict(os.environ, {key: 'memory-only' for key in reader.control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader, 'collect', side_effect=RuntimeError('stop')), \
                patch('sys.stdout', new_callable=io.StringIO):
            self.assertEqual(reader.main(['--execute']), 2)
            self.assertTrue(all(key not in os.environ for key in reader.control.access.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__': unittest.main()
