"""First three RAM-only contracts for the new119-mode midpoint prerequisite."""
import ast
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import stage1_v10k_seq18_midpoint_scalar_20261023_r1 as worker
import prepare_submit_stage1_v10k_seq18_midpoint_scalar_once_20261023_r1 as dispatch
import stage1_v10k_postpilot_parent_comparison_20261007 as original
import stage1_v10k_seq17_replacement_tree_scalar_20261020_r3 as tree


class NewMidpointContracts(unittest.TestCase):
    def test_new_mode_match_and_real_boundary_hold_decisions(self):
        np = original.np
        lv, le = np.array([.963, .967]), np.array([3., 4.])
        pv, pe = np.array([.951, .961, .963, .967, .970, .974]), np.arange(1., 7.)
        arrays = dict(lower=(lv, le), parent=(pv, pe))
        summaries = dict(parent=dict(relative_residual_max=2e-7))
        result = worker.compare_midpoint(arrays, summaries, original=original, tree=tree)
        self.assertTrue(result["comparison_passed"])
        self.assertEqual(result["midpoint"]["historical_right_neighbor"], .970)
        self.assertEqual(result["diagnostic_parent_partition"]["failed_parent_interval_observed_count"], 4)
        self.assertIsNone(result["upper_expected_count"])
        self.assertFalse(result["historical_parent_or_failed_t13492_accepted"])
        for altered in (dict(lower=(lv + 2e-8, le), parent=(pv, pe)),
                        dict(lower=(lv, le + 2e-6), parent=(pv, pe)),
                        dict(lower=(lv, le), parent=(np.append(pv, .96875 + 1e-9), np.append(pe, 8.)))):
            self.assertFalse(worker.compare_midpoint(altered, summaries, original=original, tree=tree)["comparison_passed"])
        fewer = dict(lower=(lv, le), parent=(np.delete(pv, 2), np.delete(pe, 2)))
        mismatch = worker.compare_midpoint(fewer, summaries, original=original, tree=tree)
        self.assertFalse(mismatch["comparison_passed"])
        self.assertFalse(mismatch["lower_to_historical_parent_subset"]["counts_match"])

    def test_four_original_scalar_roles_and_actual_acceptance_gate(self):
        np = original.np
        config = json.loads(dispatch.CONFIG.read_text(encoding="utf-8"))
        worker.validate_binding(config, original)
        expected = config["accepted_lower"]
        fake_reviews = {"main": dict(expected, state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY", main="PASS"),
            "independent": dict(expected, state="SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY", independent="PASS")}
        def local_text(path, *args, **kwargs):
            if path == dispatch.CONFIG:
                return json.dumps(config)
            for role, relative in config["child_acceptance"].items():
                if path == dispatch.LOCAL / relative:
                    return json.dumps(fake_reviews[role])
            raise AssertionError("unexpected local original read: " + str(path))
        with patch.object(Path, "read_text", local_text):
            self.assertEqual(dispatch.definition(), config)
            fake_reviews["independent"]["independent"] = "HOLD"
            with self.assertRaises(RuntimeError):
                dispatch.definition()
        lower = np.linspace(expected["eigenvalue_min"], expected["eigenvalue_max"], 119)
        bodies, read_roles = {}, []
        for role, values, interval in (("lower", lower, worker.LOWER_INTERVAL),
                ("parent", np.array([.951, .963, .970, .974]), worker.PARENT_INTERVAL)):
            energy = np.ones(len(values))
            summary = dict(config["common_identity"], interval=interval, n_eigenpairs=len(values),
                eigenvalue_min=float(values[0]), eigenvalue_max=float(values[-1]), modal_energy_sum=float(energy.sum()),
                parseval_total_energy=original.PARSEVAL_TOTAL, max_relative_residual_allowed=1e-7, status="complete")
            bodies[role + "_json"] = json.dumps(summary).encode()
            stream = io.BytesIO(); np.savez(stream, eigenvalues=values, modal_energy=energy)
            bodies[role + "_npz"] = stream.getvalue()
        reverse = {row["path"]: role for role, row in config["files"].items()}
        def read(row):
            role = reverse[row["path"]]; read_roles.append(role); return bodies[role]
        arrays, _ = worker.read_scalar_sources(config, original, tree, read=read)
        self.assertEqual(set(read_roles), set(config["files"]))
        self.assertEqual(len(read_roles), 4)
        self.assertEqual(len(arrays["lower"][0]), 119)
        bad = deepcopy(config); bad["common_identity"]["omega"] = 1
        with self.assertRaises(ValueError):
            worker.validate_binding(bad, original)

    def test_real_embedded_visibility_success_and_exact_small_task(self):
        queue = [dict(id="t1", status="done", node="node002"),
            dict(id="t2", status="failed", node="node003"),
            dict(id="t3", status="running", node="node006", cpu_cores=1, ram_mb=1024)]
        with patch.object(dispatch.records, "queue_tasks", return_value=queue), patch.object(Path, "exists", return_value=False):
            self.assertEqual(dispatch.require_unattempted(), [dict(task_id="t3", status="running",
                node="node006", cpu_cores=1, ram_mb=1024)])
        config = json.loads(dispatch.CONFIG.read_text(encoding="utf-8"))
        inputs = dispatch.source_inputs(config)
        members = [dict(name=name, bytes=100 + i) for i, name in enumerate(dispatch.NAMES)]
        files = {str(PurePosixPath(dispatch.SNAPSHOT) / row["name"]): row["bytes"] for row in members}
        files[str(PurePosixPath(dispatch.SNAPSHOT) / "SOURCE_READY.json")] = 100
        files[dispatch.PYTHON] = 128
        runtime = PurePosixPath(dispatch.PYTHON)
        files[str(runtime.parent.parent / "lib/python3.10/site-packages/numpy/__init__.py")] = 128
        files.update({row["path"]: row.get("existing_observed_size", 128) for row in inputs.values()})
        body_reads = []
        class MemoryPath:
            def __init__(self, value):
                self.value = str(value)
            def __str__(self):
                return self.value
            def __truediv__(self, value):
                return MemoryPath(PurePosixPath(self.value) / value)
            @property
            def parent(self):
                return MemoryPath(PurePosixPath(self.value).parent)
            def is_file(self):
                return self.value in files
            def stat(self):
                return SimpleNamespace(st_size=files[self.value])
            def exists(self):
                return self.value in files
            def read_text(self):
                body_reads.append(self.value)
                if self.value != "/proc/meminfo":
                    raise AssertionError("source or scalar body read during visibility")
                return "MemAvailable: 2097152 kB\n"
        fake_os = SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008, access=lambda *a: True,
            R_OK=4, X_OK=1, sched_getaffinity=lambda pid: {0, 1}, getloadavg=lambda: (0., 0., 0.))
        modules = dict(os=fake_os, pathlib=SimpleNamespace(Path=MemoryPath),
            socket=SimpleNamespace(gethostname=lambda: "node002"))
        argv = ["visibility", "node002", dispatch.SNAPSHOT, dispatch.OUTPUT, dispatch.PYTHON,
            json.dumps(members), json.dumps(inputs)]
        output = io.StringIO()
        with patch.dict(sys.modules, modules), patch.object(sys, "argv", argv), redirect_stdout(output):
            exec(compile(dispatch.NODE, "new_midpoint_visibility", "exec"), {})
        facts = json.loads(output.getvalue())
        self.assertTrue(facts["resource_ready_at_capture"])
        self.assertEqual({row["role"] for row in facts["inputs"]}, set(inputs))
        self.assertEqual(body_reads, ["/proc/meminfo"])
        item = dispatch.task(["node002"])
        self.assertEqual((item["cpu_cores"], item["ram_mib"]), (1, 1024))
        self.assertIn("300s", item["command"])
        self.assertIn("--max-auto-retry", item["argv"])
        self.assertNotIn("t18549", item["command"])
        for module in (worker, dispatch):
            ast.parse(Path(module.__file__).read_bytes(), feature_version=(3, 10))
        for name in ("NODE", "INSTALL"):
            ast.parse(getattr(dispatch, name), feature_version=(3, 10))
        ast.parse(Path(__file__).read_bytes(), feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
