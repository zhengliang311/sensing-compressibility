"""New software-only source/handshake contracts; no HPC imports or numeric solve."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'scripts/revision/observe_stage1_v10k_seq8_reference_event_stats_once_20261125_r1.py'
ENV_KEYS = ('GPU2_PASSWORD','GPU1_PASSWORD','LINUX311_PASSWORD','HPC_PASSWORD')
ORIGINAL_PETSC = '/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0'
ORIGINAL_PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python3.10'


def load_module():
    route=types.SimpleNamespace(LOCAL=ROOT,keys=lambda:{},access=types.SimpleNamespace(
        PASSWORD_ENVIRONMENTS=ENV_KEYS,transport=types.SimpleNamespace(python_command=lambda source,*args:(source,args))))
    spec=importlib.util.spec_from_file_location('new_empty_event_contract',SCRIPT)
    module=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{'prepare_submit_stage1ab_three_ready_routes_once_20261103_r1':route}):
        spec.loader.exec_module(module)
    return module,route


def records(module):
    return [dict(state='EMPTY_EVENT_BEFORE',perf_type='dict',perf_info=dict(count=0,time=0.0)),
        dict(state='EMPTY_EVENT_STATS_READY',event_name=module.EMPTY_EVENT,perf_type='dict',
            perf_info=dict(count=1,time=0.00001),wall_seconds=0.00002,begin_end_pairs=1,
            matrix_constructed=False,solver_executed=False),
        dict(state='EMPTY_EVENT_CHILD_COMPLETE',acknowledgement_received=True,
            original_petsc_mapped=ORIGINAL_PETSC,python=ORIGINAL_PYTHON,
            matrix_constructed=False,solver_executed=False)]


def report(module):
    return dict(state='EVENT_REGISTRATION_EMPTY_STATS_CAPTURE',node='node003',uid=1004,gid=1008,
        registrations={path:dict(state='observed',rows=[]) for path in module.SOURCE_FILES},
        child_result=dict(returncode=0,stdout=''.join(json.dumps(r)+'\n' for r in records(module)),stderr='',
            stats_received_while_child_waited=True,handshake_error=None),
        inertia_body_reread=False,interface_existence_requeried=False,source_modified=False,
        compiled=False,matrix_constructed=False,solver_executed=False,
        long_call_interruption_flush_verified=False,independent_inertia_timing_bound=False)


class EventStatisticsTests(unittest.TestCase):
    def test_fixed_config_and_observed_fields_do_not_promote_reference(self):
        module,_=load_module()
        self.assertEqual(json.loads((ROOT/module.CONFIG).read_text(encoding='utf-8')),module.binding_definition())
        value=module.qualify(report(module))
        self.assertEqual(value['after']['perf_info'],dict(count=1,time=0.00001))
        self.assertTrue(value['acknowledged_pre_exit_flush'])
        self.assertFalse(value['long_call_interruption_flush_verified'])
        self.assertFalse(value['independent_inertia_timing_bound'])
        self.assertEqual(value['reference_computation'],'NOT_RUN')

    def test_real_probe_path_creates_only_one_empty_event(self):
        module,_=load_module();calls=[]
        class Event:
            def __init__(self):self.count=0
            def getPerfInfo(self):calls.append('stats');return dict(count=self.count,time=self.count*0.00001)
            def begin(self):calls.append('begin')
            def end(self):calls.append('end');self.count+=1
        def event(name):calls.append(('event',name));return Event()
        petsc=types.SimpleNamespace(Sys=types.SimpleNamespace(getVersion=lambda:(3,14,0)),
            Log=types.SimpleNamespace(begin=lambda:calls.append('logging'),Event=event))
        imports={'numpy':types.SimpleNamespace(__version__='2.1.3'),
            'petsc4py':types.SimpleNamespace(init=lambda args:calls.append(('init',args)),PETSc=petsc)}
        class PosixProbePath(PurePosixPath):
            def resolve(self):return self
        stdout=io.StringIO()
        with patch.dict(sys.modules,imports),patch('sys.version','3.10.14 synthetic'), \
                patch('sys.executable',ORIGINAL_PYTHON),patch('pathlib.Path',PosixProbePath), \
                patch('builtins.open',return_value=io.StringIO('a b c d e '+ORIGINAL_PETSC+'\n')), \
                patch('sys.stdin',io.StringIO('finish\n')),contextlib.redirect_stdout(stdout):
            exec(compile(module.PROBE,'<new empty-event child>','exec'),{})
        rows=[json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual([r['state'] for r in rows],[r['state'] for r in records(module)])
        self.assertEqual(calls,[('init',[]),'logging',('event',module.EMPTY_EVENT),'stats','begin','end','stats'])
        self.assertEqual(rows[0]['perf_info']['count'],0)
        self.assertEqual(rows[1]['perf_info']['count'],1)
        self.assertTrue(rows[2]['acknowledgement_received'])

    def test_real_envelope_registration_filter_and_pre_exit_handshake(self):
        module,_=load_module();child_rows=records(module);opened=[];process_calls=[];limits=[]
        class Input(io.StringIO):
            def close(self):self.sent=self.getvalue();super().close()
        class Process:
            def __init__(self,*args,**kwargs):
                process_calls.append((args,kwargs));self.stdin=Input();self.ack=self.stdin
                self.stdout=io.StringIO(''.join(json.dumps(r)+'\n' for r in child_rows[:2]));self.returncode=None
            def poll(self):return None
            def communicate(self,timeout=None):
                self.returncode=0
                self.asserted_ack=self.ack.sent
                return json.dumps(child_rows[2])+'\n',''
        processes=[]
        def popen(*args,**kwargs):p=Process(*args,**kwargs);processes.append(p);return p
        def source_open(path,mode):
            opened.append(path.as_posix())
            return io.BytesIO(b'PetscLogEventRegister("MatCholFctrSym",MAT_CLASSID,&MAT_CholeskyFactorSymbolic);\n'
                b'PetscLogEventRegister("NotThisEvent",MAT_CLASSID,&OTHER);\n')
        resource=types.SimpleNamespace(RLIMIT_AS=9,getrlimit=lambda r:(-1,-1),setrlimit=lambda r,v:limits.append((r,v)))
        stdout=io.StringIO()
        with patch.dict(sys.modules,{'resource':resource}),patch('sys.argv',['source',module.PROBE,json.dumps(list(module.SOURCE_FILES))]), \
                patch('socket.gethostname',return_value='node003'),patch('os.getuid',return_value=1004,create=True), \
                patch('os.getgid',return_value=1008,create=True),patch.object(Path,'is_file',return_value=True), \
                patch.object(Path,'open',source_open),patch('subprocess.Popen',side_effect=popen), \
                contextlib.redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as stop:exec(compile(module.SOURCE,'<new registration envelope>','exec'),{})
        self.assertEqual(stop.exception.code,0)
        actual=json.loads(stdout.getvalue());module.qualify(actual)
        self.assertEqual(len(opened),3)
        self.assertTrue(all('/interface/dlregis' in p for p in opened))
        self.assertTrue(all(len(item['rows'])==1 for item in actual['registrations'].values()))
        self.assertEqual(processes[0].asserted_ack,'finish\n')
        self.assertEqual(limits,[(9,(4294967296,-1))])
        argv=process_calls[0][0][0];env=process_calls[0][1]['env']
        self.assertEqual(argv[:3],['/usr/bin/timeout','--kill-after=10s','240s'])
        self.assertEqual(env['PYTHONPATH'],'/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current')
        self.assertEqual(env['OPENBLAS_NUM_THREADS'],'1')
        self.assertNotIn('matrix.c',module.SOURCE)

    def test_failed_capture_saved_before_parse_one_request_and_cleanup(self):
        module,route=load_module();saved=[];requests=[]
        class Session:
            selected_gateway='synthetic-key-session'
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def node(self,node,command,timeout):
                requests.append((node,timeout));return types.SimpleNamespace(returncode=2,stdout='retained partial',stderr='')
        route.access.KeyObservationSession=lambda keys:Session()
        module.save=lambda label,value:saved.append((label,value))
        def read(path,**kwargs):
            if path.as_posix().endswith(module.CONFIG):return json.dumps(module.binding_definition())
            return json.dumps(dict(independent='PASS',reviewed_script=module.SCRIPT,reviewed_config=module.CONFIG))
        with patch.object(Path,'read_text',read),patch.dict(os.environ,{k:'synthetic' for k in ENV_KEYS}):
            with self.assertRaisesRegex(RuntimeError,'incomplete'):module.main()
            self.assertTrue(all(k not in os.environ for k in ENV_KEYS))
        self.assertEqual(requests,[('node003',300)])
        self.assertEqual([k for k,v in saved],['intent','result'])
        self.assertEqual(saved[-1][1]['stdout'],'retained partial')

    def test_missing_live_delivery_and_numerical_promotion_rejected(self):
        module,_=load_module();value=report(module)
        value['child_result']['stats_received_while_child_waited']=False
        with self.assertRaisesRegex(RuntimeError,'live flush'):module.qualify(value)
        value=report(module);value['independent_inertia_timing_bound']=True
        with self.assertRaisesRegex(RuntimeError,'scope differs'):module.qualify(value)


if __name__=='__main__':unittest.main()
