"""FIRST3 six-case source/own-held wiring and single-submit contracts only."""
import ast
from contextlib import redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_epa_88101_six_fixed_basis_held_20261102_r1 as worker
import prepare_submit_stage1b_epa_88101_six_held_once_20261102_r1 as control


def visibility(case, node):
    return dict(state="SIX_EPA_SELECTED_HELD_INPUT_RUNTIME_VISIBLE_ONLY", case=case, node=node, uid=1004, gid=1008,
        original_scoring=worker.SCORING.as_posix(), own_metadata_matches=True, runtime=dict(python="3.10.14", numpy="2.1.3"),
        resource_ready_at_capture=True, mem_available_kib=4194304, affinity_cpu_count=192, captured_at_epoch=control.time.time(),
        arrays_read=False, scientific_execution=False, inputs=[dict(role=role, **row, bytes=row["max_bytes"],
            present=True, readable=True, ready=True) for role, row in control.source_inputs(case).items()])


class FirstSixHeldContracts(unittest.TestCase):
    def test_first_fixed_actual_six_graph_acceptances_original_score_and_unique_cases(self):
        config = control.definition()
        self.assertEqual(config, worker.binding_definition())
        self.assertEqual([worker.specification(case)["K_op"] for case in worker.CASES], [85, 80, 69, 362, 327, 295])
        self.assertEqual([worker.specification(case)["held_rows"] for case in worker.CASES], [8760, 8784, 8760, 8760, 8784, 8760])
        for case in worker.CASES:
            target = worker.specification(case)
            self.assertLess(target["held_last_timestamp_us"], 1640995200000000)
            self.assertEqual(target["held_first_timestamp_us"], 1514764800000000 + target["fitting_rows"] * 3600000000)
            item = control.task(case, "node003")
            self.assertEqual((item["cpu_cores"], item["ram_mib"], item["max_auto_retry"], item["result_sync"], item["allowed_nodes"]), (1, 4096, 0, False, ["node003"]))
            self.assertEqual(len(control.source_inputs(case)), 10)
            self.assertFalse(any("2022" in row["path"] or "future" in row["path"] for row in control.source_inputs(case).values()))
        self.assertEqual(config["mask_role"], "coverage_only_not_filled_values_as_truth")
        self.assertFalse(config["scoring_truth_or_reconstruction_error_claimed"])
        wire, inventory = control.members(); self.assertLessEqual(len(wire), 65536)
        self.assertEqual([row["name"] for row in inventory], list(control.NAMES))
        for module in (worker, control): ast.parse(Path(module.__file__).read_bytes(), feature_version=(3, 10))
        ast.parse(control.NODE, feature_version=(3, 10))

    def test_first_own_saved_arrays_headers_calendar_and_original_score_one_call(self):
        import numpy as np
        for case in worker.CASES:
            target = worker.specification(case); specs = worker.input_specs(case)
            originals, boundary = dict(artifacts={}), dict(artifacts={})
            for role, (name, _, shape, dtype) in specs.items():
                (originals if role in ("graph_ids", "basis", "center") else boundary)["artifacts"][name] = dict(shape=shape, dtype=dtype)
            class Header:
                def __init__(self, shape, dtype): self.shape, self.dtype = tuple(shape), dtype
                def __getitem__(self, index): return target["held_first_timestamp_us" if index == 0 else "held_last_timestamp_us"]
            calls = []
            def load(path, **kwargs):
                self.assertIsInstance(path, Path); self.assertEqual(kwargs, dict(mmap_mode="r", allow_pickle=False))
                matching = [(role, value) for role, value in specs.items() if path.as_posix() == value[1] + "/" + value[0]]
                self.assertEqual(len(matching), 1); role, spec = matching[0]; calls.append(role)
                return Header(spec[2], spec[3])
            fake_np = SimpleNamespace(load=load, array_equal=lambda a, b: True, all=np.all, diff=lambda ticks: np.asarray([3600000000]))
            with patch.object(worker, "metadata", return_value=(originals, boundary)):
                arrays = worker.read_inputs(case, fake_np)
            self.assertEqual(calls, list(specs))
            scoring = SimpleNamespace(score_fixed_subspace=Mock(return_value={"synthetic": True}))
            self.assertEqual(worker.score(case, arrays, scoring), {"synthetic": True})
            scoring.score_fixed_subspace.assert_called_once_with(arrays["held_training_model_input_z"], arrays["basis"], arrays["center"], arrays["held_training_observed"], rank=target["K_op"])

    def test_first_fresh_selected_node_result_retained_failure_stop_and_exact_sole_cli(self):
        case, node = next(iter(worker.CASES)), "node003"; item = control.task(case, node)
        inventory = [dict(name=name, bytes=20) for name in control.NAMES]
        prepared = dict(state="SIX_HELD_NEW_SOURCE_INSTALLED_NOT_SUBMITTED", members=inventory)
        events = []; session = Mock(selected_gateway="GPU2"); manager = Mock()
        manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        actual = dict(signature=item["signature"], cmd=item["command"], cwd=control.ROOT, cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)
        with patch.object(control, "definition"), patch.object(control, "require_unattempted"), patch.object(control, "members", return_value=(b"memory", inventory)), \
                patch.object(control.Path, "read_text", return_value=json.dumps(prepared)), patch.object(control, "save", side_effect=lambda label, value: events.append((label, value))), \
                patch.object(control.access, "KeyObservationSession", return_value=manager), \
                patch.object(control.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="submitted t99991", stderr="")) as cli, \
                patch.object(control.records, "exact_queue_records", return_value={"t99991": actual}):
            session.node.return_value = SimpleNamespace(returncode=2, stdout="retained failure", stderr="")
            with self.assertRaises(RuntimeError): control.submit(case, node)
            cli.assert_not_called(); session.node.assert_called_once()
            self.assertEqual(events[1], (case + "_visibility", dict(selected_gateway="GPU2", returncode=2, stdout="retained failure", stderr="")))
            events.clear(); session.node.reset_mock()
            session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(visibility(case, node)), stderr="")
            self.assertEqual(control.submit(case, node)["task_id"], "t99991")
            session.node.assert_called_once(); cli.assert_called_once()
            self.assertEqual(cli.call_args.args[0], item["argv"])
        bad = visibility(case, node); bad["captured_at_epoch"] -= 121
        with self.assertRaises(RuntimeError): control.validate_visibility(case, node, bad)
        with patch.dict(os.environ, {key: "synthetic" for key in control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(control, "submit", side_effect=RuntimeError("synthetic hold")), patch.object(control, "save"), redirect_stdout(io.StringIO()):
            self.assertEqual(control.main(["submit", "--case", case, "--node", node]), 2)
            self.assertTrue(all(key not in os.environ for key in control.access.PASSWORD_ENVIRONMENTS))


if __name__ == "__main__": unittest.main()
