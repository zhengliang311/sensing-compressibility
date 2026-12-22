"""FIRST2 for the new fixed t26107 collector; no remote requests or disk writes."""
import base64
from contextlib import contextmanager
import copy
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1_v10k_t26107_terminal_once_20261102_r1 as reader


def actual_binding():
    context = reader.dispatch.context()
    receipt = reader.dispatch.load(context, "receipt")
    manifest = reader.dispatch.load(context, "manifest")
    task = reader.dispatch.records.exact_queue_records([reader.TASK])[reader.TASK]
    return receipt, manifest, task


class FixedT26107TerminalFirstTests(unittest.TestCase):
    def test_actual_receipt_manifest_cached_task_and_no_initial_execution(self):
        receipt, manifest, task = actual_binding()
        with patch.object(reader.binding, "observe", side_effect=AssertionError("retired initial observer executed")):
            wanted = reader.bind_candidate(receipt, task, manifest)
        self.assertEqual((reader.TASK, reader.NODE, reader.RUN), ("t26107", "node002",
            "seq20_lower2_verifiedfirst_10093750_10109375_r3_scheduleurm_20261101T014843Z"))
        self.assertEqual(wanted["interval"], [1.009375, 1.0109375])
        self.assertEqual((wanted["tol"], wanted["residual_gate"]), (1e-9, 1e-7))
        self.assertEqual(wanted["scientific_binding"], manifest["scientific_binding"])
        wrong = dict(task, exit_status_token="different-task-token")
        with self.assertRaises(ValueError): reader.bind_candidate(receipt, wrong, manifest)
        with self.assertRaises(RuntimeError): reader.bind_candidate(dict(receipt, task_id="t99999"), task, manifest)
        self.assertIsNone(reader.bind_candidate(receipt, dict(task, status="running", exit_code=None), manifest))

    def test_fixed_seven_paths_token_bytes_first_copy_and_selected_failure_stop(self):
        receipt, manifest, task = actual_binding()
        wanted = reader.bind_candidate(receipt, task, manifest)
        paths = reader.paths(manifest)
        root = reader.ROOT
        run = root + "/.scheduleurm_runs/stage1_v10k/" + reader.RUN
        canonical = root + "/figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/all4_w10_10093750_10109375_recert_r3"
        self.assertEqual(paths, {
            "run_exit.json": run + "/exit.json", "run_published.json": run + "/published.json",
            "claim_complete.json": root + "/.scheduleurm_claims/stage1_v10k/all4_w10_10093750_10109375_recert_r3/complete.json",
            "canonical.json": canonical + ".json", "canonical.time.txt": canonical + ".time.txt",
            "solver.stdout.log": run + "/solver.stdout.log", "solver.stderr.log": run + "/solver.stderr.log"})
        self.assertFalse(any(path.endswith((".npz", ".csv", ".ckpt")) or path.endswith("receipt.json") for path in paths.values()))
        files = {name: (json.dumps(wanted).encode() if name.endswith(".json") else b"small terminal original") for name in reader.NAMES}
        files["solver.stderr.log"] = b""
        observed = dict(state="V10K_TERMINAL_SMALL_ORIGINALS_CAPTURED_PENDING_DISPOSITION", capture_complete=True,
            task_id=reader.TASK, node=reader.NODE, run_id=reader.RUN, prefix=manifest["prefix"], interval=manifest["interval"],
            uid=1004, gid=1008, original_exit_code=0, original_exit_token_matches=True,
            arrays_read=False, source_audit=False, initial_chain_read=False, new_hashes=False,
            scientific_execution=False, scientific_acceptance=False,
            original_scheduler_exit="0\t1793541909\t" + reader.STATUS_TOKEN + "\n",
            originals=[dict(name=name, remote_path=paths[name], bytes=len(body), data_base64=base64.b64encode(body).decode())
                       for name, body in files.items()], original_bytes=sum(map(len, files.values())))
        self.assertEqual(reader.decode_files(task, manifest, observed), files)
        wrong_token = dict(observed, original_scheduler_exit="0\t1793541909\twrong-token\n")
        with self.assertRaises(ValueError): reader.decode_files(task, manifest, wrong_token)
        wrong_bytes = copy.deepcopy(observed); wrong_bytes["originals"][0]["bytes"] += 1
        with self.assertRaises(ValueError): reader.decode_files(task, manifest, wrong_bytes)
        events, copied = [], {}

        class MemoryFile:
            def __init__(self, name): self.name = name
            @contextmanager
            def open(self, mode):
                if mode != "xb" or self.name in copied: raise AssertionError("first exclusive copy required")
                events.append("write:" + self.name); stream = io.BytesIO()
                try: yield stream
                finally: copied[self.name] = stream.getvalue(); stream.close()
            def read_bytes(self): events.append("compare:" + self.name); return copied[self.name]

        class MemoryDestination:
            def mkdir(self): events.append("mkdir")
            def __truediv__(self, name): return MemoryFile(name)
            def relative_to(self, root): return PurePosixPath("logs/mock-t26107-terminal-originals")

        class Session:
            selected_gateway = "GPU2"
            def __init__(self, failed=False): self.calls = 0; self.failed = failed
            def node(self, node, command, timeout):
                self.calls += 1; events.append("node")
                if self.calls != 1 or node != "node002" or timeout != 45: raise AssertionError("one exact selected request only")
                if self.failed: return SimpleNamespace(returncode=2, stdout="partial retained output", stderr="request failed")
                return SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="")

        retained = []
        def save(label, value): events.append(label); retained.append((label, value))
        with patch.object(reader, "DESTINATION", MemoryDestination()), patch.object(reader, "save", side_effect=save):
            result = reader.collect(task, manifest, wanted, Session())
        self.assertEqual(events[:3], ["node", "result", "mkdir"])
        self.assertEqual(copied, files)
        self.assertTrue(all(row["first_copy_bytes_compared"] for row in result["files"]))
        self.assertFalse(result["scientific_acceptance"])
        self.assertEqual(json.loads(retained[0][1]["stdout"]), observed)
        events.clear(); retained.clear(); copied.clear()
        with patch.object(reader, "DESTINATION", MemoryDestination()), patch.object(reader, "save", side_effect=save):
            with self.assertRaises(RuntimeError): reader.collect(task, manifest, wanted, Session(failed=True))
        self.assertEqual(events, ["node", "result"])
        self.assertEqual(copied, {})
        self.assertEqual(retained[0][1]["stdout"], "partial retained output")


if __name__ == "__main__": unittest.main()
