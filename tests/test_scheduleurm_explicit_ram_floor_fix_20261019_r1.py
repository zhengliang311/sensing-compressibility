"""Actual four-task resource regression, entirely in memory."""

import copy
import importlib.util
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLED = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\venv\Lib\site-packages\scheduleurm\skill")
spec = importlib.util.spec_from_file_location("ram_fix", ROOT / "scripts/revision/scheduleurm_explicit_ram_floor_fix_20261019_r1.py")
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


class ExplicitRamFloorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module = types.ModuleType("candidate_explicit_ram_floor")
        sys.modules[module.__name__] = module
        source = fix.patched_source((INSTALLED / fix.RELATIVE_PATH).read_text(encoding="utf-8"))
        exec(compile(source, fix.RELATIVE_PATH, "exec"), module.__dict__)
        cls.m = module

    def deps(self):
        m = self.m
        return m.ResourceEstimateDeps(
            maybe_lower_explicit_resource_estimate=m.maybe_lower_explicit_resource_estimate,
            effective_est_vram=lambda *a: 0, effective_est_ram=lambda *a: 0,
            live_sibling_ram_floor=m.live_sibling_ram_floor,
            live_sibling_resource_estimate_index=m.live_sibling_resource_estimate_index,
            description_sibling_resource_estimate_index=m.description_sibling_resource_estimate_index,
            now=lambda: 1000)

    def task(self, identifier, signature, ram, explicit=True):
        return {"id": identifier, "status": "queued", "project": "sensing-compressibility",
                "signature": signature, "description": identifier, "est_vram_mb": 0,
                "est_vram_mb_explicit": True, "ram_mb": ram, "ram_mb_explicit": explicit}

    def test_actual_project_and_row_prefix_cannot_shrink_four_explicit_budgets(self):
        prefix = "sensing-compressibility/tamu-load-training-graph-20261018-r1"
        tasks = [self.task("t10575", "sensing-compressibility/t4124-cut09593750-upper-20261018-r1", 65536)]
        tasks.extend(self.task(f"t1057{i + 6}", f"{prefix}/finalize/{view}", 8192)
                     for i, view in enumerate(("train_janfeb_hold_marapr", "train_janapr_hold_mayjun", "full_training")))
        history = {f"{prefix}/row/{i}": {"ram_mb": 264, "project": "sensing-compressibility"} for i in range(228)}
        self.m.refresh_queued_resource_estimates({"tasks": tasks}, history, deps=self.deps())
        self.assertEqual([task["ram_mb"] for task in tasks], [65536, 8192, 8192, 8192])
        for task in tasks:
            self.assertNotIn("last_resource_estimate_update", task)

    def test_explicit_same_family_and_exact_history_cannot_lower(self):
        for kind in ("ram_live_family", "ram_exact_history"):
            task = self.task("test", "signature", 65536)
            changed = self.m._apply_live_family_estimate(
                task, "ram_mb", 264, min_mb=512, explicit=True, kind=kind, deps=self.deps())
            self.assertFalse(changed)
            self.assertEqual(task["ram_mb"], 65536)

    def test_explicit_larger_same_family_observation_can_raise(self):
        task = self.task("test", "signature", 8192)
        self.assertTrue(self.m._apply_live_family_estimate(
            task, "ram_mb", 20000, min_mb=512, explicit=True, kind="ram_live_family", deps=self.deps()))
        self.assertEqual(task["ram_mb"], 24000)

    def test_nonexplicit_project_fallback_still_lowers(self):
        task = self.task("test", "signature", 8192, explicit=False)
        self.assertTrue(self.m._apply_learned_fallback_estimate(
            task, "ram_mb", {"observed_mb": 264, "scope": "project", "sample_count": 228},
            min_mb=512, explicit=False, kind="ram_learned_project", deps=self.deps()))
        self.assertEqual(task["ram_mb"], 512)

    def test_vram_lowering_and_cpu_only_zero_are_unchanged(self):
        task = {"est_vram_mb": 8192}
        self.assertTrue(self.m._apply_live_family_estimate(
            task, "est_vram_mb", 264, min_mb=256, explicit=True, kind="vram_live_family", deps=self.deps()))
        self.assertEqual(task["est_vram_mb"], 317)
        task = {"est_vram_mb": 0}
        self.assertFalse(self.m._apply_live_family_estimate(
            task, "est_vram_mb", 20000, min_mb=256, explicit=True, kind="vram_live_family", deps=self.deps()))
        self.assertEqual(task["est_vram_mb"], 0)


if __name__ == "__main__":
    unittest.main()
