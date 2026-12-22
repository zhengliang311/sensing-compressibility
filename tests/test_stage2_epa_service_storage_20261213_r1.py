"""Check only the new t46039 handoff and separate verification publication."""
import json
import sys
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import stage2_epa_service_bounds_20261213_r1 as producer
from scripts.revision import stage2_epa_service_storage_20261213_r1 as worker


def synthetic():
    receipt = dict(task_id="t46039", node="node001", output=str(producer.OUTPUT),
                   signature="sensing-compressibility/" + producer.NAME, state="SCHEDULEURM_SUBMITTED_NOT_ACCEPTED")
    inputs = dict(inputs={k: dict(task_id=v) for k, v in producer.TASKS.items()})
    summary = dict(producer.specification()["expected_complete"], scheduler_task_id="t46039", node="node001",
                   uid=1004, gid=1008, nominal_endpoint_aliases=128, accepted_inputs=inputs,
                   accepted_input_owner_alias_counts=dict(L1=2912, L2=1002), artifacts=worker.stored.ARTIFACTS)
    body = json.dumps(summary).encode()
    copy = dict(task_id="t46039", node="node001", original_exit_code=0, original_exit_token_matches=True,
                first_copy_bytes_compared=True, state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",
                original=f"logs/{producer.NAME}_originals/complete.json", original_bytes=len(body))
    return receipt, copy, body, inputs


class StorageWorkerTest(unittest.TestCase):
    def test_continuation_handoff(self):
        receipt, copy, body, inputs = synthetic()
        request = worker.original_request(receipt, copy, body, inputs)
        self.assertEqual(request["expected"], json.loads(body))
        for override in (dict(original_exit_code=1), dict(original_exit_token_matches=False),
                         dict(original_bytes=3), dict(node="node002"), dict(original="wrong")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                worker.original_request(receipt, dict(copy, **override), body, inputs)
        with self.assertRaises(ValueError):
            worker.original_request(dict(receipt, task_id="t46040"), copy, body, inputs)
        with self.assertRaises(ValueError):
            worker.original_request(receipt, copy, body, dict(inputs, different=True))

    def test_publication_preserves_distinct_ids(self):
        req = worker.original_request(*synthetic())
        directory, resources = MagicMock(), MagicMock()
        resources.getrusage.return_value.ru_maxrss = 12
        facts = dict(worker.specification()["expected_complete"], uid=1004, gid=1008, node="node001")
        del facts["schema"]
        with patch.dict(sys.modules, {"resource": resources}), patch.object(
                worker.stored, "verify_stored", return_value=facts) as verify:
            with self.assertRaises(ValueError):
                worker.publish(req, "t46039", directory)
            verify.assert_not_called()
            report = worker.publish(req, "t99999", directory)
            verify.assert_called_once_with(req)
        directory.mkdir.assert_called_once_with(parents=True, exist_ok=False)
        directory.__truediv__.assert_called_once_with("complete.json")
        target = directory.__truediv__.return_value
        target.open.assert_called_once_with("xb")
        written = target.open.return_value.__enter__.return_value.write.call_args.args[0]
        self.assertEqual(json.loads(written), report)
        self.assertEqual((report["task_id"], report["scheduler_task_id"]), ("t46039", "t99999"))
        self.assertFalse(report["scientific_acceptance"])

    def test_only_four_original_artifacts(self):
        paths = {r["path"] for r in worker.required_inputs().values()}
        self.assertEqual(paths, {str(producer.OUTPUT / k) for k in
                               ("complete.json", "intervals.json", "global_replicate_ids.npy",
                                "paired_service_estimates.npy")} |
                         {str(producer.PYTHON), str(worker.SNAPSHOT / "original.json")})
        self.assertNotEqual(worker.OUTPUT, producer.OUTPUT)
        self.assertEqual(worker.specification()["resources"], producer.specification()["resources"])
