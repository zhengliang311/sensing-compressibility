"""Only new full-inference controller paths; all remote and scheduler calls mocked."""
import base64
import contextlib
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import prepare_submit_stage2_epa_matched_placement_full_inference_once_20261116_r1 as c


class Archive:
    def __init__(self,body=''):self.body=body
    def __truediv__(self,name):return self
    def __str__(self):return 'synthetic-state'
    def exists(self):return bool(self.body)
    def open(self,**kwargs):return io.StringIO(self.body)


@contextlib.contextmanager
def environment(*,node_failure=False,archive=''):
    saved={};files={};directories=set();requests=[];cli=[];writes=[];tasks={}
    node='node003';item=c.descriptor(node);required=c.required_inputs()
    facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case=c.worker.CASE,uid=1004,gid=1008,
        runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),
        source_bindings=dict(numpy='2.1.3',**{k:v.as_posix() for k,v in c.worker.SOURCES.items()}),
        resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
        captured_epoch=12345,mem_available_kib=64*1024**2,affinity_cpu_count=192,load1m=10.,
        inputs=[dict(role=k,path=v['path'],bytes=v.get('max_bytes',100000000),ready=True) for k,v in required.items()])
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
            if not parents or exist_ok:raise AssertionError('exclusive original destination expected')
            directories.add(self.path)
        def open(self,mode):
            if mode!='xb' or self.path in files:raise AssertionError('one exclusive first copy expected')
            key=self.path
            class Sink(io.BytesIO):
                def close(self):
                    if not self.closed:files[key]=self.getvalue()
                    super().close()
            return Sink()
    def save(label,value):
        if label in saved:raise FileExistsError(label)
        saved[label]=value
    def read(path):
        name=str(path).replace('\\','/')
        if name.endswith('.prepared.json'):return saved['prepared']
        if name.endswith('.submission_receipt.json'):return saved['submission_receipt']
        raise AssertionError('unexpected new metadata read: '+name)
    class Session:
        selected_gateway='GPU2'
        def __init__(self,keys):self.hpc=self
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def exec_command(self,command,timeout):
            requests.append(('install',command));_,inventory=c.members()
            reply=json.dumps(c.prepared(inventory)).encode()
            stdin=SimpleNamespace(write=lambda data:writes.append(data),flush=lambda:None,close=lambda:None,
                channel=SimpleNamespace(shutdown_write=lambda:None))
            stdout=SimpleNamespace(read=lambda bound:reply,channel=SimpleNamespace(recv_exit_status=lambda:0))
            return stdin,stdout,SimpleNamespace(read=lambda bound:b'')
        def node(self,node,command,timeout):
            requests.append(('node',command))
            if command=='admission':
                return SimpleNamespace(returncode=1 if node_failure else 0,stdout='failure' if node_failure else json.dumps(facts),stderr='')
            original=dict(schema=c.NAME,state=c.worker.STATE,scheduler_task_id='t999997',node=node,uid=1004,gid=1008,output=item['output'])
            body=json.dumps(original).encode()
            value=dict(state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',task_id='t999997',node=node,original_exit_code=0,
                original_exit_token_matches=True,remote_path=item['output']+'/complete.json',bytes=len(body),data_base64=base64.b64encode(body).decode())
            return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr='')
    def command(source,*args,**kwargs):
        if source==c.protocol.INSTALL:return 'install'
        if source==c.NODE:return 'admission'
        if source==c.protocol.SMALL_SOURCE:return 'collect'
        raise AssertionError('unexpected remote source')
    def submit(argv,**kwargs):
        cli.append((argv,kwargs));tasks['t999997']=dict(item,id='t999997',status='queued')
        return SimpleNamespace(returncode=0,stdout='submitted t999997',stderr='')
    peer=dict(id='peer',status='running',node=node,cpu_cores=4,ram_mb=7680)
    with contextlib.ExitStack() as stack:
        for target,name,value in ((c,'require_reviews',lambda:None),(c,'save',save),(c,'read',read),
                (c,'Path',MemoryPath),(c,'LOCAL',MemoryPath(REPO.as_posix())),(c.records,'STATE',Archive(archive)),
                (c.records,'queue_tasks',lambda:[peer]),(c.records,'exact_queue_records',lambda ids:{k:tasks[k] for k in ids}),
                (c.protocol,'keys',lambda:{}),(c.access,'KeyObservationSession',Session),
                (c.access.transport,'python_command',command),(c.subprocess,'run',submit)):
            stack.enter_context(patch.object(target,name,value))
        yield SimpleNamespace(saved=saved,files=files,requests=requests,cli=cli,writes=writes,tasks=tasks,facts=facts,item=item)


class FullInferenceController(unittest.TestCase):
    def test_all_twenty_accepted_gates_and_primary_independent_evidence(self):
        actual=c.read
        source=actual(c.SOURCE_REVIEW);review=dict(independent='PASS_ONE_FULL_PANEL_INFERENCE_CONTROLLER_ONLY',
            reviewed_controller=c.CONTROLLER,reviewed_worker=c.FILES[0],reviewed_config=c.FILES[1])
        tail=dict(state=c.CHAIN[-1][1],task_ids=c.CHAIN[-1][2],first_copy_bytes_verified=True,
            common_raw_mask_verified=True,alias_owners_verified=True,future_read=False,
            settled_loss_arrays_read=False,scientific_inference_performed=False)
        def read(path):
            if path==c.REVIEW:return review
            if path=='logs/'+c.CHAIN[-1][0]+'.accepted.json':return tail
            return actual(path)
        with patch.object(c,'read',side_effect=read),patch.object(c.access,'KeyObservationSession') as remote:
            c.require_reviews()
            tail['alias_owners_verified']=False
            with self.assertRaisesRegex(RuntimeError,'all twenty'):c.require_reviews()
            self.assertFalse(remote.called)
        self.assertEqual(source['independent'],'PASS_LOCAL_FULL_PANEL_MERGE_AND_FROZEN_PAIRED_INFERENCE_SOURCE_ONLY')

    def test_real_pair_prepare_admit_once_cli_deferred_terminal_original_copy(self):
        with environment() as e:
            installed=c.prepare();receipt=c.submit('node003')
            self.assertEqual(len(json.loads(e.writes[0])),2)
            self.assertEqual(installed,c.prepared(c.members()[1]))
            self.assertEqual(len(c.required_inputs()),176)
            self.assertLess(len(json.dumps(e.facts).encode()),65536)
            self.assertEqual(e.saved['fresh_workorder']['queue_after']['pending_reserved_ram_mib'],7680)
            self.assertEqual(len(e.cli),1);argv,kwargs=e.cli[0]
            self.assertIn('--skip-launch-staging',argv)
            self.assertTrue(all(k not in kwargs['env'] for k in c.access.PASSWORD_ENVIRONMENTS))
            self.assertNotIn('--case',receipt['cmd']);self.assertNotIn('--shard',receipt['cmd'])
            self.assertIn('--write',receipt['cmd']);self.assertIn('timeout 3600s',receipt['cmd'])
            e.tasks['t999997'].update(status='running',terminal_transition_deferred=True,backend_finished_at=12345,
                exit_code=0,exit_status_token='synthetic-original-token',exit_status_path='/tmp/scheduleurm_exit_t999997_fixture.status',
                log_path='/tmp/sched_t999997.log')
            copied=c.collect()
            self.assertTrue(copied['first_copy_bytes_compared']);self.assertFalse(copied['scientific_acceptance'])
            self.assertEqual(len(e.files),1);self.assertEqual([r[1] for r in e.requests],['install','admission','collect'])
            with self.assertRaisesRegex(RuntimeError,'collection consumed'):c.collect()
            self.assertEqual(len(e.requests),3)

    def test_selected_admission_failure_retained_and_actual_main_exit_cleanup(self):
        with environment(node_failure=True) as e:
            c.prepare()
            with patch.dict(c.os.environ,{k:'synthetic-test-value' for k in c.access.PASSWORD_ENVIRONMENTS}),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(c.main(['submit','--node','node003']),2)
                self.assertTrue(all(k not in c.os.environ for k in c.access.PASSWORD_ENVIRONMENTS))
            self.assertEqual(e.saved['visibility']['returncode'],1)
            self.assertEqual(len(e.cli),0);self.assertEqual([r[1] for r in e.requests],['install','admission'])

    def test_archive_and_peer_reservation_hold_before_cli(self):
        signature=c.descriptor('node003')['signature']
        with environment(archive=json.dumps({'signature':signature})) as e:
            with self.assertRaisesRegex(RuntimeError,'archived'):c.submit('node003')
            self.assertFalse(e.requests);self.assertFalse(e.cli)
        with environment() as e:
            c.prepare();e.facts['mem_available_kib']=(7680+4096)*1024-1
            with self.assertRaisesRegex(RuntimeError,'reservations'):c.submit('node003')
            self.assertEqual(len(e.cli),0);self.assertIn('visibility',e.saved)


if __name__=='__main__':unittest.main()
