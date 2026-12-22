"""FIRST two new t26965 wire/copy/stop contracts; no remote or array checks."""
import ast
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import readback_stage1_v10k_t26965_terminal_once_20261103_r1 as q


class MemoryDirectory:
    def __init__(self): self.files = {}; self.reads = []; self.made = False
    def mkdir(self):
        if self.made: raise FileExistsError("occupied")
        self.made = True
    def relative_to(self, _root): return Path("logs/t26965_memory_only")
    def __truediv__(self, name):
        owner = self
        class MemoryFile:
            def open(self, mode):
                if mode != "xb" or name in owner.files: raise FileExistsError(name)
                class Writer(io.BytesIO):
                    def __exit__(self, *_args):
                        owner.files[name] = self.getvalue(); self.close()
                return Writer()
            def read_bytes(self): owner.reads.append(name); return owner.files[name]
        return MemoryFile()


class NewT26965TerminalContracts(unittest.TestCase):
    def test_actual_new_wire_binding_and_nonterminal_no_consumption(self):
        c = q.dispatch.context(); receipt = q.dispatch.load(c, "receipt"); manifest = q.dispatch.load(c, "manifest")
        reviewed = json.loads((q.LOCAL / q.binding.SUBMISSION_REVIEW).read_text(encoding="utf-8"))
        row = dict(id=q.TASK, signature=receipt["signature"], cmd=receipt["command"], cwd=q.ROOT,
            cpu_cores=12, ram_mb=65536, allowed_nodes=[q.NODE], max_auto_retry=0, status="done", node=q.NODE,
            exit_code=0, exit_status_path=q.STATUS_PATH, exit_status_token=q.STATUS_TOKEN, log_path=q.binding.LOG_PATH)
        wanted = q.bind_candidate(receipt, row, manifest, reviewed)
        self.assertEqual((wanted["scheduler_task_id"], wanted["node"], wanted["interval"], wanted["preceding_comparison_task"]),
            ("t26965", "node002", [1.0109375, 1.0125], "t26956"))
        self.assertIsNone(manifest["expected_count"])
        paths = q.small.paths(q.ITEM, manifest)
        self.assertEqual(tuple(paths), q.NAMES)
        self.assertIn(q.RUN + "/exit.json", paths["run_exit.json"])
        self.assertTrue(paths["canonical.time.txt"].endswith(manifest["prefix"] + ".time.txt"))
        with self.assertRaisesRegex(RuntimeError, "exit/token/log"):
            q.bind_candidate(receipt, dict(row, exit_status_token="wrong"), manifest, reviewed)
        with patch.object(q.dispatch.records, "exact_queue_records", return_value={q.TASK: dict(row, status="running", exit_code=None)}), \
                patch.object(q.dispatch.access, "KeyObservationSession") as session, patch.object(q, "save") as save:
            self.assertEqual(q.execute()["state"], q.WAIT); session.assert_not_called(); save.assert_not_called()
        ast.parse(Path(q.__file__).read_bytes(), feature_version=(3, 10))

    def test_raw_result_first_exclusive_memory_copy_and_failure_exit_cleanup(self):
        c = q.dispatch.context(); manifest = q.dispatch.load(c, "manifest")
        failed = SimpleNamespace(selected_gateway="GPU2", node=lambda *_args, **_kw: SimpleNamespace(returncode=2, stdout="raw failure", stderr=""))
        with patch.object(q, "save") as save, patch.object(q.json, "loads", wraps=json.loads) as parse:
            with self.assertRaisesRegex(RuntimeError, "no later request/reconnect/replay"):
                q.collect({}, manifest, {}, failed)
            self.assertEqual(save.call_args.args[1]["stdout"], "raw failure"); parse.assert_not_called()
        originals = {name: name.encode() for name in q.NAMES}; memory = MemoryDirectory()
        observed = dict(original_scheduler_exit="0\t1793590283\t" + q.STATUS_TOKEN + "\n")
        successful = SimpleNamespace(selected_gateway="GPU2", node=lambda *_args, **_kw: SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr=""))
        with patch.object(q, "DESTINATION", memory), patch.object(q.small, "decode_files", return_value=originals), patch.object(q, "save") as save:
            files, total = q.collect({}, manifest, {}, successful)
            self.assertEqual((files, total), (originals, sum(map(len, originals.values()))))
            self.assertEqual(memory.files, originals); self.assertEqual(memory.reads, list(q.NAMES))
            self.assertEqual(save.call_args_list[0].args[0], "result"); self.assertEqual(save.call_args_list[-1].args[0], "copy")
            with self.assertRaises(FileExistsError): (memory / q.NAMES[0]).open("xb")
        with patch.dict(os.environ, {name: "synthetic" for name in q.dispatch.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(q, "execute", side_effect=RuntimeError("selected request incomplete")), patch.object(q, "save"), patch("builtins.print"):
            self.assertEqual(q.main(["--execute"]), 2)
            self.assertTrue(all(name not in os.environ for name in q.dispatch.access.PASSWORD_ENVIRONMENTS))


if __name__ == "__main__": unittest.main()
