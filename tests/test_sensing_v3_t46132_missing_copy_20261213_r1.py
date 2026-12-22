"""Two distinct missing reads, never two tickets for the same held-out pair."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts/revision"))
import submit_sensing_v3_sensitivity_check_once_20261213_r1 as ck
import submit_sensing_v3_sensitivity_summary_once_20261213_r1 as panel


class TwoMissingPairs(TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.files={}
        for task,f,node,pred,score,reason in (
                ("t46132","TAMU","node001","t46119","t46128","EOFError"),
                ("t46130","EEA","node005","t46122","t46126","TimeoutError")):
            hold,review=ck.MISSING[task][4:6]
            self.files[hold+"_main.json"]=dict(main="PASS_COLLECTION_GAP_ONLY")
            self.files[hold+"_independent.json"]=dict(independent="PASS_COLLECTION_GAP_ONLY",
                task_id=task,node=node,prediction_task=pred,evaluation_task=score)
            self.files[review+"_independent_review.json"]=dict(independent="PASS",controller=ck.CTRL,summary=panel.CTRL)
            self.files[review+"_tests.json"]=dict(main="PASS",python_exit=0)
            self.files[ck.path(f,"collect.disposition")]=dict(error="",error_type=reason,
                state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY")
            src=dict(predict=dict(task_id=pred),evaluate=dict(task_id=score))
            self.files[ck.path(f,"readback_intent")]=dict(task_id=task,node=node,
                expected=dict(originals=src),observation=dict(started_at=1))
        stack.enter_context(patch.object(ck.c,"read",side_effect=self.files.__getitem__))
        for test in ("exists","is_file"):
            stack.enter_context(patch.object(Path,test,lambda p:p in self.files))
        stack.enter_context(patch.object(ck,"save",side_effect=self.save))
        self.terminal=stack.enter_context(patch.object(ck,"original_terminal",side_effect=self.fresh))
        self.copy=stack.enter_context(patch.object(ck,"copy_original",side_effect=self.capture))

    def fresh(self,family):
        return {},dict(exit_code=0,finished_at=2),deepcopy(self.files[ck.path(family,"readback_intent")])

    def save(self,f,k,v):
        self.assertNotIn(ck.path(f,k),self.files)
        self.files[ck.path(f,k)]=v

    def capture(self,f,dest,item,row,intent,label):
        self.assertEqual(dest.name,f)
        self.assertEqual(self.files[ck.path(f,"missing_"+intent["task_id"]+"_intent")],intent)
        self.save(f,label,dict(returncode=0))
        return dict(task_id=intent["task_id"],node=intent["node"])

    def test_original_pair_after_other_gap_and_panel_join(self):
        with self.assertRaisesRegex(RuntimeError,"consumed"):
            ck.collect("TAMU")
        a=ck.complete_missing("t46132")
        b=ck.complete_t46130()
        self.assertEqual([c.args[-1] for c in self.copy.call_args_list],
                         ["missing_t46132_result","missing_t46130_result"])
        self.save("TAMU","complete-t46132.disposition",a)
        self.save("EEA","complete-t46130.disposition",b)
        self.assertEqual(panel.copy_disposition("TAMU",a),a)
        self.assertEqual(panel.copy_disposition("EEA",b),b)
        with self.assertRaises(ValueError):
            panel.copy_disposition("EEA",a)
        with self.assertRaises(RuntimeError):
            ck.complete_missing("t46132")
        self.assertEqual(self.copy.call_count,2)

    def test_timeout_or_eea_review_not_transferable(self):
        with patch.dict(self.files,{ck.path("TAMU","collect.disposition"):ck.TIMEOUT}),self.assertRaises(ValueError):
            ck.complete_missing("t46132")
        self.files[ck.MISSING["t46132"][4]+"_independent.json"]=self.files[ck.GAP+"_independent.json"]
        with self.assertRaises(ValueError):
            ck.complete_missing("t46132")
        self.terminal.assert_not_called()

    def test_eof_after_response_or_existing_original_blocks(self):
        for p in (ck.path("TAMU","readback_result"),ck.path("TAMU","first_copy"),
                  ck.c.LOCAL/(ck.BASE+"_originals")/"TAMU",ck.path("TAMU","missing_t46132_intent")):
            with self.subTest(p=p),patch.dict(self.files,{p:{}}),self.assertRaises(RuntimeError):
                ck.complete_missing("t46132")
        self.terminal.assert_not_called()

    def test_rebind_rejects_other_score_or_launch(self):
        orig=self.files[ck.path("TAMU","readback_intent")]
        orig["expected"]["originals"]["evaluate"]["task_id"]="t46126"
        with self.assertRaises(ValueError):
            ck.complete_missing("t46132")
        self.terminal.side_effect=None
        self.terminal.return_value=self.fresh("EEA")
        with self.assertRaises(ValueError):
            ck.complete_missing("t46132")
        self.copy.assert_not_called()
