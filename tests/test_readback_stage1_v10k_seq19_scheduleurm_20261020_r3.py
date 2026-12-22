"""First seq19 small-readback cases; memory-only originals and no Session."""
import ast
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import readback_stage1_v10k_seq19_scheduleurm_once_20261020_r3 as reader


class Seq19Readback(unittest.TestCase):
    def test_pending_task_creates_no_session_or_intent(self):
        ast.parse(reader.SOURCE,feature_version=(3,10))
        with patch.object(reader,'candidate',return_value=None),patch.object(reader,'save') as save, \
             patch.object(reader.dispatch.access,'KeyObservationSession') as session:
            self.assertEqual(reader.run()['state'],'SEQ19_NOT_TERMINAL_NO_INTENT_NO_SESSION')
        save.assert_not_called();session.assert_not_called()

    def test_original_exit_token_is_checked_before_any_output_read(self):
        calls=[]
        def open_file(path,*args,**kwargs):
            calls.append(path.name)
            return io.BytesIO(b'0\t10\tother-token\n')
        arguments=['source','node001','t12345','/tmp/status','actual-token','/tmp/original.log',reader.dispatch.ROOT,
            'seq19_10000000_10062500_r2_scheduleurm_20261020T120000Z',reader.dispatch.PREFIX]
        with patch.object(sys,'argv',arguments),patch.object(socket,'gethostname',return_value='node001'), \
             patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True), \
             patch.object(Path,'open',autospec=True,side_effect=open_file),contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'exit token differs'):
                exec(compile(reader.SOURCE,'<new-seq19-small-source>','exec'),{'__name__':'new_scope_test'})
        self.assertEqual(calls,['status'])


if __name__=='__main__':unittest.main()
