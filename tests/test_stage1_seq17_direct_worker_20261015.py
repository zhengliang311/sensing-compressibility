"""New direct-worker contracts only; no real science, cluster, or old tests."""

import contextlib
import ast
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1_v10k_seq17_direct_worker_20261015 as worker


class DirectWorkerContracts(unittest.TestCase):
    def test_group_signal_during_initial_discovery_is_termination(self):
        records = {}
        root = Path("synthetic_early_signal_root")
        run_id = worker.RUN_ID_PREFIX + "early_signal"
        process = mock.Mock(pid=123, returncode=-15)
        def discovery(*_args):
            worker.signal.getsignal(worker.signal.SIGTERM)(worker.signal.SIGTERM, None)
            raise worker.v3.DirectRunError("wrapper exited before discovery")
        with mock.patch.object(Path, "mkdir"), \
                mock.patch.object(Path, "open", side_effect=lambda *_a, **_k: io.BytesIO()), \
                mock.patch.object(worker.engine, "ensure_absent"), \
                mock.patch.object(worker.v3, "atomic_json_no_replace", side_effect=lambda path, payload: records.update({path: payload})), \
                mock.patch.object(worker.subprocess, "Popen", return_value=process), \
                mock.patch.object(worker.v3, "process_start_ticks", return_value=1), \
                mock.patch.object(worker, "discover_solver", side_effect=discovery), \
                mock.patch.object(worker, "terminate_science"):
            result = worker.run_science(root, Path("solver.py"), dict(admission={}, scientific_dependencies={}),
                run_id, "t1", "node005", (1,), (1,), mock.Mock(fds=()))
        exit_record = records[root / ".scheduleurm_runs/stage1_v10k" / run_id / "exit.json"]
        self.assertEqual((result, exit_record["status"]), (143, "terminated"))
        self.assertEqual(exit_record["reason"], "signal_15_during_DirectRunError: wrapper exited before discovery")

    def test_group_signal_after_wrapper_exit_is_termination(self):
        records = {}
        root = Path("synthetic_group_signal_root")
        run_id = worker.RUN_ID_PREFIX + "group_signal"
        process = mock.Mock(pid=123, returncode=-15)
        process.poll.return_value = -15
        process.wait.return_value = -15
        def popen(*_args, **_kwargs):
            worker.signal.getsignal(worker.signal.SIGTERM)(worker.signal.SIGTERM, None)
            return process
        with mock.patch.object(Path, "mkdir"), \
                mock.patch.object(Path, "open", side_effect=lambda *_a, **_k: io.BytesIO()), \
                mock.patch.object(worker.engine, "ensure_absent"), \
                mock.patch.object(worker.v3, "atomic_json_no_replace", side_effect=lambda path, payload: records.update({path: payload})), \
                mock.patch.object(worker.subprocess, "Popen", side_effect=popen), \
                mock.patch.object(worker.v3, "process_start_ticks", return_value=1), \
                mock.patch.object(worker, "discover_solver", return_value=(124, 2)), \
                mock.patch.object(worker, "terminate_science"):
            result = worker.run_science(root, Path("solver.py"), dict(admission={}, scientific_dependencies={}),
                run_id, "t1", "node005", (1,), (1,), mock.Mock(fds=()))
        exit_record = records[root / ".scheduleurm_runs/stage1_v10k" / run_id / "exit.json"]
        self.assertEqual((result, exit_record["status"], exit_record["reason"]), (143, "terminated", "signal_15"))
        self.assertEqual(exit_record["solver_returncode"], -15)

    def test_scheduler_group_chain_and_original_thirteen_locks(self):
        command = ["taskset", "-c", "1,2", "/usr/bin/time", "-v", "-o", "time.txt", "python", "solver.py"]
        wrapper = dict(pid=102, ppid=101, pgid=500, sid=500, start_ticks=10,
            affinity=[1, 2], argv=command[3:])
        solver = dict(pid=103, ppid=102, pgid=500, sid=500, start_ticks=11,
            affinity=[1, 2], argv=command[7:])
        process = mock.Mock(pid=102)
        streams = [mock.Mock() for _ in range(15)]
        for fd, stream in enumerate(streams):
            stream.fileno.return_value = fd
        locks = worker.Locks(streams, [Path(str(fd)) for fd in range(15)])
        with mock.patch.object(worker.os, "fstat", return_value=SimpleNamespace(st_dev=41, st_ino=1)):
            self.assertEqual(len(locks.resource_identities), 13)
            self.assertEqual(len(locks.fds), 15)
        with mock.patch.object(worker.os, "getpid", return_value=101), \
                mock.patch.object(worker.os, "getpgrp", return_value=500, create=True), \
                mock.patch.object(worker.os, "getsid", return_value=500, create=True), \
                mock.patch.object(worker.os, "fstat", return_value=SimpleNamespace(st_dev=41, st_ino=1)), \
                mock.patch.object(worker.v3, "process_identity", side_effect=[wrapper, solver]), \
                mock.patch.object(worker.v3, "process_group_members", return_value=[wrapper, solver]), \
                mock.patch.object(worker.v3, "verify_inherited_lock_fds", return_value=[]) as verify:
            worker.validate_compute_chain(process, 10, 103, 11, command, (1, 2), locks)
            self.assertEqual(verify.call_count, 2)
            self.assertTrue(all(len(call.args[1]) == 13 for call in verify.call_args_list))

    def test_direct_subtree_discovery_excludes_scheduler_shell(self):
        members = [dict(pid=500, ppid=1, argv=["scheduler-shell"]),
            dict(pid=101, ppid=500, argv=["worker"]),
            dict(pid=102, ppid=101, argv=["time"]),
            dict(pid=103, ppid=102, argv=["python", "solver"], start_ticks=11),
            dict(pid=104, ppid=500, argv=["python", "solver"], start_ticks=12)]
        with mock.patch.object(worker.os, "getpgrp", return_value=500, create=True), \
                mock.patch.object(worker.v3, "process_group_members", return_value=members):
            self.assertEqual([item["pid"] for item in worker.scientific_members(102)], [102, 103])
            self.assertEqual(worker.discover_solver(mock.Mock(pid=102), ("python", "solver")), (103, 11))

    def test_watchdog_cleanup_does_not_kill_scheduler_group(self):
        process = mock.Mock(pid=102)
        with mock.patch.object(worker, "scientific_members", side_effect=[
                [dict(pid=102), dict(pid=103)], [], [], []]), \
                mock.patch.object(worker.os, "kill") as kill, mock.patch.object(worker.v3, "emit"):
            worker.terminate_science(process, 103, "synthetic_watchdog")
        self.assertEqual([call.args[0] for call in kill.call_args_list], [103, 102])
        self.assertTrue(all(call.args[1] == worker.signal.SIGTERM for call in kill.call_args_list))
        process.wait.assert_called_once_with(timeout=30)

    def test_actual_scheduler_launch_marker(self):
        environment = dict(SCHEDULEURM_TASK_ID="t0160", SCHEDULEURM_LAUNCH_TOKEN="synthetic-launch")
        worker.validate_scheduler_context("t0160", environment)
        for changed in ({}, dict(environment, SCHEDULEURM_TASK_ID="t0161"),
                dict(environment, SCHEDULEURM_LAUNCH_TOKEN="")):
            with self.assertRaises(worker.v3.DirectRunError):
                worker.validate_scheduler_context("t0160", changed)

    def test_compute_context_and_half2_hold(self):
        self.assertEqual(worker.validate_direct_context("node005.cluster", 1004, 1008, "t0160"), "node005")
        for host, uid, gid, task in (("node007", 1004, 1008, "t1"), ("gpu2", 1004, 1008, "t1"),
                ("node005", 0, 0, "t1"), ("node005", 1004, 1008, "19395")):
            with self.assertRaises(worker.v3.DirectRunError):
                worker.validate_direct_context(host, uid, gid, task)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            worker.main(["--half", "2", "--manifest", "/unused", "--run-id", "unused", "--scheduler-task-id", "t1"])
        self.assertEqual(caught.exception.code, 2)

    def test_logical_to_physical_reservation(self):
        logical = tuple(range(12)) + tuple(range(96, 108))
        topology = {cpu: (0, cpu % 96) for cpu in logical}
        self.assertEqual(worker.validate_cpu_binding(tuple(range(192)), logical, topology), tuple(range(12)))
        for cpus, topo in ((logical[:-1], topology), (tuple(range(24)), {cpu: (0, cpu) for cpu in range(24)})):
            with self.assertRaises(worker.v3.DirectRunError):
                worker.validate_cpu_binding(tuple(range(192)), cpus, topo)

    def test_queue_safe_control_preparation_is_not_current_capacity(self):
        admission = dict(cpu_resource_policy=worker.RESOURCE_POLICY,
            parallel_interval_limit=6, actual_target_admission="AT_WORKER_BEFORE_SCIENCE")
        self.assertIsNone(worker.validate_preparation_binding(admission))
        self.assertNotIn("account_allocated_logical_cpu_limit", worker.SETTINGS)
        for changed in (dict(admission, parallel_interval_limit=7),
                        dict(admission, actual_target_admission="OLD_INSTALLATION_TIME")):
            with self.assertRaises(worker.v3.DirectRunError):
                worker.validate_preparation_binding(changed)

    def test_queue_safe_control_binds_original_numerical_paths_without_rehashing_them(self):
        root = Path("/science")
        run_id = worker.RUN_ID_PREFIX + "synthetic"
        files = {(worker.NUMERICAL_SNAPSHOT_REL / path).as_posix(): "original" for path in worker.BUNDLE_FILES[1:]}
        solver = root / worker.NUMERICAL_SNAPSHOT_REL / "scripts/revision" / worker.v3.SOLVER_BUNDLE_NAME
        files[solver.relative_to(root).as_posix()] = worker.v3.EXPECTED_SOLVER_SHA256
        files[(worker.SNAPSHOT_REL / worker.WORKER_REL).as_posix()] = "new_control"
        manifest = dict(execution_protocol=worker.PROTOCOL, half=1, sequence=17, prefix=worker.PREFIX,
            interval=worker.INTERVAL, requested_node="node005", code_snapshot=worker.SNAPSHOT_REL.as_posix(),
            run_id=run_id, scheduler_task_id=None, files=files,
            scientific_dependencies={path.as_posix(): value for path, value in worker.v3.EXPECTED_HASHES.items()},
            **worker.SETTINGS)
        with mock.patch.object(worker.engine, "__file__", str(root / worker.NUMERICAL_SNAPSHOT_REL /
                "scripts/revision/stage1_v10k_slurm_runner_v1.py")), \
                mock.patch.object(worker.v3, "__file__", str(root / worker.NUMERICAL_SNAPSHOT_REL /
                "scripts/revision/stage1_v10k_parallel_runner_v3.py")), \
                mock.patch.object(worker.v3, "sha256_file", return_value="new_control") as digest:
            self.assertEqual(worker.check_manifest(root, manifest, "node005", run_id, "t9999"), solver)
        digest.assert_called_once_with(root / worker.SNAPSHOT_REL / worker.WORKER_REL)

    def test_queue_safe_control_observes_actual_target_resources_before_science(self):
        logical = tuple(range(24))
        topology = {cpu: (0, cpu % 12) for cpu in logical}
        live = dict(load_1m=.1, mem_available_kib=188000000)
        with mock.patch.object(worker.os, "sched_getaffinity", return_value=logical, create=True), \
                mock.patch.object(worker.os, "getppid", return_value=1), \
                mock.patch.object(worker.engine, "topology_for", return_value=topology), \
                mock.patch.object(worker.v3, "resource_snapshot", return_value=live), \
                mock.patch.object(Path, "iterdir", return_value=[]), \
                mock.patch.object(Path, "exists", return_value=False), \
                mock.patch.object(worker.engine, "ensure_absent"), \
                mock.patch.object(worker.subprocess, "run", return_value=SimpleNamespace(
                    returncode=0, stdout="", stderr="")):
            result = worker.fresh_target_admission(Path("/science"), "node005", logical, tuple(range(12)))
            self.assertTrue(result["live_target_complete"])
            for changed in (dict(live, load_1m=19), dict(live, mem_available_kib=100663295)):
                with mock.patch.object(worker.v3, "resource_snapshot", return_value=changed):
                    with self.assertRaisesRegex(worker.v3.DirectRunError, "96GiB"):
                        worker.fresh_target_admission(Path("/science"), "node005", logical, tuple(range(12)))

    def test_queue_safe_control_competing_compute_prevents_claim(self):
        logical = tuple(range(24))
        topology = {cpu: (0, cpu % 12) for cpu in logical}
        status = "555 (python3.10) S " + " ".join(["0"] * 19)
        for compute in (True,):
            with self.subTest(competing_compute=compute), \
                    mock.patch.object(worker.os, "sched_getaffinity", return_value=logical, create=True), \
                    mock.patch.object(worker.os, "getppid", return_value=1), \
                    mock.patch.object(worker.os, "sysconf", return_value=100, create=True), \
                    mock.patch.object(worker.engine, "topology_for", return_value=topology), \
                    mock.patch.object(worker.v3, "resource_snapshot", return_value=dict(
                        load_1m=.1, mem_available_kib=188000000)), \
                    mock.patch.object(Path, "iterdir", return_value=[Path("/proc/555")] if compute else []), \
                    mock.patch.object(Path, "stat", return_value=SimpleNamespace(st_uid=1004)), \
                    mock.patch.object(Path, "read_text", return_value=status), \
                    mock.patch.object(worker.engine, "ensure_absent") as claim_check, \
                    mock.patch.object(worker.subprocess, "run", return_value=SimpleNamespace(
                        returncode=0, stdout="20001|other-user|RUNNING|node005|24\n", stderr="")):
                with self.assertRaisesRegex(worker.v3.DirectRunError, "competing|legacy allocation"):
                    worker.fresh_target_admission(Path("/science"), "node005", logical, tuple(range(12)))
                claim_check.assert_not_called()

    def test_control3_runtime_has_no_compute_node_slurm_cli_dependency(self):
        tree = ast.parse(Path(worker.__file__).read_text(encoding="utf-8"))
        fresh = next(item for item in tree.body if isinstance(item, ast.FunctionDef)
                     and item.name == "fresh_target_admission")
        literals = {item.value for item in ast.walk(fresh)
                    if isinstance(item, ast.Constant) and isinstance(item.value, str)}
        self.assertFalse(literals.intersection({"squeue", "sacct", "sbatch"}))
        logical = tuple(range(24))
        with mock.patch.object(worker.os, "sched_getaffinity", return_value=logical, create=True), \
                mock.patch.object(worker.os, "getppid", return_value=1), \
                mock.patch.object(worker.engine, "topology_for", return_value={cpu: (0, cpu % 12) for cpu in logical}), \
                mock.patch.object(worker.v3, "resource_snapshot", return_value=dict(
                    load_1m=.1, mem_available_kib=188000000)), \
                mock.patch.object(Path, "iterdir", return_value=[]), \
                mock.patch.object(Path, "exists", return_value=False), \
                mock.patch.object(worker.engine, "ensure_absent"), \
                mock.patch.object(worker.subprocess, "run", side_effect=FileNotFoundError("squeue")) as command:
            result = worker.fresh_target_admission(Path("/science"), "node005", logical, tuple(range(12)))
        command.assert_not_called()
        self.assertTrue(result["live_target_complete"])
        self.assertNotIn("live_legacy_allocations", result)

    def test_direct_cpu_policy_has_six_interval_slots_and_thirteen_resource_fds(self):
        attempted = []
        def acquire(path):
            attempted.append(path.name)
            if path.name in {f"scheduleurm_v10k_interval_slot{index}.lock" for index in range(5)}:
                raise worker.v3.DirectRunError("synthetic occupied interval slot")
            return mock.Mock()
        fcntl = SimpleNamespace(LOCK_SH=1, LOCK_NB=4, flock=mock.Mock())
        with mock.patch.dict(sys.modules, {"fcntl": fcntl}), \
                mock.patch.object(Path, "mkdir"), mock.patch.object(Path, "open", return_value=mock.Mock()), \
                mock.patch.object(worker.v3, "acquire_lock", side_effect=acquire), \
                mock.patch.object(worker.os, "fstat", return_value=SimpleNamespace(st_dev=41, st_ino=1)):
            locks = worker.acquire_locks(Path("synthetic"), "node005", tuple(range(12)))
            self.assertEqual(len(locks.fds), 15)
            self.assertEqual(len(locks.resource_identities), 13)
            locks.close()
        self.assertEqual([name for name in attempted if "_slot" in name],
                         [f"scheduleurm_v10k_interval_slot{index}.lock" for index in range(6)])
        self.assertTrue(all("account" not in name for name in attempted))

    def test_unchanged_solver_arguments_and_secret_cleanup(self):
        root = Path("/science")
        command = worker.solver_command(root, Path("/snapshot/solver.py"), root / "staging" / worker.PREFIX, (1, 2))
        self.assertIn("--lower=0.94999999999999996", command)
        self.assertIn("--upper=0.95625000000000004", command)
        self.assertEqual(command[command.index("--tol") + 1], "1e-9")
        self.assertEqual(command[command.index("--max-relative-residual") + 1], "1e-7")
        secret_names = ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD")
        with mock.patch.dict(worker.os.environ, {name: "synthetic-not-a-secret" for name in secret_names}):
            environment = worker.solver_environment(root)
        self.assertFalse(set(secret_names).intersection(environment))
        self.assertEqual(environment["OMP_NUM_THREADS"], "12")

    def test_intent_precedes_solver_and_duplicate_claim_does_not_launch(self):
        # This tests the NEW launch ordering, not settled numerical/publication checks.
        with contextlib.ExitStack() as stack:
            root = Path("synthetic_science_root")
            run_id = worker.RUN_ID_PREFIX + "synthetic"
            manifest = dict(admission={}, scientific_dependencies={})
            locks = mock.Mock(fds=())
            process = mock.Mock(pid=123, returncode=1)
            process.poll.return_value = 1
            process.wait.return_value = 1
            run_dir = root / ".scheduleurm_runs/stage1_v10k" / run_id
            claim_dir = root / ".scheduleurm_claims/stage1_v10k" / worker.PREFIX
            directories, records = set(), {}
            def mkdir(path, parents=False, exist_ok=False):
                if path in directories and not exist_ok:
                    raise FileExistsError(path)
                directories.add(path)
            def atomic(path, payload):
                if path in records:
                    raise FileExistsError(path)
                records[path] = json.loads(json.dumps(payload))
            def popen(*_args, **_kwargs):
                self.assertIn(run_dir / "intent.json", records)
                self.assertIn(claim_dir / "claim.json", records)
                self.assertIs(_kwargs["start_new_session"], False)
                return process
            stack.enter_context(mock.patch.object(Path, "mkdir", autospec=True, side_effect=mkdir))
            stack.enter_context(mock.patch.object(Path, "open", side_effect=lambda *_a, **_k: io.BytesIO()))
            stack.enter_context(mock.patch.object(worker.engine, "ensure_absent"))
            stack.enter_context(mock.patch.object(worker, "terminate_science"))
            with mock.patch.object(worker.v3, "atomic_json_no_replace", side_effect=atomic), \
                    mock.patch.object(worker.subprocess, "Popen", side_effect=popen) as launch, \
                    mock.patch.object(worker.v3, "process_start_ticks", return_value=1), \
                    mock.patch.object(worker, "discover_solver", return_value=(124, 2)):
                result = worker.run_science(root, Path("solver.py"), manifest, run_id, "t1", "node005", (1,), (1,), locks)
                self.assertEqual(result, 1)
                self.assertEqual(launch.call_count, 1)
                exit_record = records[run_dir / "exit.json"]
                self.assertEqual(exit_record["status"], "solver_failed")
                self.assertNotIn("slurm_job_id", exit_record)
                with self.assertRaises(FileExistsError):
                    worker.run_science(root, Path("solver.py"), manifest,
                        worker.RUN_ID_PREFIX + "duplicate", "t2", "node005", (1,), (1,), locks)
                self.assertEqual(launch.call_count, 1)
            locks.close.assert_called()


if __name__ == "__main__":
    unittest.main()
