"""FIRST synthetic contracts for new five-pair dispatch and isolation branches only."""
import ast
from contextlib import redirect_stdout
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import prepare_submit_stage1_v10k_five_parent_scalar_comparisons_once_20261025_r1 as entry
import stage1_v10k_five_parent_scalar_comparisons_20261025_r1 as worker


class NewFivePairDelta(unittest.TestCase):
    def test_five_original_bindings_and_unique_cpu_routes(self):
        binding = entry.definition()
        tasks = [entry.task(sequence, ["node003"]) for sequence in worker.TARGETS]
        self.assertEqual(len({row["signature"] for row in tasks}), 5)
        self.assertEqual(len({row["output"] for row in tasks}), 5)
        self.assertEqual([row["sequence"] for row in tasks], [10, 12, 14, 16, 20])
        for row in tasks:
            case = binding["cases"][str(row["sequence"])]
            self.assertIsNone(case["right_expected_count"])
            self.assertFalse(case["historical_producer_runtime_required"])
            self.assertFalse(case["historical_npz_whole_file_pin_required"])
            self.assertEqual(set(case["files"]), {"left_json", "left_npz", "parent_json", "parent_npz"})
            self.assertEqual((row["cpu_cores"], row["ram_mib"], row["max_auto_retry"], row["result_sync"]), (1, 1024, 0, False))
            self.assertIn("--allow-cpu-training", row["argv"])
            self.assertIn("--sequence " + str(row["sequence"]) + " --write", row["command"])
        for source in (Path(entry.__file__).read_bytes(), Path(worker.__file__).read_bytes(), Path(__file__).read_bytes(), entry.INSTALL, entry.NODE):
            ast.parse(source, feature_version=(3, 10))

    def test_new_pair_math_pass_and_real_disagreement_hold(self):
        import numpy as np
        original = SimpleNamespace(np=np, BOUNDARY_ATOL=1e-8)
        def match(lv, le, pv, pe, **_):
            passed = bool(len(lv) == len(pv) and np.max(np.abs(lv - pv)) <= 1e-8 and np.max(np.abs(le - pe)) <= 1e-6)
            return dict(comparison_passed=passed)
        tree = SimpleNamespace(mode_match=match)
        row = dict(parent_interval=[1., 2.], split=1.5)
        values, energy = np.array([1.1, 1.3, 1.6, 1.9]), np.array([1., 2., 3., 4.])
        arrays = dict(left=(values[:2], energy[:2]), parent=(values, energy))
        report = worker.compare(row, arrays, dict(parent={}), original=original, tree=tree)
        self.assertTrue(report["comparison_passed"])
        self.assertIsNone(report["right_expected_count"])
        self.assertEqual(report["diagnostic_parent_partition"]["upper_subset_count"], 2)
        self.assertFalse(report["diagnostic_upper_count_is_completeness_witness"])
        mismatch = dict(arrays, left=(values[:2], energy[:2] + 1e-3))
        self.assertFalse(worker.compare(row, mismatch, dict(parent={}), original=original, tree=tree)["comparison_passed"])
        near = dict(arrays, parent=(np.array([1.1, 1.3, 1.5 + 5e-9, 1.9]), energy))
        adverse = worker.compare(row, near, dict(parent={}), original=original, tree=tree)
        self.assertFalse(adverse["comparison_passed"])
        self.assertEqual(adverse["midpoint"]["near_midpoint_count"], 1)
        self.assertFalse(adverse["right_ready_or_submitted"])

    def test_using_node_one_pair_missing_does_not_hold_another(self):
        snapshot, python = "/new", "/env/bin/python"
        sizes = {"/new/worker.py": 10, "/new/binding.json": 20, python: 30,
            "/env/lib/python3.10/site-packages/numpy/__init__.py": 40, "/comparator": 50, "/tree": 60,
            "/left10": 70, "/parent10": 80, "/left12": 90}
        opened = []
        class MemoryPath:
            def __init__(self, value): self.value = str(value)
            def __truediv__(self, value): return MemoryPath(PurePosixPath(self.value) / value)
            @property
            def parent(self): return MemoryPath(PurePosixPath(self.value).parent)
            def __str__(self): return self.value
            def is_file(self): return self.value in sizes
            def exists(self): return self.value in sizes
            def stat(self): return SimpleNamespace(st_size=sizes[self.value])
            def read_text(self):
                opened.append(self.value)
                if self.value != "/proc/meminfo": raise AssertionError("no scalar/source body read")
                return "MemAvailable: 2097152 kB\n"
        members = [dict(name="worker.py", bytes=10), dict(name="binding.json", bytes=20)]
        common = dict(comparator=dict(path="/comparator", max_bytes=100), tree=dict(path="/tree", max_bytes=100, existing_observed_size=60))
        cases = {"10": dict(output="/out10", files=dict(left=dict(path="/left10", max_bytes=100), parent=dict(path="/parent10", max_bytes=100))),
            "12": dict(output="/out12", files=dict(left=dict(path="/left12", max_bytes=100), parent=dict(path="/missing12", max_bytes=100)))}
        modules = dict(pathlib=SimpleNamespace(Path=MemoryPath), socket=SimpleNamespace(gethostname=lambda: "node003"),
            os=SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008, access=lambda *_: True, R_OK=4, X_OK=1, sched_getaffinity=lambda _: {1}))
        args = ["visibility", "node003", snapshot, python, json.dumps(members), json.dumps(common), json.dumps(cases)]
        output = io.StringIO()
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", args), redirect_stdout(output):
            exec(compile(entry.NODE, "new_pair_node_metadata", "exec"), {})
        observed = json.loads(output.getvalue())
        self.assertTrue(observed["cases"]["10"]["ready_at_capture"])
        self.assertFalse(observed["cases"]["12"]["ready_at_capture"])
        self.assertFalse(observed["arrays_read"])
        self.assertEqual(opened, ["/proc/meminfo"])


if __name__ == "__main__": unittest.main()
