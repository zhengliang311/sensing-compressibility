"""Only local pre-admission metadata and intercepted operations."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

w,g,n = c.remaining,"spatial_coverage_k0129","node003"


class Continuation(unittest.TestCase):
    def test_only_this_group_node_and_before_visibility(self):
        item=c.descriptor(w,g,n)
        for args in [(w,"physical_only_QR_k0129",n),(w,g,"node002"),(c.sim_degree,g,n)]:
            with self.assertRaisesRegex(ValueError,"original EEA"):
                c.require_spatial_129_gap(*args,item)
        for suffix in ("visibility","fresh_admission","submission_result","receipt","continue_spatial_129_intent"):
            original_exists=Path.exists
            def exists(path):
                return path==c.path(w,g,suffix) or original_exists(path)
            with patch.object(Path,"exists",exists),self.assertRaisesRegex(RuntimeError,"pre-admission gap"):
                c.require_spatial_129_gap(w,g,n,item)

    def test_missing_decision_or_changed_command(self):
        item=c.descriptor(w,g,n)
        with self.assertRaisesRegex(RuntimeError,"pre-admission gap"):
            c.require_spatial_129_gap(w,g,n,dict(item,cmd=item["cmd"]+" changed"))
        original=c.read
        def read(path):
            r=original(path)
            return dict(r,independent="HOLD") if "k0129_gap_independent" in str(path) else r
        with patch.object(c,"read",side_effect=read),self.assertRaisesRegex(ValueError,"both original"):
            c.require_spatial_129_gap(w,g,n,item)

    def test_original_stays_consumed_and_new_intent_precedes_check(self):
        item=c.descriptor(w,g,n)
        original=c.read
        def read(path):
            if "_continue_spatial_129_" in str(path):
                return dict(independent="PASS",controller=c.CTRL,main="PASS",python_exit=0)
            return original(path)
        events=[]
        def stop(*_):
            events.append("admission")
            raise TimeoutError()
        with patch.object(c,"read",side_effect=read),patch.object(c,"save",side_effect=lambda w,g,k,v:events.append(k)), \
             patch.object(c.prior,"no_existing",side_effect=lambda x:events.append(("absence",x))), \
             patch.object(c.c.protocol,"keys",return_value={}),patch.object(c.access,"KeyObservationSession",side_effect=stop), \
             patch.object(c.subprocess,"run",side_effect=AssertionError):
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                c.submit(w,g,n)
            self.assertFalse(events)
            with self.assertRaises(TimeoutError):
                c.submit(w,g,n,continue_spatial_129=True)
            self.assertEqual(events,[("absence",item),"continue_spatial_129_intent","admission"])
