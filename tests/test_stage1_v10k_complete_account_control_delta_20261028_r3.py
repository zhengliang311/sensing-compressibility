"""FIRST three new control deltas; RAM Results/install streams, never remote/CLI/science."""
import ast
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LOCAL/"scripts/revision"))
import continue_stage1_v10k_seq18_lower2_complete_account_once_20261028_r3 as lower
import prepare_submit_stage1_v10k_three_rights_complete_account_once_20261028_r3 as rights


class RamSession:
    selected_gateway="GPU2"
    def __enter__(self):return self
    def __exit__(self,*args):return False


class RamInstallationSession(RamSession):
    def __init__(self):self.hpc=self;self.wire=None;self.install_calls=0
    def exec_command(self,command,timeout):
        self.install_calls+=1
        def write(body):self.wire=body
        def result(bound):
            members=[dict(name=row["name"],bytes=row["bytes"]) for row in json.loads(self.wire)]
            return json.dumps(dict(state="NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY",members=members,
                first_copy_bytes_compared=True,scientific_execution=False)).encode()
        channel=SimpleNamespace(shutdown_write=lambda:None,recv_exit_status=lambda:0)
        return (SimpleNamespace(write=write,flush=lambda:None,close=lambda:None,channel=channel),
            SimpleNamespace(read=result,channel=channel),SimpleNamespace(read=lambda bound:b""))


class FirstCompleteAccountControlDelta(unittest.TestCase):
    def test_new_account_512k_retains_result_before_parse_and_stops_bad_reply(self):
        retained=[];calls=[]
        body=json.dumps(dict(observation_complete=True,padding="a"*300000))
        reply=SimpleNamespace(returncode=0,stdout=body,stderr="")
        session=RamSession()
        def node(name,command,timeout):calls.append((name,timeout));return reply
        session.node=node
        with patch.object(lower.original.access.transport,"python_command",return_value="RAM_ONLY"),patch.object(
                lower.original,"save",side_effect=lambda c,label,value:retained.append((c,label,value))):
            result=lower.request(dict(base="new_RAM"),session,"account_node001",lower.ACCOUNT_SOURCE,"node001","-1",node="node001")
            self.assertTrue(result["observation_complete"])
            self.assertGreater(len(retained[0][2]["stdout"].encode()),262144)
            self.assertEqual((lower.ACCOUNT_STDOUT_LIMIT,calls), (524288,[("node001",60)]))
            reply=SimpleNamespace(returncode=2,stdout="not JSON",stderr="")
            with patch.object(lower.json,"loads",side_effect=AssertionError("failed Result must not be parsed")):
                with self.assertRaisesRegex(RuntimeError,"no later remote or CLI or replay"):
                    lower.request(dict(base="new_RAM"),session,"failed_account",lower.ACCOUNT_SOURCE,node="node001")
            self.assertEqual(retained[-1][2]["returncode"],2)
            reply=SimpleNamespace(returncode=0,stdout='"'+"a"*524288+'"',stderr="")
            with self.assertRaisesRegex(RuntimeError,"incomplete"):
                lower.request(dict(base="new_RAM"),session,"oversized_account",lower.ACCOUNT_SOURCE,node="node001")
            self.assertEqual(len(retained),3)
            self.assertGreater(len(retained[-1][2]["stdout"].encode()),524288)

    def test_lower_linked_reuses_run_no_install_actual_namespace_and_failure_stop_cleanup(self):
        c=lower.original.context("seq18_lower2")
        def invoke(mode):
            saved,calls={},[]
            def request(context,session,label,source,*args,node=None):
                calls.append((label,source,node,context["base"]))
                if source==lower.original.TARGET_SOURCE:return dict(existing=[],coordinate_family_complete=True,queue=[])
                if source==lower.ACCOUNT_SOURCE:
                    if mode=="failed" and node=="node001":raise RuntimeError("RAM selected request incomplete")
                    return dict(node=node,captured_at_epoch=100)
                self.assertEqual(source,lower.RESOURCE_SOURCE)
                report=dict(state="LINKED_LOWER2_MEASURED_ADMISSION_READY",node=node,uid=1004,gid=1008,
                    run_id=lower.ORIGINAL_RUN,scientific_execution=False,installed_members_reinstalled_or_rehashed=False,facts={})
                return report
            with ExitStack() as stack:
                stack.enter_context(patch.object(lower,"bound_original",return_value=(c,dict(run_id=lower.ORIGINAL_RUN))))
                stack.enter_context(patch.object(lower,"save",side_effect=lambda label,value:saved.setdefault(label,value)))
                stack.enter_context(patch.object(lower,"request",side_effect=request))
                stack.enter_context(patch.object(lower.original,"save",side_effect=AssertionError("linked prepare must not write original actual namespace")))
                stack.enter_context(patch.object(lower.original,"prepare",side_effect=AssertionError("retired prepare must not execute")))
                stack.enter_context(patch.object(lower.original,"require_unattempted"))
                stack.enter_context(patch.object(lower.original,"reservation_snapshot",return_value=[dict(node="node002")]))
                stack.enter_context(patch.object(lower.original.admission,"current_records",return_value=[]))
                stack.enter_context(patch.object(lower.original.admission,"classify_node",side_effect=lambda node,rows,facts:
                    dict(eligible=node not in lower.original.RETAINED_UNKNOWN_NODES,exit_items=[])))
                stack.enter_context(patch.object(lower.original.access,"passive_account_bound_summary"))
                stack.enter_context(patch.object(lower.original.access,"KeyObservationSession",return_value=RamSession()))
                stack.enter_context(patch.object(lower.time,"time",return_value=100))
                stack.enter_context(patch.object(lower.subprocess,"Popen",side_effect=AssertionError("prepare must not CLI submit")))
                stack.enter_context(patch.dict(lower.os.environ,{key:"RAM_ONLY" for key in lower.original.access.PASSWORD_ENVIRONMENTS}))
                with redirect_stdout(io.StringIO()):code=lower.main(["prepare"])
                self.assertTrue(all(key not in lower.os.environ for key in lower.original.access.PASSWORD_ENVIRONMENTS))
            return code,saved,calls
        code,saved,calls=invoke("ready")
        self.assertEqual(code,0)
        prepared=saved["prepared"]
        self.assertEqual((prepared["run_id"],prepared["source_members"],prepared["allowed_nodes"]),(lower.ORIGINAL_RUN,lower.MEMBERS,["node003"]))
        self.assertEqual(prepared["command"],lower.original.phase_command(c,lower.ORIGINAL_RUN))
        self.assertEqual(prepared["complete_account_source_scope"],lower.ACCOUNT_SCOPE)
        self.assertFalse(saved["preparation_intent"]["new_installation"])
        self.assertEqual([node for _,source,node,_ in calls if source==lower.ACCOUNT_SOURCE],list(lower.original.NODES))
        self.assertEqual([node for _,source,node,_ in calls if source==lower.RESOURCE_SOURCE],["node003","node006"])
        self.assertTrue(all(base==lower.BASE for *_,base in calls))
        code,saved,calls=invoke("failed")
        self.assertEqual(code,2)
        self.assertNotIn("prepared",saved)
        self.assertEqual([label for label,*_ in calls],["target_before","account_node001"])
        with patch.object(lower.original,"validate_local_target"),patch.object(lower.original,"require_release_order") as order,patch.object(
                lower.original,"require_unattempted") as unattempted,patch.object(lower.original,"submission_argv",side_effect=RuntimeError("RAM fresh reservation hold")),patch.object(
                lower.original,"save",side_effect=AssertionError("hold precedes actual intent")):
            with self.assertRaisesRegex(RuntimeError,"RAM fresh reservation hold"):
                lower.submit_prepared(c,prepared,"new_r3.prepared.json")
            order.assert_called_once_with(c);unattempted.assert_called_once_with(c)
        tree=ast.parse(Path(lower.__file__).read_bytes(),feature_version=(3,10))
        helper=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=="submit_prepared")
        old_saves=[node for node in ast.walk(helper) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="save"]
        self.assertTrue(old_saves)
        self.assertTrue(all(isinstance(node.args[0],ast.Name) and node.args[0].id=="c" for node in old_saves))

    def test_three_original_rights_release_order_single_first_install_and_same_actual_slot(self):
        self.assertEqual(rights.RIGHTS,("seq14_right","seq16_right","seq20_right"))
        for key in rights.RIGHTS:self.assertEqual(rights.context(key),lower.original.context(key))
        with self.assertRaises(RuntimeError):rights.context("seq18_lower2")
        c=rights.context("seq16_right")
        with patch.object(rights.original,"validate_local_target",return_value={}),patch.object(
                rights.original,"load",side_effect=FileNotFoundError("RAM prior14 receipt absent")),patch.object(
                rights.original,"save",side_effect=AssertionError("out-of-order must not consume prepare")),patch.object(
                rights.original.access,"KeyObservationSession",side_effect=AssertionError("out-of-order must not open Session")):
            with self.assertRaises(FileNotFoundError):rights.prepare(c)
        c=rights.context("seq14_right");saved={};calls=[];session=RamInstallationSession()
        def save(context,label,value):
            self.assertEqual(context,c);self.assertNotIn(label,saved);saved[label]=value
        def request(context,selected,label,source,*args,node=None):
            self.assertIs(selected,session);self.assertEqual(context,c);calls.append((label,source,node))
            if source==rights.original.TARGET_SOURCE:return dict(existing=[],coordinate_family_complete=True,queue=[])
            if source==lower.ACCOUNT_SOURCE:return dict(node=node,captured_at_epoch=100)
            self.assertEqual(source,rights.original.NODE_SOURCE)
            state="NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY" if node=="node002" else "NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED"
            return dict(state=state,node=node,dependencies_visible=True,scientific_execution=False,accepted_assets_rehashed=False,facts={})
        with ExitStack() as stack:
            stack.enter_context(patch.object(rights.original,"validate_local_target",return_value={}))
            stack.enter_context(patch.object(rights.original,"require_unattempted"))
            stack.enter_context(patch.object(rights.original,"save",side_effect=save))
            stack.enter_context(patch.object(rights.original,"prepare",side_effect=AssertionError("old prepare entry must not execute")))
            stack.enter_context(patch.object(lower,"request",side_effect=request))
            stack.enter_context(patch.object(rights.original,"reservation_snapshot",return_value=[]))
            stack.enter_context(patch.object(rights.original.admission,"current_records",return_value=[]))
            stack.enter_context(patch.object(rights.original.admission,"classify_node",side_effect=lambda node,rows,facts:
                dict(eligible=node not in rights.original.RETAINED_UNKNOWN_NODES,exit_items=[])))
            stack.enter_context(patch.object(rights.original.access,"passive_account_bound_summary"))
            stack.enter_context(patch.object(rights.original.access,"KeyObservationSession",return_value=session))
            stack.enter_context(patch.object(rights.time,"time",return_value=100))
            stack.enter_context(patch.object(rights.time,"strftime",return_value="20261028T000000Z"))
            stack.enter_context(patch.object(rights.ast,"parse"))
            prepared=rights.prepare(c)
        self.assertEqual(session.install_calls,1)
        self.assertEqual([row["name"] for row in json.loads(session.wire)],[rights.original.WORKER,"configs/target.json"])
        self.assertEqual(prepared["allowed_nodes"],["node002"])
        self.assertIsNone(prepared["expected_count"])
        self.assertEqual(prepared["command"],rights.original.phase_command(c,prepared["run_id"]))
        self.assertEqual(prepared["signature"],c["signature"])
        self.assertFalse(saved["preparation_intent"]["original_prepare_called"])
        self.assertEqual([node for _,source,node in calls if source==lower.ACCOUNT_SOURCE],list(rights.original.NODES))
        with patch.object(rights.original,"validate_local_target",return_value={}),patch.object(rights.original,"require_unattempted"),patch.object(
                rights.Path,"exists",return_value=True),patch.object(rights.original,"save",side_effect=AssertionError("consumed prepare must not be overwritten")):
            with self.assertRaisesRegex(RuntimeError,"preparation consumed"):
                rights.prepare(c)
        with patch.object(rights.original,"load",return_value=prepared),patch.object(lower,"submit_prepared",return_value={}) as actual:
            rights.submit(c)
        actual.assert_called_once_with(c,prepared,str(c["base"].relative_to(rights.original.LOCAL)).replace("\\","/")+".prepared.json")
        for path in (Path(lower.__file__),Path(rights.__file__),Path(__file__)):
            ast.parse(path.read_bytes(),feature_version=(3,10))


if __name__=="__main__":unittest.main()
