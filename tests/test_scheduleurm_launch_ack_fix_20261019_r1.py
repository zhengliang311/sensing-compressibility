"""Focused in-memory tests; no queue, processes, network or installed edits."""

import importlib.util
import copy
from contextlib import nullcontext
from pathlib import Path
import subprocess
import sys
import types
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALLED = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\venv\Lib\site-packages\scheduleurm\skill")
sys.path.insert(0, str(INSTALLED))
spec = importlib.util.spec_from_file_location("ack_fix", ROOT / "scripts/revision/scheduleurm_launch_ack_fix_20261019_r1.py")
fix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


def candidate(relative):
    module = types.ModuleType("candidate_" + relative.replace("/", "_").replace(".py", ""))
    sys.modules[module.__name__] = module
    source = fix.patched_source(relative, (INSTALLED / relative).read_text(encoding="utf-8"))
    exec(compile(source, relative, "exec"), module.__dict__)
    return module


class AckFixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.launch = candidate("scheduler_backend/local_launch.py")
        cls.result = candidate("scheduler_launch/result.py")
        cls.recovery = candidate("scheduler_launch/recovery.py")
        cls.commit = candidate("scheduler_launch/commit.py")

    def task(self):
        return {"id": "exact_test_task", "status": "launching", "node": "node004",
                "gpu_idx": None, "launch_token": "original-token", "launching_started_at": 10,
                "cmd": "python worker.py", "cwd": "/work"}

    def launch_deps(self, run_on, released):
        return self.launch.LocalLaunchDeps(
            state_dir="unused", node_configs={"node004": {"host": "example"}},
            remote_path_for_node=lambda n, p: p, apply_node_cmd_rewrites=lambda n, p: p,
            rewrite_command_paths_for_node=lambda n, p: p, inject_python_u=lambda c: c,
            maybe_wrap_docker=lambda t, c, d: (c, None), run_on=run_on,
            claim_enabled_for=lambda n: True, claim=lambda *a: (True, {"claim": 1}, "ok"),
            update_claim_pid=lambda *a: True, release_task_claims_and_intents=lambda *a, **k: released.append(a),
            task_required_gpu_idx=lambda t: None, gpu_fits=lambda *a: False,
            node_launch_extra_env=lambda t: {}, safe_extra_env_items=lambda e: [],
            remember_last_placement=lambda t: None, set_current_usage=lambda *a: None,
            now=lambda: 1000, sleep=lambda _: None)

    def result_deps(self, released):
        return self.result.LaunchResultDeps(
            max_launch_retry=3, remember_claim_intent=lambda *a: None,
            release_task_claims_and_intents=lambda *a, **k: released.append(a),
            write_escalation=lambda *a: None, clear_claim_intent_markers=lambda t: None)

    def test_timeout_keeps_same_node_token_and_claim(self):
        task, released, calls = self.task(), [], []
        def run_on(node, command, **kwargs):
            calls.append(command)
            if command.startswith("test -d"):
                return 0, "", ""
            raise subprocess.TimeoutExpired(command, 20)
        ok, msg = self.launch.local_backend_launch(task, node_state=None, deps=self.launch_deps(run_on, released))
        events = []
        self.assertFalse(self.result.apply_launch_result_to_task(task, ok, msg, events, deps=self.result_deps(released)))
        self.assertEqual((task["status"], task["node"], task["launch_token"]), ("launching", "node004", "original-token"))
        self.assertTrue(task["launch_ack_uncertain"])
        self.assertEqual(released, [])
        self.assertEqual(len(calls), 2)
        self.assertEqual(events[0]["type"], "launch_ack_uncertain")
        self.assertNotIn("launch_fail_count", task)
        # Its original launcher may finish while SSH acknowledgement is lost.
        evidence = {"ok": True, "rows_by_task": {}, "exit_statuses": {
            task["id"]: {"token": task["launch_token"], "exit_code": 0, "finished_at": 900}}}
        self.recovery.recover_stale_launching_tasks_outside_lock(
            reset_s=120, deps=self.stale_deps({"tasks": [task]}, evidence, released))
        self.assertEqual(task["status"], "running")
        self.assertEqual(task["exit_status_token"], "original-token")
        self.assertEqual(task["exit_code"], 0)
        self.assertNotIn("launch_ack_uncertain", task)
        self.assertEqual(released, [])
        self.assertEqual(len(calls), 2)  # Recovery never executes launch again.

    def test_nonzero_and_missing_pid_are_also_uncertain(self):
        for reply in [(255, "", "connection reset"), (0, "", "")]:
            with self.subTest(reply=reply):
                task, released = self.task(), []
                def run_on(node, command, **kwargs):
                    return (0, "", "") if command.startswith("test -d") else reply
                ok, msg = self.launch.local_backend_launch(task, node_state=None, deps=self.launch_deps(run_on, released))
                self.assertFalse(ok)
                self.assertTrue(msg.startswith("LAUNCH_UNCERTAIN:"))
                self.assertEqual(released, [])

    def test_prelaunch_cwd_failure_does_not_become_uncertain(self):
        task, released = self.task(), []
        deps = self.launch_deps(lambda *a, **k: (1, "", ""), released)
        ok, msg = self.launch.local_backend_launch(task, node_state=None, deps=deps)
        self.assertFalse(ok)
        self.assertTrue(msg.startswith("cwd missing"))
        self.result.apply_launch_result_to_task(task, ok, msg, [], deps=self.result_deps(released))
        self.assertEqual(task["status"], "queued")
        self.assertNotIn("launch_ack_uncertain", task)

    def test_prelaunch_transport_wait_and_claim_race_keep_queue_semantics(self):
        from scheduler_transport.budget import TransportBusy
        task, released = self.task(), []
        def busy(*args, **kwargs):
            raise TransportBusy(["gateway"])
        ok, msg = self.launch.local_backend_launch(task, node_state=None, deps=self.launch_deps(busy, released))
        events = []
        self.result.apply_launch_result_to_task(task, ok, msg, events, deps=self.result_deps(released))
        self.assertEqual(task["status"], "queued")
        self.assertEqual(events[0]["type"], "transport_waiting")
        self.assertNotIn("launch_ack_uncertain", task)

        task = self.task()
        deps = self.launch_deps(lambda *a, **k: (0, "", ""), released)
        object.__setattr__(deps, "claim", lambda *a: (False, "occupied", "conflict"))
        ok, msg = self.launch.local_backend_launch(task, node_state=None, deps=deps)
        events = []
        self.result.apply_launch_result_to_task(task, ok, msg, events, deps=self.result_deps(released))
        self.assertEqual(task["status"], "queued")
        self.assertEqual(events[0]["type"], "claim_race")
        self.assertNotIn("launch_ack_uncertain", task)

    def test_normal_acknowledgement_still_runs(self):
        task, released = self.task(), []
        def run_on(node, command, **kwargs):
            return (0, "", "") if command.startswith("test -d") else (0, "PID=4321\nSTART_TICKS=100\n", "")
        ok, msg = self.launch.local_backend_launch(task, node_state=None, deps=self.launch_deps(run_on, released))
        self.assertTrue(ok)
        self.result.apply_launch_result_to_task(task, ok, msg, [], deps=self.result_deps(released))
        self.assertEqual(task["status"], "running")
        self.assertEqual(task["exit_status_token"], "original-token")
        self.assertNotIn("launch_token", task)

    def stale_deps(self, state, evidence, released):
        return self.recovery.StaleLaunchRecoveryDeps(
            state_lock=lambda **k: nullcontext(), load_state=lambda: state,
            save_state=lambda s: None, scan_node_evidence=lambda *a: evidence,
            adopt_live_pid_rows=lambda t, n, r, s: t.update(status="running") or True,
            node_is_windows=lambda n: False, claim_enabled_for=lambda n: True,
            release_task_claims_and_intents=lambda *a, **k: released.append(a),
            clear_live_eta_fields=lambda *a, **k: None, set_current_usage=lambda *a: None,
            notify=lambda *a, **k: None, now=lambda: 1000)

    def test_uncertain_absence_and_transport_failure_never_requeue(self):
        for evidence in [{"ok": True, "rows_by_task": {}, "exit_statuses": {}}, {"ok": False}]:
            task, released = self.task(), []
            task["launch_ack_uncertain"] = True
            state = {"tasks": [task]}
            self.recovery.recover_stale_launching_tasks_outside_lock(reset_s=120, deps=self.stale_deps(state, evidence, released))
            self.assertEqual((task["status"], task["node"], task["launch_token"]), ("launching", "node004", "original-token"))
            self.assertEqual(released, [])
        deps = self.recovery.LaunchRecoveryDeps(
            try_recover_orphan_local_task=lambda *a: False, try_finalize_terminal_local_task=lambda *a: False,
            claim_enabled_for=lambda n: True, release_task_claims_and_intents=lambda *a, **k: released.append(a),
            clear_live_eta_fields=lambda *a, **k: None, now=lambda: 1000)
        self.recovery.recover_stale_launching_tasks(state, reset_s=120, deps=deps)
        self.assertEqual(task["status"], "launching")
        self.assertEqual(released, [])

    def test_same_token_exit_or_live_process_recovers_without_launch(self):
        for evidence in [
            {"ok": True, "rows_by_task": {}, "exit_statuses": {"exact_test_task": {"token": "original-token", "exit_code": 0, "finished_at": 900}}},
            {"ok": True, "rows_by_task": {"exact_test_task": [{"pid": 4321}]}, "exit_statuses": {}},
        ]:
            task, released = self.task(), []
            task["launch_ack_uncertain"] = True
            self.recovery.recover_stale_launching_tasks_outside_lock(reset_s=120, deps=self.stale_deps({"tasks": [task]}, evidence, released))
            self.assertEqual(task["status"], "running")
            self.assertNotIn("launch_ack_uncertain", task)
            self.assertEqual(released, [])

    def test_both_deferred_commits_persist_only_bound_uncertain_metadata(self):
        for batched in (False, True):
            original = self.task()
            launched = copy.deepcopy(original)
            released = []
            def run_on(node, command, **kwargs):
                if command.startswith("test -d"):
                    return 0, "", ""
                raise subprocess.TimeoutExpired(command, 20)
            ok, msg = self.launch.local_backend_launch(launched, node_state=None, deps=self.launch_deps(run_on, released))
            state = {"tasks": [original]}
            saves = []
            deps = self.commit.LaunchCommitDeps(
                state_lock=lambda **k: nullcontext(), load_state=lambda: state,
                save_state=lambda s: saves.append(copy.deepcopy(s)),
                apply_launch_result_to_task=lambda t, o, m, e: self.result.apply_launch_result_to_task(
                    t, o, m, e, deps=self.result_deps(released)),
                kill_task=lambda t: self.fail("Uncertain child must not be killed"),
                release_task_claims_and_intents=lambda t: released.append(t))
            intent = {"task_id": original["id"], "task": copy.deepcopy(original)}
            if batched:
                self.commit.commit_deferred_launch_results_batch(
                    [{"idx": 0, "intent": intent, "task": launched, "ok": ok, "msg": msg}], deps=deps)
            else:
                self.commit.commit_deferred_launch_result(intent, launched, ok, msg, deps=deps)
            self.assertEqual(len(saves), 1)
            persisted = saves[0]["tasks"][0]
            self.assertEqual((persisted["status"], persisted["node"], persisted["launch_token"]),
                             ("launching", "node004", "original-token"))
            self.assertTrue(persisted["launch_ack_uncertain"])
            for key in ("exit_status_path", "exit_status_token", "log_path"):
                self.assertEqual(persisted[key], launched[key])
            self.assertEqual(persisted["log_path"], "/tmp/sched_exact_test_task.log")
            self.assertEqual(released, [])
            evidence = {"ok": True, "rows_by_task": {}, "exit_statuses": {
                original["id"]: {"token": "original-token", "exit_code": 0, "finished_at": 900}}}
            self.recovery.recover_stale_launching_tasks_outside_lock(
                reset_s=120, deps=self.stale_deps(state, evidence, released))
            self.assertEqual(original["log_path"], "/tmp/sched_exact_test_task.log")
            self.assertEqual(original["exit_status_token"], "original-token")
            self.assertNotIn("launch_ack_uncertain", original)


if __name__ == "__main__":
    unittest.main()
