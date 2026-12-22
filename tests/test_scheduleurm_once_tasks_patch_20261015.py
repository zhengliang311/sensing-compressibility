"""Exercise the proposed scheduler diff in memory; no queue, remote or install writes.

Run with the scheduler's Python. Override SCHEDULEURM_PATCH_SOURCE only to point
to another reviewed package root containing skill/. This is a patch test, not
scientific acceptance or a shared-watcher deployment test.
"""

import argparse
import ast
import copy
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import time
from types import SimpleNamespace as NS
import unittest


REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "patches/scheduleurm_once_tasks_20261015.patch"
SOURCE = Path(os.environ.get(
    "SCHEDULEURM_PATCH_SOURCE",
    r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\venv\Lib\site-packages\scheduleurm",
))


def patched_sources():
    """Apply exact unified hunks to installed source bytes in memory only."""
    lines = PATCH.read_text(encoding="utf-8").splitlines()
    results = {}
    i = 0
    while i < len(lines):
        if not lines[i].startswith("--- a/"):
            i += 1
            continue
        relative = lines[i][6:]
        original = (SOURCE / relative).read_text(encoding="utf-8").splitlines()
        i += 2
        cursor = 0
        revised = []
        while i < len(lines) and lines[i].startswith("@@"):
            match = re.fullmatch(r"@@ -(\d+),(\d+) \+(\d+),(\d+) @@", lines[i])
            if not match:
                raise AssertionError(f"invalid hunk: {lines[i]}")
            start, old_count, _, new_count = map(int, match.groups())
            revised.extend(original[cursor:start - 1])
            cursor = start - 1
            consumed = produced = 0
            i += 1
            while i < len(lines) and lines[i][:1] in (" ", "+", "-"):
                operation, content = lines[i][0], lines[i][1:]
                if operation != "+":
                    if original[cursor] != content:
                        raise AssertionError(f"source drift: {relative}:{cursor + 1}")
                    cursor += 1
                    consumed += 1
                if operation != "-":
                    revised.append(content)
                    produced += 1
                i += 1
            if (consumed, produced) != (old_count, new_count):
                raise AssertionError(f"hunk count mismatch: {relative}")
        revised.extend(original[cursor:])
        results[relative.removeprefix("skill/")] = "\n".join(revised) + "\n"
    return results


PATCHED = patched_sources()


def functions(relative, names, **injected):
    tree = ast.parse(PATCHED[relative], filename=relative)
    selected = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
            node.decorator_list = [] if isinstance(node, ast.FunctionDef) else node.decorator_list
            selected.append(node)
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[
        ast.alias(name="annotations")], level=0), *selected], type_ignores=[])
    namespace = dict(dataclass=dataclass, field=field, _time=time, time=time,
                     copy=copy, os=os, argparse=argparse, **injected)
    exec(compile(ast.fix_missing_locations(module), relative, "exec"), namespace)
    return namespace


def forbidden(*args, **kwargs):
    raise AssertionError("unexpected external/kill/retry side effect")


class OnceTaskPatchTests(unittest.TestCase):
    def test_patch_matches_and_all_changed_sources_compile(self):
        self.assertEqual(len(PATCHED), 13)
        for relative, source in PATCHED.items():
            with self.subTest(relative=relative):
                compile(source, relative, "exec")

    def test_cli_and_mcp_preserve_zero_and_omit_default_limits(self):
        cli = functions("scheduler_commands/cli.py", ["_add_submit_parser"])
        parser = argparse.ArgumentParser()
        deps = NS(node_names=["node004"], default_vram_mb=0,
                  default_ram_mb=128, default_cpu_cores=1, node_down_requeue_s=300,
                  cmd_submit=lambda _: None)
        cli["_add_submit_parser"](parser.add_subparsers(), deps)
        mcp = functions("integrations/scheduler_mcp.py", ["submit_task"], _run=lambda args: args)
        base = dict(description="control", cmd="true", cwd="/project", signature="test/control")
        default = parser.parse_args(mcp["submit_task"](**base))
        self.assertIsNone(default.max_auto_retry)
        self.assertIsNone(default.max_launch_attempts)
        self.assertFalse(default.strict_no_auto_eviction)
        explicit = parser.parse_args(mcp["submit_task"](**base, max_auto_retry=0,
            max_launch_attempts=1, strict_no_auto_eviction=True))
        self.assertEqual((explicit.max_auto_retry, explicit.max_launch_attempts,
                          explicit.strict_no_auto_eviction), (0, 1, True))

    def test_task_record_and_invalid_limits(self):
        record = functions("scheduler_submit/task.py", ["_build_task_record"],
            SubmitTaskRefusal=ValueError, _task_project=lambda *a: "sensing-compressibility",
            _eta_lookup_metadata_from_args=lambda a: {},
            _int_arg=lambda a, k: getattr(a, k, None) or 0,
            _parallel_task_fields=lambda p: {}, _cpu_plan_task_fields=lambda p: {})

        class Args(NS):
            def __getattr__(self, name):
                return None

        def build(**limits):
            return record["_build_task_record"]({}, Args(description="control", cmd="true",
                cwd="/project", priority="normal", **limits),
                NS(ckpt_dir_was_inferred=False, inferred_resume_managed=False),
                sig="test/control", extra_env={}, allowed_nodes=["node004"],
                stage_excludes=[], parallel={}, est_vram=0, ram_mb=128, cpu_cores=1,
                cpu_auto_plan=None, deps=NS(allocate_task_id=lambda s: "t-test",
                    local_user=lambda: "operator", local_host_short=lambda: "host",
                    scheduler_id=lambda: "test", now=lambda: 100))
        task = build(max_auto_retry=0, max_launch_attempts=1, strict_no_auto_eviction=True)
        self.assertEqual((task["max_auto_retry"], task["max_launch_attempts"],
                          task["strict_no_auto_eviction"]), (0, 1, True))
        default = build()
        self.assertIsNone(default["max_auto_retry"])
        self.assertIsNone(default["max_launch_attempts"])
        for limits in ({"max_auto_retry": -1}, {"max_launch_attempts": 0}):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                build(**limits)

    def test_launch_lease_counter_is_persisted_before_backend_and_copied_to_intent(self):
        code = functions("scheduler_dispatch/launch_execution.py", [
            "apply_dispatch_launch_execution", "_post_launch_snapshot",
            "_annotate_crossed_thresholds", "_mark_running_for_dispatch_pass"])
        for deferred in (False, True):
            task = dict(id="t-test", status="queued", node="node004", max_launch_attempts=1)
            events, observations = [], []
            deps = NS(resource_snapshot_for_placement=lambda *a: {}, new_launch_token=lambda: "token",
                now=lambda: 100, debit_node_resources_for_launch=lambda *a: None,
                task_run_identity=lambda t: None,
                save_state=lambda state: observations.append(("save", task["launch_attempt_count"])),
                launch=lambda *a, **k: (observations.append(("launch", task["launch_attempt_count"])) or (True, "ok")),
                apply_launch_result_to_task=lambda *a: True, notify=forbidden)
            code["apply_dispatch_launch_execution"](task, state={"tasks": [task]}, nodes=[],
                picked_state={}, running_keys=set(), events=events, defer_launches=deferred, deps=deps)
            self.assertEqual(task["launch_attempt_count"], 1)
            if deferred:
                intent = next(event for event in events if event["type"] == "launch_intent")
                self.assertEqual(intent["task"]["launch_attempt_count"], 1)
            else:
                self.assertEqual(observations[:2], [("save", 1), ("launch", 1)])
        deps.save_state = forbidden
        deps.launch = forbidden
        with self.assertRaises(AssertionError):
            code["apply_dispatch_launch_execution"](
                dict(id="t-test", node="node004", max_launch_attempts=1),
                state={}, nodes=[], picked_state={}, running_keys=set(), events=[],
                defer_launches=False, deps=deps)

    def test_launch_failure_transport_wait_and_claim_race_do_not_replay_at_cap(self):
        code = functions("scheduler_launch/result.py", ["apply_launch_result_to_task"],
                         transport_waiting=lambda msg: msg == "transport-wait")
        deps = NS(now=lambda: 100, release_task_claims_and_intents=forbidden,
                  remember_claim_intent=forbidden, write_escalation=forbidden)
        for message in ("transport-wait", "CLAIM_RACE: cpu", "CLAIM_ERROR: empty output", "unknown exit"):
            task = dict(id="t-test", node="node004", launch_token="token",
                        launch_attempt_count=1, max_launch_attempts=1)
            events = []
            self.assertFalse(code["apply_launch_result_to_task"](task, False, message, events, deps=deps))
            self.assertEqual(task["status"], "failed")
            self.assertEqual((task["node"], task["launch_token"]), ("node004", "token"))
            self.assertEqual(events[0]["type"], "launch_failed_terminal")

    def test_default_launch_failure_still_requeues(self):
        code = functions("scheduler_launch/result.py", ["apply_launch_result_to_task"],
                         transport_waiting=lambda msg: False)
        deps = NS(max_launch_retry=3, now=lambda: 100,
                  release_task_claims_and_intents=lambda *a, **k: None)
        task = dict(id="t-test", node="node004")
        code["apply_launch_result_to_task"](task, False, "error", [], deps=deps)
        self.assertEqual(task["status"], "queued")
        self.assertEqual(task["launch_fail_count"], 1)

    def test_exhausted_task_cannot_reenter_dispatch_or_staging(self):
        code = functions("scheduler_dispatch/task_gates.py", [
            "apply_dispatch_task_gates", "_blocked_event", "DispatchTaskGateResult"])
        task = dict(id="t-test", max_launch_attempts=1, launch_attempt_count=1)
        result = code["apply_dispatch_task_gates"](task, state={}, running_keys=set(), deps=NS())
        self.assertTrue(result.skip_task)
        self.assertEqual(task["status"], "failed")
        staging = functions("scheduler_dispatch/launch_staging.py", [
            "apply_launch_staging_gate", "_clear_launch_selection", "DispatchLaunchStagingResult"])
        deps = NS(max_launch_retry=3, now=lambda: 100,
                  stage_failure_reason=lambda *a: "stage failed",
                  release_task_claims_and_intents=lambda *a, **k: None,
                  write_escalation=lambda *a: None)
        for limit, expected in ((None, "queued"), (1, "failed")):
            task = dict(id="t-test", max_launch_attempts=limit)
            staging["apply_launch_staging_gate"](task, target="node004", cwd_for_stage="/project",
                                                   stage_state="stage_failed", deps=deps)
            self.assertEqual(task["status"], expected)

    def test_crash_retry_zero_blocks_environment_recovery_and_keeps_default_retry(self):
        code = functions("scheduler_failure/crash_requeue.py", ["requeue_after_crash"],
            HARD_FAIL_CATEGORIES=set(), RETRY_CLEAR_KEYS=(),
            protocol_integrity_failure=lambda d: False,
            freqduet_keyerr25_bugfix_retry_allowed=lambda p, d: False)
        for parent in (dict(max_auto_retry=0, resolved_environment_retry={"fixed": True}),
                       dict(max_launch_attempts=1, launch_attempt_count=1)):
            state = {"tasks": [parent]}
            self.assertIsNone(code["requeue_after_crash"](parent, state,
                deps=NS(recorded_launch_safety_state=lambda p: ("dead", "exit"))))
            self.assertEqual(len(state["tasks"]), 1)
        deps = NS(max_auto_retry=3, recorded_launch_safety_state=lambda p: ("dead", "exit"),
            task_run_identity=lambda p: None, classify_failure=lambda d: "APP_BUG",
            write_escalation=lambda *a: None, allocate_task_id=lambda s: "t-retry",
            local_user=lambda: "operator", local_host_short=lambda: "host",
            scheduler_id=lambda: "test", clear_live_eta_fields=lambda *a, **k: None)
        parent = dict(id="t-test", cmd="true", retry_count=0)
        state = {"tasks": [parent]}
        self.assertEqual(code["requeue_after_crash"](parent, state, deps=deps), "t-retry")
        self.assertEqual(state["tasks"][-1]["retry_count"], 1)

    def test_unknown_launch_artifact_keeps_once_task_observable_without_clone(self):
        code = functions("scheduler_failure/crash_requeue.py", ["requeue_after_crash"])
        for limits in (dict(max_auto_retry=0),
                       dict(max_launch_attempts=1, launch_attempt_count=1)):
            parent = dict(id="t-test", cmd="true", status="failed", finished_at=99,
                          node="node004", **limits)
            state = {"tasks": [parent]}
            deps = NS(recorded_launch_safety_state=lambda p: ("unknown", "transport unavailable"),
                      now=lambda: 100)
            self.assertIsNone(code["requeue_after_crash"](parent, state, deps=deps))
            self.assertEqual(parent["status"], "running")
            self.assertTrue(parent["terminal_transition_deferred"])
            self.assertEqual(parent["node_probe_state"], "unknown")
            self.assertNotIn("finished_at", parent)
            self.assertEqual(len(state["tasks"]), 1)

    def test_both_stale_wal_recovery_paths_preserve_once_attempt(self):
        code = functions("scheduler_launch/recovery.py", [
            "_revert_stale_launch", "recover_stale_launching_tasks"])
        deps = NS(now=lambda: 100, claim_enabled_for=forbidden,
            release_task_claims_and_intents=forbidden, clear_live_eta_fields=forbidden,
            try_recover_orphan_local_task=lambda *a: False,
            try_finalize_terminal_local_task=lambda *a: False)
        task = dict(id="t-test", status="launching", node="node004", launch_token="token",
                    launching_started_at=1, max_launch_attempts=1, launch_attempt_count=1)
        for outside in (True, False):
            candidate = dict(task)
            if outside:
                code["_revert_stale_launch"](candidate, age=99, deps=deps)
            else:
                code["recover_stale_launching_tasks"]({"tasks": [candidate]}, reset_s=1, deps=deps)
            self.assertEqual(candidate["status"], "failed")
            self.assertEqual(candidate["launch_token"], "token")
            self.assertEqual(candidate["node"], "node004")

    def test_strict_eviction_has_no_fallback_kill_or_false_release(self):
        pressure = functions("scheduler_placement_engine/post_dispatch_thresholds.py", [
            "_prefer_unprotected_candidates", "_eligible_running", "_enforce_ram_headroom"])
        strict = dict(id="strict", status="running", started_at=1, node="node004",
                      strict_no_auto_eviction=True)
        soft = dict(id="soft", protect_from_auto_eviction=True)
        deps = NS(task_evict_loss_protected=lambda t: bool(t.get("protect_from_auto_eviction")),
                  is_slurm_managed=lambda t: False,
                  node_ram_snapshot=lambda n: {"below_eviction_headroom": True})
        self.assertEqual(pressure["_prefer_unprotected_candidates"]([strict], deps)[0], [])
        self.assertEqual(pressure["_prefer_unprotected_candidates"]([strict, soft], deps)[0], [soft])
        pressure["_enforce_ram_headroom"]({"tasks": [strict, dict(strict, id="strict2")]},
                                           {"name": "node004"}, [], set(), deps)
        eviction = functions("scheduler_placement_engine/eviction.py", ["evict_to_queue"])
        eviction["evict_to_queue"](strict, {}, "pressure", deps=NS())
        self.assertEqual(strict["status"], "running")
        priority = functions("scheduler_placement_engine/preemption.py", ["_eligible_victims"])
        strict.update(priority="normal", started_at=50)
        eligible = priority["_eligible_victims"]({"tasks": [strict]}, "node004",
            NS(now=lambda: 1000, victim_min_age_min=0, victim_max_age_min=100,
               is_slurm_managed=lambda t: False))
        self.assertEqual(eligible, [])

    def test_gpu_freeze_with_only_strict_tasks_has_no_victim(self):
        pressure = functions("scheduler_placement_engine/post_dispatch_thresholds.py", [
            "_enforce_gpu_freeze_line", "_eligible_running", "_gpu_evict_candidate",
            "_prefer_unprotected_candidates"])
        strict = dict(id="strict", status="running", started_at=1, node="node007",
                      gpu_idx=0, strict_no_auto_eviction=True)
        tasks = [strict, dict(strict, id="strict2")]
        deps = NS(node_configs={"node007": {}}, is_slurm_managed=lambda t: False,
                  gpu_freeze_line_mb=lambda total: total // 3,
                  effective_elapsed_s=lambda t: 10,
                  gpu_evict_stable_progress_min_age_s=60,
                  gpu_evict_rollback_max_age_s=30,
                  task_has_progress_evidence=lambda t: False,
                  task_ignores_one_third_pack_rule=lambda *a: False,
                  task_evict_loss_protected=lambda t: False,
                  evict_to_queue=forbidden)
        evicted = []
        pressure["_enforce_gpu_freeze_line"](
            {"tasks": tasks}, {"name": "node007"},
            {"idx": 0, "total_mb": 12000, "used_mb": 5000},
            evicted, set(), deps)
        self.assertEqual(evicted, [])
        self.assertTrue(all(task["status"] == "running" for task in tasks))

    def test_unknown_probe_retains_running_once_task(self):
        code = functions("scheduler_running/lifecycle.py", ["handle_unknown_probe_result"])
        marked = []
        deps = NS(mark_probe_unknown=lambda t, r: marked.append(t["id"]))
        task = dict(id="t-test", status="running", max_auto_retry=0,
                    reroute_on_node_down=True)
        code["handle_unknown_probe_result"](task, {}, {"state": "unknown"}, deps=deps)
        self.assertEqual(marked, ["t-test"])
        self.assertEqual(task["status"], "running")


if __name__ == "__main__":
    unittest.main(verbosity=2)
