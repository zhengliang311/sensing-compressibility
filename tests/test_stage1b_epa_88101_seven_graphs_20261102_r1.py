"""FIRST three seven-view wiring contracts; metadata/headers/mocks, no science."""
import ast
import copy
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_epa_88101_seven_training_graphs_20261102_r1 as worker
import prepare_submit_stage1b_epa_88101_seven_graphs_once_20261102_r1 as control


def manifest(case):
    target = worker.specification(case)
    summary = {key: target[key] for key in ("case", "scale", "view", "train_rows", "train_first_timestamp_us",
        "train_last_timestamp_us", "training_observed_count")}
    summary.update(retained_stations=target["N"], selected_geometry_unresolved=0)
    return dict(schema=worker.BOUNDARY_SCHEMA, scale_id=target["scale_id"], source_unit="Micrograms/cubic meter (LC)",
        source_task_id="t24652", physical_axis="node_ids.npy", timestamp_unit="microseconds", summary=summary,
        training_cohort_definition=dict(primary_parameter="88101", fitting_view=target["view"],
            source_task_id="t24652", original_static_cohort_replaced=False),
        artifacts={name: dict(shape=shape, dtype=dtype) for name, (shape, dtype) in worker.array_specs(case).items()},
        POC_selection_or_eligibility_recomputed=False, fitting_center_or_scale_recomputed=False,
        source_arrays_modified=False, validation_or_future_read=False)


def visibility(case, node):
    return dict(state="EPA_SEVEN_SELECTED_VIEW_INPUT_RUNTIME_VISIBLE_ONLY", case=case, node=node, uid=1004, gid=1008,
        all_sources_readable=True, own_fit_manifest_matches=True, resources=worker.resource_plan(case),
        arrays_or_csv_bodies_read=False, scientific_execution=False,
        original_adapter=worker.GRAPH_CLOSURE.as_posix() + "/stage1b_epa_air_graph_adapter_20261017.py",
        runtime=dict(python="3.10.14", numpy="2.1.3"), captured_at_epoch=control.time.time(),
        resource_ready_at_capture=True, mem_available_kib=worker.resource_plan(case)["ram_mib"] * 1024,
        affinity_cpu_count=worker.resource_plan(case)["jobs"], inputs=[dict(role=key, **value,
            bytes=value["max_bytes"], present=True, readable=True, ready=True)
            for key, value in control.source_inputs(case).items()])


class SevenNaturalGraphContracts(unittest.TestCase):
    def test_fixed_actual_seven_boundaries_shape_budget_and_original_mathematics(self):
        binding = control.definition()
        self.assertEqual(len(binding["cases"]), 7)
        self.assertNotIn("L1__full_training", binding["cases"])
        self.assertEqual([row["N"] for row in binding["cases"].values()], [102, 95, 84, 312, 412, 371, 335])
        self.assertEqual([row["ram_mib"] for row in binding["resources"].values()], [8192, 8192, 8192, 16384, 8192, 12288, 12288])
        self.assertEqual([row["cpu_cores"] for row in binding["resources"].values()], [4, 4, 4, 8, 8, 8, 8])
        bad = copy.deepcopy(binding)
        bad["cases"]["L2__full_training"]["N"] = 76
        with self.assertRaises(RuntimeError):
            worker.validate_binding(bad)
        for case in worker.CASES:
            item = control.task(case, "node003")
            self.assertEqual((item["max_auto_retry"], item["result_sync"], item["allowed_nodes"]), (0, False, ["node003"]))
            self.assertIn("--case " + case + " --write", item["command"])
            self.assertEqual(len(control.source_inputs(case)), 7)
            self.assertFalse(any("held" in row["path"].rsplit("/", 1)[-1] or "future" in row["path"]
                for row in control.source_inputs(case).values()))
            self.assertFalse(worker.resource_plan(case)["peak_rss_observed"])
        wire, inventory = control.members()
        self.assertLessEqual(len(wire), 65536)
        self.assertEqual([row["name"] for row in inventory], list(control.NAMES))
        self.assertIn("snapshot.mkdir();output.mkdir();installed=[]", control.INSTALL)
        for path in (worker.__file__, control.__file__):
            ast.parse(Path(path).read_bytes(), feature_version=(3, 10))
        ast.parse(control.NODE, feature_version=(3, 10))

    def test_each_view_own_axis_time_center_and_training_only_adapter_call(self):
        binding = json.loads(control.CONFIG.read_text(encoding="utf-8"))
        class Header:
            def __init__(self, shape, dtype, target):
                self.shape, self.dtype, self.target = tuple(shape), dtype, target
            def __getitem__(self, index):
                return self.target["train_first_timestamp_us" if index == 0 else "train_last_timestamp_us"]
        for case in worker.CASES:
            saved = manifest(case)
            target = worker.specification(case)
            calls = []
            def load(path, **kwargs):
                self.assertIsInstance(path, Path)
                self.assertEqual(kwargs, dict(mmap_mode="r", allow_pickle=False))
                self.assertEqual(path.parent.as_posix(), target["boundary"])
                calls.append(path.name)
                return Header(*worker.array_specs(case)[path.name], target)
            with patch.object(worker.Path, "open", return_value=io.StringIO("{}")), patch.object(worker.json, "load", return_value=saved):
                arrays, _ = worker.read_fitting_arrays(case, binding, SimpleNamespace(load=load))
            self.assertEqual(calls, list(worker.TRAIN_FILES))
            adapter = SimpleNamespace(build_training_graph=Mock(return_value="synthetic"))
            self.assertEqual(worker.fit_graph(case, arrays, Path("/synthetic"), adapter), "synthetic")
            self.assertEqual(adapter.build_training_graph.call_args.kwargs,
                dict(workspace=Path("/synthetic"), jobs=worker.resource_plan(case)["jobs"]))
            bad = copy.deepcopy(saved)
            bad["summary"]["train_last_timestamp_us"] += 3600000000
            with self.assertRaises(RuntimeError):
                worker.validate_manifest(case, bad)
            bad = copy.deepcopy(saved)
            bad["training_cohort_definition"]["fitting_view"] = "full_training_from_different_fold"
            with self.assertRaises(RuntimeError):
                worker.validate_manifest(case, bad)

    def test_one_selected_request_raw_result_before_parse_stop_and_exact_single_cli(self):
        case, node = "L2__full_training", "node003"
        item = control.task(case, node)
        inventory = [dict(name=name, bytes=20) for name in control.NAMES]
        prepared = dict(state="SEVEN_GRAPH_TWO_NEW_MEMBERS_INSTALLED_NOT_SUBMITTED", members=inventory,
            original_closure_reinstallation=False)
        saved = []
        session = Mock(selected_gateway="GPU2")
        context = Mock()
        context.__enter__ = Mock(return_value=session)
        context.__exit__ = Mock(return_value=False)
        actual = dict(signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
            cpu_cores=item["cpu_cores"], ram_mb=item["ram_mib"], allowed_nodes=[node], max_auto_retry=0)
        with patch.object(control, "definition"), patch.object(control, "require_unattempted", return_value=[]), \
                patch.object(control, "members", return_value=(b"synthetic", inventory)), \
                patch.object(control.Path, "read_text", return_value=json.dumps(prepared)), \
                patch.object(control, "save", side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(control.access, "KeyObservationSession", return_value=context) as connect, \
                patch.object(control.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="submitted t99990", stderr="")) as cli, \
                patch.object(control.records, "exact_queue_records", return_value={"t99990": actual}):
            session.node.return_value = SimpleNamespace(returncode=1, stdout="retained failure", stderr="")
            with self.assertRaisesRegex(RuntimeError, "selected graph request incomplete"):
                control.submit(case, node)
            self.assertEqual(saved[0][0], case + "_submission_intent")
            self.assertEqual(saved[1], (case + "_visibility", dict(selected_gateway="GPU2", returncode=1,
                stdout="retained failure", stderr="")))
            cli.assert_not_called()
            session.node.assert_called_once()
            connect.assert_called_once()
            saved.clear()
            session.node.reset_mock()
            session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(visibility(case, node)), stderr="")
            result = control.submit(case, node)
            self.assertEqual((result["state"], result["task_id"]), ("EPA_NATURAL_GRAPH_SUBMITTED_ONLY", "t99990"))
            self.assertEqual(cli.call_args.args[0], item["argv"])
            cli.assert_called_once()
            session.node.assert_called_once()
            self.assertEqual(saved[1][0], case + "_visibility")
            self.assertEqual(saved[1][1]["returncode"], 0)
        with patch.dict(os.environ, {key: "synthetic" for key in control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(control, "submit", side_effect=RuntimeError("synthetic stop")), patch.object(control, "save"), \
                patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(control.main(["submit", "--case", case, "--node", node]), 2)
            self.assertTrue(all(key not in os.environ for key in control.access.PASSWORD_ENVIRONMENTS))


if __name__ == "__main__":
    unittest.main()
