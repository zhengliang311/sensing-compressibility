"""Missing t46071 readback: local records only; no live queue or connection."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

W,G=c.sim_degree,"physical_degree"


class InterruptedCollection(unittest.TestCase):
    def setUp(self):
        self.intent=c.read(c.path(W,G,"readback_intent"))
        read=c.read
        def local(path):
            if "_t46071_independent_review" in str(path):
                return dict(controller=c.CTRL,independent="PASS")
            if "_t46071_tests" in str(path):
                return dict(controller=c.CTRL,main="PASS",python_exit=0)
            return read(path)
        r=patch.object(c,"read",side_effect=local)
        r.start()
        self.addCleanup(r.stop)
        exists=Path.exists
        def at_interruption(p):
            if p.name.startswith(W.NAME+"."+G+".") and p.suffix==".json":
                return p==c.path(W,G,"readback_intent")
            if p.name==G and p.parent.name==W.CASE:
                return False
            return exists(p)
        state=patch.object(Path,"exists",at_interruption)
        state.start()
        self.addCleanup(state.stop)

    def test_same_target_only_and_consumed_original(self):
        self.assertEqual(c.missing_t46071(W,G,Mock(exists=lambda:False)),self.intent)
        with self.assertRaises(RuntimeError):
            c.collect(W,G)
        with self.assertRaises(ValueError):
            c.missing_t46071(c.remaining,G,None)
        with self.assertRaises(RuntimeError):
            c.missing_t46071(W,G,Mock(exists=lambda:True))

    def test_stop_if_result_or_read_intent_exists(self):
        exists=Path.exists
        for suffix in ("readback_result","missing_t46071_intent","first_copy"):
            with patch.object(Path,"exists",lambda p:p.name.endswith("."+suffix+".json") or exists(p)):
                with self.assertRaises(RuntimeError):
                    c.missing_t46071(W,G,Mock(exists=lambda:False))

    def test_original_terminal_required_before_new_intent(self):
        row=dict(status="done",node="node005",started_at=1,exit_code=0,exit_status_token="synthetic",
                 exit_status_path="/tmp/scheduleurm_exit_t46071_fake",log_path="/tmp/sched_t46071.log")
        altered=deepcopy(self.intent["observation"])
        altered["started_at"]+=1
        with patch.object(c.records,"exact_queue_records",return_value={"t46071":row}), \
                patch.object(c,"match",return_value=altered),patch.object(c,"save") as save, \
                patch.object(c.access,"KeyObservationSession") as session:
            with self.assertRaisesRegex(ValueError,"terminal identity"):
                c.collect(W,G,missing_only_t46071=True)
            session.assert_not_called()
            save.assert_not_called()

    def test_one_attempt_even_when_connection_fails(self):
        row=dict(status="done",node="node005",started_at=self.intent["observation"]["started_at"],exit_code=0,
                 exit_status_token="synthetic",exit_status_path="/tmp/scheduleurm_exit_t46071_fake",
                 log_path="/tmp/sched_t46071.log")
        with patch.object(c.records,"exact_queue_records",return_value={"t46071":row}), \
                patch.object(c,"match",return_value=self.intent["observation"]),patch.object(c,"save") as save, \
                patch.object(c.c.protocol,"keys",return_value={}), \
                patch.object(c.access,"KeyObservationSession",side_effect=TimeoutError) as session:
            with self.assertRaises(TimeoutError):
                c.collect(W,G,missing_only_t46071=True)
            session.assert_called_once()
            save.assert_called_once_with(W,G,"missing_t46071_intent",self.intent)
