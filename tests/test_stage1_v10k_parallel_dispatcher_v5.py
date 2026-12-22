from __future__ import annotations

import hashlib
import shlex
import sys
import uuid
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import dispatch_stage1_v10k_parallel_v5_via_gpu2 as dispatcher  # noqa: E402
import run_stage1_v10k_parallel_batch_v5 as coordinator  # noqa: E402
import stage1_v10k_parallel_v5_bootstrap as secure_bootstrap  # noqa: E402


@pytest.fixture(autouse=True)
def _reviewed_node_hostkeys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, digest in (
        ("REMOTE_PYTHON_SHA256", "6" * 64),
        ("SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "8" * 64),
        ("SQUEUE_SHA256", "a" * 64),
        ("PGREP_SHA256", "b" * 64),
    ):
        monkeypatch.setattr(dispatcher, name, digest)
    monkeypatch.setattr(dispatcher, "REMOTE_PYTHON_VERSION", "3.10.14")
    monkeypatch.setattr(
        dispatcher,
        "_load_reviewed_scientific_runtime_manifest",
        lambda: {"human_review_approved": True},
    )
    monkeypatch.setattr(dispatcher, "_SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD", b"fixture")
    nodes = {
        node: {
            "node": node,
            "algorithm": "ssh-ed25519",
            "public_key": f"test-key-{node}",
            "fingerprint_sha256": "SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
        }
        for node in dispatcher.V4._v3.ALL_NODES
    }
    monkeypatch.setattr(
        dispatcher,
        "_NODE_HOSTKEY_CONTEXT",
        {
            "known_hosts_sha256": "7" * 64,
            "known_hosts_path": dispatcher.NODE_KNOWN_HOSTS,
            "nodes_by_name": nodes,
        },
    )


def _payload_args(command: list[str]) -> list[str]:
    return command[command.index("--") + 1 :]


def test_secure_runtime_contract_rejects_unsealed_direct_execution() -> None:
    source = Path(dispatcher.__file__).read_text(encoding="utf-8")
    assert 'sys.modules.get("stage1_v5_secure_runtime")' in source
    assert "v3 dispatcher did not consume sealed Paramiko" in source
    assert "isolated Stage1 v5 bootstrap is required" in source
    assert dispatcher.main([]) == 2


def test_secure_bootstrap_transport_root_rejects_preloaded_paramiko() -> None:
    payload = secure_bootstrap._stable_bytes(
        secure_bootstrap.UPLOADER, secure_bootstrap.UPLOADER_SHA256
    )
    trust_root = secure_bootstrap._module_from_bytes(
        "_stage1_test_transport_root", secure_bootstrap.UPLOADER, payload
    )
    with pytest.raises(trust_root.UploadError, match="preloaded"):
        trust_root._reject_transport_module_pollution()


def test_secure_bootstrap_rejects_dispatcher_fingerprint_mismatch() -> None:
    with pytest.raises(secure_bootstrap.BootstrapError, match="identity differs"):
        secure_bootstrap._stable_bytes(coordinator.DISPATCHER, "0" * 64)


def test_secure_bootstrap_rejects_nonisolated_controller() -> None:
    with pytest.raises(secure_bootstrap.BootstrapError, match="requires -I -B -S"):
        secure_bootstrap._verify_controller_runtime()


def test_secure_bootstrap_rejects_wrong_interpreter_before_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrong = REVISION.parents[1] / ".venv/Scripts/python.exe"
    monkeypatch.setattr(secure_bootstrap.sys, "executable", str(wrong))
    with pytest.raises(secure_bootstrap.BootstrapError, match="interpreter path differs"):
        secure_bootstrap._verify_controller_runtime()


def test_formal_launch_rejects_missing_secure_controller_before_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(sys.modules, "stage1_v5_secure_runtime", raising=False)
    with pytest.raises(coordinator.CoordinationError, match="sealed bootstrap"):
        coordinator.require_secure_controller_runtime()


def test_verified_exec_replaces_same_name_cache_pollution() -> None:
    name = "stage1_v5_contract_cache_pollution_test"
    polluted = ModuleType(name)
    polluted.CONTRACT_SCHEMA = "attacker-controlled"
    sys.modules[name] = polluted
    try:
        loaded = dispatcher._exec_verified(
            name, dispatcher.CONTRACT_PATH, dispatcher.CONTRACT_SHA256
        )
        assert loaded is not polluted
        assert sys.modules[name] is loaded
        assert loaded.CONTRACT_SCHEMA == dispatcher.CONTRACT.CONTRACT_SCHEMA
    finally:
        sys.modules.pop(name, None)


def test_stable_source_rejects_unverified_bytes_before_exec() -> None:
    name = "stage1_v5_contract_wrong_hash_test"
    polluted = ModuleType(name)
    sys.modules[name] = polluted
    try:
        with pytest.raises(dispatcher.BootstrapError, match="fingerprint differs"):
            dispatcher._exec_verified(name, dispatcher.CONTRACT_PATH, "0" * 64)
        assert sys.modules[name] is polluted
    finally:
        sys.modules.pop(name, None)


def test_dispatcher_has_no_reverse_coordinator_import() -> None:
    source = Path(dispatcher.__file__).read_text(encoding="utf-8")
    assert "run_stage1_v10k_parallel_batch_v5" not in source
    assert "COORDINATOR" not in dispatcher.__dict__


def test_all_three_pilot_commands_pass_exact_local_configuration() -> None:
    rows = coordinator.load_batch()
    for row in (rows[2], rows[4], rows[6]):
        command = coordinator.dispatcher_command(
            row,
            coordinator.TERMINAL_LEDGER,
            "a" * 64,
        )
        args = dispatcher.parse_args(_payload_args(command))
        dispatcher.configure_contract(args)
        assert dispatcher.CURRENT_ROW.sequence == row.sequence
        assert dispatcher.CURRENT_ROW.prefix == row.prefix
        assert dispatcher.V4.PREFIX == row.prefix
        assert dispatcher.V4.MAX_CONCURRENT_EXECUTIONS == 3


def test_seq7_is_fresh_and_recovery_prefixes_are_never_reused() -> None:
    rows = coordinator.load_batch()
    slot1 = coordinator.dispatcher_command(rows[2], coordinator.TERMINAL_LEDGER, "a" * 64)
    slot2 = coordinator.dispatcher_command(rows[4], coordinator.TERMINAL_LEDGER, "a" * 64)
    slot3 = coordinator.dispatcher_command(rows[6], coordinator.TERMINAL_LEDGER, "a" * 64)
    assert slot1[slot1.index("--recovery-of-prefix") + 1] == coordinator.FAILED_PREFIX
    assert slot2[slot2.index("--recovery-of-prefix") + 1] == coordinator.V4.CONSUMED_PREFIX
    assert slot3[slot3.index("--recovery-of-prefix") + 1].startswith("fresh_parent:")
    assert "--force" not in slot1 + slot2 + slot3


@pytest.mark.parametrize("row_index", [2, 4, 6, 3, 8, 19])
def test_each_pilot_deep_preflight_composes_v4_runtime_safely(
    monkeypatch: pytest.MonkeyPatch, row_index: int
) -> None:
    row = coordinator.load_batch()[row_index]
    command = coordinator.dispatcher_command(
        row,
        coordinator.TERMINAL_LEDGER,
        "a" * 64,
    )
    dispatcher.configure_contract(dispatcher.parse_args(_payload_args(command)))
    capacity = 3 if row.sequence in {3, 5, 7} else 6
    lineage = coordinator.CONTRACT.runtime_lineage_for(row, capacity)
    sentinel = {
        "transition_id": "a" * 64,
        "generation": 1,
        "capacity": capacity,
        "evidence": {},
        "runtime_lineage": lineage,
    }
    monkeypatch.setattr(dispatcher, "revalidate_transition_context", lambda: sentinel)

    def fake_v3_execute(launch: bool) -> int:
        assert launch is False
        assert dispatcher.V4._v3.revalidate_transition_context() == sentinel
        assert dispatcher.V4._v3.singleton_audit is dispatcher.V4.singleton_audit
        assert (
            dispatcher.V4._v3.global_transition_claim_audit
            is dispatcher.V4.global_transition_claim_audit
        )
        payload = dispatcher.V4._v3.transition_claim_payload(
            "node006", tuple(range(12)), "pv3_test", {}
        )
        assert payload["prefix"] == row.prefix
        assert payload["maximum_concurrent_executions"] == capacity
        assert payload["supersedes"] == coordinator.expected_lineage_for(row)
        assert payload["lineage_contract"] == lineage
        # The deep global audit retains the independently certified slot-2
        # claim-only closure, irrespective of the currently selected pilot.
        assert dispatcher.V4._consumed_claim_spec()["prefix"] == coordinator.V4.CONSUMED_PREFIX
        assert dispatcher.V4.install_bundle is dispatcher._read_only_install_bundle
        assert dispatcher.V4._v3.nfs_flock_test is dispatcher._read_only_nfs_flock_audit
        assert dispatcher.V4._v3.global_lock_audit is dispatcher._read_only_global_lock_audit
        assert dispatcher.V4._v3.resource_lock_audit is dispatcher._read_only_resource_lock_audit
        assert dispatcher.V4._v3.admission_lock_audit is dispatcher._read_only_admission_lock_audit
        assert " -B " in dispatcher.V4._v3.python_command("print('read only')")
        assert " -I " not in dispatcher.V4._v3.python_command("print('read only')")
        session = dispatcher.V4._v3.Session.__new__(dispatcher.V4._v3.Session)
        with pytest.raises(dispatcher.SafetyError, match="forbids SFTP"):
            session.sftp()
        return 0

    monkeypatch.setattr(dispatcher.V4._v3, "execute", fake_v3_execute)
    assert dispatcher.execute(False) == 0


def test_default_runtime_has_no_remote_mutation_primitives() -> None:
    bundle_dir = "/fixed/bundle"
    original_install = dispatcher.V4.install_bundle
    original_nfs = dispatcher.V4._v3.nfs_flock_test
    original_global = dispatcher.V4._v3.global_lock_audit
    original_resource = dispatcher.V4._v3.resource_lock_audit
    original_admission = dispatcher.V4._v3.admission_lock_audit
    try:
        with dispatcher._v5_runtime(read_only=True, bundle_dir=bundle_dir):
            assert dispatcher.V4.install_bundle is dispatcher._read_only_install_bundle
            assert dispatcher.V4._v3.nfs_flock_test is dispatcher._read_only_nfs_flock_audit
            assert dispatcher.V4._v3.global_lock_audit is dispatcher._read_only_global_lock_audit
            assert (
                dispatcher.V4._v3.resource_lock_audit is dispatcher._read_only_resource_lock_audit
            )
            assert (
                dispatcher.V4._v3.admission_lock_audit is dispatcher._read_only_admission_lock_audit
            )
            source = dispatcher._read_only_install_bundle.__code__.co_names
            assert "sftp" not in source
    finally:
        assert dispatcher.V4.install_bundle is original_install
        assert dispatcher.V4._v3.nfs_flock_test is original_nfs
        assert dispatcher.V4._v3.global_lock_audit is original_global
        assert dispatcher.V4._v3.resource_lock_audit is original_resource
        assert dispatcher.V4._v3.admission_lock_audit is original_admission


def test_node_ssh_is_fixed_noninteractive_and_cannot_update_user_state() -> None:
    command = dispatcher._pinned_wrap_node("node001", "printf ok")
    for required in (
        "/usr/bin/sudo",
        "/usr/bin/ssh",
        "BatchMode=yes",
        "StrictHostKeyChecking=yes",
        "HostKeyAlgorithms=ssh-ed25519",
        f"UserKnownHostsFile={dispatcher.NODE_KNOWN_HOSTS}",
        "GlobalKnownHostsFile=/dev/null",
        "UpdateHostKeys=no",
        "ControlMaster=no",
        "ControlPath=none",
        "ControlPersist=no",
        "PasswordAuthentication=no",
        "/usr/sbin/runuser",
        "/usr/bin/env -i",
        "/bin/bash --noprofile --norc -c",
    ):
        assert required in command
    assert "bash -l" not in command
    assert "bash -lc" not in command
    assert "ControlMaster=auto" not in command
    assert "/usr/bin/sha256sum" in command
    assert "7" * 64 in command


def test_missing_reviewed_internal_hostkeys_fail_before_dispatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "_NODE_HOSTKEY_CONTEXT", {})
    monkeypatch.setattr(
        dispatcher.V4,
        "execute",
        lambda _launch: pytest.fail("remote dispatcher reached without host-key pins"),
    )
    with pytest.raises(dispatcher.SafetyError, match="not pinned"):
        dispatcher.execute(False)


def test_formal_dispatcher_consumes_coordinator_invocation_exactly_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = (
        REVISION.parents[1] / "logs" / f"test_stage1_dispatcher_invocation_{uuid.uuid4().hex}"
    )
    directory.mkdir(parents=True)
    monkeypatch.setattr(
        coordinator,
        "_secure_invocation_claim_directory",
        lambda: (directory, (71, 72)),
    )
    monkeypatch.setattr(coordinator, "_verify_windows_directory_seal", lambda _h: None)
    monkeypatch.setattr(coordinator, "_close_windows_handle", lambda _h: None)
    row = coordinator.load_batch()[2]
    command = coordinator.dispatcher_command(row, coordinator.TERMINAL_LEDGER, "a" * 64)
    payload_arguments = _payload_args(command)
    transition_id = "b" * 64
    coordinator.consume_launch_invocation(
        row=row,
        transition_id=transition_id,
        transition_evidence_sha256="a" * 64,
        capacity=coordinator.PILOT_CAPACITY,
        command=command,
    )
    dispatcher.configure_contract(dispatcher.parse_args(payload_arguments))
    lineage = coordinator.CONTRACT.runtime_lineage_for(row, 3)
    dispatcher.configure_transition_context(
        {
            "path": coordinator.TERMINAL_LEDGER,
            "sha256": "a" * 64,
            "transition_id": transition_id,
            "generation": 1,
            "capacity": 3,
            "evidence": {},
            "runtime_lineage": lineage,
        }
    )
    marker = SimpleNamespace(bootstrap_sha256=coordinator.BOOTSTRAP_SHA256)
    monkeypatch.setattr(dispatcher, "_SECURE_RUNTIME", marker)
    monkeypatch.setattr(dispatcher, "INVOCATION_CLAIM_DIR", directory)
    record = dispatcher.consume_coordinator_invocation_claim(payload_arguments)
    assert record["transition_id"] == transition_id
    assert (
        record["dispatcher_payload_argv_sha256"]
        == hashlib.sha256(coordinator.CONTRACT.canonical_bytes(payload_arguments)).hexdigest()
    )
    with pytest.raises(dispatcher.SafetyError, match="already consumed"):
        dispatcher.consume_coordinator_invocation_claim(payload_arguments)


def test_remote_python_probe_disables_bytecode_without_breaking_reviewed_site_paths() -> None:
    command = dispatcher._read_only_python_command(
        "print('ok')",
        environment={"PYTHONPATH": "/reviewed/slepc:/reviewed/repo"},
    )
    words = shlex.split(command)
    python_index = words.index(dispatcher.V4._v3.REMOTE_PYTHON)
    assert words[python_index : python_index + 4] == [
        dispatcher.V4._v3.REMOTE_PYTHON,
        dispatcher.REMOTE_PYTHON_SHA256,
        "-B",
        "-c",
    ]
    assert "/proc/self/fd" not in command
    assert "exec -a" in command
    assert "PYTHONPATH=/reviewed/slepc:/reviewed/repo" in command
    for binding in (
        "/usr/bin/env -i",
        "HOME=/home/zhengliang01",
        "USER=zhengliang01",
        "LOGNAME=zhengliang01",
        "PATH=/usr/bin:/bin",
        "LC_ALL=C",
        "LANG=C",
    ):
        assert binding in command
    assert " -I " not in command
    assert " -S " not in command


def test_missing_remote_python_pin_blocks_before_transport_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "REMOTE_PYTHON_SHA256", "")
    monkeypatch.setattr(
        dispatcher,
        "_SecureNodeSession",
        lambda: pytest.fail("transport constructed before remote Python pin check"),
    )
    with pytest.raises(dispatcher.SafetyError, match="remote Python"):
        dispatcher._CollectorReadOnlySession()


def test_remote_python_command_uses_declared_infrastructure_trust_boundary() -> None:
    command = dispatcher._read_only_python_command("print('sealed')")
    assert dispatcher.REMOTE_PYTHON_SHA256 in command
    assert 'observed=$(/usr/bin/sha256sum -- "$target_path")' in command
    assert 'exec -a "$target_path" "$target_path" "$@"' in command
    assert "/proc/self/fd" not in command


def test_identity_candidate_path_is_reachable_without_formal_runtime_pins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "REMOTE_PYTHON_SHA256", "")
    monkeypatch.setattr(dispatcher, "REMOTE_PYTHON_VERSION", "")
    monkeypatch.setattr(dispatcher, "SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "")
    command = dispatcher._runtime_identity_candidate_command("node001")
    assert dispatcher.V4._v3.REMOTE_PYTHON in command
    assert "/usr/bin/sha256sum" in command
    assert "-I -B -S" in command
    assert "mkdir" not in command
    assert "touch" not in command
    assert "nohup" not in command


def test_sealed_identity_collection_bypasses_formal_pins_and_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "_SECURE_RUNTIME", object())
    monkeypatch.setattr(dispatcher, "configure_contract", lambda _args: None)
    monkeypatch.setattr(
        dispatcher,
        "_require_read_only_tool_pins",
        lambda: pytest.fail("formal runtime pins consulted by candidate collection"),
    )
    monkeypatch.setattr(
        dispatcher,
        "consume_coordinator_invocation_claim",
        lambda _args: pytest.fail("candidate collection consumed a transition claim"),
    )
    monkeypatch.setattr(dispatcher, "collect_runtime_identity_candidate", lambda: 17)
    assert (
        dispatcher.main(
            [
                "--prefix",
                "candidate-only",
                "--lower",
                "0",
                "--upper",
                "1",
                "--collect-runtime-identity",
            ]
        )
        == 17
    )


def test_missing_runtime_manifest_pin_blocks_formal_path_before_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "")
    with pytest.raises(dispatcher.SafetyError, match="runtime manifest"):
        dispatcher._require_read_only_tool_pins()


def test_collector_transport_denies_mutating_and_streaming_capabilities() -> None:
    session = object.__new__(dispatcher._CollectorReadOnlySession)
    with pytest.raises(dispatcher.SafetyError, match="forbids SFTP"):
        session.sftp()
    with pytest.raises(dispatcher.SafetyError, match="streaming"):
        session.start_node("node001", "true")
    with pytest.raises(dispatcher.SafetyError, match="interactive"):
        session.start_node_interactive("node001", "true")


def test_read_only_session_enter_failure_closes_both_transports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Connection:
        def __init__(self) -> None:
            self.closed = 0

        def close(self) -> None:
            self.closed += 1

    gateway = Connection()
    hpc = Connection()
    session_type = dispatcher._read_only_session_type("/sealed/bundle")
    session = object.__new__(session_type)
    session.gateway = gateway
    session.hpc = hpc
    monkeypatch.setattr(
        dispatcher,
        "_surface_snapshot",
        lambda *_a, **_k: (_ for _ in ()).throw(dispatcher.SafetyError("snapshot failed")),
    )
    with pytest.raises(dispatcher.SafetyError, match="snapshot failed"):
        session.__enter__()
    assert gateway.closed == 1
    assert hpc.closed == 1


def test_collector_queue_requires_pinned_absolute_squeue_and_minimal_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    commands: list[str] = []

    class Result:
        stdout = ""

        def require(self, _label: str):
            return self

    class Session:
        def login(self, command: str, *, timeout: int):
            assert timeout == 60
            commands.append(command)
            return Result()

    monkeypatch.setattr(dispatcher, "SQUEUE_SHA256", "a" * 64)
    monkeypatch.setattr(dispatcher, "PGREP_SHA256", "b" * 64)
    queue, per_node = dispatcher._read_only_queue_snapshot(Session())
    assert queue == []
    assert per_node == {node: [] for node in dispatcher.V4._v3.ALL_NODES}
    assert len(commands) == 8
    for command in commands:
        assert "/usr/bin/sha256sum" in command
        assert "/usr/bin/env -i" in command
        assert "/usr/bin/squeue" in command
        assert "HOME=/home/zhengliang01" in command
        assert "PATH=/usr/bin:/bin" in command


def test_collector_queue_pin_missing_blocks_before_session_use(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "SQUEUE_SHA256", "")
    with pytest.raises(dispatcher.SafetyError, match="squeue"):
        dispatcher._read_only_queue_snapshot(
            SimpleNamespace(
                login=lambda *_a, **_k: pytest.fail("queue transport opened without pin")
            )
        )


def test_scientific_runner_argv_uses_clean_environment_and_isolated_no_site_python(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "CURRENT_RUNTIME_LINEAGE", {"fixed": True})
    monkeypatch.setattr(
        dispatcher,
        "_BASE_BUILD_RUNNER_ARGUMENTS",
        lambda *_a, **_k: [
            dispatcher.V4._v3.REMOTE_PYTHON,
            "-u",
            "/sealed/runner.py",
            "--fixed",
        ],
    )
    arguments = dispatcher._v5_build_runner_arguments()
    assert arguments[:9] == [
        "/usr/bin/env",
        "-i",
        "HOME=/home/zhengliang01",
        "USER=zhengliang01",
        "LOGNAME=zhengliang01",
        "PATH=/usr/bin:/bin",
        "LC_ALL=C",
        "LANG=C",
        "DIRECT_EXECUTION_MODE=guarded_direct_ssh",
    ]
    python_index = arguments.index(dispatcher.V4._v3.REMOTE_PYTHON)
    assert arguments[python_index : python_index + 6] == [
        dispatcher.V4._v3.REMOTE_PYTHON,
        dispatcher.REMOTE_PYTHON_SHA256,
        "-I",
        "-B",
        "-S",
        "-u",
    ]
    assert arguments[9:14] == [
        dispatcher.BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        dispatcher._INFRASTRUCTURE_VERIFIED_EXEC_WRAPPER,
    ]
    assert arguments.count("--launch-intent-sha256") == 1
    assert (
        arguments[arguments.index("--launch-intent-sha256") + 1]
        == dispatcher.LAUNCH_INTENT_SHA256_PLACEHOLDER
    )


def test_prepare_runtime_is_explicit_and_mutually_exclusive() -> None:
    args = dispatcher.parse_args(
        [
            "--prefix",
            coordinator.RECOVERY_PREFIX,
            "--lower",
            "1.05",
            "--upper",
            "1.053125",
            "--prepare-runtime",
        ]
    )
    assert args.prepare_runtime is True
    assert args.launch is False
    with pytest.raises(SystemExit):
        dispatcher.parse_args(
            [
                "--prefix",
                coordinator.RECOVERY_PREFIX,
                "--lower",
                "1.05",
                "--upper",
                "1.053125",
                "--prepare-runtime",
                "--launch",
            ]
        )


def test_prepare_runtime_is_fail_closed_until_materializer_and_receipt_are_pinned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        dispatcher.V4,
        "execute",
        lambda _launch: pytest.fail("unreviewed preparation reached remote mutation"),
    )
    with pytest.raises(dispatcher.SafetyError, match="is disabled"):
        dispatcher.prepare_runtime()


def test_runtime_preparation_attempt_is_nonoverwrite_and_single_use(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempt_dir = (
        REVISION.parents[1] / "output" / f"test_stage1_v5_preparation_attempt_{uuid.uuid4().hex}"
    )
    monkeypatch.setattr(dispatcher, "PREPARATION_ATTEMPT_DIR", attempt_dir)
    bundle = SimpleNamespace(
        manifest_sha256="a" * 64,
        runner_sha256="b" * 64,
        solver_sha256="c" * 64,
    )
    path = dispatcher._consume_preparation_attempt(bundle)
    assert path.is_file()
    with pytest.raises(dispatcher.SafetyError, match="already consumed"):
        dispatcher._consume_preparation_attempt(bundle)


def _runtime_smoke_manifest() -> dict[str, object]:
    return {
        "environment": {
            "HOME": "/home/zhengliang01",
            "USER": "zhengliang01",
            "LOGNAME": "zhengliang01",
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "LANG": "C",
            "DIRECT_EXECUTION_MODE": "guarded_direct_ssh",
            "PETSC_DIR": dispatcher.V4._v3.PETSC_DIR,
            "PETSC_ARCH": dispatcher.V4._v3.PETSC_ARCH,
            "SLEPC_DIR": dispatcher.V4._v3.SLEPC_DIR,
            "LD_LIBRARY_PATH": (
                f"{dispatcher.V4._v3.SLEPC_DIR}/{dispatcher.V4._v3.PETSC_ARCH}/lib:"
                f"{dispatcher.V4._v3.PETSC_DIR}/{dispatcher.V4._v3.PETSC_ARCH}/lib"
            ),
            "MPICH_CC": "/usr/bin/gcc",
            "MPICH_CXX": "/usr/bin/g++",
            "MPICH_FC": "/usr/bin/gfortran",
            "OMP_NUM_THREADS": "12",
            "MKL_NUM_THREADS": "12",
            "OPENBLAS_NUM_THREADS": "12",
            "PYTHONOPTIMIZE": "0",
            "SENSINGCOMPRESS_REPO_ROOT": dispatcher.V4.REMOTE_ROOT,
        },
        "files": [
            {
                "path": "/sealed/runtime-file",
                "realpath": "/sealed/runtime-file",
                "bytes": 1,
                "sha256": "1" * 64,
                "roles": ["numpy_distribution"],
            }
        ],
        "native_dependencies": {
            "petsc": ["/sealed/libpetsc.so"],
            "slepc": ["/sealed/libslepc.so"],
            "mpi": ["/sealed/libmpi.so"],
            "blas_lapack": ["/sealed/libopenblas.so"],
        },
    }


def test_runtime_smoke_uses_same_sealed_chain_and_python_is_last_hashed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "_SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD", b'{"v":2}\n')
    command = dispatcher._runtime_smoke_command(
        "node001", _runtime_smoke_manifest(), "/sealed/runtime-manifest.json"
    )
    words = shlex.split(command)
    assert words[:6] == ["/usr/bin/nice", "-n", "5", "/usr/bin/taskset", "-c", "0"]
    assert words[6:12] == [
        "/usr/bin/time",
        "-v",
        "-o",
        "/dev/null",
        "/usr/bin/env",
        "-i",
    ]
    bash_index = words.index(dispatcher.BASH_PATH)
    assert words[bash_index : bash_index + 5] == [
        dispatcher.BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        dispatcher._SEALED_RUNTIME_FILE_VERIFIER,
    ]
    python_index = max(
        index for index, value in enumerate(words) if value == dispatcher.V4._v3.REMOTE_PYTHON
    )
    assert words[python_index + 1] == dispatcher.REMOTE_PYTHON_SHA256
    assert words[python_index + 2 : python_index + 7] == ["-I", "-B", "-S", "-u", "-c"]
    assert words[python_index + 7] == dispatcher._SEALED_RUNTIME_DRIVER
    assert "mkdir" not in command
    assert "touch" not in command
    assert "nohup" not in command


def test_v5_bundle_adds_exact_reviewed_runtime_member(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = dispatcher.V4._v3.Member("runner.py", b"runner", "1" * 64)
    second = dispatcher.V4._v3.Member("solver.py", b"solver", "2" * 64)
    monkeypatch.setattr(
        dispatcher,
        "_BASE_LOCAL_BUNDLE",
        lambda: dispatcher.V4._v3.Bundle((first, second), "3" * 64, "1" * 64, "2" * 64),
    )
    monkeypatch.setattr(
        dispatcher,
        "_load_reviewed_scientific_runtime_manifest",
        lambda: {"human_review_approved": True},
    )
    monkeypatch.setattr(dispatcher, "_SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD", b"reviewed\n")
    bundle = dispatcher._v5_local_bundle()
    assert [item.name for item in bundle.members] == [
        "runner.py",
        "solver.py",
        dispatcher._SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME,
    ]
    assert bundle.members[-1].data == b"reviewed\n"
    assert bundle.members[-1].sha256 == dispatcher.SCIENTIFIC_RUNTIME_MANIFEST_SHA256


def test_launch_entrypoint_requires_all_node_smoke_before_v4_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(dispatcher, "_RUNTIME_SMOKE_MANIFEST_SHA256", "")
    monkeypatch.setattr(
        dispatcher.V4,
        "execute",
        lambda _launch: pytest.fail("v4 engine reached without runtime smoke"),
    )
    with pytest.raises(dispatcher.SafetyError, match="all-node runtime import smoke"):
        dispatcher.execute(True)


def test_formal_main_smokes_before_consuming_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    args = SimpleNamespace(
        collect_runtime_identity=False,
        transition_evidence_json=Path("transition.json"),
        transition_evidence_sha256="1" * 64,
        launch=True,
        prepare_runtime=False,
    )
    monkeypatch.setattr(dispatcher, "_SECURE_RUNTIME", object())
    monkeypatch.setattr(dispatcher, "parse_args", lambda _argv: args)
    monkeypatch.setattr(dispatcher, "configure_contract", lambda _args: None)
    monkeypatch.setattr(dispatcher, "_require_read_only_tool_pins", lambda: None)
    monkeypatch.setattr(
        dispatcher,
        "_load_reviewed_scientific_runtime_manifest",
        lambda: calls.append("manifest") or {"reviewed": True},
    )
    monkeypatch.setattr(dispatcher, "load_transition_context", lambda *_a: {"fixed": True})
    monkeypatch.setattr(
        dispatcher, "configure_transition_context", lambda _value: calls.append("transition")
    )
    monkeypatch.setattr(
        dispatcher, "_formal_runtime_smoke_all_nodes", lambda _manifest: calls.append("smoke")
    )
    monkeypatch.setattr(
        dispatcher,
        "consume_coordinator_invocation_claim",
        lambda _argv: calls.append("claim"),
    )
    monkeypatch.setattr(dispatcher, "execute", lambda launch: calls.append("execute") or 0)
    assert dispatcher.main(["fixture"]) == 0
    assert calls == ["manifest", "transition", "smoke", "claim", "execute"]


def test_candidate_v2_collects_all_distributions_and_proc_maps_without_writes() -> None:
    source = dispatcher.RUNTIME_IDENTITY_CANDIDATE_PROBE
    for token in (
        '"numpy"',
        '"scipy"',
        '"petsc4py"',
        '"slepc4py"',
        "from petsc4py import PETSc",
        "from slepc4py import SLEPc",
        '"/proc/self/maps"',
        '"petsc_native"',
        '"slepc_native"',
        '"mpi_native"',
        '"blas_lapack_native"',
        '"python_standard_library"',
        '"standard_library_root"',
    ):
        assert token in source
    assert 'name != "__pycache__"' not in source
    for forbidden in ("mkdir(", "makedirs(", 'open("w', "write_text", "touch("):
        assert forbidden not in source
