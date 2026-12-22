"""Remaining-budget profile admission and original installed-worker receipt tests."""
import base64
import copy
import json
from pathlib import Path
import sys
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_submit_stage2_eea_remaining_calibration_once_20261125_r1 as c


class EEAMissingBudgetContracts(unittest.TestCase):
    def profile_records(self):
        accepted=dict(state='MAIN_AND_INDEPENDENT_ACCEPTED_REMAINING_TRAINING_AVAILABILITY',independent='PASS',
            main_review='PASS_TRAINING_AVAILABILITY_ONLY',original=c.PROFILE_ORIGINAL,task_id='t999031')
        source=dict(schema=c.availability.NAME,state=c.availability.STATE,scheduler_task_id='t999031',case='eea_l0',
            definition=c.availability.binding_definition(),coordinates=44,budget_count=11,observed_training_cells=4949852,
            validation_or_future_read=False,original_k3_recomputed=False,eligible_budgets=list(c.availability.BUDGETS),blocked_budgets=[],
            budget_summaries=[dict(budget=k,within_all_year_limits=True,maximum_year_patterns=32,
                seven_lambda_factorization_coordinates=896) for k in c.availability.BUDGETS])
        return {c.PROFILE_ACCEPTANCE:accepted,c.PROFILE_ORIGINAL:source}

    def test_accepted_actual_profile_required_per_budget_and_k3_impossible(self):
        records=self.profile_records()
        profile=c.admitted_profile(7,records.__getitem__)
        self.assertEqual(profile['budget_summary']['budget'],7)
        self.assertEqual(profile['availability_task_id'],'t999031')
        for fn in (lambda:c.base(3),lambda:c.descriptor(3,'node006'),lambda:c.admitted_profile(3,records.__getitem__)):
            with self.assertRaisesRegex(ValueError,'k3 is excluded'):fn()
        blocked=copy.deepcopy(records);row=blocked[c.PROFILE_ORIGINAL]['budget_summaries'][1]
        row.update(within_all_year_limits=False,maximum_year_patterns=4097)
        with self.assertRaisesRegex(RuntimeError,'4096'):c.admitted_profile(15,blocked.__getitem__)
        wrong=copy.deepcopy(records);wrong[c.PROFILE_ORIGINAL]['scheduler_task_id']='t999032'
        with self.assertRaisesRegex(RuntimeError,'identity/scope'):c.admitted_profile(7,wrong.__getitem__)
        tasks=[c.descriptor(k,'node006') for k in c.availability.BUDGETS]
        self.assertEqual(len({r['signature'] for r in tasks}),11);self.assertEqual(len({r['output'] for r in tasks}),11)
        for k,item in zip(c.availability.BUDGETS,tasks):
            self.assertIn(c.worker.NAME+'.py --budget '+str(k)+' --write',item['cmd'])
            self.assertIn('timeout 7200s',item['cmd'])
            self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
            self.assertEqual(c.expected_complete(k,'t999033','node006')['budget'],k)

    def test_one_budget_uses_new_receipt_but_same_source_and_original_small_collection(self):
        tmp=ROOT/'logs'/('eea_remaining_contract_'+uuid.uuid4().hex);tmp.mkdir(mode=0o777)
        records=self.profile_records();admit=c.admitted_profile;profile=admit(7,records.__getitem__)
        item=c.descriptor(7,'node006');task='t999034';queue_row=dict(item,id=task,status='running')
        scheduler=SimpleNamespace(STATE=tmp,CLI='mock-scheduleurm.cmd',queue_tasks=Mock(return_value=[]),
            exact_queue_records=Mock(return_value={task:queue_row}))
        inputs=c.original.required_inputs()
        facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node='node006',case='eea_l0',uid=1004,gid=1008,
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=c.original.expected_sources(),
            resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
            inputs=[dict(role=k,path=row['path'],ready=True) for k,row in inputs.items()],
            mem_available_kib=32*1024**2,affinity_cpu_count=8,load1m=0.,captured_epoch=1.)
        session=Mock(selected_gateway='GPU2');session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
        session.node.return_value=c.access.transport.Result(json.dumps(facts),'',0)
        factory=Mock(return_value=session);cli=Mock(return_value=subprocess.CompletedProcess([],0,'submitted '+task+'\n',''))
        with patch.object(c,'NAME',tmp.name),patch.object(c,'base',lambda budget:tmp/('k%04d'%budget)), \
                patch.object(c,'records',scheduler),patch.object(c,'require_review'), \
                patch.object(c,'admitted_profile',lambda budget:admit(budget,records.__getitem__)), \
                patch.object(c.access,'KeyObservationSession',factory),patch.object(c.subprocess,'run',cli):
            receipt=c.submit(7,'node006')
            self.assertEqual(receipt,c.receipt_for(item,task,profile));self.assertFalse(receipt['original_calibration_source_reinstalled'])
            self.assertEqual(json.loads((tmp/'k0007.submission_result.json').read_text())['stdout'],'submitted '+task+'\n')
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit(7,'node006')
            self.assertEqual(cli.call_count,1);self.assertEqual(session.node.call_count,1)
            self.assertEqual(c.collect(7)['state'],'REMAINING_BUDGET_NOT_TERMINAL_NO_SESSION')
            self.assertEqual(session.node.call_count,1)
            queue_row.update(status='running',terminal_transition_deferred=True,backend_finished_at=1.,exit_code=0,exit_status_token='synthetic-token',
                exit_status_path='/tmp/scheduleurm_exit_'+task+'_token',log_path='/tmp/sched_'+task+'.log')
            body=json.dumps(c.expected_complete(7,task,'node006')).encode()
            captured=dict(state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',task_id=task,node='node006',original_exit_code=0,
                original_exit_token_matches=True,remote_path=item['output']+'/complete.json',bytes=len(body),
                data_base64=base64.b64encode(body).decode())
            session.node.return_value=c.access.transport.Result(json.dumps(captured),'',0)
            report=c.collect(7)
            self.assertEqual((ROOT/report['original']).read_bytes(),body)
            self.assertFalse(report['scientific_acceptance']);self.assertEqual(report['budget'],7)
            self.assertEqual(session.node.call_count,2)
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.collect(7)


if __name__=='__main__':unittest.main()
