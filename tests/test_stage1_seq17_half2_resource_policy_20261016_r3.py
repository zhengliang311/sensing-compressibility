"""One new resource-policy delta case; no settled suites or server science."""

import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/stage1_v10k_seq17_half2_direct_worker_20261016.py"


class ResourcePolicyDelta(unittest.TestCase):
    def test_high_load_is_observed_not_vetoed_while_memory_and_twelve_cores_remain(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
        names = {"measured_resource_snapshot", "fresh_target_admission", "validate_cpu_binding"}
        functions = ast.Module(body=[item for item in tree.body
            if isinstance(item, ast.FunctionDef) and item.name in names], type_ignores=[])
        logical, selected = tuple(range(24)), tuple(range(12))
        v3 = SimpleNamespace(DirectRunError=RuntimeError, MIN_FREE_DISK_KIB=10485760,
            RESULT_DIR_REL=Path("result"), selected_cpu_busy=lambda cpus: {cpu: .01 for cpu in cpus})
        context = dict(Path=Path, v3=v3,
            os=SimpleNamespace(sched_getaffinity=lambda _pid: logical, cpu_count=lambda: 192,
                statvfs=lambda _path: SimpleNamespace(f_bavail=10485760, f_frsize=4096)),
            engine=SimpleNamespace(topology_for=lambda cpus: {cpu: (0, cpu % 12) for cpu in cpus},
                ensure_absent=lambda _path: None), time=SimpleNamespace(time=lambda: 1),
            CANONICAL_ROOT=Path("/science"), PREFIX="new_half2_only",
            RESOURCE_POLICY="human_authorized_measured_cpu_pool_20261016_r3")
        exec(compile(functions, str(SOURCE), "exec"), context)
        available = 172569196
        def proc_text(path, *args, **kwargs):
            return ("200.0 150.0 120.0 1/100 1\n" if path.as_posix() == "/proc/loadavg"
                else f"MemAvailable: {available} kB\nMemTotal: 200000000 kB\n")
        with mock.patch.object(Path, "read_text", autospec=True, side_effect=proc_text), \
                mock.patch.object(Path, "exists", return_value=False):
            observed = context["fresh_target_admission"](Path("/science"), "node006",
                logical, selected, {})
            self.assertEqual(observed["resources"]["load_1m"], 200)
            self.assertIs(observed["load_is_independent_veto"], False)
            available = 100663295
            with self.assertRaisesRegex(RuntimeError, "96GiB"):
                context["fresh_target_admission"](Path("/science"), "node006", logical, selected, {})
        with self.assertRaisesRegex(RuntimeError, "24 available logical"):
            context["validate_cpu_binding"](logical, logical[:-1], {cpu: (0, cpu % 12) for cpu in logical})
        selector = next(item for item in tree.body if isinstance(item, ast.FunctionDef)
                        and item.name == "select_idle_pairs")
        self.assertIn("eligible[:12]", ast.unparse(selector))
        self.assertNotIn("resource_snapshot", {item.func.attr for item in ast.walk(functions)
            if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute)})


if __name__ == "__main__":
    unittest.main()
