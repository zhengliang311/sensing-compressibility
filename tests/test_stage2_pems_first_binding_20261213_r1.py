"""Synthetic PeMS first-only request against the installed Scheduleurm record vocabulary."""
import io
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as coord


class FirstBinding(TestCase):
    def setUp(self):
        proposal=dict(cpu_cores=12,ram_mib=172032,allowed_nodes=["node003"])
        order=dict(attempt_id=coord.NAME,remote_root=coord.validation.ROOT,
                   snapshot_relative="code_snapshots/"+coord.NAME,candidate_shard_count=12,
                   actual_execution_authorized=True)
        self.item=coord.scheduler.dispatch_descriptions(order,resource_proposal=proposal)["shards"][0]
        self.row=dict(signature=self.item["signature"], cmd=self.item["command"], cwd=coord.validation.ROOT,
                      no_auto_requeue=True,ram_resource_family="sensing-compressibility/pems-l1/ordinary-sample-lmmse-12cpu-as160",
                      cpu_cores=12,ram_mb=172032,allowed_nodes=["node003"])

    def mock_submit(self,row):
        def stream(path,mode,**kwargs):
            if mode=="rb":
                return io.BytesIO(b"submitted t900\n" if "stdout" in str(path) else b"")
            return io.StringIO()
        records=SimpleNamespace(STATE=Path("mock-state"),exact_queue_records=Mock(return_value={"t900":row}))
        with patch.object(coord,"require_first_resource_authority"),patch.object(coord,"require_unattempted"), \
                patch.object(coord,"save"),patch.object(Path,"open",new=stream), \
                patch.object(coord.subprocess,"Popen",return_value=SimpleNamespace(wait=lambda timeout:0)) as proc:
            result=coord.submit_one(self.item,label="mock-first",records=records)
        self.assertEqual(proc.call_count,1)
        return result

    def test_one_first_bound_no_requeue_and_dedicated_ram_family(self):
        args=self.item["cli_argv"]
        self.assertEqual(args.count("--no-auto-requeue"),1)
        self.assertNotIn("--max-auto-retry",args)
        self.assertEqual(args[args.index("--ram-resource-family")+1],self.row["ram_resource_family"])
        self.assertEqual(self.mock_submit(self.row)["scheduler_task_id"],"t900")

    def test_never_accept_a_weaker_or_unrelated_row(self):
        for edit in (dict(no_auto_requeue=False,max_auto_retry=0),dict(ram_resource_family=None),
                     dict(ram_mb=512),dict(allowed_nodes=["node005"])):
            with self.subTest(edit=edit), self.assertRaises(coord.OrdinaryDispatchUncertain):
                self.mock_submit(dict(self.row,**edit))
