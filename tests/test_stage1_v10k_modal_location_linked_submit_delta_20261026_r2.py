"""FIRST local-only pre-queue proof, exact linked identity and no-duplicate contracts."""
import ast
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import continue_stage1_v10k_modal_location_submit_linked_once_20261026_r2 as entry


class LinkedLocalSubmitDelta(unittest.TestCase):
    def test_exact_prequeue_permission_trace_only_not_unknown_refusals(self):
        result = json.loads(Path(str(entry.prior.BASE) + ".seq10_result.json").read_text(encoding="utf-8"))
        self.assertTrue(entry.prove_prequeue(result))
        for changed in (dict(result, returncode=2), dict(result, stdout="submitted t99999"), dict(result, stderr="SSH failed"),
                dict(result, stderr=result["stderr"].replace("path.touch()", "state.tasks.append(task)"))):
            with self.assertRaises(RuntimeError):
                entry.prove_prequeue(changed)

    def test_linked_seq10_and_original_unattempted_seq12_keep_same_tasks(self):
        tasks = entry.selected_tasks()
        self.assertEqual([row["sequence"] for row in tasks], [10, 12])
        self.assertEqual(entry.slot(10), entry.BASE)
        self.assertEqual(entry.slot(12), entry.prior.BASE)
        self.assertNotEqual(entry.BASE, entry.prior.BASE)
        for item in tasks:
            self.assertEqual(item, entry.prior.task(item["sequence"], item["allowed_nodes"]))
            self.assertEqual((item["cpu_cores"], item["ram_mib"], item["max_auto_retry"], item["result_sync"]), (1, 1024, 0, False))
            self.assertEqual(item["argv"][0], entry.prior.records.CLI)
        for source in (Path(entry.__file__).read_bytes(), Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))

    def test_fresh_same_identity_queue_or_archive_blocks_without_cli(self):
        tasks = [entry.prior.task(10, ["node002"]), entry.prior.task(12, ["node002"])]
        with patch.object(entry.prior.records, "queue_tasks", return_value=[dict(signature=tasks[0]["signature"])]), \
                patch.object(entry.subprocess, "Popen", side_effect=AssertionError("read-only proof must not launch CLI")):
            with self.assertRaises(RuntimeError):
                entry.fresh_absence(tasks)
        archived = json.dumps(dict(signature=tasks[1]["signature"], cmd=tasks[1]["command"])) + "\n"
        with patch.object(entry.prior.records, "queue_tasks", return_value=[]), \
                patch.object(Path, "open", side_effect=lambda *_args, **_kwargs: io.StringIO(archived)):
            with self.assertRaises(RuntimeError):
                entry.fresh_absence(tasks)
        with patch.object(entry.prior.records, "queue_tasks", return_value=[]), \
                patch.object(Path, "open", side_effect=lambda *_args, **_kwargs: io.StringIO("")):
            absent = entry.fresh_absence(tasks)
        self.assertEqual(absent["original_state"], str(entry.prior.records.STATE))
        self.assertFalse(absent["state_substituted"])
        self.assertEqual(absent["current_same_signature_or_command_matches"], 0)
        saved = []
        def memory_open(path, mode, **_kwargs):
            if mode == "rb": return io.BytesIO(b"permission denied" if str(path).endswith("_stderr.txt") else b"")
            return io.StringIO()
        with patch.object(entry, "selected_tasks", return_value=tasks), patch.object(entry, "fresh_absence", return_value=absent), \
                patch.object(entry, "save_to", side_effect=lambda base, label, value: saved.append((base, label, value))), \
                patch.object(Path, "open", memory_open), \
                patch.object(entry.subprocess, "Popen", return_value=SimpleNamespace(wait=lambda **_kwargs: 1)) as launch:
            with self.assertRaises(RuntimeError):
                entry.submit()
        self.assertEqual(launch.call_count, 1)
        self.assertEqual(launch.call_args.args[0], tasks[0]["argv"])
        self.assertTrue(any(label == "seq10_result" for _, label, _ in saved))
        self.assertFalse(any(label.startswith("seq12") for _, label, _ in saved))


if __name__ == "__main__": unittest.main()
