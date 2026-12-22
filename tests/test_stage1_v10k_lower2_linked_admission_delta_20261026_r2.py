"""FIRST installed-identity admission deltas; no Session, CLI, or science."""
import ast
from contextlib import ExitStack, redirect_stdout
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LOCAL/"scripts/revision"))
import continue_stage1_v10k_seq18_lower2_fresh_admission_once_20261026_r2 as entry


class FakeSession:
    def __enter__(self):return self
    def __exit__(self,*args):return False


class FirstLinkedAdmissionDelta(unittest.TestCase):
    def invoke(self,mode):
        saved,calls={},[]
        def request(c,session,label,source,*args,node=None):
            calls.append((label,source,node,c["base"]))
            if source==entry.original.TARGET_SOURCE:return dict(existing=[],coordinate_family_complete=True,queue=[])
            if source==entry.original.access.ACCOUNT_BOUND_SOURCE:return dict(node=node,captured_at_epoch=100)
            if source!=entry.RESOURCE_SOURCE:raise AssertionError("no source installation or unrelated request")
            if mode=="failed" and node=="node002":raise RuntimeError("synthetic selected request uncertainty")
            ready=mode=="ready" and node=="node002"
            report=dict(state="LINKED_LOWER2_MEASURED_ADMISSION_READY" if ready else "LINKED_LOWER2_MEASURED_ADMISSION_HELD",
                node=node,uid=1004,gid=1008,run_id=entry.ORIGINAL_RUN,scientific_execution=False,
                installed_members_reinstalled_or_rehashed=False,numeric_idle_pair_count=None)
            if ready:report["facts"]=dict(original_measured_core_and_lock_admission=True)
            else:report["reason"]="fewer than12 live idle complete SMT pairs without explicit pinned peers"
            return report
        def classify(node,rows,facts):
            return dict(eligible=node not in entry.original.RETAINED_UNKNOWN_NODES,exit_items=[],live=[])
        with ExitStack() as stack:
            stack.enter_context(patch.object(entry,"save",side_effect=lambda label,value:saved.setdefault(label,value)))
            stack.enter_context(patch.object(entry.original,"save",side_effect=AssertionError("prepare must not write original actual namespace")))
            stack.enter_context(patch.object(entry.original,"require_unattempted"))
            stack.enter_context(patch.object(entry.original,"request",side_effect=request))
            stack.enter_context(patch.object(entry.original,"reservation_snapshot",return_value=[]))
            stack.enter_context(patch.object(entry.original.admission,"current_records",return_value=[]))
            stack.enter_context(patch.object(entry.original.admission,"classify_node",side_effect=classify))
            stack.enter_context(patch.object(entry.original.access,"passive_account_bound_summary"))
            stack.enter_context(patch.object(entry.original.access,"KeyObservationSession",return_value=FakeSession()))
            stack.enter_context(patch.object(entry.time,"time",return_value=100))
            stack.enter_context(patch.object(entry.subprocess,"Popen",side_effect=AssertionError("prepare must never submit")))
            output=io.StringIO()
            with redirect_stdout(output):code=entry.main(["prepare"])
        return code,saved,calls

    def test_exact_installed_manifest_run_and_original_submission_namespace_python310_ast(self):
        c,manifest=entry.bound_original()
        self.assertEqual(manifest["run_id"],entry.ORIGINAL_RUN)
        self.assertEqual(manifest["interval"],[.96875,.971875])
        self.assertIsNone(manifest["expected_count"])
        self.assertEqual(entry.MEMBERS,[dict(name=entry.original.WORKER,bytes=26148),dict(name="configs/target.json",bytes=6559)])
        linked=entry.result_context(c)
        self.assertEqual(linked["base"],entry.BASE)
        self.assertNotEqual(linked["base"],c["base"])
        self.assertEqual(linked["signature"],c["signature"])
        self.assertEqual(linked["snapshot"],c["snapshot"])
        tree=ast.parse(Path(entry.__file__).read_bytes(),feature_version=(3,10))
        submit=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=="submit")
        old_saves=[node for node in ast.walk(submit) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="save"]
        self.assertTrue(all(isinstance(node.args[0],ast.Name) and node.args[0].id=="c" for node in old_saves))
        self.assertIn("submission_intent",Path(entry.__file__).read_text())
        for source in (Path(entry.__file__).read_bytes(),Path(__file__).read_bytes(),entry.RESOURCE_SOURCE):ast.parse(source,feature_version=(3,10))

    def test_expected_resource_hold_is_successful_entry_with_no_actual_or_install(self):
        code,saved,calls=self.invoke("held")
        self.assertEqual(code,0)
        report=saved["prepare_disposition"]
        self.assertEqual(report["state"],"LINKED_LOWER2_EXPECTED_ADMISSION_HOLD_NO_ACTUAL_SUBMISSION")
        self.assertFalse(report["transport_failure_or_uncertainty"])
        self.assertEqual(report["actual_opportunity"],"UNATTEMPTED")
        self.assertNotIn("prepared",saved)
        self.assertEqual([node for label,source,node,base in calls if source==entry.RESOURCE_SOURCE],["node002","node003","node006"])
        self.assertEqual([label for label,*_ in calls].count("target_after"),1)
        self.assertTrue(all(base==entry.BASE for _,_,_,base in calls))

    def test_ready_reuses_original_command_singleton_and_selected_failure_stops(self):
        code,saved,calls=self.invoke("ready")
        self.assertEqual(code,0)
        prepared=saved["prepared"];c=entry.original.context("seq18_lower2")
        self.assertEqual(prepared["run_id"],entry.ORIGINAL_RUN)
        self.assertEqual(prepared["allowed_nodes"],["node002"])
        self.assertEqual(prepared["command"],entry.original.phase_command(c,entry.ORIGINAL_RUN))
        self.assertEqual(prepared["source_members"],entry.MEMBERS)
        self.assertFalse(prepared["original_prepare_replayed"])
        with patch.object(entry.original,"reservation_snapshot",return_value=[]),patch.object(entry.time,"time",return_value=100):
            argv=entry.original.submission_argv(c,prepared)
        self.assertEqual(argv[argv.index("--signature")+1],c["signature"])
        self.assertEqual(argv[argv.index("--cpu")+1],"12")
        code,saved,calls=self.invoke("failed")
        self.assertEqual(code,2)
        self.assertEqual(saved["prepare_disposition"]["state"],"HOLD_LINKED_LOWER2_FAILED_OR_UNCERTAIN_NO_LATER_REMOTE_OR_CLI")
        self.assertNotIn("prepared",saved)
        self.assertEqual([node for _,source,node,_ in calls if source==entry.RESOURCE_SOURCE],["node002"])
        self.assertNotIn("target_after",[label for label,*_ in calls])


if __name__=="__main__":unittest.main()
