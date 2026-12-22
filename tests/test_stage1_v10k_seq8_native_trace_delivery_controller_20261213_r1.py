"""No PETSc, connection or queue I/O. Test the new software observation boundary."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import observe_stage1_v10k_seq8_native_trace_delivery_once_20261213_r1 as run


class ObservationBoundary(unittest.TestCase):
    def test_worker_as_the_only_remote_argument(self):
        body=Path(run.WORKER).read_text(encoding="utf-8")
        ast.parse(body)
        ast.parse(run.SOURCE)
        self.assertIn('sys.argv[1]',run.SOURCE)
        self.assertIn(run.probe.PYTHON,run.SOURCE)
        command=run.route.access.transport.python_command(run.SOURCE,body)
        self.assertTrue(0<len(command)<65536)

    def test_no_delivery_claim_from_child_exit_or_truncation(self):
        wrap=dict(directory="/tmp/s255_native_trace_fake",mem_available_kib=5300000,
                  exit=0,stderr="",truncated=False,stdout=json.dumps(dict(schema="wrong")))
        for delta in (dict(exit=2),dict(truncated=True),dict(stderr="error"),{}):
            with self.subTest(delta=delta),self.assertRaises(ValueError):
                run.qualify(dict(wrap,**delta))

    def test_capture_precedes_error_and_no_second_request(self):
        seen=[]
        reply=SimpleNamespace(returncode=2,stdout="partial",stderr="diagnostic")
        with patch.object(run,"ready",return_value="pass"),patch.object(run,"save",side_effect=lambda k,v:seen.append((k,v))), \
                patch.object(run.route,"keys",return_value=None),patch.object(run.route.access,"KeyObservationSession") as session, \
                patch.object(run.route.access,"PASSWORD_ENVIRONMENTS",()),patch.object(sys,"argv",["observe","--observe"]):
            remote=session.return_value.__enter__.return_value
            remote.node.return_value=reply
            with self.assertRaisesRegex(RuntimeError,"no replay"):
                run.main()
            self.assertEqual([k for k,_ in seen],["intent","result"])
            self.assertEqual(seen[-1][1]["stdout"],reply.stdout)
            self.assertEqual(seen[-1][1]["stderr"],reply.stderr)
            self.assertEqual(remote.node.call_count,1)

    def test_prior_intent_blocks_connection(self):
        with patch.object(run,"ready",return_value="pass"),patch.object(run,"save",side_effect=FileExistsError), \
                patch.object(run.route,"keys") as keys,patch.object(run.route.access,"PASSWORD_ENVIRONMENTS",()), \
                patch.object(sys,"argv",["observe","--observe"]):
            with self.assertRaises(FileExistsError):
                run.main()
            keys.assert_not_called()
