"""FIRST new production contracts; mock science and no remote requests."""
from contextlib import ExitStack, contextmanager, redirect_stdout
from copy import deepcopy
import base64
import io
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_epa_88101_validation_service_20261109_r1 as worker
from scripts.revision import prepare_submit_stage2_epa_88101_validation_service_once_20261109_r1 as controller

ROOT = Path(__file__).resolve().parents[1]


def full_score(case, method, budget, available=True):
    """A realistic complete scalar-score schema; no model or truth is evaluated."""
    definition = worker.binding_definition()["cases"][case]
    n, k = definition["N"], definition["K_op"]
    numerical = dict(status="available" if available else "unavailable")
    if not available:
        numerical.update(unavailable_reasons=["available_sensor_count_below_K_op"], hours_below_K_op=8760)
        return dict(status="unavailable", numerical_diagnostics=numerical, scores=None, daily_epa_reference=None)
    numerical["maximum_normalized_backward_error"] = 1.234567890123456e-15
    if method == "tikhonov":
        numerical["lambda"] = float(definition["selected_lambda_by_budget"][str(budget)])
    views, daily_views = {}, {}
    for name, count in (("all_network", n), ("fixed_sentinel", n-k), ("dynamic_unretained", n-budget)):
        observed = 8760 * count
        views[name] = dict(target_observation_count=observed, requested_target_count=observed,
            zero_observation_node_count=0, sum_squared_error=12345.678901234567,
            sum_absolute_error=2345.678901234567,
            matched_information=dict(matched_reference_sum_squared_error=98765.43210987654,
                skill=.8749999988609375, skill_undefined_reason=None))
        comparison = dict(meets_reference_count=count, does_not_meet_reference_count=0,
            unassessable_count=0, total_site_denominator=count, assessable_site_denominator=count)
        daily_views[name] = dict(site_count=count, zero_observation_site_count=0,
            zero_eligible_day_site_count=0, valid_hour_count=observed,
            eligible_site_day_count=365*count,
            pooled_site_day=dict(sum_squared_error=12345.678901234567, rmse_original=1.2345678901234567,
                mae_original=1.2345678901234567, matched_reference_sum_squared_error=98765.43210987654,
                matched_information_skill=.8749999988609375, skill_undefined_reason=None),
            reference_counts={key: dict(comparison) for key in (
                "rmse_or_nrmse", "regression_R2", "rmse_original", "nrmse_percent",
                "regression_slope", "regression_intercept_original")})
    return dict(status="scored_no_service_acceptance", numerical_diagnostics=numerical,
        scores=views, daily_epa_reference=dict(views=daily_views,
            per_site=[dict(physical_id=f"synthetic-{i}", detailed_only="x" * 400) for i in range(n)]))


def report_for(case, method, shard, task):
    spec = worker.specification(case, method, shard)
    definition = worker.binding_definition()["cases"][case]
    available = method != "strict_bandlimited"
    rows = []
    for k in spec["budgets"]:
        own = PurePosixPath(spec["output"]) / f"k{k:04d}"
        rows.append(dict(budget=k,
            selected_lambda=definition["selected_lambda_by_budget"][str(k)] if method == "tikhonov" else None,
            prediction_available=available, prediction_path=(own / "prediction_original.npy").as_posix() if available else None,
            prediction_shape=[8760, spec["N"]] if available else None,
            prediction_dtype="float64" if available else None, score_path=(own / "score.json").as_posix(),
            **worker.compact_score(full_score(case, method, k, available))))
    return dict(schema=worker.NAME, state=worker.STATE, scheduler_task_id=task, node="node002", uid=1004, gid=1008,
        case=case, method=method, shard=shard, expected_budgets=spec["budgets"],
        original_requests=definition["original_requests"], results=rows,
        runtime=dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1",
            imported_modules=controller.expected_source_bindings(worker), virtual_limit_bytes=worker.MEMORY_BYTES),
        scoring_definition=worker.MODULE_NAMES["scoring"], output=spec["output"],
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], validation_rows=8760,
        prediction_semantics="decoder_output_before_retained_observed_truth_substitution",
        all_network_scoring_uses_matched_retained_observations=True,
        full_site_scores_and_predictions_retained_server_side=True,
        formal_inference_or_count_selection=False, future_read=False, retraining=False)


@contextmanager
def mocked_science(case, method, shard, root, *, available=True):
    """Exercise the new publish sequence without rerunning any accepted math."""
    modules = worker._modules()
    files, service = modules["file_binding"], modules["service"]
    events, saved = [], []
    loaded = SimpleNamespace(binding=object(), model_input_z=object(), raw_mask=object(),
        physical_ids=np.array(["synthetic-A", "synthetic-B"]), timestamps_us=object(),
        sources=object(), raw_truth_record=object())
    def retain(binding, *, sensor_budget, **kwargs):
        events.append((sensor_budget, "retain"))
        return SimpleNamespace(budget=sensor_budget, retained_only=True)
    def predict(binding, retained, *, method):
        assert retained.retained_only
        events.append((retained.budget, "predict"))
        return SimpleNamespace(budget=retained.budget,
            prediction_original=np.full((2, 2), retained.budget, dtype=np.float64) if available else None)
    def save_prediction(stream, value, *, allow_pickle):
        assert allow_pickle is False
        budget = int(value[0, 0])
        events.append((budget, "save_prediction")); saved.append(budget)
        stream.write(b"NEW_SYNTHETIC_PREDICTION_ONLY")
    def truth(*args):
        events.append((events[-1][0], "read_raw_truth"))
        return object()
    def scoring(binding, prediction, **kwargs):
        events.append((prediction.budget, "score"))
        return full_score(case, method, prediction.budget, available)
    with ExitStack() as stack:
        stack.enter_context(patch.object(worker, "OUTPUT", PurePosixPath(root.as_posix())))
        stack.enter_context(patch.object(worker.os, "getuid", return_value=1004, create=True))
        stack.enter_context(patch.object(worker.os, "getgid", return_value=1008, create=True))
        load = stack.enter_context(patch.object(files, "load_case", return_value=loaded))
        stack.enter_context(patch.object(service, "retain_inputs", side_effect=retain))
        stack.enter_context(patch.object(service, "predict_retained", side_effect=predict))
        stack.enter_context(patch.object(service.np, "save", side_effect=save_prediction))
        stack.enter_context(patch.object(files, "_array", side_effect=truth))
        stack.enter_context(patch.object(service, "score_complete_validation", side_effect=scoring))
        yield events, saved, load


class FirstEPAValidationProduction(unittest.TestCase):
    def test_first_bundle_imports_only_installed_closure_and_direct_controller_resolves_project(self):
        wire, inventory = controller.members()
        members = json.loads(wire)
        self.assertEqual([r["relative_path"] for r in members], [r["name"] for r in inventory])
        with tempfile.TemporaryDirectory(prefix="epa_bundle_first_", dir=ROOT / "logs") as temporary:
            snapshot = Path(temporary)
            for row in members:
                path = snapshot / row["relative_path"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(base64.b64decode(row["body_b64"], validate=True))
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            script = """import importlib.util,json,pathlib,sys
root=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(root))
spec=importlib.util.spec_from_file_location('new_worker',root/(sys.argv[2]+'.py'))
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
worker.SNAPSHOT=pathlib.PurePosixPath(root.as_posix())
paths=worker.load_math()
assert all(pathlib.Path(p).is_relative_to(root) for p in paths.values())
print(json.dumps(paths))
"""
            reply = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(snapshot), worker.NAME],
                cwd=snapshot, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(reply.returncode, 0, reply.stdout + reply.stderr)
            self.assertEqual(set(json.loads(reply.stdout)), {"file_binding", "service", "scoring"})
            direct = """import json,runpy,sys
controller=runpy.run_path(sys.argv[1],run_name='controller_not_main')
worker=controller['worker_module']()
controller['require_predecessors'](worker)
print(json.dumps({'schema':worker.binding_definition()['schema']}))
"""
            reply = subprocess.run([sys.executable, "-I", "-B", "-c", direct, str(ROOT / controller.CONTROLLER)],
                cwd=snapshot, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(reply.returncode, 0, reply.stdout + reply.stderr)
            self.assertEqual(json.loads(reply.stdout)["schema"], worker.NAME)

    def test_first_fixed_config_dispatches_twelve_original_groups_with_frozen_lambdas(self):
        config = json.loads((ROOT / "configs" / (worker.NAME + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(config, worker.binding_definition())
        controller.require_predecessors(worker)
        signatures, coordinates = set(), set()
        with patch.object(controller, "worker_module", return_value=worker):
            for case in worker.CASES:
                for method in worker.METHODS:
                    for shard in worker.SHARDS:
                        item = controller.descriptor(case, method, shard, "node002")
                        signatures.add(item["signature"])
                        self.assertEqual((item["cpu_cores"], item["ram_mib"], item["max_auto_retry"], item["result_sync"]), (1, 4096, 0, False))
                        self.assertIn("PYTHONPATH=" + worker.SNAPSHOT.as_posix(), item["command"])
                        self.assertNotIn("sbatch", item["command"])
                        coordinates.update((case, method, k) for k in worker.specification(case, method, shard)["budgets"])
        self.assertEqual((len(signatures), len(coordinates)), (12, 66))
        for case in worker.CASES:
            self.assertEqual(sum(r["status"] == "unavailable" for r in config["cases"][case]["original_requests"]), 5)
        def changed_record(path):
            record = controller.read(path)
            if path == controller.L1:
                record["focused_scalar_verification"]["selected_lambda"]["budget_2"] = 5.
            return record
        with self.assertRaisesRegex(RuntimeError, "selected parameters differ"):
            controller.require_predecessors(worker, read_record=changed_record)

    def test_first_publish_predicts_once_before_truth_saves_detail_and_collects_only_small_complete(self):
        case, method, shard, task = worker.CASES[0], "tikhonov", "low6", "t99991"
        with tempfile.TemporaryDirectory(prefix="epa_publish_first_", dir=ROOT / "logs") as temporary:
            root = Path(temporary)
            with mocked_science(case, method, shard, root / "server") as (events, saved, load):
                with redirect_stdout(io.StringIO()):
                    report = worker.run_shard(case, method, shard, task=task, node="node002", runtime={})
                self.assertEqual((report["uid"], report["gid"]), (1004, 1008))
                load.assert_called_once_with(case)
                for budget in report["expected_budgets"]:
                    self.assertEqual([event for k, event in events if k == budget],
                        ["retain", "predict", "save_prediction", "read_raw_truth", "score"])
                self.assertEqual(saved, report["expected_budgets"])
                for row in report["results"]:
                    self.assertEqual(Path(row["prediction_path"]).read_bytes(), b"NEW_SYNTHETIC_PREDICTION_ONLY")
                    detailed = json.loads(Path(row["score_path"]).read_text(encoding="utf-8"))
                    self.assertEqual(len(detailed["daily_epa_reference"]["per_site"]), 76)
                    self.assertNotIn("per_site", json.dumps(row))
                complete = Path(report["output"]) / "complete.json"
                body = complete.read_bytes()
                self.assertLessEqual(len(body), 32768)
                before_calls = load.call_count
                with self.assertRaises(FileExistsError):
                    worker.run_shard(case, method, shard, task=task, node="node002", runtime={})
                self.assertEqual(load.call_count, before_calls)
                local = root / "local"
                (local / "logs").mkdir(parents=True)
                with ExitStack() as stack:
                    stack.enter_context(patch.object(controller, "LOCAL", local))
                    stack.enter_context(patch.object(controller, "BASE", local / "logs" / (worker.NAME + ".dispatch")))
                    stack.enter_context(patch.object(controller, "worker_module", return_value=worker))
                    stack.enter_context(patch.object(controller, "require_reviews", return_value=worker))
                    item = controller.descriptor(case, method, shard, "node002")
                    receipt = dict(item, state="NEW_EPA_VALIDATION_SERVICE_SUBMITTED_NOT_ACCEPTED", task_id=task, scientific_acceptance=False)
                    queue = dict(controller.task_binding(item), id=task, node="node002", status="done", exit_code=0,
                        exit_status_token="synthetic-token", exit_status_path=f"/tmp/scheduleurm_exit_{task}_synthetic",
                        log_path=f"/tmp/sched_{task}.log")
                    value = dict(task_id=task, node="node002", original_exit_code=0, original_exit_token_matches=True,
                        data_base64=base64.b64encode(body).decode("ascii"), bytes=len(body))
                    stack.enter_context(patch.object(controller, "read", return_value=receipt))
                    saved_reports = stack.enter_context(patch.object(controller, "save"))
                    stack.enter_context(patch.object(controller.records, "exact_queue_records", return_value={task: queue}))
                    stack.enter_context(patch.object(controller.protocol, "keys", return_value={}))
                    command = stack.enter_context(patch.object(controller.access.transport, "python_command", return_value="mock-small-only"))
                    session_type = stack.enter_context(patch.object(controller.access, "KeyObservationSession"))
                    session = session_type.return_value.__enter__.return_value
                    session.selected_gateway = "SYNTHETIC_NO_NETWORK"
                    session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(value), stderr="")
                    copied = controller.collect(case, method, shard)
                    self.assertFalse(copied["scientific_acceptance"])
                    self.assertEqual(copied["original_bytes"], len(body))
                    self.assertEqual((local / copied["original"]).read_bytes(), body)
                    session.node.assert_called_once()
                    self.assertEqual(command.call_args.args[0], controller.protocol.SMALL_SOURCE)
                    self.assertTrue(saved_reports.called)

    def test_first_unavailable_strict_coordinates_remain_explicit_without_prediction_files(self):
        case, method, shard = worker.CASES[1], "strict_bandlimited", "high5"
        with tempfile.TemporaryDirectory(prefix="epa_unavailable_first_", dir=ROOT / "logs") as temporary:
            with mocked_science(case, method, shard, Path(temporary), available=False) as (events, saved, load):
                with redirect_stdout(io.StringIO()):
                    report = worker.run_shard(case, method, shard, task="t99992", node="node003", runtime={})
                self.assertEqual(saved, [])
                self.assertEqual(len(report["results"]), 5)
                for row in report["results"]:
                    self.assertEqual(row["status"], "unavailable")
                    self.assertFalse(row["prediction_available"])
                    self.assertIsNone(row["prediction_path"])
                    self.assertIsNone(row["hourly"])
                    self.assertIsNone(row["daily"])
                    self.assertTrue(Path(row["score_path"]).is_file())
                    self.assertEqual([event for k, event in events if k == row["budget"]],
                        ["retain", "predict", "read_raw_truth", "score"])
                self.assertIs(worker.validate_shard_report(report), report)

    def test_first_complete_join_rejects_missing_duplicate_or_wrong_parameter_and_stays_small(self):
        reports = []
        for case in worker.CASES:
            for method in worker.METHODS:
                for shard in worker.SHARDS:
                    report = report_for(case, method, shard, "t" + str(99900 + len(reports)))
                    self.assertLessEqual(len(worker._json_bytes(report)), 32768)
                    reports.append(report)
        joined = worker.join_reports(reports)
        self.assertEqual((joined["shard_count"], joined["coordinate_count"]), (12, 66))
        self.assertEqual(sum(not r["prediction_available"] for r in joined["results"]), 22)
        self.assertFalse(joined["formal_inference_or_count_selection"])
        with self.assertRaisesRegex(ValueError, "exact12"):
            worker.join_reports(reports[:-1])
        with self.assertRaisesRegex(ValueError, "duplicated"):
            worker.join_reports(reports + [reports[0]])
        bad = deepcopy(next(r for r in reports if r["method"] == "tikhonov"))
        bad["results"][0]["selected_lambda"] = 999.
        with self.assertRaisesRegex(ValueError, "fixed lambda"):
            worker.validate_shard_report(bad)
        bad = deepcopy(reports[0])
        bad["results"][1]["budget"] = bad["results"][0]["budget"]
        with self.assertRaisesRegex(ValueError, "unique budgets"):
            worker.validate_shard_report(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
