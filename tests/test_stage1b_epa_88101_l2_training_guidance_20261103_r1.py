"""FIRST3 L2 binding contracts only; no real sources, remote or old math suites."""
import ast
from contextlib import nullcontext
import copy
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
import stage1b_epa_88101_l2_training_guidance_20261103_r1 as worker


class FirstL2BindingContracts(unittest.TestCase):
    def test_first_exact_L2_config_inputs_and_no_old_case_execution(self):
        config = json.loads((ROOT / "configs" / (worker.NAME + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(config, worker.binding_definition())
        definition = config["source_definition"]
        self.assertEqual((definition["N"], definition["K_op"], definition["graph_task"], definition["boundary_task"]),
            (312, 272, "t26960", "t26120"))
        self.assertTrue(definition["all_budgets_use_one_saved_ranking_prefix"])
        inputs = worker.source_inputs()
        self.assertEqual(len(inputs), 12)
        self.assertFalse(any("train_model_input" in row["path"] or "observed.npy" in row["path"]
            or "held_training" in row["path"] or "L1__" in row["path"] for row in inputs.values()))
        self.assertLess(312 * 312 * 8 + 256, inputs["full_node_basis"]["max_bytes"])
        self.assertTrue(all(row["path"].startswith("/home/") and "\\" not in row["path"] for row in inputs.values()))
        self.assertEqual(config["execution"], dict(cpu_cores=1, ram_mib=4096, timeout_seconds=600,
            blas_threads=1, allowed_nodes=list(worker.NODES), max_auto_retry=0, result_sync=False))
        tree = ast.parse(Path(worker.__file__).read_text(encoding="utf-8"), feature_version=(3, 10))
        calls = [node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))]
        self.assertFalse({"hash", "sha256", "eigh", "eigsh", "build_training_graph", "read_fitting_arrays", "load_guidance"}.intersection(calls))
        self.assertEqual(calls.count("complete_order"), 1)
        self.assertNotIn("CASES", {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)})

    def test_first_reject_cross_cohort_graph_or_boundary_metadata(self):
        graph = dict(schema=worker.GRAPH_NAME, scheduler_task_id="t26960", case=worker.CASE,
            scale_id=worker.SCALE, view="full_training", state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
            source_view=worker.BOUNDARY.as_posix(), boundary_task_id="t26120",
            summary=dict(physical_node_count=312, K_op=272, fitting_rows=35064, complete_spectrum=True, resolved=True),
            held_block_read=False, validation_or_future_read=False,
            artifacts={"node_ids.npy": dict(shape=[312], dtype="<U11"),
                "node_basis.npy": dict(shape=[312, 312], dtype="float64"),
                "analysis_center_z.npy": dict(shape=[312], dtype="float64")})
        boundary = dict(schema="stage1b_epa_88101_boundaries_20261101_r2", scale_id=worker.SCALE,
            source_unit="Micrograms/cubic meter (LC)", source_task_id="t24652",
            summary=dict(case=worker.CASE, retained_stations=312, train_rows=35064),
            training_cohort_definition=dict(primary_parameter="88101", fitting_view="full_training", source_task_id="t24652"),
            validation_or_future_read=False, artifacts={"node_ids.npy": dict(shape=[312], dtype="<U11")})
        def check(graph_record, boundary_record):
            with mock.patch.object(worker.Path, "read_text", side_effect=[json.dumps(graph_record), json.dumps(boundary_record)]):
                return worker.read_metadata()
        self.assertEqual(check(graph, boundary), (graph, boundary))
        for key, value in (("scheduler_task_id", "t26934"), ("boundary_task_id", "t26116"), ("case", "L1__full_training")):
            wrong = copy.deepcopy(graph); wrong[key] = value
            with self.assertRaises(RuntimeError):
                check(wrong, boundary)
        wrong = copy.deepcopy(graph); wrong["summary"]["K_op"] = 63
        with self.assertRaises(RuntimeError):
            check(wrong, boundary)
        wrong = copy.deepcopy(boundary); wrong["artifacts"]["node_ids.npy"]["shape"] = [76]
        with self.assertRaises(RuntimeError):
            check(graph, wrong)

    def test_first_one_order_and_original_L2_guidance_join_in_memory(self):
        import numpy as np
        import scipy.sparse as sp
        spec = importlib.util.spec_from_file_location("first_L2_guidance_class",
            ROOT / "scripts/revision/stage1b_source_bound_train_only_guidance_20261020_r2.py")
        guidance = importlib.util.module_from_spec(spec); sys.modules[spec.name] = guidance; spec.loader.exec_module(guidance)
        ids = np.asarray(["06-001-%04d" % i for i in range(312)], dtype="U11")
        basis = np.eye(312, dtype=np.float64); center = np.arange(312, dtype=np.float64)
        parameters = dict(center=np.ones(312), scale=np.ones(312))
        operator = sp.eye(312, format="csr", dtype=np.float64)
        ranking = np.arange(311, -1, -1, dtype=np.int64)
        order = mock.Mock(return_value=(ranking, ids[ranking], dict(N=312, K_op=272, complete_permutation=True)))
        joins, files, directories = [], {}, set()
        def join(*args):
            value = guidance.Guidance(*args); joins.append(value); return value
        def mkdir_memory(path, **kwargs):
            key = path.as_posix()
            if key in directories:
                raise FileExistsError(key)
            directories.add(key)
        def open_memory(path, mode, **kwargs):
            self.assertIn(mode, ("x", "xb")); key = path.as_posix()
            if key in files:
                raise FileExistsError(key)
            stream = io.BytesIO() if "b" in mode else io.StringIO(); files[key] = stream
            return nullcontext(stream)
        graph = dict(summary=dict(operator_construction=dict(operator_sha256="existing-reference-only")))
        with mock.patch.object(worker.Path, "mkdir", autospec=True, side_effect=mkdir_memory), \
                mock.patch.object(worker.Path, "open", autospec=True, side_effect=open_memory), \
                mock.patch.object(worker, "read_metadata", return_value=(graph, {})), \
                mock.patch.object(worker, "read_guidance_assets", return_value=(ids, basis, center, parameters, operator)):
            report = worker.publish(np=np, sp=sp, math=(SimpleNamespace(complete_order=order), object(), SimpleNamespace(Guidance=join)),
                task="t99999", node="node003", resources=dict(mem_available_kib=4194304))
            self.assertEqual(order.call_count, 1)
            self.assertEqual(order.call_args.args[0].shape, (312, 272))
            self.assertIs(joins[0].analysis_center, center)
            self.assertIs(joins[0].normalized_laplacian, operator)
            self.assertIs(joins[0].complete_ranking, ranking)
            self.assertTrue(np.array_equal(joins[0].centered_graph_input(np.zeros((2, 312))), -np.broadcast_to(center, (2, 312))))
            self.assertEqual(directories, {worker.OUTPUT.as_posix()})
            self.assertTrue(np.array_equal(np.load(io.BytesIO(files[(worker.OUTPUT / "ranking.npy").as_posix()].getvalue()), allow_pickle=False), ranking))
            self.assertTrue(np.array_equal(np.load(io.BytesIO(files[(worker.OUTPUT / "ranked_node_ids.npy").as_posix()].getvalue()), allow_pickle=False), ids[ranking]))
            self.assertEqual(report["guidance_summary"]["low_frequency_basis_shape"], [312, 272])
            self.assertTrue(report["guidance_summary"]["sample_lmmse_guidance_loaded"])
            self.assertEqual(report["full_ranking_computations"], 1)
            self.assertFalse(report["observations_or_held_or_future_arrays_read"])
            self.assertFalse(report["sensor_quantity_or_service_requirement_selected"])
            self.assertEqual(json.loads(files[(worker.OUTPUT / "guidance.json").as_posix()].getvalue())["K_op"], 272)
            with self.assertRaises(FileExistsError):
                worker.write_json(worker.OUTPUT / "complete.json", {})


if __name__ == "__main__":
    unittest.main()
