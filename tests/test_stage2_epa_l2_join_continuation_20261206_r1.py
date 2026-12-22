"""New continuation contracts only; no installed worker or original task runs."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import unittest

SOURCE=Path(__file__).resolve().parents[1]/'scripts/revision/continue_stage2_epa_l2_join_once_20261206_r1.py'
SPEC=importlib.util.spec_from_file_location('l2_join_continuation',SOURCE)
entry=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(entry)


def history():
    item=entry.original.descriptor('node003')
    authority=dict(state='HUMAN_AUTHORIZED_NEW_L2_JOIN_SINGLE_CONTINUATION',fixed_signature=item['signature'],future_read=False,
        unchanged_resources=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=900),preserve_consumed_original_intent=True,
        no_reinstall=True,no_accepted_task_rerun_or_duplicate_dispatch=True)
    intent=dict(item,state='CONSUMED_BEFORE_ONE_FULL_INPUT_AND_RESOURCE_ADMISSION')
    disposition=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type='RuntimeError',
        error='complete source/runtime/live-resource admission failed')
    capture=dict(returncode=0,stderr='',stdout=json.dumps(dict(node='node003',uid=1004,gid=1008,input_count=1486,
        arrays_read=False,scientific_execution=False)))
    failure=dict(independent='PASS_FAILURE_CAUSE_QUALIFICATION',old_submission_intent_remains_consumed=True)
    fix=dict(independent='PASS',source=entry.original.CONTROLLER)
    tests=dict(main='PASS',first_new_tests=2,tests_exit=0,independent=entry.FIX_REVIEW)
    return [authority,intent,disposition,capture,failure,fix,tests,dict(fresh_admission=False,submission_result=False,receipt=False)]


class ContinuationContracts(unittest.TestCase):
    def test_source_parse_and_pre_cli_history_only(self):
        ast.parse(SOURCE.read_text(encoding='utf-8'),feature_version=(3,10))
        values=history();self.assertEqual(entry.require_history(*values),entry.original.descriptor('node003'))
        for key in values[-1]:
            bad=copy.deepcopy(values);bad[-1][key]=True
            with self.assertRaisesRegex(RuntimeError,'reconcile read-only'):entry.require_history(*bad)

    def test_new_authority_and_narrow_fix_acceptance_required(self):
        values=history();values[0]['state']='OLD_AUTHORITY'
        with self.assertRaisesRegex(RuntimeError,'new direct'):entry.require_history(*values)
        values=history();values[6]['tests_exit']=1
        with self.assertRaisesRegex(RuntimeError,'narrow tested fix'):entry.require_history(*values)

    def test_original_collect_receipt_schema_is_exact(self):
        item=entry.original.descriptor('node003');receipt,body=entry.original_receipt_bytes(item,'t99999')
        self.assertEqual(json.loads(body),dict(item,state=entry.original.SUBMITTED,task_id='t99999',result_sync=False,scientific_acceptance=False))
        self.assertEqual(receipt,json.loads(body))
        self.assertEqual(item['cpu_cores'],1);self.assertEqual(item['ram_mb'],4096)
        self.assertEqual(item['max_auto_retry'],0);self.assertIn('timeout 900s',item['cmd'])

    def test_no_old_actual_replay_and_one_cli_after_fresh_gate(self):
        tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
        execute=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='execute')
        names=[ast.unparse(n.func) for n in ast.walk(execute) if isinstance(n,ast.Call)]
        self.assertNotIn('original.submit',names);self.assertNotIn('original.install',names)
        self.assertNotIn('original.save',names);self.assertNotIn('original.retain',names)
        self.assertEqual(names.count('subprocess.run'),1)
        source=ast.unparse(execute)
        self.assertLess(source.index('original.check_admission'),source.index('subprocess.run'))
        self.assertIn('time.monotonic() - started',source);self.assertNotIn('time.time()',source)
        self.assertIn("ORIGINAL_RECEIPT.open('xb')",source)
        main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        final=next(n.finalbody for n in main.body if isinstance(n,ast.Try))
        self.assertTrue(any(isinstance(n,ast.For) and ast.unparse(n.iter)=='access.PASSWORD_ENVIRONMENTS' for n in final))


if __name__=='__main__':unittest.main()
