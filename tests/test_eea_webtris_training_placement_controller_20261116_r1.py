"""New geographic-placement controller contracts; all external effects mocked."""
import base64
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import prepare_submit_stage2_eea_webtris_training_placement_ids_once_20261116_r1 as c

REPO=Path(__file__).resolve().parents[1]


class Archive:
    def __init__(self,body=''):self.body=body
    def __truediv__(self,name):return self
    def __str__(self):return 'synthetic-state'
    def exists(self):return bool(self.body)
    def open(self,**kwargs):return io.StringIO(self.body)


@contextlib.contextmanager
def environment(case='eea_l0',*,node_failure=False,archive=''):
    saved={};files={};directories=set();requests=[];cli=[];writes=[];tasks={}
    node='node003';item=c.descriptor(case,node);required=c.required_inputs(case)
    facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case=case,uid=1004,gid=1008,
        runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),
        source_bindings=dict(epa=c.worker.EPA_SOURCE.as_posix(),ranking=c.worker.RANK_SOURCE.as_posix()),
        resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
        captured_epoch=12345,mem_available_kib=64*1024**2,affinity_cpu_count=192,load1m=10.,
        inputs=[dict(role=k,path=v['path'],bytes=v.get('max_bytes',100000),ready=True) for k,v in required.items()])
    class MemoryPath:
        def __init__(self,path):self.path=str(path).replace('\\','/')
        def __str__(self):return self.path
        def __truediv__(self,part):return MemoryPath(self.path+'/'+str(part).replace('\\','/'))
        @property
        def name(self):return Path(self.path).name
        @classmethod
        def cwd(cls):return cls(REPO.as_posix())
        def resolve(self):return self
        def __eq__(self,other):return self.path==str(other).replace('\\','/')
        def relative_to(self,root):return Path(self.path).relative_to(str(root))
        def as_posix(self):return self.path
        def exists(self):return self.path in directories or self.path in files
        def read_bytes(self):return files[self.path] if self.path in files else Path(self.path).read_bytes()
        def mkdir(self,parents,exist_ok):
            if self.path in directories:raise FileExistsError(self.path)
            if not parents or exist_ok:raise AssertionError('exclusive original destination required')
            directories.add(self.path)
        def open(self,mode):
            if mode!='xb' or self.path in files:raise AssertionError('exclusive first copy required')
            key=self.path
            class Sink(io.BytesIO):
                def close(self):
                    if not self.closed:files[key]=self.getvalue()
                    super().close()
            return Sink()
    def save(label,value):
        if label in saved:raise FileExistsError(label)
        saved[label]=value;files[str(c.BASE)+'.'+label+'.json']=json.dumps(value).encode()
    def read(path):
        name=str(path).replace('\\','/')
        if name.endswith('.prepared.json'):return saved['prepared']
        if name.endswith('.'+case+'.receipt.json'):return saved[case+'.receipt']
        raise AssertionError('unexpected metadata read: '+name)
    class Session:
        selected_gateway='GPU2'
        def __init__(self,keys):self.hpc=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def exec_command(self,command,timeout):
            requests.append(('install',command));_,inventory=c.checked_bundle()
            reply=json.dumps(c.prepared(inventory)).encode()
            stdin=SimpleNamespace(write=lambda data:writes.append(data),flush=lambda:None,close=lambda:None,
                channel=SimpleNamespace(shutdown_write=lambda:None))
            stdout=SimpleNamespace(read=lambda bound:reply,channel=SimpleNamespace(recv_exit_status=lambda:0))
            return stdin,stdout,SimpleNamespace(read=lambda bound:b'')
        def node(self,node,command,timeout):
            requests.append(('node',command))
            if command=='admission':
                return SimpleNamespace(returncode=1 if node_failure else 0,
                    stdout='failure' if node_failure else json.dumps(facts),stderr='')
            original=dict(schema=c.NAME,state=c.worker.STATE,case=case,scheduler_task_id='t999996',node=node,
                uid=1004,gid=1008,partition_task='t30932',graph_task=c.worker.CASES[case]['graph_task'],
                validation_or_future_read=False,score_or_fit_read=False,primary_order_reused=True,
                service_acceptance=False,scientific_acceptance=False)
            body=json.dumps(original).encode()
            value=dict(state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',task_id='t999996',node=node,
                original_exit_code=0,original_exit_token_matches=True,remote_path=item['output']+'/complete.json',
                bytes=len(body),data_base64=base64.b64encode(body).decode())
            return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr='')
    def command(source,*args,**kwargs):
        if source==c.protocol.INSTALL:return 'install'
        if source==c.NODE:return 'admission'
        if source==c.protocol.SMALL_SOURCE:return 'collect'
        raise AssertionError('unexpected remote source')
    def submit(argv,**kwargs):
        cli.append((argv,kwargs));tasks['t999996']=dict(item,id='t999996',status='queued')
        return SimpleNamespace(returncode=0,stdout='submitted t999996',stderr='')
    peer=dict(id='peer',status='running',node=node,cpu_cores=4,ram_mb=7680)
    with contextlib.ExitStack() as stack:
        for target,name,value in ((c,'require_reviews',lambda:None),(c,'save',save),(c,'read',read),
                (c,'Path',MemoryPath),(c,'LOCAL',MemoryPath(REPO.as_posix())),(c,'BASE',MemoryPath(str(c.BASE))),
                (c.records,'STATE',Archive(archive)),(c.records,'queue_tasks',lambda:[peer]+list(tasks.values())),
                (c.records,'exact_queue_records',lambda ids:{k:tasks[k] for k in ids}),
                (c.protocol,'keys',lambda:{}),(c.access,'KeyObservationSession',Session),
                (c.access.transport,'python_command',command),(c.subprocess,'run',submit)):
            stack.enter_context(patch.object(target,name,value))
        yield SimpleNamespace(saved=saved,files=files,requests=requests,cli=cli,writes=writes,tasks=tasks,facts=facts,item=item)


class GeographicPlacementController(unittest.TestCase):
    def test_actual_source_config_first_and_partition_prerequisites(self):
        actual=c.read
        review=dict(independent='PASS_TRAINING_ONLY_TWO_CASE_PLACEMENT_CONTROLLER',
            reviewed_controller=c.CONTROLLER,reviewed_worker=c.PATHS[0],reviewed_config=c.PATHS[1])
        def read(path):return review if path==c.REVIEW else actual(path)
        with patch.object(c,'read',side_effect=read),patch.object(c.access,'KeyObservationSession') as remote:
            wire,members=c.checked_bundle()
            self.assertEqual([r['name'] for r in members],[c.NAME+'.py',c.NAME+'.json'])
            self.assertLess(len(wire),65536)
            for case in c.worker.CASES:
                self.assertEqual(len(c.required_inputs(case)),13)
                self.assertTrue(all('validation' not in role and 'score' not in role for role in c.required_inputs(case)))
            review['reviewed_worker']='incorrect.py'
            with self.assertRaisesRegex(RuntimeError,'reviewed fixed'):c.require_reviews()
            self.assertFalse(remote.called)

    def test_real_pair_two_cases_once_cli_and_original_small_collection(self):
        for case in c.worker.CASES:
            with self.subTest(case=case),environment(case) as e:
                c.prepare();receipt=c.submit(case,'node003')
                self.assertEqual(len(json.loads(e.writes[0])),2)
                self.assertEqual(e.saved[case+'.fresh_admission']['queue_after']['pending_reserved_ram_mib'],7680)
                self.assertEqual(len(e.cli),1);argv,kwargs=e.cli[0]
                self.assertIn('--skip-launch-staging',argv);self.assertIn('timeout 600s',receipt['cmd'])
                self.assertIn('--case '+case,receipt['cmd'])
                self.assertEqual(kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
                self.assertTrue(all(k not in kwargs['env'] for k in c.access.PASSWORD_ENVIRONMENTS))
                with self.assertRaisesRegex(RuntimeError,'already consumed'):c.submit(case,'node003')
                self.assertEqual(c.collect(case)['state'],'NOT_TERMINAL_NO_SESSION')
                self.assertEqual(len(e.requests),2)
                e.tasks['t999996'].update(status='running',terminal_transition_deferred=True,backend_finished_at=12345,
                    exit_code=0,exit_status_token='original-token',exit_status_path='/tmp/scheduleurm_exit_t999996_fixture.status',
                    log_path='/tmp/sched_t999996.log')
                copied=c.collect(case)
                self.assertTrue(copied['first_copy_bytes_compared']);self.assertFalse(copied['scientific_acceptance'])
                self.assertEqual([r[1] for r in e.requests],['install','admission','collect'])
                with self.assertRaisesRegex(RuntimeError,'collection already consumed'):c.collect(case)
                self.assertEqual(len(e.requests),3)

    def test_failed_selected_admission_retained_main_exit_and_cleanup(self):
        with environment(node_failure=True) as e:
            c.prepare()
            with patch.dict(c.os.environ,{k:'synthetic-value' for k in c.access.PASSWORD_ENVIRONMENTS}),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(c.main(['submit','--case','eea_l0','--node','node003']),2)
                self.assertTrue(all(k not in c.os.environ for k in c.access.PASSWORD_ENVIRONMENTS))
            self.assertEqual(e.saved['eea_l0.visibility']['returncode'],1)
            self.assertFalse(e.cli);self.assertEqual(len(e.requests),2)

    def test_archived_identity_resource_or_source_mismatch_prevents_cli(self):
        signature=c.descriptor('eea_l0','node003')['signature']
        with environment(archive=json.dumps(dict(signature=signature))) as e:
            with self.assertRaisesRegex(RuntimeError,'archived'):c.submit('eea_l0','node003')
            self.assertFalse(e.requests);self.assertFalse(e.cli)
        with environment() as e:
            c.prepare();e.facts['mem_available_kib']=(7680+4096)*1024-1
            with self.assertRaisesRegex(RuntimeError,'reservations'):c.submit('eea_l0','node003')
            self.assertFalse(e.cli)
        with environment() as e:
            c.prepare();e.facts['source_bindings']['epa']='unreviewed.py'
            with self.assertRaisesRegex(RuntimeError,'admission incomplete'):c.submit('eea_l0','node003')
            self.assertFalse(e.cli)


if __name__=='__main__':unittest.main()
