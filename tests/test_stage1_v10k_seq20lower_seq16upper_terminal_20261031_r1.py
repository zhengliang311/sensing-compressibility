"""FIRST two new RAM-only terminal bindings; no filesystem writes or remote calls."""
import base64
import importlib.util
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/revision/readback_stage1_v10k_seq20lower_seq16upper_terminal_once_20261031_r1.py'
SPEC = importlib.util.spec_from_file_location('new_two_terminal_readback', SOURCE)
q = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(q)


def fixture(item):
    binding, c = q.binding_context(item); d = binding.dispatch; target = c['target']
    manifest = {key:target[key] for key in ('sequence','prefix','interval','parent_prefix','child_index','execution_role','scientific_binding')}
    manifest.update(schema=d.NAME,target_key=item['key'],run_id=item['run'],code_snapshot=c['snapshot'],expected_count=None,
        execution_protocol='scheduleurm_'+item['key']+'_verifiedfirst_20261030_r1',startup_order=d.STARTUP_ORDER)
    members = [dict(name=d.WORKER,bytes=14963 if item['key']=='seq20_lower1' else 6882),
        dict(name='configs/target.json',bytes=5462 if item['key']=='seq20_lower1' else 5634)]
    receipt = dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',target_key=item['key'],task_id=item['task'],
        run_id=item['run'],prefix=target['prefix'],interval=target['interval'],signature=c['signature'],allowed_nodes=[item['node']],
        cpu_cores=12,ram_mib=65536,max_auto_retry=0,result_sync=False,scientific_acceptance=False,expected_count=None,
        startup_order=d.STARTUP_ORDER,source_members=members,command=d.phase_command(c,item['run']))
    task = dict(id=item['task'],signature=c['signature'],cmd=receipt['command'],cwd=d.ROOT,cpu_cores=12,ram_mb=65536,
        allowed_nodes=[item['node']],max_auto_retry=0,status='done',node=item['node'],exit_code=0,
        exit_status_path='/fixed/exit',exit_status_token='fixed-token',log_path='/fixed/log')
    return receipt,task,manifest


class NewTwoTerminalContracts(unittest.TestCase):
    def test_two_genuine_context_bindings_not_retired_three_target_tuple(self):
        for item in q.TASKS:
            receipt,task,manifest = fixture(item)
            wanted=q.bind_candidate(item,receipt,task,manifest)
            self.assertEqual((wanted['scheduler_task_id'],wanted['node'],wanted['interval']),
                (item['task'],item['node'],manifest['interval']))
            with self.assertRaises(RuntimeError): q.bind_candidate(item,dict(receipt,task_id='t23092'),task,manifest)
            self.assertIsNone(q.bind_candidate(item,receipt,dict(task,status='queued',node=None),manifest))
        self.assertEqual(q.binding_context(q.TASKS[0])[0],q.lower)
        self.assertEqual(q.binding_context(q.TASKS[1])[0],q.upper)

    def test_exact_exit_token_and_original_paths_before_first_copy(self):
        item=q.TASKS[0];_receipt,task,manifest=fixture(item);paths=q.paths(item,manifest)
        rows=[dict(name=name,remote_path=path,bytes=2,data_base64=base64.b64encode(b'{}').decode()) for name,path in paths.items()]
        value=dict(state='V10K_TERMINAL_SMALL_ORIGINALS_CAPTURED_PENDING_DISPOSITION',capture_complete=True,
            task_id=item['task'],node=item['node'],run_id=item['run'],prefix=manifest['prefix'],interval=manifest['interval'],
            uid=1004,gid=1008,original_exit_code=0,original_exit_token_matches=True,arrays_read=False,source_audit=False,
            initial_chain_read=False,new_hashes=False,scientific_execution=False,scientific_acceptance=False,
            original_scheduler_exit='0\t1\tfixed-token\n',originals=rows,original_bytes=14)
        self.assertEqual(len(q.decode_files(item,task,manifest,value)),7)
        with self.assertRaises(ValueError): q.decode_files(item,task,manifest,dict(value,original_scheduler_exit='0\t1\twrong\n'))
        altered=[dict(row) for row in rows];altered[0]['remote_path']+='.other'
        with self.assertRaises(ValueError): q.decode_files(item,task,manifest,dict(value,originals=altered))


if __name__=='__main__':
    unittest.main()
