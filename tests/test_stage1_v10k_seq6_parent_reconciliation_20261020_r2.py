"""First seq6-only binding/math/dispatch cases; no real data, Session or queue."""
import ast
import copy
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import stage1_v10k_seq6_parent_reconciliation_20261020_r2 as worker
import prepare_submit_stage1_v10k_seq6_parent_once_20261020_r2 as dispatch
import readback_stage1_v10k_seq6_parent_once_20261020_r2 as reader


def binding():
    return json.loads((ROOT/'configs/stage1_v10k_seq6_parent_reconciliation_20261020_r2.json').read_text())


class NewSeq6(unittest.TestCase):
    def test_actual_binding_source_batch_and_cpu_command(self):
        config=binding();files=worker.validate_binding(config)
        self.assertNotIn('lower_npz',files)
        self.assertNotIn('size',files['upper_npz'])
        changed=copy.deepcopy(config);changed['files']['upper_npz']['path']='/wrong.npz'
        with self.assertRaisesRegex(ValueError,'path/bound'):worker.validate_binding(changed)
        wire,inventory=dispatch.source_batch()
        self.assertLess(len(wire),65536)
        self.assertEqual([row['name'] for row in inventory],[worker.NAME+'.py','configs/sequence6.json'])
        for source in (dispatch.INSTALL,dispatch.VISIBILITY,reader.SOURCE):ast.parse(source,feature_version=(3,10))
        item=dispatch.task(6,dispatch.NODES);command=shlex.split(item['command'])
        self.assertEqual(command[-2:],['--binding',worker.BINDING])
        self.assertNotIn('--sequence',command)
        self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(1,1024,0,False))

    def test_new_245_plus207_target_uses_only_parent_and_upper_scalars(self):
        config=binding();review=config['settled_lower_comparison'];files=config['files']
        pv=worker.np.concatenate([worker.np.linspace(.75001,review['left_max'],245),worker.np.linspace(review['right_min'],.79998,207)])
        uv=pv[245:];common=dict(worker.IDENTITY,parseval_total_energy=worker.PARSEVAL_TOTAL)
        low=dict(common,status='complete',interval=[.75,.775],n_eigenpairs=245,tol=1e-9,max_relative_residual_allowed=1e-7,
            eigenvalue_min=float(pv[0]),eigenvalue_max=float(pv[244]),modal_energy_sum=245.)
        up=dict(common,status='complete',interval=[.775,.8],n_eigenpairs=207,tol=1e-9,max_relative_residual_allowed=1e-7,
            eigenvalue_min=float(uv[0]),eigenvalue_max=float(uv[-1]),modal_energy_sum=207.,relative_residual_max=1e-9,captured_energy_fraction=207/worker.PARSEVAL_TOTAL)
        parent=dict(common,interval=[.75,.8],n_eigenpairs=452,eigenvalue_min=float(pv[0]),eigenvalue_max=float(pv[-1]),modal_energy_sum=452.)
        pub=dict(sequence=6,prefix=worker.TARGETS[6][5],run_id=worker.TARGETS[6][7],slurm_job_id='19280',interval=[.775,.8],
            state='COMPLETED',json_published_last=True,tol=1e-9,residual_gate=1e-7,
            canonical={suffix:files[role]['path'] for role,suffix in [('upper_summary','json'),('upper_npz','npz')]},
            sha256={suffix:files[role]['sha256'] for role,suffix in [('upper_summary','json'),('upper_npz','npz')]},
            validation={key:up[key] for key in ['n_eigenpairs','eigenvalue_min','eigenvalue_max','relative_residual_max','captured_energy_fraction']})
        records={files[role]['path']:json.dumps(value).encode() for role,value in [('lower_summary',low),('upper_summary',up),('parent_summary',parent),('upper_publication',pub)]}
        records[files['parent_npz']['path']]=b'parent';records[files['upper_npz']['path']]=b'upper'
        keys=[]
        class Archive:
            def __init__(self,values):self.values=values
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def __getitem__(self,key):
                keys.append(key)
                if key=='eigenvalues':return self.values
                if key=='modal_energy':return worker.np.ones(len(self.values))
                raise AssertionError('no residual or eigenvector fields')
        def load(stream,*,allow_pickle):
            self.assertFalse(allow_pickle)
            return Archive(pv if stream.getvalue()==b'parent' else uv)
        with patch.object(worker.np,'load',side_effect=load):
            result=worker.compare_bound(config,read=lambda record:records[record['path']])
        self.assertEqual((result['sequence'],result['child_count'],result['count_difference']),(6,452,0))
        self.assertEqual((result['spectral_match_max_abs'],result['modal_match_max_abs']),(0.,0.))
        self.assertEqual(keys,['eigenvalues','modal_energy']*2)

    def test_first_new_visibility_failure_stops_and_pending_readback_has_no_session(self):
        saved,requests=[],[];inventory=[dict(name='new',bytes=1)]
        class Session:
            selected_gateway='GPU2'
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def node(self,node,command,timeout):
                requests.append(node);return SimpleNamespace(returncode=1,stdout='partial',stderr='missing')
        installed=dict(state='FIXED_SEQ6_TWO_MEMBERS_INSTALLED_ONLY',members=inventory,first_copy_bytes_compared=True)
        with patch.object(dispatch,'require_new_family'),patch.object(dispatch,'source_batch',return_value=(b'[]',inventory)), \
             patch.object(dispatch,'save',side_effect=lambda label,value:saved.append(label)), \
             patch.object(dispatch,'KeyObservationSession',return_value=Session()),patch.object(dispatch,'install_once',return_value=installed):
            with self.assertRaisesRegex(RuntimeError,'no later remote or CLI'):dispatch.prepare()
        self.assertEqual(requests,['node001']);self.assertEqual(saved,['preparation_intent','prepared_node001'])
        with patch.object(reader,'candidate',return_value=None),patch.object(reader,'save') as save, \
             patch.object(dispatch,'KeyObservationSession') as session:
            self.assertEqual(reader.run()['state'],'SEQ6_NOT_TERMINAL_NO_INTENT_NO_SESSION')
        save.assert_not_called();session.assert_not_called()


if __name__=='__main__':unittest.main()
