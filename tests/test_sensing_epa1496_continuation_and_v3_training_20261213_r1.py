"""No CLI execution, task, connection, arrays or scheduler state: new work-order contracts."""
import argparse
import ast
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'/'revision'))
import submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1 as c
import sensing_v3_training_scalars_20261213_r1 as v3


class WorkOrders(unittest.TestCase):
    def test_only_original_precreation_parse_failure(self):
        intent = dict(c.original.descriptor('node003'),state='CONSUMED_BEFORE_ONE_SERVICE_BOUNDS_ADMISSION')
        rejected = dict(returncode=2,stdout='',stderr='scheduler: error: unrecognized arguments: --max-auto-retry 0\n')
        stop = dict(error='new service bounds original submission unconfirmed; no replay',error_type='RuntimeError',
                    state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY')
        c.check_rejection(intent,rejected,stop,False)
        for failure in (dict(uncertain=True),dict(rejected,returncode=1),dict(rejected,stdout='submitted t1'),
                        dict(rejected,stderr='transport unavailable')):
            with self.assertRaises(RuntimeError):
                c.check_rejection(intent,failure,stop,False)
        with self.assertRaises(RuntimeError):
            c.check_rejection(intent,rejected,stop,True)
        item = c.descriptor(c.EPA,c.original.worker,'node003')
        self.assertEqual({k:v for k,v in item.items() if k!='no_auto_requeue'},
                         {k:v for k,v in intent.items() if k not in ('state','max_auto_retry')})
        self.assertNotEqual(c.base(c.EPA),c.original.BASE)

    def test_option_grammar_and_record_for_both_paths(self):
        # Parse the installed option declarations only. No import or call to the scheduler.
        path = Path(c.records.CLI).parent/'venv/Lib/site-packages/scheduleurm/skill/scheduler_commands/cli.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        add = next(f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name=='_add_submit_parser')
        parser = argparse.ArgumentParser()
        submit = parser.add_subparsers().add_parser('submit')
        for line in add.body:
            if not isinstance(line,ast.Expr) or not isinstance(line.value,ast.Call):
                continue
            opt = line.value
            if getattr(opt.func,'attr',None)!='add_argument':
                continue
            kw = {}
            for arg in opt.keywords:
                if arg.arg in ('dest','action','required'):
                    kw[arg.arg] = ast.literal_eval(arg.value)
                elif arg.arg=='type':
                    kw['type'] = int
                elif arg.arg=='choices':
                    kw['choices'] = v3.NODES if isinstance(arg.value,ast.Name) else ast.literal_eval(arg.value)
            submit.add_argument(*(ast.literal_eval(x) for x in opt.args),**kw)
        for case,worker in [(c.EPA,c.original.worker),(c.CASES[0],v3)]:
            item = c.descriptor(case,worker,'node003')
            parsed = parser.parse_args(c.arguments(case,item)[1:])
            flags = vars(parsed)
            self.assertIs(flags['no_auto_requeue'],True)
            row = dict(item,id='t90',est_vram_mb=0,protect_from_auto_eviction=parsed.protect_from_auto_eviction,
                       skip_launch_staging=parsed.skip_launch_staging,no_auto_requeue=parsed.no_auto_requeue)
            c.check_row(row,item,'t90')
            with self.assertRaises(RuntimeError):
                c.check_row(dict(row,no_auto_requeue=False,max_auto_retry=0),item,'t90')

    def test_v3_routes(self):
        wire,inventory = c.v3_members(v3)
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([x['name'] for x in inventory],[v3.NAME+'.py',v3.CONFIG_NAME])
        items = [c.descriptor(case,v3,'node002') for case in c.CASES]
        for key in ('signature','cmd','output'):
            self.assertEqual(len({i[key] for i in items}),6)
        self.assertEqual(set(c.CASES),set(v3.CASES))
        self.assertNotIn(c.base(c.EPA),[c.base(case) for case in c.CASES])
        with self.assertRaises(ValueError):
            c.descriptor(c.CASES[0],v3,'node007')

    def test_actual_training_case_binding_before_launch(self):
        case = c.CASES[0]
        item = c.descriptor(case,v3,'node002')
        inputs = dict(v3.source_inputs(case),runtime=dict(path=str(v3.PYTHON),kind='runtime'))
        result = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',uid=1004,gid=1008,node='node002',case=case,
                      runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),resource_ready=True,captured_epoch=1,
                      inputs=[dict(role=k,path=r['path'],ready=True) for k,r in inputs.items()],
                      arrays_read=False,scientific_execution=False,capacity_reserved=False,installed_case=v3.CASES[case])
        with patch.object(c,'read',return_value=c.prior.retained.prepared(c.v3_members(v3)[1])), \
             patch.object(c.prior,'no_existing'),patch.object(c,'save'),patch.object(c,'retain',return_value=result), \
             patch.object(c.access,'KeyObservationSession'),patch.object(c.access.transport,'python_command') as command:
            c.admit(case,v3,item)
            src = command.call_args.args[0]
            self.assertIn('installed_case=worker.CASES[case]',src)
            ast.parse(src,feature_version=(3,10))
            result['installed_case']=v3.CASES[c.CASES[1]]
            with self.assertRaises(RuntimeError):
                c.admit(case,v3,item)

    def test_existing_intent_and_pending_case_do_not_contact_node(self):
        item = c.descriptor(c.CASES[0],v3,'node002')
        receipt = dict(item,state=c.SUBMITTED,task_id='t91',result_sync=False,scientific_acceptance=False)
        row = dict(item,id='t91',est_vram_mb=0,status='running',protect_from_auto_eviction=True,skip_launch_staging=True)
        with patch.object(c,'require_reviews',return_value=v3),patch.object(c.access,'KeyObservationSession') as session, \
             patch.object(c,'read',return_value=receipt),patch.object(c.records,'exact_queue_records',return_value={'t91':row}), \
             patch.object(c.subprocess,'run') as run:
            with patch.object(c.Path,'exists',return_value=True),self.assertRaises(RuntimeError):
                c.submit(c.CASES[0],'node002')
            with patch.object(c.Path,'exists',return_value=False):
                self.assertEqual(c.collect(c.CASES[0])['state'],c.NOT_TERMINAL)
            session.assert_not_called()
            run.assert_not_called()
