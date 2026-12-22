"""FIRST Path API-contract and unchanged-science checks; not runtime2.1.3 science."""
import ast
import json
from pathlib import Path, PurePosixPath
import unittest

LOCAL = Path(__file__).resolve().parents[1]
REVISION = LOCAL / "scripts/revision"
OLD = "stage1b_epa_88101_boundaries_20261101_r1"
NEW = "stage1b_epa_88101_boundaries_20261101_r2"
CONTROLLER = "prepare_submit_stage1b_epa_88101_boundaries_once_20261101_"


class NewPathFixContracts(unittest.TestCase):
    def test_two_actual_mmap_expressions_supply_concrete_Path_API_only(self):
        tree = ast.parse((REVISION / (NEW + ".py")).read_text(encoding="utf-8"), feature_version=(3, 10))
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "np" and node.func.attr == "load"
            and any(keyword.arg == "mmap_mode" for keyword in node.keywords)]
        self.assertEqual(len(calls), 2)
        captured = []
        test = self

        class ConcretePathMmapAPI:
            @staticmethod
            def load(filename, *, mmap_mode, allow_pickle):
                test.assertIsInstance(filename, Path)
                test.assertTrue(callable(filename.resolve))
                test.assertEqual((mmap_mode, allow_pickle), ("r", False))
                captured.append(filename.name)

        for call in calls:
            expression = ast.Expression(body=call)
            eval(compile(expression, "<new actual mmap Path API contract>", "eval"),
                dict(np=ConcretePathMmapAPI, Path=Path, SOURCE=PurePosixPath("/synthetic/epa")))
        self.assertEqual(captured, ["primary_stream_values.npy", "training_timestamps_us.npy"])
        # This is a path/API test, not a claim that local NumPy equals remote2.1.3.

    def test_only_identity_and_two_Path_calls_differ_in_worker_science(self):
        old_worker = (REVISION / (OLD + ".py")).read_text(encoding="utf-8")
        worker = (REVISION / (NEW + ".py")).read_text(encoding="utf-8")
        normalized = worker.replace(NEW, OLD)
        for filename in ("primary_stream_values.npy", "training_timestamps_us.npy"):
            normalized = normalized.replace('np.load(Path(SOURCE / "' + filename + '"), mmap_mode="r", allow_pickle=False)',
                'np.load(SOURCE / "' + filename + '", mmap_mode="r", allow_pickle=False)')
        self.assertEqual(normalized, old_worker)
        controller = (REVISION / (CONTROLLER + "r2.py")).read_text(encoding="utf-8")
        old_config = json.loads((LOCAL / "configs" / (OLD + ".json")).read_text(encoding="utf-8"))
        config = json.loads((LOCAL / "configs" / (NEW + ".json")).read_text(encoding="utf-8"))
        config.pop("recovery_scope")  # Staged execution is covered by its new focused tests.
        config["schema"], config["state"] = old_config["schema"], old_config["state"]
        self.assertEqual(config, old_config)
        for source in (worker, controller, Path(__file__).read_text(encoding="utf-8")):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
