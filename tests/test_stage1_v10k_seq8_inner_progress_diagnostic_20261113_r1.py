"""New diagnostic integration only: scalar logs and mocked worker publication."""
import ast
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts.revision import stage1_v10k_seq8_inner_progress_diagnostic_20261113_r1 as worker

ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8'))


def progress_log(pairs=280,complete=True,unmatched=False):
    lines=['{"event": "slepc_setup_start"}', worker.MARKER+' outer=1 inner=1',
           '{"event": "slepc_setup_complete", "setup_time_s": 2.0}',
           '{"event": "slepc_solve_start"}']
    for i in range(1,pairs+1):
        clock=100+(i-1)*300
        lines.append(worker.PROGRESS_MARKER+f' event=enter call={i} sample={i} unix_seconds=1794570000 monotonic={clock} seconds_since_first_hook={clock-100} nconv_snapshot=0 nv=25 candidate_start=0 candidate_count=25 tolerance=1e-09')
        if unmatched and i==pairs:break
        lines.append(worker.PROGRESS_MARKER+f' event=return call={i} sample={i} unix_seconds=1794570001 monotonic={clock+1} call_seconds=1 cumulative_call_seconds={i} maximum_call_seconds=1 completed_calls={i} nconv_snapshot=0 returned_k=0 candidate_start=0 candidate_count=25 finite_count=25 nonfinite_count=0 error_min=1e-09 error_max=1e-07 errors_below_tol=0')
    if complete:lines.append('{"event": "slepc_solve_complete", "n_eigenpairs": 3}')
    return ('\n'.join(lines)+'\n').encode()


def metadata():
    return dict(numerical_method=worker.METHOD,
        scientific_runtime_binding=dict(method=worker.METHOD,new_slepc_mapped=worker.NEW_LIBRARY.as_posix(),
            original_petsc_mapped=worker.PETSC_LIBRARY.as_posix(),mapped_before_scientific_cache_and_matrix=True,
            numpy_imported_first=True,python='3.10.14',numpy='2.1.3',petsc=[3,14,0],slepc=[3,14,2]),
        inner_true_residual_observation=dict(marker=worker.MARKER,outer=1,inner=1,occurrences=1,
            observed_in_this_scientific_process_stdout=True,synthetic_evidence_reused=False))


class NewDiagnosticIntegration(unittest.TestCase):
    def test_actual_new_definition_and_retained_numerical_functions(self):
        # Detect wrong leaf/library/resource binding or accidental numerical editing.
        worker.validate_definition(CONFIG)
        self.assertEqual(CONFIG['failed_previous_attempt']['task_id'],'t30917')
        self.assertEqual(CONFIG['scientific_binding']['failed_parent']['task_id'],'t30819')
        self.assertIsNone(CONFIG['scientific_binding']['scalar']['task_id'])
        self.assertEqual(CONFIG['interval'],[.9875,.9890625])
        self.assertEqual((CONFIG['allocated_logical_cpus'],CONFIG['scientific_physical_cores'],
                         CONFIG['memory_gib'],CONFIG['watchdog_seconds']),(24,12,64,82800))
        self.assertEqual((CONFIG['tol'],CONFIG['residual_gate']),(1e-9,1e-7))
        def functions(name):
            tree=ast.parse((ROOT/'scripts/revision'/name).read_text(encoding='utf-8'),feature_version=(3,10))
            return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,ast.FunctionDef)}
        new=functions(worker.SOLVER_NAME)
        old=functions('stage1_v10k_seq8_inner_lower3_solve_20261110_r1.py')
        self.assertEqual(new['solve_interval'],old['solve_interval'])
        self.assertEqual(new['actual_runtime_binding'],old['actual_runtime_binding'])

    def test_real_progress_format_above_old_64k_bound_and_pair_summary(self):
        # Detect a valid long diagnostic being rejected by the old whole-file limit.
        body=progress_log()
        self.assertGreater(len(body),65536)
        self.assertLessEqual(max(map(len,body.splitlines())),1024)
        with patch.object(Path,'open',side_effect=lambda *a,**k:io.BytesIO(body)):
            report=worker.qualify_scientific_method(Path('/original/solver.stdout.log'),metadata())
        progress=report['inner_progress_observation']
        self.assertEqual(progress['state'],'OBSERVED_BOUNDED_PROGRESS')
        self.assertEqual((progress['line_count'],progress['enter_count'],progress['return_count']),(560,280,280))
        self.assertEqual(progress['last_return']['cumulative_call_seconds'],'280')

    def test_instrumentation_absence_or_malformed_record_does_not_reject_science(self):
        # Diagnostic-only failures must neither change scientific quality nor trigger retry.
        for body,expected in [(progress_log(0),'NOT_OBSERVED'),
                (progress_log(1)+worker.PROGRESS_MARKER.encode()+b' event=invalid\n','INVALID_DIAGNOSTIC_ONLY')]:
            with self.subTest(expected=expected),patch.object(Path,'open',side_effect=lambda *a,**k:io.BytesIO(body)):
                report=worker.qualify_scientific_method(Path('/original/stdout'),metadata())
            self.assertEqual(report['inner_progress_observation']['state'],expected)

    def run_mock_worker(self,watchdog):
        # Full worker receipt -> sole Popen -> original validator/publication -> exit path.
        body=progress_log(1,complete=not watchdog,unmatched=watchdog)
        records=[]
        stream=Mock();stream.fileno.return_value=10
        process=Mock(pid=123,returncode=-15 if watchdog else 0)
        process.poll.return_value=None if watchdog else 0
        process.wait.return_value=process.returncode
        class Interrupted(RuntimeError):pass
        engine=SimpleNamespace(utc_now=lambda:'test-only',ensure_absent=Mock(),check_interrupted=Mock(),
            RunInterruptedError=Interrupted,publish_with_signal_barrier=Mock())
        engine.publish_with_signal_barrier.side_effect=lambda staged,canonical,signals,after_publish:after_publish({}, {'json':'original-canonical'})
        v3=SimpleNamespace(RESULT_DIR_REL=worker.RESULT_REL,
            atomic_json_no_replace=lambda path,data:records.append((path.name,data)),
            process_start_ticks=lambda pid:456,validate_staged_result=Mock(return_value={'all_records_checked':True}))
        command=['wrapper']*7+['solver','--lower','0.9875','--upper','0.9890625']
        core=SimpleNamespace(engine=engine,v3=v3,discover_solver=lambda *a:(123,456),
            validate_compute_chain=Mock(),terminate_science=Mock(),solver_command=Mock(return_value=command),
            fresh=SimpleNamespace(solver_environment=lambda root:{}))
        locks=Mock(fds=(40,41))
        def opening(path,mode='r',*args,**kwargs):
            if mode=='xb':return stream
            if path.name=='solver.stdout.log':return io.BytesIO(body)
            return io.BytesIO(json.dumps(metadata()).encode())
        with patch.object(worker,'core_module',return_value=core), \
                patch.object(Path,'mkdir'),patch.object(Path,'open',autospec=True,side_effect=opening), \
                patch.object(worker.subprocess,'Popen',return_value=process) as popen, \
                patch.object(worker.os,'fsync'),patch.object(worker.signal,'signal'), \
                patch.object(worker.signal,'getsignal',return_value=0), \
                patch.object(worker.time,'monotonic',side_effect=[0,82801] if watchdog else [0]):
            code=worker.run_science(worker.ROOT,Path('/new/solver'),CONFIG,
                worker.RUN_PREFIX+'20261113T000000Z','t900099','node002',tuple(range(12)),tuple(range(24)),locks)
        popen.assert_called_once()
        self.assertEqual(popen.call_args.kwargs['env']['SLEPC_DIR'],worker.NEW_SOURCE.as_posix())
        receipt=next(row for name,row in records if name=='receipt.json')
        self.assertIsNone(receipt['preceding_comparison_task'])
        self.assertEqual(receipt['scientific_binding']['scalar'],CONFIG['scientific_binding']['scalar'])
        exit_record=next(row for name,row in records if name=='exit.json')
        self.assertEqual(exit_record['exit_code'],124 if watchdog else 0)
        if watchdog:
            self.assertEqual(exit_record['reason'],'watchdog_timeout')
            self.assertEqual(exit_record['solver_returncode'],-15)
            self.assertEqual(exit_record['inner_progress_observation']['state'],'OBSERVED_CENSORED_CALL')
            self.assertEqual(exit_record['inner_progress_observation']['unmatched_call'],1)
            v3.validate_staged_result.assert_not_called()
            engine.publish_with_signal_barrier.assert_not_called()
        else:
            v3.validate_staged_result.assert_called_once()
            engine.publish_with_signal_barrier.assert_called_once()
            self.assertEqual([n for n,_ in records].count('published.json'),1)
            self.assertEqual([n for n,_ in records].count('complete.json'),1)
        self.assertEqual(code,exit_record['exit_code'])
        locks.close.assert_called_once()

    def test_mocked_original_scalar_none_to_successful_publication(self):
        self.run_mock_worker(False)

    def test_mocked_watchdog_keeps_original_exit_and_censored_diagnostic(self):
        self.run_mock_worker(True)


if __name__=='__main__':unittest.main()
