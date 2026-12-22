"""Only new upper target/boundary/dispatch RAM contracts; no original science."""
import ast
from copy import deepcopy
import fnmatch
import importlib.util
import json
from pathlib import Path, PurePosixPath
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL = Path(__file__).resolve().parents[1]
NAME = "stage1_v10k_seq18_upper1_verifiedfirst_20261025_r1"
sys.path.insert(0, str(LOCAL / "scripts/revision"))
import prepare_submit_stage1_v10k_seq18_upper1_verifiedfirst_once_20261025_r1 as controller


def configuration():
    return json.loads((LOCAL / "configs" / (NAME + ".json")).read_text(encoding="utf-8"))


def ram_worker():
    config = configuration()
    settings = ("allocated_logical_cpus", "scientific_physical_cores", "memory_gib", "minimum_live_available_memory_gib",
        "load_is_independent_veto", "walltime_seconds", "watchdog_seconds", "heartbeat_seconds", "tol", "residual_gate",
        "cpu_resource_policy", "max_parallel_jobs", "max_jobs_per_node")
    engine = SimpleNamespace(CPU_NODES=tuple(config["allowed_nodes"]), topology_for=lambda cpus: "original-topology",
        ensure_absent=lambda prefix: None)
    v3 = SimpleNamespace(DirectRunError=RuntimeError,
        EXPECTED_HASHES={Path(key): value for key, value in config["scientific_dependencies"].items()},
        PYTHON_BIN=Path(controller.PYTHON), RESULT_DIR_REL=Path("figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2"))
    fresh = SimpleNamespace(engine=engine, v3=v3, RESOURCE_POLICY=config["cpu_resource_policy"],
        SETTINGS={key: config[key] for key in settings}, validate_preparation_binding=lambda value: None,
        solver_environment=None, discover_solver=None, validate_compute_chain=None, terminate_science=None,
        validate_cpu_binding=lambda *args: None, measured_resource_snapshot=lambda selected: dict(mem_available_kib=100663296))
    path = LOCAL / "scripts/revision" / (NAME + ".py")
    spec = importlib.util.spec_from_file_location("new_upper_ram_worker", path)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"stage1_v10k_seq17_half2_freshcore_worker_20261016": fresh}):
        spec.loader.exec_module(module)
    return module, path


class NewUpperDelta(unittest.TestCase):
    def test_actual_upper_dependency_geometry_and_count_policy(self):
        w, path = ram_worker(); config = configuration()
        manifest = dict(config, run_id=w.RUN_ID_PREFIX + "20261025T120000Z")
        self.assertEqual(w.validate_work_order(manifest), manifest["run_id"])
        self.assertEqual(w.INTERVAL, [.96875, .975])
        self.assertEqual(w.ACCEPTED_DEPENDENCIES["midpoint"]["task_id"], "t19682")
        self.assertIsNone(manifest["expected_count"])
        for changed in (dict(manifest, expected_count=124), dict(manifest, interval=[.9625, .96875])):
            with self.assertRaises(RuntimeError):
                w.validate_work_order(changed)
        bad = deepcopy(manifest); bad["real_boundary"]["historical_right_min"] = .96875 + 1e-10
        with self.assertRaises(RuntimeError):
            w.validate_work_order(bad)
        bad = deepcopy(manifest); bad["accepted_dependencies"]["lower"]["task_id"] = "t_other"
        with self.assertRaises(RuntimeError):
            w.validate_work_order(bad)
        staged = w.ROOT / "new-upper-stage" / w.PREFIX
        command = w.solver_command(w.ROOT, w.ROOT / "fixed-solver.py", staged, tuple(range(12)))
        self.assertIn("--lower=0.96875", command)
        self.assertIn("--upper=0.97499999999999998", command)
        self.assertNotIn("--expected-count", command)
        tree = ast.parse(path.read_bytes(), feature_version=(3, 10))
        main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
        order = []
        for node in ast.walk(main):
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else None
                if name == "sched_setaffinity": name = "setaffinity"
                if name in w.STARTUP_ORDER: order.append((node.lineno, name))
        self.assertEqual([name for _, name in sorted(order)], w.STARTUP_ORDER)

    def test_new_upper_coordinate_admission_does_not_reopen_accepted_lower(self):
        w, _ = ram_worker()
        occupied = {"root/.scheduleurm_claims/stage1_v10k/all4_w10_09625000_09687500_recert_r2"}
        patterns = []
        class MemoryPath:
            def __init__(self, value): self.value = str(value)
            def __truediv__(self, value): return MemoryPath(str(PurePosixPath(self.value) / value))
            def exists(self): return self.value in occupied
            def glob(self, pattern):
                patterns.append(pattern)
                return [MemoryPath(value) for value in occupied if str(PurePosixPath(value).parent) == self.value
                    and fnmatch.fnmatch(PurePosixPath(value).name, pattern)]
        with patch.object(w.os, "sched_getaffinity", return_value=set(range(24)), create=True):
            result = w.fresh_target_admission(MemoryPath("root"), "node002", "new-upper-run", tuple(range(24)), tuple(range(12)), {})
            self.assertTrue(result["live_target_complete"])
            self.assertTrue(patterns and set(patterns) == {"*09687500_09750000*"})
            occupied.add("root/.scheduleurm_claims/stage1_v10k/" + w.PREFIX)
            with self.assertRaises(RuntimeError):
                w.fresh_target_admission(MemoryPath("root"), "node002", "new-upper-run", tuple(range(24)), tuple(range(12)), {})

    def test_sole_upper_dispatch_binding_and_actual_four_acceptance_records(self):
        config = configuration()
        lower = json.loads(controller.admission.CONFIG.read_text(encoding="utf-8"))
        left, mid = config["accepted_dependencies"]["lower"], config["accepted_dependencies"]["midpoint"]
        identity = dict(task_id=left["task_id"], node=left["node"], run_id=left["run_id"], prefix=left["prefix"],
            interval=left["interval"], n_eigenpairs=left["count"], eigenvalue_min=left["eigenvalue_min"],
            eigenvalue_max=left["eigenvalue_max"], max_relative_residual=left["max_relative_residual"])
        proofs = dict(lower_main=dict(identity, state=left["main_state"], main="PASS"),
            lower_independent=dict(identity, state=left["independent_state"], independent="PASS"),
            midpoint_main=dict(state=mid["main_state"], main="PASS", task_id="t19682", node="node003", accepted_lower_count=119,
                spectral_max_abs_difference=mid["spectral_difference"], modal_max_abs_difference=mid["modal_difference"],
                boundary=.96875, accepted_left_max=left["eigenvalue_max"], actual_historical_right_neighbor=.9687598662728427,
                upper_expected_count=None, diagnostic124_is_completeness_evidence=False),
            midpoint_independent=dict(state=mid["independent_state"], task_id="t19682", node="node003",
                upper_expected_count=None, diagnostic_upper_count_is_completeness_witness=False,
                accepted_scope=dict(accepted_and_diagnostic_lower_count=119, spectral_match_max_abs=mid["spectral_difference"],
                    modal_match_max_abs=mid["modal_difference"], boundary=.96875,
                    historical_right_neighbor=.9687598662728427, near_start_and_midpoint_counts=[0, 0])))
        def read(path, *args, **kwargs):
            if path == controller.CONFIG: return json.dumps(config)
            if path == controller.admission.CONFIG: return json.dumps(lower)
            for key, relative in controller.ACCEPTANCE_PATHS.items():
                if path == LOCAL / relative: return json.dumps(proofs[key])
            raise AssertionError("unexpected original/science read: " + str(path))
        with patch.object(Path, "read_text", read):
            self.assertEqual(controller.validate_local_target(), config)
            proofs["midpoint_independent"]["state"] = "NOT_ACCEPTED"
            with self.assertRaises(RuntimeError): controller.validate_local_target()
        run = controller.RUN_PREFIX + "20261025T120000Z"
        prepared = dict(state="SEQ18_UPPER_PREPARED_NOT_SUBMITTED", signature=controller.SIGNATURE,
            prefix=controller.PREFIX, interval=controller.INTERVAL, complete_account_nodes=list(controller.NODES),
            account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True,
            lower_task="t18549", midpoint_task="t19682", expected_count=None, startup_order=controller.STARTUP_ORDER,
            run_id=run, command=controller.phase_command(run), allowed_nodes=["node002"], prepared_at_epoch=time.time())
        argv = controller.submission_argv(prepared)
        self.assertEqual(argv[argv.index("--cpu") + 1], "12")
        self.assertEqual(argv[argv.index("--ram-mb") + 1], "65536")
        with self.assertRaises(RuntimeError): controller.submission_argv(dict(prepared, allowed_nodes=["node004"]))
        with self.assertRaises(RuntimeError): controller.submission_argv(dict(prepared, prepared_at_epoch=time.time() - 121))
        for source in (Path(controller.__file__).read_bytes(), controller.TARGET_SOURCE, controller.NODE_SOURCE, controller.INSTALL_SOURCE, Path(__file__).read_bytes()):
            ast.parse(source, feature_version=(3, 10))


if __name__ == "__main__":
    unittest.main()
