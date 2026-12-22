"""First RAM contracts for the linked identity and fresh only-unsubmitted gate."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import continue_submit_stage1b_epa_source_semantics_cpu_once_20261023_r2 as continuation
import readback_stage1b_epa_source_semantics_once_20261022_r1 as collector


class NewLinkedContinuationContracts(unittest.TestCase):
    def test_linked_first_identity_seven_originals_and_collector_manifest_binding(self):
        with patch.object(continuation.original, "prepare", side_effect=AssertionError("no original preparation")), \
                patch.object(continuation.original, "submit", side_effect=AssertionError("no original submission")):
            manifest = continuation.bind_original()
        old = continuation.original.load("prepared")
        self.assertEqual(manifest["state"], continuation.PREPARED_STATE)
        self.assertEqual(len(manifest["tasks"]), 8)
        self.assertFalse(manifest["source_installed_again"])
        self.assertEqual(manifest["tasks"][0]["signature"], continuation.FIRST_SIGNATURE)
        for index, (task, previous) in enumerate(zip(manifest["tasks"], old["tasks"])):
            self.assertEqual(task["command"], previous["command"])
            self.assertEqual((task["cpu"], task["ram_mib"], task["output"]), (previous["cpu"], previous["ram_mib"], previous["output"]))
            if index:
                self.assertEqual(task["signature"], previous["signature"])
                self.assertEqual(continuation.case_base(task["key"]), continuation.original.BASE)
        self.assertEqual(continuation.case_base(continuation.FIRST), continuation.BASE)
        receipts, tasks = [], {}
        for index, task in enumerate(manifest["tasks"]):
            task_id = "t" + str(90000 + index)
            receipts.append(dict(task, state="NEW_EPA_SOURCE_DIAGNOSTIC_SUBMITTED_ONLY", task_id=task_id, scientific_acceptance=False))
            tasks[task_id] = dict(id=task_id, signature=task["signature"], cmd=task["command"], cwd=continuation.ROOT,
                                 status="running", exit_code=None)
        with patch.object(collector.dispatch, "load", side_effect=lambda key: {"prepared": manifest, "receipts": receipts}[key]), \
                patch.object(collector.dispatch.records, "exact_queue_records", return_value=tasks):
            self.assertIsNone(collector.candidates())
        self.assertEqual(collector.dispatch.BASE, continuation.BASE)

    def test_fresh_current_archive_absence_only_and_existing_task_holds(self):
        manifest = dict(tasks=[continuation.description(key, ["node002"]) for key in continuation.worker.SPECS])
        with patch.object(continuation.records, "queue_tasks", return_value=[]) as current, \
                patch.object(Path, "open", return_value=io.StringIO("")) as archive:
            facts = continuation.fresh_family_reconciliation()
        current.assert_called_once(); archive.assert_called_once()
        self.assertEqual(continuation.only_unsubmitted(manifest, facts), manifest["tasks"])
        self.assertFalse(facts["account_capacity_inferred"])
        matching = dict(id="t99999", signature=continuation.FIRST_SIGNATURE, cmd=manifest["tasks"][0]["command"], status="running")
        for source in ("current", "archive"):
            with self.subTest(source=source), \
                    patch.object(continuation.records, "queue_tasks", return_value=[matching] if source == "current" else []), \
                    patch.object(Path, "open", return_value=io.StringIO(json.dumps(matching) + "\n" if source == "archive" else "")):
                observed = continuation.fresh_family_reconciliation()
            with self.assertRaises(RuntimeError):
                continuation.only_unsubmitted(manifest, observed)
        with self.assertRaises(RuntimeError):
            continuation.only_unsubmitted(manifest, dict(state="UNKNOWN", matches=[]))


if __name__ == "__main__":
    unittest.main()
