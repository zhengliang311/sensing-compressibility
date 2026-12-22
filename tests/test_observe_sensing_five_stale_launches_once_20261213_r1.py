"""Only synthetic launch data, memory files and a mock session."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import observe_sensing_five_stale_launches_once_20261213_r1 as observer
from tests.test_sensing_five_launch_estimates_20261213_r1 import launched


class Stale(unittest.TestCase):
    def test_original_timeout_only(self):
        case, task, item, row = next(launched())
        obs = observer.control.read(observer.LAUNCHES)["tasks"][0]
        row.update(remote_pids=obs["pids"], exit_status_token="sample",
                   exit_status_path="/tmp/scheduleurm_exit_"+task+"_example")
        receipt = dict(item, state=observer.control.SUBMITTED, task_id=task, result_sync=False,
                       scientific_acceptance=False)
        def allowed(r, age):
            return observer.pending(obs,r,receipt,item,row["started_at"]+age)
        self.assertFalse(allowed(row,3599))
        self.assertTrue(allowed(row,3601))
        self.assertFalse(allowed(dict(row,status="done",exit_code=0),3601))
        self.assertFalse(allowed(dict(row,terminal_transition_deferred=True,
                                      backend_finished_at=1,exit_code=0),3601))
        with self.assertRaises(RuntimeError):
            allowed(dict(row,remote_pids=[123]),3601)

    def test_only_exit_opened(self):
        def remote(body):
            with patch("builtins.open", return_value=io.BytesIO(body)) as opened, \
                 patch.object(sys,"argv",["-","node001","t46039","51","exit","sample","case/complete.json"]), \
                 patch.object(socket,"gethostname",return_value="node001"), \
                 patch.object(os,"getuid",create=True,return_value=1004), \
                 patch.object(os,"getgid",create=True,return_value=1008), \
                 patch.object(os.path,"isdir",return_value=False), \
                 patch.object(Path,"stat",return_value=MagicMock(st_size=1234)), redirect_stdout(io.StringIO()) as out:
                exec(observer.SOURCE,{})
                opened.assert_called_once_with("exit","rb")
                return json.loads(out.getvalue())
        data = remote(b"0\t1234\tsample\n")
        self.assertEqual((data["exit_code"],data["summary_bytes"],data["token_matches"]),(0,1234,True))
        with self.assertRaises(RuntimeError):
            remote(b"0\t1234\twrong\n")

    def test_first_failed_reply_ends_session(self):
        c = observer.control
        mock_session = MagicMock()
        node = mock_session.return_value.__enter__.return_value.node
        node.return_value = MagicMock(returncode=1, stdout="", stderr="error")
        obs = c.read(observer.LAUNCHES)
        rows = {key:dict(exit_status_token="sample",exit_status_path="path") for key in observer.CASES}
        review = dict(independent="PASS", observer="scripts/revision/"+Path(observer.__file__).name)
        with patch.object(c,"read",side_effect=lambda p:obs if p==observer.LAUNCHES else review), \
             patch.object(c,"require_reviews"),patch.object(c,"descriptor"),patch.object(c,"save") as save, \
             patch.object(c.records,"exact_queue_records",return_value=rows), \
             patch.object(c.access,"KeyObservationSession",mock_session),patch.object(c.protocol,"keys"), \
             patch.object(observer,"pending",return_value=True),patch.object(Path,"exists",return_value=False):
            with self.assertRaisesRegex(RuntimeError,"selected request incomplete"):
                observer.observe()
            self.assertEqual(node.call_count,1)
            self.assertEqual([call.args[1] for call in save.call_args_list],["stale_intent","stale_metadata"])
