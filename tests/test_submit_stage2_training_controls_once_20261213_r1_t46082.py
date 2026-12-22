"""t46082 only: retained small metadata, simulated terminal row, no live connection."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

W,G=c.remaining,"physical_only_QR_k0103"


class MissingEEA103(unittest.TestCase):
    def setUp(self):
        self.intent=c.read(c.path(W,G,"readback_intent"))
        read=c.read
        def local(p):
            if "_t46082_independent_review" in str(p):
                return dict(controller=c.CTRL,independent="PASS")
            if "_t46082_tests" in str(p):
                return dict(controller=c.CTRL,main="PASS",python_exit=0)
            return read(p)
        exists=Path.exists
        def initial(p):
            if p.name.startswith(W.NAME+"."+G+".") and p.suffix==".json":
                return p==c.path(W,G,"readback_intent")
            return False if p.name==G and p.parent.name==W.CASE else exists(p)
        for mock in (patch.object(c,"read",side_effect=local),patch.object(Path,"exists",initial)):
            mock.start()
            self.addCleanup(mock.stop)
        self.row=dict(status="done",node="node003",started_at=self.intent["observation"]["started_at"],
                      exit_code=0,exit_status_token="fixture",exit_status_path="/tmp/scheduleurm_exit_t46082_fixture",
                      log_path="/tmp/sched_t46082.log")

    def test_missing_only_original_consumed(self):
        self.assertEqual(c.missing_t46082(W,G,Mock(exists=lambda:False)),self.intent)
        with self.assertRaises(RuntimeError):
            c.collect(W,G)
        with self.assertRaises(ValueError):
            c.missing_t46082(W,"physical_only_QR_k0102",None)
        with self.assertRaises(RuntimeError):
            c.missing_t46082(W,G,Mock(exists=lambda:True))
        exists=Path.exists
        for label in ("readback_result","first_copy","missing_t46082_intent","missing_t46082_result"):
            with patch.object(Path,"exists",lambda p:p==c.path(W,G,label) or exists(p)):
                with self.assertRaises(RuntimeError):
                    c.missing_t46082(W,G,Mock(exists=lambda:False))

    def test_changed_launch_never_opens_session(self):
        changed=dict(self.intent["observation"],started_at=self.row["started_at"]+1)
        with patch.object(c.records,"exact_queue_records",return_value={"t46082":self.row}), \
                patch.object(c,"match",return_value=changed),patch.object(c,"save") as save, \
                patch.object(c.access,"KeyObservationSession") as session:
            with self.assertRaisesRegex(ValueError,"terminal identity"):
                c.collect(W,G,missing_only_t46082=True)
            save.assert_not_called()
            session.assert_not_called()

    def test_only_new_intent_consumed_on_connection_error(self):
        with patch.object(c.records,"exact_queue_records",return_value={"t46082":self.row}), \
                patch.object(c,"match",return_value=self.intent["observation"]),patch.object(c,"save") as save, \
                patch.object(c.c.protocol,"keys",return_value={}), \
                patch.object(c.access,"KeyObservationSession",side_effect=TimeoutError) as session:
            with self.assertRaises(TimeoutError):
                c.collect(W,G,missing_only_t46082=True)
            session.assert_called_once()
            save.assert_called_once_with(W,G,"missing_t46082_intent",self.intent)


if __name__=="__main__":
    unittest.main()
