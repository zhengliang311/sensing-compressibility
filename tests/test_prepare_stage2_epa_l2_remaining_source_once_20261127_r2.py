"""New source-only continuation contracts; local synthetic protocol only."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import Mock,patch
import uuid

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_stage2_epa_l2_remaining_source_once_20261127_r2 as c


class SourceContinuationContracts(unittest.TestCase):
    def run_source(self,source,snapshot,output,members):
        stream=io.StringIO();wire=json.dumps(members).encode()
        with patch.object(sys,'argv',['install',str(snapshot),json.dumps([r['name'] for r in members]),str(output)]), \
             patch.object(sys,'stdin',type('Input',(),{'buffer':io.BytesIO(wire)})()), \
             patch.object(socket,'gethostname',return_value='zndx'), \
             patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),redirect_stdout(stream):
            exec(source,{})
        return json.loads(stream.getvalue())

    def test_existing_result_parent_preserved_and_original_failure_precedes_all_writes(self):
        root=ROOT/'logs'/('epa_l2_source_continuation_contract_'+uuid.uuid4().hex);root.mkdir()
        output=root/'existing_batches';output.mkdir();sentinel=output/'accepted_result.json';sentinel.write_bytes(b'original accepted result\n')
        snapshot=root/'same_snapshot'
        bodies=[b'print("synthetic source only")\n',b'{"synthetic":true}\n']
        members=[dict(name=n,bytes=len(b),body_b64=base64.b64encode(b).decode()) for n,b in zip(('worker.py','worker.json'),bodies)]
        with self.assertRaisesRegex(RuntimeError,'source/output occupied'):
            self.run_source(c.original.protocol.INSTALL,snapshot,output,members)
        self.assertFalse(snapshot.exists());self.assertEqual(sentinel.read_bytes(),b'original accepted result\n')
        result=self.run_source(c.SOURCE,snapshot,output,members)
        self.assertEqual(result,c.original.prepared([dict(name=r['name'],bytes=r['bytes']) for r in members]))
        self.assertEqual(sorted(p.name for p in output.iterdir()),['accepted_result.json'])
        self.assertEqual(sentinel.read_bytes(),b'original accepted result\n')
        self.assertEqual(sorted(p.name for p in snapshot.iterdir()),['SOURCE_READY.json','worker.json','worker.py'])
        before={p.name:p.read_bytes() for p in snapshot.iterdir()}
        with self.assertRaisesRegex(RuntimeError,'source occupied'):
            self.run_source(c.SOURCE,snapshot,output,members)
        self.assertEqual({p.name:p.read_bytes() for p in snapshot.iterdir()},before)
        self.assertEqual(sentinel.read_bytes(),b'original accepted result\n')

    def test_new_authority_and_consumed_identity_stop_before_session(self):
        root=ROOT/'logs'/('epa_l2_source_continuation_gate_'+uuid.uuid4().hex);root.mkdir()
        inventory=[dict(name='worker.py',bytes=3),dict(name='worker.json',bytes=2)]
        evidence={c.AUTHORITY:dict(state='HUMAN_AUTHORIZED_ONE_SOURCE_ONLY_CONTINUATION_SAME_DESTINATION',future_read=False),
            c.REVIEW:dict(independent='PASS',reviewed_consumer=c.SCRIPT)}
        prefix=(root/'old').relative_to(c.original.LOCAL).as_posix()
        evidence.update({prefix+'.source.installation_intent.json':dict(state='CONSUMED_BEFORE_NEW_L2_FAULT_BLOCK_SOURCE_INSTALL',members=inventory),
            prefix+'.source.installation_result.json':dict(returncode=1,stdout='',selected_gateway='GPU2',stderr='RuntimeError: new midpoint source/output occupied or oversized\n'),
            prefix+'.source.prepare.disposition.json':dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY')})
        with patch.object(c.original,'BASE',root/'old'),patch.object(c,'BASE',root/'new'), \
             patch.object(c.original,'require_reviews'),patch.object(c.original,'members',return_value=(b'[]',inventory)), \
             patch.object(c.original.access,'KeyObservationSession') as session:
            self.assertEqual(c.requirements(evidence.__getitem__),(b'[]',inventory))
            evidence[c.AUTHORITY]['state']='NOT_AUTHORIZED'
            with self.assertRaisesRegex(RuntimeError,'authority'):c.requirements(evidence.__getitem__)
            session.assert_not_called()
            evidence[c.AUTHORITY]['state']='HUMAN_AUTHORIZED_ONE_SOURCE_ONLY_CONTINUATION_SAME_DESTINATION'
            c.save('intent',dict(consumed=True))
            with patch.object(c,'requirements',return_value=(b'[]',inventory)):
                with self.assertRaises(FileExistsError):c.execute()
            session.assert_not_called()


if __name__=='__main__':unittest.main()
