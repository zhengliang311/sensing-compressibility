"""New t46039 verification controls: synthetic identities, no real queue, connection or publication."""
import base64
from contextlib import contextmanager
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from tests.test_stage2_epa_service_storage_20261213_r1 import synthetic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "revision"))
import prepare_submit_stage2_epa_service_storage_once_20261213_r1 as c

TASK = "t91001"


def queue_row():
    return dict(c.descriptor(), id=TASK, est_vram_mb=0, protect_from_auto_eviction=True, skip_launch_staging=True,
                status="done", dispatch_attempt_count=1, started_at=12, submitted_at=8,
                exit_code=0, exit_status_token="test", exit_status_path="/tmp/scheduleurm_exit_"+TASK+"_test",
                log_path="/tmp/sched_"+TASK+".log")


class StorageController(unittest.TestCase):
    def test_first_copy_handoff_and_size_limits(self):
        _, copied, body, bindings = synthetic()
        item = c.source.descriptor(c.source.EPA, c.source.original.worker, "node001")
        receipt = dict(item, state=c.source.SUBMITTED, task_id="t46039", result_sync=False, scientific_acceptance=False)
        with patch.object(c, "read", side_effect=[receipt,copied,copied]), \
             patch.object(c.source.original, "accepted_bindings", return_value=(bindings, b"")), \
             patch.object(Path, "read_bytes", return_value=body):
            request = c.original_request()
        wire, members = c.members(request)
        self.assertLessEqual(len(wire),65536)
        self.assertEqual([m["name"] for m in members], [c.NAME+".py",c.NAME+".json",
                         "verify_"+c.worker.stored.NAME+".py","original.json"])
        rows = json.loads(wire)
        self.assertEqual(json.loads(base64.b64decode(rows[1]["body_b64"])), c.worker.definition())
        self.assertEqual(json.loads(base64.b64decode(rows[3]["body_b64"])), request)
        self.assertEqual(request["expected"],json.loads(body))
        with self.assertRaisesRegex(RuntimeError,"64 KiB"):
            c.members({"field":"x"*33000})

    def test_recorded_project_estimate_not_updated_request(self):
        item = c.descriptor()
        update = dict(kind="ram_learned_project_lower", evidence_scope="project", old_ram_mb=4096,
                      new_ram_mb=512, observed_mb=319, sample_count=121, ts=10)
        row = dict(queue_row(), ram_mb=512, ram_mb_explicit=True, last_resource_estimate_update=update)
        c.check_row(row,item,TASK)
        self.assertEqual((row["ram_mb"], item["ram_mb"]),(512,4096))
        for change in (dict(ram_mb=513),dict(last_resource_estimate_update={}),dict(submitted_at=11),
                       dict(started_at=9), dict(no_auto_requeue=False), dict(allowed_nodes=["node002"])):
            with self.assertRaises(RuntimeError):
                c.check_row(dict(row,**change),item,TASK)
        with self.assertRaises(RuntimeError):
            c.check_row(dict(row,id="t46039"),item,"t46039")

    def test_admission_and_consumed_submission(self):
        inputs = c.worker.required_inputs()
        inventory = c.members(c.worker.original_request(*synthetic()))[1]
        facts = dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY", node="node001", case="two_cases",
                     uid=1004, gid=1008, runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),
                     source_bindings=c.worker.source_bindings_expected(), resource_ready=True, captured_epoch=2,
                     arrays_read=False, scientific_execution=False, capacity_reserved=False,
                     inputs=[dict(role=k,path=v["path"],ready=True) for k,v in inputs.items()])
        session = MagicMock()
        with patch.object(c, "read",return_value=c.prior.retained.prepared(inventory)), \
             patch.object(c.prior,"no_existing") as absent,patch.object(c,"save") as save, \
             patch.object(c.access,"KeyObservationSession",session),patch.object(c.protocol,"keys"), \
             patch.object(c.access.transport,"python_command",return_value="mock") as command, \
             patch.object(c,"retain",return_value=facts):
            c.admit(c.descriptor(),inventory)
            self.assertEqual(absent.call_count,2)
            self.assertEqual([call.args[0] for call in save.call_args_list],["submission_intent","fresh_admission"])
            args = command.call_args.args
            self.assertEqual(args[1],"node001")
            self.assertEqual(json.loads(args[7]),inputs)
            self.assertEqual(args[8],"4096")
            facts["inputs"].pop()
            with self.assertRaisesRegex(RuntimeError,"admission failed"):
                c.admit(c.descriptor(),inventory)
        with patch.object(Path,"exists",return_value=True),patch.object(c,"admit") as admission:
            with self.assertRaisesRegex(RuntimeError,"consumed"):
                c.submit()
            admission.assert_not_called()

    def test_submit_uses_original_cli_contract(self):
        row = queue_row()
        reply = SimpleNamespace(returncode=0,stdout="submitted "+TASK,stderr="")
        with patch.object(c,"original_request",return_value=c.worker.original_request(*synthetic())), \
             patch.object(Path,"exists",return_value=False), patch.object(c,"admit") as admission, \
             patch.object(c.records,"exact_queue_records",return_value={TASK:row}),patch.object(c,"save"), \
             patch.object(c.subprocess,"run",return_value=reply) as submit:
            receipt = c.submit()
            self.assertEqual(submit.call_count,1)
            admission.assert_called_once()
            argv = submit.call_args.args[0]
            self.assertIn("--no-auto-requeue",argv)
            self.assertNotIn("--max-auto-retry",argv)
            self.assertEqual([argv[argv.index(k)+1] for k in ("--cpu","--ram-mb","--allowed-node","--cmd")],
                             ["1","4096","node001",c.descriptor()["cmd"]])
            self.assertEqual(receipt["task_id"],TASK)
            self.assertFalse(receipt["scientific_acceptance"])

    def test_terminal_collection_keeps_both_task_identities(self):
        TASK = "t46047"
        row = queue_row()
        row.update(id=TASK, dispatch_attempt_count=2, remote_pids=[1234],
                   exit_status_path="/tmp/scheduleurm_exit_"+TASK+"_test", log_path="/tmp/sched_"+TASK+".log")
        receipt = dict(c.descriptor(), task_id=TASK, state=c.source.SUBMITTED,
                       result_sync=False, scientific_acceptance=False)
        def original_records(path):
            if str(path).endswith(".receipt.json"):
                return receipt
            if path == "prior":
                return dict(items=[dict(id=TASK,status="queued",placement_attempts=1,
                                        started=None,pids=[],block_reason="no fit")])
            return dict(prior="prior",launch=dict(row,status="running"))
        report = dict(c.worker.specification()["expected_complete"],scheduler_task_id=TASK,node="node001",uid=1004,gid=1008)
        body = json.dumps(report).encode()
        captured = dict(task_id=TASK,node="node001",original_exit_code=0,original_exit_token_matches=True,
                        state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", remote_path=receipt["output"]+"/complete.json",
                        bytes=len(body),data_base64=base64.b64encode(body).decode())
        dest = MagicMock()
        dest.exists.return_value = False
        file = dest.__truediv__.return_value
        @contextmanager
        def exclusive(mode):
            self.assertEqual(mode,"xb")
            with io.BytesIO() as out:
                yield out
                file.read_bytes.return_value = out.getvalue()
        file.open.side_effect = exclusive
        with patch.object(c,"read",side_effect=original_records),patch.object(c,"DEST",dest), \
             patch.object(c.records,"exact_queue_records",return_value={TASK:row}), \
             patch.object(Path,"exists",return_value=False),patch.object(c,"save"), \
             patch.object(c.access,"KeyObservationSession") as session,patch.object(c.protocol,"keys"), \
             patch.object(c.access.transport,"python_command",return_value="mock"), \
             patch.object(c,"retain",return_value=captured):
            row["status"]="running"
            self.assertEqual(c.collect()["state"],c.source.NOT_TERMINAL)
            session.assert_not_called()
            row["status"]="done"
            result = c.collect()
            self.assertEqual((result["task_id"],result["source_task"]),(TASK,"t46039"))
            self.assertFalse(result["scientific_acceptance"])
            self.assertEqual(file.read_bytes.return_value,body)
            self.assertEqual(session.call_count,1)
            dest.mkdir.assert_called_once_with(parents=True,exist_ok=False)
