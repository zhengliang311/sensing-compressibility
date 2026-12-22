"""Only the split between a normal first copy and the missing t46130 original."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import submit_sensing_v3_sensitivity_check_once_20261213_r1 as ck
import submit_sensing_v3_sensitivity_summary_once_20261213_r1 as panel


class OnlyMissingEEA(TestCase):
    def setUp(self):
        src=dict(predict=dict(task_id="t46122"),evaluate=dict(task_id="t46126"))
        self.intent=dict(task_id="t46130",node="node005",expected=dict(originals=src),observation=dict(started_at=1))
        self.data={
            ck.GAP+"_main.json":dict(main="PASS_COLLECTION_GAP_ONLY"),
            ck.GAP+"_independent.json":dict(independent="PASS_COLLECTION_GAP_ONLY",task_id="t46130",
                node="node005",prediction_task="t46122",evaluation_task="t46126"),
            ck.GAP_REVIEW+"_independent_review.json":dict(independent="PASS",controller=ck.CTRL,summary=panel.CTRL),
            ck.GAP_REVIEW+"_tests.json":dict(main="PASS",python_exit=0),
            ck.path("EEA","readback_intent"):deepcopy(self.intent),
            ck.path("EEA","collect.disposition"):dict(ck.TIMEOUT)}
        st=ExitStack()
        self.addCleanup(st.close)
        st.enter_context(patch.object(ck.c,"read",side_effect=self.data.__getitem__))
        for attr in ("exists","is_file"):
            st.enter_context(patch.object(Path,attr,lambda p:p in self.data))
        st.enter_context(patch.object(ck,"save",side_effect=self.save))
        self.terminal=st.enter_context(patch.object(ck,"original_terminal",
            return_value=({},dict(exit_code=0,finished_at=2),self.intent)))
        self.copy=st.enter_context(patch.object(ck,"copy_original"))

    def save(self,family,key,data):
        p=ck.path(family,key)
        self.assertNotIn(p,self.data)
        self.data[p]=data

    def test_new_identity_only_once(self):
        with self.assertRaises(RuntimeError):
            ck.collect("EEA")
        ck.complete_t46130()
        self.assertEqual(self.copy.call_args.args[-1],"missing_t46130_result")
        self.assertEqual(self.data[ck.path("EEA","missing_t46130_intent")],self.intent)
        with self.assertRaises(RuntimeError):
            ck.complete_t46130()
        self.copy.assert_called_once()
        self.assertEqual(self.data[ck.path("EEA","collect.disposition")],ck.TIMEOUT)

    def test_existing_evidence_blocks(self):
        for key in ("readback_result","first_copy","missing_t46130_result","complete-t46130.disposition"):
            with self.subTest(key=key),patch.dict(self.data,{ck.path("EEA",key):{}}),self.assertRaises(RuntimeError):
                ck.complete_t46130()
        self.terminal.assert_not_called()
        self.copy.assert_not_called()

    def test_changed_launch_or_other_hold(self):
        self.intent["observation"]["started_at"]=3
        with self.assertRaisesRegex(ValueError,"terminal"):
            ck.complete_t46130()
        self.data[ck.path("EEA","collect.disposition")]["error_type"]="ValueError"
        with self.assertRaisesRegex(ValueError,"timeout"):
            ck.complete_t46130()
        self.copy.assert_not_called()

    def test_summary_requires_separate_result_and_disposition(self):
        first=dict(task_id="t46130",node="node005")
        self.save("EEA","missing_t46130_intent",self.intent)
        self.save("EEA","complete-t46130.disposition",first)
        with self.assertRaises(ValueError):
            panel.copy_disposition("EEA",first)
        self.save("EEA","missing_t46130_result",dict(returncode=0))
        self.assertEqual(panel.copy_disposition("EEA",first),first)
        with self.assertRaises(ValueError):
            panel.copy_disposition("TAMU",first)

    def test_normal_sibling_keeps_original_capture(self):
        f="SimBench"
        self.terminal.return_value=({},dict(exit_code=0),dict(task_id="t46131"))
        ck.collect(f)
        self.assertEqual(self.copy.call_args.args[-1],"readback_result")
        self.assertIn(ck.path(f,"readback_intent"),self.data)
        self.save(f,"collect.disposition",dict(task_id="t46131"))
        self.assertEqual(panel.copy_disposition(f,dict(task_id="t46131")),dict(task_id="t46131"))
