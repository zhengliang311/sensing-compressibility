"""Execute the new NODE request solely against in-memory paths and OS facts."""
import base64
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import prepare_submit_stage1b_observed_slot_time_null_once_20261022_r1 as dispatch


class MemoryPath:
    missing = set()
    sizes = {}

    def __init__(self, value):
        self.value = PurePosixPath(str(value))

    def __str__(self):
        return str(self.value)

    def __truediv__(self, value):
        return MemoryPath(self.value / value)

    @property
    def parent(self):
        return MemoryPath(self.value.parent)

    def is_file(self):
        return str(self) not in self.missing

    def exists(self):
        return False

    def stat(self):
        return SimpleNamespace(st_size=self.sizes.get(str(self), 128))

    def read_text(self):
        if str(self) != "/proc/meminfo":
            raise AssertionError("NODE must not read any source or scientific body")
        return "MemAvailable: 8388608 kB\n"


class NodeVisibilityDelta(unittest.TestCase):
    def test_actual_node_source_success_sorting_and_single_fold_missing(self):
        _, _, bindings = dispatch.definitions()
        inventory = [dict(name=name, bytes=10 + index) for index, name in enumerate(dispatch.NAMES)]
        MemoryPath.sizes = {dispatch.SNAPSHOT + "/" + row["name"]: row["bytes"] for row in inventory}
        MemoryPath.missing = set()
        packed = base64.b64encode(zlib.compress(json.dumps(bindings).encode())).decode()
        argv = ["memory-only-node", "node003", dispatch.SNAPSHOT, dispatch.PYTHON, json.dumps(inventory), packed]
        with ExitStack() as stack:
            stack.enter_context(patch("pathlib.Path", MemoryPath))
            stack.enter_context(patch("socket.gethostname", return_value="node003"))
            stack.enter_context(patch("os.getuid", return_value=1004, create=True))
            stack.enter_context(patch("os.getgid", return_value=1008, create=True))
            stack.enter_context(patch("os.sched_getaffinity", return_value={0, 1}, create=True))
            stack.enter_context(patch("os.getloadavg", return_value=(.1, .2, .3), create=True))
            stack.enter_context(patch("os.access", return_value=True))
            stack.enter_context(patch.object(sys, "argv", argv))
            captured = io.StringIO()
            with redirect_stdout(captured):
                exec(compile(dispatch.NODE, "<new-node-memory-contract>", "exec"), {})
            facts = json.loads(captured.getvalue())
            self.assertEqual(set(facts["cases"]), set(dispatch.worker.CASES))
            self.assertNotEqual(list(facts["cases"]), list(dispatch.worker.CASES))
            self.assertTrue(facts["resource_ready_at_capture"])
            self.assertTrue(all(row["inputs_visible"] for row in facts["cases"].values()))
            self.assertEqual(sum(len(row["new_mask_basis_stat"]) for row in facts["cases"].values()), 22)
            MemoryPath.missing = {bindings["pems_l0"]["mask_and_basis"][0]}
            held_capture = io.StringIO()
            with redirect_stdout(held_capture):
                exec(compile(dispatch.NODE, "<new-node-one-held-memory-contract>", "exec"), {})
            held = json.loads(held_capture.getvalue())
            self.assertEqual([case for case, row in held["cases"].items() if not row["inputs_visible"]], ["pems_l0"])
            self.assertFalse(held["arrays_read"])
        MemoryPath.missing = set()


if __name__ == "__main__":
    unittest.main()
