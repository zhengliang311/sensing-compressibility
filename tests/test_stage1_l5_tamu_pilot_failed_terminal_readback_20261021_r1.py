"""New terminal-job failures are data; incomplete captures still stop the batch."""
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1_l5_tamu_native_pilots_once_20261020_r7 as readback


class NewFailedTerminalReadback(unittest.TestCase):
    def test_matched_job_failure_continues_but_capture_failure_stops(self):
        selected = []
        for index, key in enumerate(("tamu_load__L5__w1", "tamu_v2k__L5__w1")):
            row = dict(id="t" + str(18099 + index), node="node005", exit_status_path="/tmp/fixed-exit" + str(index),
                exit_status_token="fixed-token" + str(index), log_path="/tmp/fixed-log" + str(index))
            selected.append((dict(row=dict(target=dict(key=key)), output="/fixed/" + key), row))
        for capture_failed in (False, True):
            with self.subTest(capture_failed=capture_failed):
                replies = []
                for receipt, row in selected:
                    value = dict(state="FAILED_LINKED_L5_PILOT_ORIGINAL_ONLY", task_id=row["id"], node=row["node"],
                        key=receipt["row"]["target"]["key"], original_exit_identity_matches=True, original_exit_code=1,
                        log_tail="original causal failure")
                    replies.append(types.SimpleNamespace(returncode=1 if capture_failed else 0,
                        stdout=json.dumps(value), stderr="capture failed" if capture_failed else ""))
                requests, saved = [], []
                session = types.SimpleNamespace(selected_gateway="GPU2",
                    node=lambda *_args, **_kwargs: (requests.append(True) or replies[len(requests) - 1]))
                class Context:
                    def __init__(self, *_): pass
                    def __enter__(self): return session
                    def __exit__(self, *_): pass
                with patch.object(readback, "candidates", return_value=selected), patch.object(Path, "exists", return_value=False), patch.object(readback.dispatch, "definition", return_value=({}, [])), patch.object(readback, "save", side_effect=lambda label, value: saved.append((label, value))), patch.object(readback.dispatch.shared, "KeyObservationSession", Context):
                    if capture_failed:
                        with self.assertRaisesRegex(RuntimeError, "no later request"):
                            readback.run()
                        self.assertEqual(len(requests), 1)
                        self.assertEqual(saved[-1][0], "tamu_load__L5__w1_result")
                    else:
                        report = readback.run()
                        self.assertEqual(len(requests), 2)
                        self.assertEqual(report["failed_original_job_count"], 2)
                        self.assertEqual(report["successful_original_count"], 0)
                        self.assertFalse(report["scientific_acceptance"])
                        self.assertFalse(report["remaining21_released"])


if __name__ == "__main__":
    unittest.main()
