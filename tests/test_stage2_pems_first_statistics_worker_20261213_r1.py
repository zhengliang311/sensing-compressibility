"""Synthetic coordinator objects, local code paths and an in-memory destination."""
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_pems_first_statistics_worker_20261213_r1 as w
from scripts.revision import stage2_pems_first_statistics_binding_20261213_r1 as binding
from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as c


def fixtures():
    order = dict(attempt_id=w.ATTEMPT, remote_root=str(w.ROOT), snapshot_relative="code_snapshots/"+w.ATTEMPT,
                 actual_execution_authorized=True, future_confirmation_authorized=False,
                 candidate_shard_count=12, process_memory_limit_bytes=160*1024**3)
    proposal = dict(cpu_cores=12,ram_mib=168*1024,allowed_nodes=["node002","node005"])
    item, = c.scheduler.dispatch_descriptions(order,resource_proposal=proposal)["shards"]
    receipt = dict(item,scheduler_task_id="t90001",scientific_acceptance=False)
    original = dict(task_id="t90001",node="node005",uid=1004,gid=1008,original_exit_identity_matches=True,
                    original_finished_epoch=101.,original_exit_code=0)
    resource = dict(decoder_id=item["decoder_id"],start=0,stop=54,scheduler_task_id="t90001",node="node005",
                    elapsed_seconds=5.,maximum_rss_bytes=20*1024**3,read_bytes=1000,read_characters=1500,
                    write_bytes=3000)
    release = dict(original_exit=original,resource_observation=resource,capture_complete=True,arrays_read=False)
    return order,receipt,release


def handoff(order,receipt,release):
    files = {c.LOCAL/c.scheduler.WORK_ORDER_RELATIVE:order,
             c.LOCAL/"logs"/(w.ATTEMPT+".first_shard_receipt.json"):receipt,
             c.LOCAL/"logs"/(w.ATTEMPT+".first_resource_release.json"):release}
    with patch.object(c,"require_first_resource_authority"), patch.object(w,"_small",side_effect=files.__getitem__):
        return w.original_request()


class FirstStatisticsWorker(TestCase):
    def test_full_original_pair_and_only_first_shard_path(self):
        order,receipt,release = fixtures()
        request = w.decode_request(w.encode_request(handoff(order,receipt,release)))
        self.assertEqual(request,dict(first_receipt=receipt,first_resource_release=release))
        self.assertFalse(receipt["actual_submission_performed"])  # inherited description, not observed state
        stored = dict(scheduler_task_id="t90001",verification_task_id="t90002",verification_node="node002",
                      node="node005",scientific_acceptance=False,remaining_59_released=False,projection_count=864)
        with patch.object(Path,"stat",autospec=True,return_value=SimpleNamespace(st_size=1234567)) as stat, \
             patch.object(binding,"bind_first_statistics",return_value=stored) as check:
            result = w.check_saved(request,"t90002",binding)
            stat.assert_called_once_with(binding.OUTPUT/"shards"/"train_only_sample_lmmse__r0000_0054"/"shard.json")
            check.assert_called_once_with(verification_task_id="t90002",**request)
            self.assertEqual(result["original_shard_bytes"],1234567)
            self.assertNotEqual(result["verification_node"],result["node"])
            self.assertFalse(result["remaining_59_released"] or result["scientific_acceptance"])

    def test_failure_wrong_node_and_changed_ram(self):
        order,receipt,release = fixtures()
        release["original_exit"]["original_exit_code"] = 1
        with self.assertRaises(c.validation.UserValidationError):
            handoff(order,receipt,release)
        release["original_exit"].update(original_exit_code=0,node="node003")
        release["resource_observation"]["node"] = "node003"
        with self.assertRaisesRegex(ValueError,"original node"):
            handoff(order,receipt,release)
        order,receipt,release = fixtures()
        argv = receipt["cli_argv"]
        argv[argv.index("--ram-mb")+1] = "512"
        with self.assertRaisesRegex(ValueError,"resource request"):
            handoff(order,receipt,release)

    def test_check_bundle_and_original_namespace(self):
        root = Path(__file__).resolve().parents[1]
        with patch.object(w,"ORIGINAL",root),patch.object(w,"SNAPSHOT",root):
            w.check_sources(binding)
            with patch.object(w,"SNAPSHOT",root/"other"):
                with self.assertRaisesRegex(ValueError,"check installation"):
                    w.check_sources(binding)

    def test_no_reuse_no_oversize_read_and_exclusive_summary(self):
        request = handoff(*fixtures())
        with patch.object(Path,"stat",return_value=SimpleNamespace(st_size=8*1024**2+1)) as stat, \
             patch.object(binding,"bind_first_statistics") as check:
            with self.assertRaisesRegex(ValueError,"distinct"):
                w.check_saved(request,"t90001",binding)
            stat.assert_not_called()
            with self.assertRaisesRegex(ValueError,"size"):
                w.check_saved(request,"t90002",binding)
            check.assert_not_called()
        with patch.object(Path,"mkdir",autospec=True) as mkdir, patch.object(Path,"open",autospec=True) as opened:
            with self.assertRaisesRegex(ValueError,"summary"):
                w.publish(dict(extra="x"*w.LIMIT))
            mkdir.assert_not_called()
            result = dict(state="synthetic",scientific_acceptance=False)
            w.publish(result)
            mkdir.assert_called_once_with(Path(w.OUTPUT),parents=True,exist_ok=False)
            opened.assert_called_once_with(Path(w.OUTPUT)/"complete.json","xb")
            self.assertEqual(json.loads(opened.return_value.__enter__.return_value.write.call_args.args[0]),result)
