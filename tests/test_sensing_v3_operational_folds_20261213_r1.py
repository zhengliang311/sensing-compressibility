"""Synthetic deployment and prediction-only V3 work orders. No live sessions or queues."""
import base64
from contextlib import ExitStack, contextmanager
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_sensing_v3_operational_folds_once_20261213_r1 as c
from tests.test_sensing_v3_fold_visibility_20261213_r1 import setup, simulate


def synthetic_records():
    packet, prepared, _ = setup("EPA")
    main = dict(main=c.ACCEPT,independent=c.ACCEPT,independent_record=c.INDEPENDENT,
                training_inputs="configs/"+c.worker.TRAIN,cases=packet["cases"])
    independent = dict(independent="PASS",panel="operational",cases={})
    for case, row in packet["cases"].items():
        x = row["features"]
        independent["cases"][case] = dict(x,task_id=row["task_id"],fit_task=row["fit_task"],original_exit_code=0,
                                        independent=c.ACCEPT,ratio=x["covariance_effective_rank_ratio"])
    return main, independent, prepared


def queue_row(item, **kwargs):
    row = dict(item,id="t99999",status="done",node=item["node"],dispatch_attempt_count=3,
               protect_from_auto_eviction=True,skip_launch_staging=True,est_vram_mb=0,
               submitted_at=1,started_at=2,finished_at=3,exit_code=0,exit_status_token="mock",
               exit_status_path="/tmp/scheduleurm_exit_t99999_mock",log_path="/tmp/sched_t99999.log")
    return dict(row,**kwargs)


class Controller(unittest.TestCase):
    def setUp(self):
        self.main, self.independent, self.prepared = synthetic_records()
        self.packet = c.bind(self.main,self.independent)
        self.item = c.descriptor("EPA","node002")
        self.receipt = dict(self.item,state=c.original.SUBMITTED,task_id="t99999",result_sync=False,scientific_acceptance=False)

    def test_joint_acceptance(self):
        for case,task in c.delivery.TASKS.items():
            row = self.packet["cases"][case]
            self.assertEqual((row["task_id"],row["main_record"],row["independent_record"]),(task,c.MAIN,c.INDEPENDENT))
        other = self.independent["cases"]["epa_88101_L1"]
        other["task_id"] = "t99999"
        with self.assertRaises(ValueError):
            c.bind(self.main,self.independent)
        other["task_id"] = "t46040"
        other["ratio"] += 0.1
        with self.assertRaises(ValueError):
            c.bind(self.main,self.independent)

    def test_three_predictions_and_no_scoring(self):
        items = [c.descriptor(f,"node002") for f in c.FAMILIES]
        self.assertEqual(len({i["signature"] for i in items}),3)
        self.assertEqual(len({i["output"] for i in items}),3)
        for item in items:
            args = c.arguments(item)
            self.assertIn("--no-auto-requeue",args)
            self.assertEqual(args[args.index("--ram-mb")+1],"4096")
            self.assertTrue(item["cmd"].endswith("--family "+item["family"]+" --phase predict"))
            self.assertTrue(all(c.worker.route.predict.GRID[k].family!=item["family"] for k in item["spec"]["response_inputs"]))
        with self.assertRaises(ValueError):
            c.descriptor("TAMU","node002")

    def test_original_task_and_estimate(self):
        event = dict(kind="ram_learned_project_lower",evidence_scope="project",old_ram_mb=4096,new_ram_mb=512,
                     observed_mb=319,sample_count=121,ts=1.5)
        row = queue_row(self.item,ram_mb_explicit=True,ram_mb=512,last_resource_estimate_update=event)
        result = c.match(row,self.item,"t99999")
        self.assertEqual(result["dispatch_attempt_count"],3)
        self.assertEqual((result["submitted_ram_mb"],result["queue_ram_mb"]),(4096,512))
        queued = dict(row,status="queued",node=None,started_at=None,finished_at=None,exit_code=None,
                      ram_mb=768,last_resource_estimate_update=dict(event,new_ram_mb=768))
        self.assertEqual(c.match(queued,self.item,"t99999")["queue_ram_mb"],768)
        for change in (dict(last_resource_estimate_update=None),dict(last_resource_estimate_update=dict(event,ts=3)),
                       dict(node="node005"),dict(cmd="other"),dict(no_auto_requeue=False)):
            with self.assertRaises(RuntimeError):
                c.match(dict(row,**change),self.item,"t99999")

    def test_closed_on_prior_attempt(self):
        with patch.object(c.access,"KeyObservationSession") as session, patch.object(Path,"exists",return_value=True):
            for call,args in ((c.install,()),(c.submit,("EPA","node002")),(c.collect,("EPA",))):
                with self.assertRaises(RuntimeError):
                    call(self.packet,*args)
            session.assert_not_called()

    def mock_transport(self, stack):
        session = MagicMock()
        stack.enter_context(patch.object(c.access,"KeyObservationSession",return_value=session))
        stack.enter_context(patch.object(c.protocol,"keys"))
        stack.enter_context(patch.object(c,"save"))
        stack.enter_context(patch.object(Path,"exists",return_value=False))
        return session.__enter__.return_value

    def test_install_exact_members(self):
        _, self.prepared["members"] = c.delivery.pack(self.packet)
        with ExitStack() as stack:
            session = self.mock_transport(stack)
            stdin,stdout,stderr = MagicMock(),MagicMock(),MagicMock()
            stdout.read.return_value = json.dumps(self.prepared).encode()
            stdout.channel.recv_exit_status.return_value = 0
            stderr.read.return_value = b""
            session.hpc.exec_command.return_value = stdin,stdout,stderr
            self.assertEqual(c.install(self.packet),self.prepared)
            self.assertEqual(len(self.prepared["members"]),8)
            stdin.write.assert_called_once_with(c.delivery.pack(self.packet)[0])
            session.hpc.exec_command.assert_called_once()

    def test_mock_admission_to_submission(self):
        _, self.prepared["members"] = c.delivery.pack(self.packet)
        q = c.visibility.request("node001",self.packet,self.prepared,"EPA","predict")
        item = c.descriptor("EPA","node001")
        facts = simulate(q)
        with ExitStack() as stack:
            session = self.mock_transport(stack)
            prior = c.read
            stack.enter_context(patch.object(c,"read",side_effect=lambda p:self.prepared if p==c.path(c.SOURCE,"prepared") else prior(p)))
            checks = stack.enter_context(patch.object(c.original.prior,"no_existing"))
            stack.enter_context(patch.object(c.records,"exact_queue_records",return_value={"t99999":queue_row(item)}))
            cli = stack.enter_context(patch.object(c.subprocess,"run",return_value=SimpleNamespace(
                returncode=0,stdout="submitted t99999",stderr="")))
            session.node.return_value = SimpleNamespace(returncode=0,stdout=json.dumps(facts),stderr="")
            stack.enter_context(patch.object(c.os,"environ",{}))
            result = c.submit(self.packet,"EPA","node001")
            self.assertEqual(result["task_id"],"t99999")
            self.assertEqual(checks.call_count,2)
            cli.assert_called_once()
            session.node.return_value = SimpleNamespace(returncode=1,stdout="",stderr="error")
            with self.assertRaisesRegex(RuntimeError,"incomplete"):
                c.submit(self.packet,"EPA","node001")
            cli.assert_called_once()

    def test_pending_or_first_summary_only(self):
        published = {}
        class MemoryPath(PurePosixPath):
            def exists(self):
                return self in published
            def mkdir(self,parents,exist_ok):
                if exist_ok:
                    raise AssertionError("exclusive expected")
            @contextmanager
            def open(self,mode):
                if mode!="xb" or self.exists():
                    raise AssertionError("one exclusive copy")
                with BytesIO() as out:
                    yield out
                    published[self]=out.getvalue()
            def read_bytes(self):
                return published[self]
        report = dict(schema=c.worker.NAME,state=c.worker.STATE["predict"],spec=self.item["spec"],
                      scheduler_task_id="t99999",node="node002",uid=1004,gid=1008,training=self.packet,
                      runtime=c.worker.RUNTIME,future_read=False,scientific_acceptance=False)
        body = json.dumps(report).encode()
        reply = dict(task_id="t99999",node="node002",original_exit_code=0,original_exit_token_matches=True,
                     state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path=self.item["spec"]["complete"],
                     bytes=len(body),data_base64=base64.b64encode(body).decode())
        with ExitStack() as stack:
            session = self.mock_transport(stack)
            prior = c.read
            stack.enter_context(patch.object(c,"LOCAL",MemoryPath("/synthetic")))
            stack.enter_context(patch.object(c,"read",side_effect=lambda p:self.receipt if p==c.path("EPA","receipt") else prior(p)))
            rows = stack.enter_context(patch.object(c.records,"exact_queue_records"))
            rows.return_value = {"t99999":queue_row(self.item,status="running",exit_code=None,finished_at=None)}
            self.assertEqual(c.collect(self.packet,"EPA")["state"],c.original.NOT_TERMINAL)
            session.node.assert_not_called()
            rows.return_value = {"t99999":queue_row(self.item)}
            session.node.return_value = SimpleNamespace(returncode=0,stdout=json.dumps(reply),stderr="")
            result = c.collect(self.packet,"EPA")
            self.assertTrue(result["first_copy_bytes_compared"])
            self.assertFalse(result["scientific_acceptance"])
            self.assertEqual([p.name for p in published],["complete.json"])
            session.node.assert_called_once()
