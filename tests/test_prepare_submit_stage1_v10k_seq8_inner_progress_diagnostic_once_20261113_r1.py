"""First new diagnostic controller contracts, memory-only remote/CLI/filesystem mocks."""
import ast
import copy
import fnmatch
import io
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import prepare_submit_stage1_v10k_seq8_inner_progress_diagnostic_once_20261113_r1 as c


class MemoryPath:
    files={}
    dirs=set()
    def __init__(self,path):self.path=PurePosixPath(str(path))
    def __str__(self):return str(self.path)
    def __truediv__(self,part):return type(self)(self.path/str(part))
    def relative_to(self,other):return self.path.relative_to(str(other))
    def exists(self):return str(self) in self.files or str(self) in self.dirs
    def open(self,mode):return io.BytesIO(self.files[str(self)])
    def glob(self,pattern):
        return [type(self)(p) for p in sorted(set(self.files)|self.dirs)
            if PurePosixPath(p).parent==self.path and fnmatch.fnmatch(PurePosixPath(p).name,pattern)]


class DiagnosticController(unittest.TestCase):
    def test_actual_current_metadata_and_new_library_are_bound(self):
        ctx=c.context(); config=c.definition(ctx)
        self.assertEqual(config['interval'],[.9875,.9890625])
        self.assertEqual(config['residual_gate'],1e-7)
        self.assertEqual(config['watchdog_seconds'],82800)
        self.assertEqual(c.worker.NEW_LIBRARY.as_posix(),
            '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1/src/test/lib/libslepc.so.3.14.2')
        original=c.read_record
        def wrong(path):
            value=original(path)
            if str(path).endswith('_software_acceptance.json'):value=dict(value,task_id='t30950')
            return value
        with patch.object(c,'read_record',side_effect=wrong),patch.object(c.access,'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError,'t30952'):c.definition(ctx)
            session.assert_not_called()

    def test_exact_prior_history_allowed_unknown_or_published_history_holds(self):
        tree=ast.parse(c.TARGET_SOURCE)
        funcs=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef)],type_ignores=[])
        ns=dict(json=json,Path=MemoryPath,SNAPSHOT=c.worker.SNAPSHOT,FAILED=c.worker.FAILED,
            FAMILIES=c.worker.FAMILIES,RESULT_REL=c.worker.RESULT_REL)
        exec(compile(funcs,'new_actual_target_scope','exec'),ns)
        root=MemoryPath('/root');failed=c.worker.FAILED
        run='/root/.scheduleurm_runs/stage1_v10k/'+failed['run_id']
        claim='/root/.scheduleurm_claims/stage1_v10k/'+failed['prefix']
        identity=dict(scheduler_task_id=failed['task_id'],run_id=failed['run_id'],prefix=failed['prefix'],
            node=failed['node'],interval=failed['interval'],sequence=8)
        exit_record=dict(identity,status='terminated',reason='watchdog_timeout',exit_code=124,solver_returncode=-15,cleanup_error=None)
        MemoryPath.dirs={run,claim};MemoryPath.files={run+'/exit.json':json.dumps(exit_record).encode(),
            run+'/receipt.json':json.dumps(identity).encode(),claim+'/claim.json':json.dumps(identity).encode()}
        expected=ns['reconcile_coordinate'](root,False)
        self.assertEqual(expected['unknown_coordinate_paths'],[])
        self.assertEqual(c.worker.reconcile_coordinate(root,False),expected)
        for extra in ['/root/'+str(c.worker.RESULT_REL)+'/'+c.worker.TARGET['prefix']+'.json',
                run+'/published.json',claim+'/complete.json',
                '/root/.scheduleurm_runs/stage1_v10k/unrelated_09875000_09890625']:
            with self.subTest(extra=extra):
                MemoryPath.files[extra]=b'{}'
                with self.assertRaises(RuntimeError):ns['reconcile_coordinate'](root,False)
                with self.assertRaises(RuntimeError):c.worker.reconcile_coordinate(root,False)
                del MemoryPath.files[extra]
        MemoryPath.files[run+'/exit.json']=json.dumps(dict(exit_record,exit_code=0)).encode()
        with self.assertRaises(RuntimeError):ns['reconcile_coordinate'](root,False)

    def test_current_known_failure_only_not_unknown_or_new_consumption(self):
        ctx=c.context();old=c.read_record('logs/stage1_v10k_seq8_inner_lower3_20261110_r1.dispatch.receipt.json')
        known=dict(id='t30917',status='failed',signature=old['signature'],cmd=old['command'])
        self.assertTrue(c.known_failed_queue_row(known))
        with patch.object(Path,'exists',return_value=False),patch.object(c.records,'queue_tasks',return_value=[known]):
            c.require_unattempted(ctx)
        for row in [dict(known,id='tOTHER'),dict(known,status='running'),
                dict(known,signature=ctx['signature']),dict(known,cmd=old['command']+' altered')]:
            with self.subTest(row=row),patch.object(Path,'exists',return_value=False),patch.object(c.records,'queue_tasks',return_value=[row]):
                with self.assertRaisesRegex(RuntimeError,'unknown coordinate'):c.require_unattempted(ctx)
        with patch.object(Path,'exists',return_value=True),patch.object(c.access,'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.require_unattempted(ctx)
            session.assert_not_called()

    def test_actual_three_member_prepare_to_single_cli_receipt(self):
        ctx=c.context();saved={};session=MagicMock();session.selected_gateway='GPU2'
        stdin,stdout,stderr=MagicMock(),MagicMock(),MagicMock()
        session.hpc.exec_command.return_value=(stdin,stdout,stderr)
        stdout.read.side_effect=lambda _:json.dumps(dict(state='NEW_LOWER_THREE_MEMBERS_INSTALLED_ONLY',
            members=saved['preparation_intent']['members'],first_copy_bytes_compared=True)).encode()
        stdout.channel.recv_exit_status.return_value=0;stderr.read.return_value=b''
        factory=MagicMock();factory.return_value.__enter__.return_value=session
        labels=[]
        def request(ctx,session,label,source,*args,**kwargs):
            labels.append(label)
            if label in ('preinstall_target','postinstall_target'):
                return dict(existing=[],coordinate_family_complete=True,queue=[])
            if label.startswith('account_'):return dict(node=label[8:])
            node=label[len('resources_'):]
            return dict(node=node,dependencies_visible=True,scientific_execution=False,accepted_assets_rehashed=False,
                state='NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY' if node=='node002' else 'NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED',
                facts=dict(logical_cpus=list(range(24)),scientific_cpus=list(range(12))))
        def queue(ids):
            p=saved['prepared']
            return {ids[0]:dict(signature=p['signature'],cmd=p['command'],cwd=c.ROOT,cpu_cores=12,ram_mb=65536,
                allowed_nodes=['node002'],max_auto_retry=0)}
        with patch.object(c,'require_reviews'),patch.object(c,'require_unattempted'), \
                patch.object(c,'save',side_effect=lambda ctx,label,value:saved.__setitem__(label,copy.deepcopy(value))), \
                patch.object(c,'load',side_effect=lambda ctx,label:saved[label]),patch.object(c,'request',side_effect=request), \
                patch.object(c.access,'KeyObservationSession',factory),patch.object(c.access,'passive_account_bound_summary'), \
                patch.object(c.admission,'current_records',return_value=[]),patch.object(c.admission,'changed_nodes',return_value=set()), \
                patch.object(c.admission,'classify_node',side_effect=lambda node,*args:dict(eligible=node=='node002',exit_items=[])), \
                patch.object(c,'reservation_snapshot',return_value=[]), \
                patch.object(c.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='submitted t39991',stderr='')) as cli, \
                patch.object(c.records,'exact_queue_records',side_effect=queue):
            prepared=c.prepare(ctx);receipt=c.submit(ctx)
        wire=stdin.write.call_args.args[0]
        self.assertLessEqual(len(wire),65536-512)
        self.assertEqual(len(json.loads(wire)),3)
        self.assertEqual(prepared['allowed_nodes'],['node002'])
        self.assertEqual(receipt['task_id'],'t39991')
        self.assertEqual(receipt['ram_mib'],65536)
        self.assertEqual(labels,['preinstall_target']+['account_'+n for n in c.NODES]+['resources_'+n for n in c.NODES]+['postinstall_target'])
        factory.assert_called_once();session.hpc.exec_command.assert_called_once();cli.assert_called_once()
        argv=cli.call_args.args[0]
        self.assertEqual(argv[argv.index('--allowed-node')+1],'node002')
        self.assertIn(c.worker.NEW_SOURCE.as_posix(),prepared['command'])
        print('NEW_DIAGNOSTIC_SOURCE_WIRE_BYTES='+str(len(wire)))

    def test_first_selected_failure_retained_no_install_or_cli(self):
        ctx=c.context();saved={};session=MagicMock();session.selected_gateway='GPU2'
        session.login.return_value=SimpleNamespace(returncode=1,stdout='partial new target',stderr='failed request')
        factory=MagicMock();factory.return_value.__enter__.return_value=session
        sink=lambda ctx,label,value:saved.__setitem__(label,copy.deepcopy(value))
        with patch.object(c,'require_reviews'),patch.object(c,'require_unattempted'), \
                patch.object(c,'save',side_effect=sink),patch.object(c.protocol.retained,'save',side_effect=sink), \
                patch.object(c.access,'KeyObservationSession',factory),patch.object(c.subprocess,'run') as cli:
            with self.assertRaisesRegex(RuntimeError,'selected request incomplete'):c.prepare(ctx)
        self.assertEqual(saved['preinstall_target'],dict(selected_gateway='GPU2',returncode=1,stdout='partial new target',stderr='failed request'))
        session.login.assert_called_once();session.node.assert_not_called();session.hpc.exec_command.assert_not_called();cli.assert_not_called()


if __name__=='__main__':unittest.main()
