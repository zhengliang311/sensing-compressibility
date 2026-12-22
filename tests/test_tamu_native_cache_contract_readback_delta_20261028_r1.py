"""FIRST two native-cache result binding contracts; original payloads are RAM."""
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_tamu_native_cache_contract_once_20261028_r1 as result


class FirstNativeMetadataResultContracts(unittest.TestCase):
    def fixtures(self):
        item = result.control.description(); task_id = "t90001"
        prepared = dict(state="TWO_NATIVE_CACHE_CONTRACT_PREPARED_NOT_SUBMITTED", task=item)
        receipt = dict(item, state="NATIVE_CACHE_CONTRACT_TASK_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False)
        task = dict(id=task_id, signature=result.control.SIGNATURE, cmd=item["command"], cwd=result.control.SNAPSHOT,
            cpu_cores=1, ram_mb=8192, allowed_nodes=["node002"], max_auto_retry=0, status="queued")
        return prepared, receipt, task

    def test_new_cache_receipt_resources_and_nonterminal_do_not_open_session(self):
        prepared, receipt, task = self.fixtures()
        self.assertIsNone(result.bind_task(prepared, receipt, task))
        with self.assertRaisesRegex(RuntimeError, "identity/resources"):
            result.bind_task(prepared, receipt, dict(task, ram_mb=4096))
        with patch.object(result.control, "definition", return_value={}), \
                patch.object(result.control, "load", side_effect=lambda label: prepared if label == "prepared" else receipt), \
                patch.object(result.control.records, "exact_queue_records", return_value={task["id"]: task}), \
                patch.object(result.control.access.shared, "KeyObservationSession", side_effect=AssertionError("no queued Session")), \
                patch.object(result, "save", side_effect=AssertionError("no queued consumed original")):
            self.assertEqual(result.execute()["state"], "NATIVE_CACHE_CONTRACT_NOT_CACHED_TERMINAL_NO_SESSION")

    def test_two_case_order_paths_shapes_and_no_conversion_or_scientific_promotion(self):
        _prepared, _receipt, task = self.fixtures(); task.update(node="node002", exit_status_token="RAM_TOKEN")
        wanted = result.expected_complete(task); cases = []
        for item in result.control.worker.CASES:
            cases.append(dict(case=item["key"], source_cache=item["cache"], observed_cache_bytes=item["bytes"],
                native_full_cache_load_completed=True, meta_values_compared=False, cache_coerced_or_modified=False,
                raw_numeric_values_scanned=False, axis_values_or_meta_values_returned=False, conversion_or_math_performed=False,
                dense=dict(X=dict(shape=[item["T"], item["N"]]))))
        def wire(value):
            body = json.dumps(value).encode()
            return dict(state="NEW_READER_CHECK_SMALL_COMPLETE_CAPTURED_ONLY", task_id=task["id"], node="node002",
                original_exit_code=0, original_exit_token_matches=True, remote_path=result.control.OUTPUT + "/complete.json",
                bytes=len(body), data_base64=base64.b64encode(body).decode())
        raw, value = result.decode_complete(wire(dict(wanted, cases=cases)), task, wanted)
        self.assertEqual(len(value["cases"]), 2); self.assertLess(len(raw), 16384)
        self.assertFalse(value["conversion_performed"]); self.assertFalse(value["scientific_acceptance"])
        with self.assertRaisesRegex(RuntimeError, "original order"):
            result.decode_complete(wire(dict(wanted, cases=list(reversed(cases)))), task, wanted)
        with self.assertRaisesRegex(RuntimeError, "embedded scope"):
            result.decode_complete(wire(dict(wanted, cases=cases, conversion_performed=True)), task, wanted)


if __name__ == "__main__": unittest.main()
