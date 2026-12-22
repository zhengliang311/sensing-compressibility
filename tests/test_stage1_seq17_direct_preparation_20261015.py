"""First synthetic checks of the new direct half1 preparation contract.

Detect incomplete/stale accounting, unknown target science, occupied dispatch,
and remote-request replay; failures keep the new scientific opportunity held.
No server connection or real scientific inputs are used.
"""

import ast
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/revision/prepare_stage1_v10k_seq17_direct_half1_20261015.py"
sys.path.insert(0, str(SOURCE.parent))
spec = importlib.util.spec_from_file_location("seq17_direct_preparation", SOURCE)
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


def fixtures():
    account = dict(hostname="zndx", uid=1004, gid=1008,
                   captured_at_epoch=990, queue=[], existing=[], coordinate_family_complete=True)
    nodes = {node: dict(node=node, uid=1004, gid=1008, captured_at_epoch=995,
        processes=[], mem_available_kib=188000000, load_1m=.1,
        shared_guard_available=True, node_lock_available=True, selected_cpu_locks_available=True,
        topology=[[cpu, 0, cpu % 12] for cpu in range(24)]) for node in prepare.CPU_NODES}
    return account, nodes


class DirectPreparationTests(unittest.TestCase):
    def control_evidence(self):
        import stage1_v10k_seq17_direct_worker_20261015 as worker
        files = {prepare.SNAPSHOT + "/" + path.as_posix(): "installed" for path in worker.BUNDLE_FILES}
        old = dict(run_id="old_unsubmitted", requested_node="node005", prefix=prepare.PREFIX,
            code_snapshot=prepare.SNAPSHOT, interval=[.95, .95625], files=files,
            logical_cpu_list=list(range(24)), scientific_dependencies={})
        installed = dict(state="READY_FOR_SOLE_DIRECT_SCHEDULEURM_DISPATCH",
            scientific_execution=False, scientific_acceptance=False, manifest=old,
            installation=[dict(state="EXCLUSIVELY_INSTALLED")] * 4,
            manifest_installation=dict(state="EXCLUSIVELY_INSTALLED"),
            requests=[dict(returncode=0, stderr="")])
        refused = dict(returncode=2, stdout="", run_id=old["run_id"], stderr=
            "usage: scheduler submit\nscheduler submit: error: argument --require-node: "
            "invalid choice: 'node005' (choose from local)\n")
        return old, installed, refused

    def test_queue_safe_control_requires_exact_local_zero_effect_evidence(self):
        _old, installed, refused = self.control_evidence()
        with patch.object(Path, "read_text", side_effect=[json.dumps(installed), json.dumps(refused)]):
            old, proof = prepare.installed_control_continuation("installed", "refused", "node005")
        self.assertEqual(old["run_id"], "old_unsubmitted")
        self.assertTrue(proof["original_science_unattempted"])
        for changed in (dict(refused, stdout="submitted t9999"), dict(refused, returncode=0),
                        dict(refused, run_id="another_attempt")):
            with self.subTest(refusal=changed):
                with patch.object(Path, "read_text",
                                  side_effect=[json.dumps(installed), json.dumps(changed)]):
                    with self.assertRaisesRegex(RuntimeError, "zero submission effect"):
                        prepare.installed_control_continuation("installed", "refused", "node005")

    def test_queue_safe_control_installs_two_new_files_and_reuses_three_originals(self):
        old, _installed, _refused = self.control_evidence()
        class Session:
            selected_gateway = "GPU2"
            def __enter__(self): return self
            def __exit__(self, *_args): pass
        class MemoryStream(io.StringIO):
            def __exit__(self, *_args): pass
        paths = {}
        def memory_open(path, mode, **_kwargs):
            if mode != "x" or path in paths:
                raise FileExistsError(path)
            paths[path] = MemoryStream()
            return paths[path]
        sent = []
        def request(_report, _session, label, _source, _root, payload):
            sent.extend(json.loads(payload))
            return dict(state="EXCLUSIVELY_INSTALLED")
        with patch.object(prepare, "pre_science_failure_continuation", return_value=(old, {})), \
                patch.object(prepare, "retained_request", side_effect=request), \
                patch.object(Path, "read_bytes", return_value=b"synthetic new control source"), \
                patch.object(Path, "open", memory_open):
            report, code = prepare.install_control_once(ROOT / "logs/new_control.intent.json",
                ROOT / "logs/new_control.json", "node005", {}, installed_output=ROOT / "logs/old.json",
                pre_science_failure_output=ROOT / "logs/pre_science_failure.json",
                terminal_task_output=ROOT / "logs/terminal_task.json", session_factory=Session)
        self.assertEqual(code, 0)
        self.assertEqual([item["relative"] for item in sent],
                         [prepare.CONTROL_SNAPSHOT + "/" + prepare.WORKER, prepare.CONTROL_MANIFEST])
        self.assertEqual(len(report["manifest"]["files"]), 4)
        originals = [path for path in report["manifest"]["files"] if path.startswith(prepare.SNAPSHOT + "/")]
        self.assertEqual(len(originals), 3)
        self.assertNotIn("captured_at_epoch", report["manifest"]["admission"])

    def test_control3_requires_exact_terminal_squeue_failure_before_scientific_intent(self):
        old, installed, _refused = self.control_evidence()
        control2 = prepare.SNAPSHOT + "_r2"
        old["code_snapshot"] = control2
        old["files"].pop(prepare.SNAPSHOT + "/" + prepare.WORKER)
        old["files"][control2 + "/" + prepare.WORKER] = "installed_control2"
        installed.update(state="READY_FOR_SOLE_NEW_CONTROL_SCHEDULEURM_DISPATCH",
                         control_installation=dict(state="EXCLUSIVELY_INSTALLED"))
        failure = dict(node="node005", uid=1004, gid=1008, task_id="t0247", run_id=old["run_id"],
            intent=None, receipt=None, exit=None, latest_heartbeat=None, heartbeat_count=0,
            tails=dict(solver_stdout=None, solver_stderr=None, scheduler_log=control2 + "/" + prepare.WORKER
                + " fresh_target_admission FileNotFoundError: [Errno 2] No such file or directory: 'squeue'"))
        observed = dict(returncode=0, stderr="", stdout=json.dumps(failure))
        terminal = dict(task_id="t0247", status="failed", node="node005", run_id=old["run_id"],
                        max_auto_retry=0, automatic_retry_task_ids=[])
        with patch.object(Path, "read_text", side_effect=list(map(json.dumps, (installed, observed, terminal)))):
            _old, proof = prepare.pre_science_failure_continuation("installed", "failed", "terminal", "node005")
        self.assertTrue(proof["failed_task_retired"])
        self.assertTrue(proof["original_science_unattempted"])
        for changed_failure, changed_terminal in (
                (dict(failure, intent={}), terminal), (dict(failure, heartbeat_count=1), terminal),
                (failure, dict(terminal, status="running")),
                (failure, dict(terminal, automatic_retry_task_ids=["t0248"]))):
            changed_observation = dict(observed, stdout=json.dumps(changed_failure))
            with patch.object(Path, "read_text", side_effect=list(map(json.dumps,
                    (installed, changed_observation, changed_terminal)))):
                with self.assertRaisesRegex(RuntimeError, "before science"):
                    prepare.pre_science_failure_continuation("installed", "failed", "terminal", "node005")

    def test_scheduler_snapshot_completed_record_drops_after_eight_fixed_captures(self):
        account, nodes = fixtures()
        old = dict(id="t9998", node="node005", status="running", cpu_cores=12,
                   remote_pids=[10], process_group=10, started_at=900)
        report = {}
        with patch.object(prepare, "current_scheduler_allocations", side_effect=[[old], []]), \
                patch.object(prepare, "retained_request",
                             side_effect=[account, *nodes.values()]) as request, \
                patch.object(prepare.time, "time", return_value=1000):
            result = prepare.capture_admission(report, object(), "node005", installed=False)
        self.assertEqual(request.call_count, 7)
        self.assertEqual([call.kwargs.get("node") for call in request.call_args_list],
                         [None, *prepare.CPU_NODES])
        self.assertEqual(result["cpu_resource_policy"], prepare.RESOURCE_POLICY)
        self.assertNotIn("account_external_logical_cpus", result)
        capture = report["scheduler_account_observations"][0]
        self.assertEqual(capture["before"]["allocations"], [old])
        self.assertEqual(capture["after"]["allocations"], [])
        self.assertEqual(capture["reconciliation"]["completed_absent_from_node_capture"], ["t9998"])

    def test_scheduler_snapshot_completed_but_observed_roots_retain_target_occupation(self):
        account, nodes = fixtures()
        old = dict(id="t9998", node="node001", cpu_cores=1, remote_pids=[10], process_group=10)
        nodes["node001"]["processes"] = [dict(pid=10, ppid=1, comm="bash", argv="worker",
                                                cgroup="", cpu_seconds=0)]
        scheduled, proof = prepare.reconcile_scheduler_captures([old], [], nodes, "node001")
        self.assertEqual(proof["completed_but_observed_processes_retained"], ["t9998"])
        with self.assertRaisesRegex(RuntimeError, "requested node has a direct scheduler allocation"):
            prepare.admission(account, nodes, scheduled, "node001", now=1000)

    def test_scheduler_snapshot_new_launch_requires_time_at_or_before_observed_node(self):
        account, nodes = fixtures()
        nodes["node001"]["processes"] = [dict(pid=10, ppid=1, comm="bash", argv="worker",
                                                cgroup="", cpu_seconds=0)]
        task = dict(id="t9999", node="node001", cpu_cores=1, remote_pids=[10], process_group=10,
                    started_at=994)
        scheduled, _ = prepare.reconcile_scheduler_captures([], [task], nodes, "node001")
        self.assertEqual(scheduled, [task])
        for changed in (dict(task, started_at=996), dict(task, started_at=None)):
            with self.subTest(started_at=changed["started_at"]):
                with self.assertRaisesRegex(RuntimeError, "after its node capture"):
                    prepare.reconcile_scheduler_captures([], [changed], nodes, "node001")

    def stale_scheduler_fixture(self):
        account, nodes = fixtures()
        nodes["node007"] = dict(nodes["node006"], node="node007")
        output = ROOT / "logs/synthetic_preinstall_stale_scheduler.json"
        intent = dict(state="CONSUMED_BEFORE_SESSION", node="node005", install=True,
                      scope="NEW_SEQ17_HALF1_ACCOUNT_HOLD_CONTINUATION")
        requests = [dict(label="complete_account_and_new_coordinate", node=None,
                         stdout=json.dumps(account), stderr="", returncode=0)] + [
            dict(label="current_compute_account", node=node, stdout=json.dumps(observed),
                 stderr="", returncode=0) for node, observed in nodes.items()]
        previous = dict(state="HELD", scientific_execution=False, scientific_acceptance=False,
            error="scheduler allocation is not reconciled to live own-user processes",
            requests=requests)
        return output, intent, previous

    def test_stale_scheduler_continuation_retains_only_historical_empty_account_proof(self):
        output, intent, previous = self.stale_scheduler_fixture()
        with patch.object(Path, "read_text",
                          side_effect=[json.dumps(intent), json.dumps(previous)]):
            result = prepare.account_hold_continuation(output, "node005")
        self.assertEqual(result["previous_empty_own_process_nodes"], list(prepare.NODES))
        self.assertTrue(result["historical_scheduler_task_identity_unobserved"])
        self.assertFalse(result["earlier_capture_is_current_capacity"])
        self.assertEqual(result["cpu_resource_policy"], prepare.RESOURCE_POLICY)

    def test_stale_scheduler_continuation_rejects_failed_nonempty_or_installed_history(self):
        output, intent, previous = self.stale_scheduler_fixture()
        failed = copy.deepcopy(previous)
        failed["requests"][2]["returncode"] = 1
        live = copy.deepcopy(previous)
        observed = json.loads(live["requests"][1]["stdout"])
        observed["processes"] = [dict(pid=10)]
        live["requests"][1]["stdout"] = json.dumps(observed)
        installed = dict(previous, installation=[])
        for changed in (failed, live, installed):
            with self.subTest(history=changed):
                with patch.object(Path, "read_text",
                                  side_effect=[json.dumps(intent), json.dumps(changed)]):
                    with self.assertRaises(RuntimeError):
                        prepare.account_hold_continuation(output, "node005")

    def test_original_installation_route_is_retired_before_session(self):
        with self.assertRaisesRegex(ValueError, "original source installation is consumed"):
            prepare.prepare_once(ROOT / "logs/retired.intent.json", ROOT / "logs/retired.json",
                                 "node005", {}, install=True)

    def test_new_remote_sources_compile_and_identity_is_enforced(self):
        for name in ("ACCOUNT_SOURCE", "NODE_SOURCE", "INSTALL_SOURCE", "RUNTIME_SOURCE"):
            compile(getattr(prepare, name), name, "exec")
        account, nodes = fixtures()
        for field, value in (("hostname", "another-host"), ("uid", 1001), ("gid", 1001)):
            with self.subTest(field=field):
                changed = dict(account, **{field: value})
                with self.assertRaisesRegex(RuntimeError, "login host"):
                    prepare.admission(changed, nodes, [], "node005", now=1000)

    def test_complete_current_account_and_twelve_smt_pairs(self):
        account, nodes = fixtures()
        result = prepare.admission(account, nodes, [], "node005", now=1000, postinstall=True)
        self.assertEqual(result["logical_cpus"], list(range(24)))
        self.assertTrue(result["cpu_candidates_complete"])
        self.assertNotIn("account_external_logical_cpus", result)
        self.assertTrue(result["postinstall"])
        self.assertEqual(result["captured_at_epoch"], 990)
        # The actual remote observation must append each CPU's topology inside
        # the CPU loop, not only return the last CPU seen.
        tree = ast.parse(prepare.NODE_SOURCE)
        loop = next(node for node in tree.body if isinstance(node, ast.For)
                    and isinstance(node.target, ast.Name) and node.target.id == "cpu")
        self.assertTrue(any(isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "append"
            for node in loop.body))

    def test_direct_resource_policy_ignores_old48_and_unmanaged_other_nodes(self):
        account, nodes = fixtures()
        account["queue"] = [dict(job_id="20001", user="zhengliang01", state="RUNNING",
                                 nodes="node001", logical_cpus=192),
            dict(job_id="20002", user="another-user", state="RUNNING",
                 nodes="node[002-003]", logical_cpus=384),
            dict(job_id="20003", user="zhengliang01", state="RUNNING",
                 nodes="node007", logical_cpus=64)]
        nodes["node001"]["processes"] = [dict(pid=9, ppid=1, comm="python3.10",
                                               argv="another-project", cgroup="", cpu_seconds=200)]
        direct = [dict(id="t9999", node="node002", cpu_cores=96,
                       remote_pids=[10], process_group=10)]
        result = prepare.admission(account, nodes, direct, "node005", now=1000)
        self.assertEqual(result["cpu_resource_policy"], prepare.RESOURCE_POLICY)
        self.assertEqual(result["parallel_interval_limit"], 6)
        self.assertNotIn("account_external_logical_cpus", result)

    def test_direct_resource_policy_still_holds_all_users_legacy_target_allocation(self):
        account, nodes = fixtures()
        for node_specification in ("node005", "node[004-006]", "node[001-002,005]"):
            account["queue"] = [dict(job_id="20001", user="another-user", state="RUNNING",
                                     nodes=node_specification, logical_cpus=24)]
            with self.subTest(nodes=node_specification):
                with self.assertRaisesRegex(RuntimeError, "requested node has a live legacy allocation"):
                    prepare.admission(account, nodes, [], "node005", now=1000)

    def test_direct_resource_policy_ignores_new_othernode_scheduler_record(self):
        account, nodes = fixtures()
        task = dict(id="t9999", node="node002", cpu_cores=96,
                    remote_pids=[10], process_group=10, started_at=999)
        scheduled, proof = prepare.reconcile_scheduler_captures([], [task], nodes, "node005")
        self.assertEqual(scheduled, [])
        self.assertFalse(proof["newly_started_after_node_capture_allowed"])
        result = prepare.admission(account, nodes, [], "node005", now=1000)
        self.assertTrue(result["node_complete"])

    def test_target_unmanaged_process_holds_but_othernode_compute_does_not(self):
        account, nodes = fixtures()
        nodes["node002"]["processes"] = [
            dict(pid=10, ppid=1, comm="bash", argv="worker", cgroup="", cpu_seconds=0),
            dict(pid=11, ppid=10, comm="python3.10", argv="science", cgroup="", cpu_seconds=20)]
        self.assertTrue(prepare.admission(account, nodes, [], "node005", now=1000)["node_complete"])
        nodes["node005"]["processes"] = nodes["node002"]["processes"]
        with self.assertRaisesRegex(RuntimeError, "unreconciled own-user"):
            prepare.admission(account, nodes, [], "node005", now=1000)
        direct = [dict(id="t9999", node="node005", cpu_cores=12,
                       remote_pids=[10], process_group=10)]
        with self.assertRaisesRegex(RuntimeError, "requested node has a direct scheduler allocation"):
            prepare.admission(account, nodes, direct, "node005", now=1000)

    def test_stale_missing_occupied_or_locked_observations_hold(self):
        account, nodes = fixtures()
        cases = []
        stale = copy.deepcopy(nodes); stale["node001"]["captured_at_epoch"] = 879
        cases.append((account, stale))
        cases.append((account, {key: value for key, value in nodes.items() if key != "node006"}))
        occupied = dict(account, existing=["new-target-intent"]); cases.append((occupied, nodes))
        locked = copy.deepcopy(nodes); locked["node005"]["selected_cpu_locks_available"] = False
        cases.append((account, locked))
        for changed_account, changed_nodes in cases:
            with self.subTest(changed_account=changed_account, nodes=list(changed_nodes)):
                with self.assertRaises(RuntimeError):
                    prepare.admission(changed_account, changed_nodes, [], "node005", now=1000)

    def test_failed_request_retained_before_parsing_and_no_second_request(self):
        class Session:
            selected_gateway = "GPU2"
            calls = 0
            def __enter__(self): return self
            def __exit__(self, *_args): pass
            def login(self, *_args, **_kwargs):
                self.calls += 1
                return prepare.transport.Result("unparsed failure", "diagnostic", 1)
            def node(self, *_args, **_kwargs):
                raise AssertionError("a second remote request must not occur")
        session = Session()
        class MemoryStream(io.StringIO):
            def __exit__(self, *_args): pass
        files = {}
        def memory_open(path, mode, **_kwargs):
            if mode != "x" or path in files:
                raise FileExistsError(path)
            files[path] = MemoryStream()
            return files[path]
        intent, output = [ROOT / "logs" / name for name in ("synthetic_intent.json", "synthetic_output.json")]
        with patch.object(prepare, "source_members", return_value=([], None)), \
                patch.object(prepare, "current_scheduler_allocations", return_value=[]), \
                patch.object(Path, "open", memory_open):
            report, code = prepare.prepare_once(intent, output, "node005", {}, session_factory=lambda: session)
            self.assertEqual(code, 2)
            self.assertEqual(session.calls, 1)
            self.assertEqual(report["requests"][0]["stdout"], "unparsed failure")
            self.assertEqual(json.loads(files[output].getvalue())["requests"][0]["returncode"], 1)
            with self.assertRaises(FileExistsError):
                prepare.prepare_once(intent, output, "node005", {}, session_factory=lambda: session)
            self.assertEqual(session.calls, 1)


if __name__ == "__main__":
    unittest.main()
