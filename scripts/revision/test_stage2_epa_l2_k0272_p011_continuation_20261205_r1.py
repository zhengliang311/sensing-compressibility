"""New target binding and consumed/created-task stops; no actual requests."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import continue_stage2_epa_l2_k0272_p011_once_20261205_r1 as c


def supplied_records():
    read=c.original.read
    def supplied(path):
        if path==c.REVIEW:return dict(independent='PASS',reviewed_controller=c.CONTROLLER)
        return read(path)
    return supplied


class NewContinuationContracts(unittest.TestCase):
    def test_actual_original_failed_target_binding_and_unchanged_science(self):
        plan,item=c.requirements(supplied_records())
        self.assertEqual(item,c.original.descriptor('k0272_p011','node005',plan))
        old=c.original.read(c.previous_path('submission_intent').relative_to(c.LOCAL))
        self.assertTrue(all(old[k]==value for k,value in item.items()))
        self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
        self.assertIn('--batch k0272_p011 --write',item['cmd']);self.assertTrue(item['output'].endswith('/k0272_p011'))
        self.assertNotEqual(c.BASE,c.PREVIOUS_BASE)

    def test_wrong_authority_or_original_later_receipt_stops(self):
        read=supplied_records()
        def wrong(path):
            value=read(path)
            return dict(value,node='node004') if path==c.AUTHORITY else value
        with self.assertRaises(RuntimeError):c.requirements(wrong)
        exists=Path.exists
        for label in ('visibility','fresh_admission','submission_result','receipt'):
            target=c.previous_path(label)
            with self.subTest(label=label),patch.object(Path,'exists',lambda p:p==target or exists(p)):
                with self.assertRaises(RuntimeError):c.requirements(read)

    def test_consumed_new_intent_prevents_session_or_cli(self):
        plan,item=c.requirements(supplied_records());target=Path(str(c.BASE)+'.submission_intent.json');exists=Path.exists
        with patch.object(c,'requirements',return_value=(plan,item)),patch.object(Path,'exists',lambda p:p==target or exists(p)),\
                patch.object(c.access,'KeyObservationSession') as session,patch.object(c.subprocess,'run') as cli,patch.object(c,'save') as save:
            with self.assertRaises(RuntimeError):c.submit()
        session.assert_not_called();cli.assert_not_called();save.assert_not_called()

    def test_new_selected_failure_stops_before_cli_and_retains_result(self):
        plan,item=c.requirements(supplied_records());inventory=[dict(name='original.py',bytes=1)]
        reply=SimpleNamespace(returncode=1,stdout='partial new admission',stderr='failed selected request')
        session=SimpleNamespace(selected_gateway='GPU2',node=lambda *args,**kwargs:reply)
        saved=[]
        with patch.object(c,'requirements',return_value=(plan,item)),patch.object(Path,'exists',return_value=False),\
                patch.object(c.records,'queue_tasks',return_value=[]),patch.object(c.original,'queue_audit',return_value={}),\
                patch.object(c.original,'members',return_value=(b'',inventory)),\
                patch.object(c.original,'read',return_value=c.original.prepared(inventory)),\
                patch.object(c.worker,'source_inputs',return_value={}),patch.object(c.original.protocol,'keys',return_value={}),\
                patch.object(c.access.transport,'python_command',return_value='mock'),patch.object(c.access,'KeyObservationSession') as factory,\
                patch.object(c.subprocess,'run') as cli,patch.object(c,'save',side_effect=lambda k,v:saved.append((k,v))):
            factory.return_value.__enter__.return_value=session
            with self.assertRaises(RuntimeError):c.submit()
        cli.assert_not_called()
        self.assertEqual([k for k,v in saved],['submission_intent','visibility'])
        self.assertEqual(saved[-1][1],dict(selected_gateway='GPU2',returncode=1,stdout=reply.stdout,stderr=reply.stderr))


if __name__=='__main__':unittest.main()
