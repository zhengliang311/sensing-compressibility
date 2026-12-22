"""FIRST2 new-cohort wiring contracts only; no remote, CLI or science test suite."""
import ast
from contextlib import nullcontext
import importlib.util
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_epa_88101_l1_training_guidance_20261102_r1 as worker
import prepare_submit_stage1b_epa_88101_l1_training_guidance_once_20261102_r1 as control


class FirstNewCohortContracts(unittest.TestCase):
    def test_first_fixed_cohort_inputs_schedule_and_no_retired_case_execution(self):
        config = json.loads(control.CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(config, worker.binding_definition())
        self.assertEqual(control.definition(), config)
        spec = config["source_definition"]
        self.assertEqual((spec["N"], spec["K_op"], spec["graph_task"], spec["boundary_task"]), (76, 63, "t26934", "t26116"))
        self.assertTrue(all(row.startswith("/home/") and "\\" not in row
            for row in (control.ROOT, control.PYTHON, control.SNAPSHOT, control.OUTPUT,
                *config["original_math"].values(), *spec["source_records"].values())))
        inputs = control.source_inputs(config)
        self.assertEqual(len(inputs), 12)
        self.assertFalse(any("train_model_input" in row["path"] or "observed.npy" in row["path"]
            or "held_training" in row["path"] for row in inputs.values()))
        order = control.task("node003")
        self.assertEqual((order["allowed_nodes"], order["cpu_cores"], order["ram_mib"], order["max_auto_retry"], order["result_sync"]), (["node003"], 1, 4096, 0, False))
        self.assertNotIn("sbatch", order["command"])
        for source in (Path(worker.__file__), Path(control.__file__)):
            tree = ast.parse(source.read_text(encoding="utf-8"), feature_version=(3, 10))
            forbidden = {"hash", "sha256", "eigh", "eigsh", "build_training_graph", "read_fitting_arrays", "load_guidance"}
            calls = [node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
                for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))]
            self.assertFalse(forbidden.intersection(calls))
            self.assertNotIn("CASES", {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)})
        failed = SimpleNamespace(returncode=2, stdout="not-json", stderr="fixed failure")
        with mock.patch.object(control, "save") as save:
            with self.assertRaises(RuntimeError):
                control.retain("new_result", failed, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], "not-json")

    def test_first_one_order_original_guidance_consumers_and_exclusive_publication(self):
        import numpy as np
        import scipy.sparse as sp
        path = ROOT / "scripts/revision/stage1b_source_bound_train_only_guidance_20261020_r2.py"
        module_spec = importlib.util.spec_from_file_location("first_epa_guidance_pure_class", path)
        guidance = importlib.util.module_from_spec(module_spec); sys.modules[module_spec.name] = guidance
        module_spec.loader.exec_module(guidance)
        ids = np.asarray(["06-001-%04d" % i for i in range(76)], dtype="U11")
        basis = np.eye(76, dtype=np.float64); center = np.arange(76, dtype=np.float64)
        parameters = dict(center=np.ones(76), scale=np.ones(76))
        operator = sp.eye(76, format="csr", dtype=np.float64)
        ranking = np.arange(75, -1, -1, dtype=np.int64)
        order = mock.Mock(return_value=(ranking, ids[ranking], dict(N=76, K_op=63, complete_permutation=True)))
        actual_guidance = []
        def join(*args):
            value = guidance.Guidance(*args); actual_guidance.append(value); return value
        output, files, directories = worker.OUTPUT, {}, set()
        def mkdir_memory(path, **kwargs):
            key = path.as_posix()
            if key in directories:
                raise FileExistsError(key)
            directories.add(key)
        def open_memory(path, mode, **kwargs):
            self.assertIn(mode, ("x", "xb"))
            key = path.as_posix()
            if key in files:
                raise FileExistsError(key)
            stream = io.BytesIO() if "b" in mode else io.StringIO()
            files[key] = stream
            return nullcontext(stream)
        graph = dict(summary=dict(operator_construction=dict(operator_sha256="existing-reference-not-computed")))
        with mock.patch.object(worker.Path, "mkdir", autospec=True, side_effect=mkdir_memory), \
                mock.patch.object(worker.Path, "open", autospec=True, side_effect=open_memory), \
                mock.patch.object(worker, "read_metadata", return_value=(graph, {})), \
                mock.patch.object(worker, "read_guidance_assets", return_value=(ids, basis, center, parameters, operator)):
            report = worker.publish(np=np, sp=sp, math=(SimpleNamespace(complete_order=order), object(), SimpleNamespace(Guidance=join)),
                task="t99999", node="node003", resources=dict(mem_available_kib=4194304))
            self.assertEqual(order.call_count, 1)
            self.assertEqual(directories, {output.as_posix()})
            joined = actual_guidance[0]
            self.assertIs(joined.analysis_center, center)
            self.assertIs(joined.normalized_laplacian, operator)
            self.assertIs(joined.complete_ranking, ranking)
            self.assertTrue(np.array_equal(joined.centered_graph_input(np.zeros((2, 76), dtype=np.float64)), -np.broadcast_to(center, (2, 76))))
            self.assertTrue(np.array_equal(np.load(io.BytesIO(files[(output / "ranking.npy").as_posix()].getvalue()), allow_pickle=False), ranking))
            self.assertTrue(np.array_equal(np.load(io.BytesIO(files[(output / "ranked_node_ids.npy").as_posix()].getvalue()), allow_pickle=False), ids[ranking]))
            self.assertEqual(report["full_ranking_computations"], 1)
            self.assertFalse(report["observations_or_held_or_future_arrays_read"])
            self.assertTrue(report["guidance_summary"]["sample_lmmse_guidance_loaded"])
            self.assertEqual(json.loads(files[(output / "guidance.json").as_posix()].getvalue())["K_op"], 63)
            with self.assertRaises(FileExistsError):
                worker.write_json(output / "complete.json", {})


if __name__ == "__main__":
    unittest.main()
