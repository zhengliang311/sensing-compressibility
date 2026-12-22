from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts/revision/stage2_os_isolation_preflight.py"
)
SPEC = importlib.util.spec_from_file_location("stage2_os_isolation_preflight", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


@pytest.fixture
def case_dir() -> Path:
    """Use a unique workspace path; this Windows host's pytest tmp ACL is broken."""

    root = Path(__file__).resolve().parents[1] / "output/.stage2_os_isolation_tests"
    root.mkdir(parents=True, exist_ok=True)
    path = root / uuid.uuid4().hex
    path.mkdir()
    return path


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_bytes(path: Path, payload: bytes) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return {
        "path": "",
        "bytes": len(payload),
        "file_sha256": sha256(payload),
        "semantic_sha256": sha256(payload),
    }


def relative_record(path: Path, root: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(payload),
        "file_sha256": sha256(payload),
        "semantic_sha256": sha256(payload),
    }


def write_manifest(path: Path, root: Path, value: dict[str, Any]) -> dict[str, Any]:
    payload = dict(value)
    payload["manifest_payload_sha256"] = MODULE._raw_boundary_canonical_sha256(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(MODULE._raw_boundary_canonical_bytes(payload))
    return relative_record(path, root)


def declared_file(path: Path, *, virtual: str | None = None) -> dict[str, Any]:
    payload = path.read_bytes()
    value = {
        "source_path": str(path.resolve()),
        "bytes": len(payload),
        "sha256": sha256(payload),
    }
    if virtual is not None:
        value["virtual_path"] = virtual
    return value


def source(path: str, role: str, date: str | None) -> dict[str, Any]:
    payload = f"{path}:{role}".encode()
    return {
        "path": path,
        "bytes": len(payload),
        "sha256": sha256(payload),
        "role": role,
        "date": date,
    }


def build_fixture(tmp_path: Path) -> SimpleNamespace:
    repository = tmp_path / "repo"
    boundary = repository / "data/stage2_pems_l1_raw_boundary_v1"
    code = repository / "scripts/revision"
    runtime = tmp_path / "runtime"
    code.mkdir(parents=True)
    runtime.mkdir()
    materializer = code / "stage2_pems_l1_raw_boundary_materializer.py"
    model = code / "formal_model_entry.py"
    helper = code / "formal_helper.py"
    runtime_file = runtime / "python-runtime-sentinel.bin"
    materializer.write_text("MATERIALIZER = True\n", encoding="utf-8")
    model.write_text("MODEL_ENTRY = True\n", encoding="utf-8")
    helper.write_text("HELPER = True\n", encoding="utf-8")
    runtime_file.write_bytes(b"runtime-identity")
    materializer_sha = sha256(materializer.read_bytes())

    def artifacts(directory: str, names: set[str] | frozenset[str]) -> dict[str, Any]:
        result = {}
        for name in sorted(names):
            path = boundary / directory / name
            write_bytes(path, f"{directory}:{name}".encode())
            result[name] = relative_record(path, boundary)
        return result

    train_artifacts = artifacts(
        "training_graph_input", MODULE.EXPECTED_TRAINING_ARTIFACTS
    )
    validation_artifacts = artifacts(
        "validation_visible", MODULE.EXPECTED_VALIDATION_ARTIFACTS
    )
    future_artifacts = artifacts(
        "sealed_future_preparatory", MODULE.EXPECTED_FUTURE_ARTIFACTS
    )
    future_file = boundary / "sealed_future_preparatory/future_model_input_z.npy"

    metadata_source = source("data/pems/meta.txt", "metadata", None)
    training_sources = [
        source(f"data/pems/train_{index:02d}.gz", "training", f"2026-04-{13 + index:02d}")
        for index in range(14)
    ]
    validation_sources = [
        source(
            f"data/pems/validation_{index:02d}.gz",
            "validation",
            f"2026-04-{27 + index:02d}",
        )
        for index in range(4)
    ] + [
        source(
            f"data/pems/validation_{index:02d}.gz",
            "validation",
            f"2026-05-{index - 3:02d}",
        )
        for index in range(4, 7)
    ]
    future_sources = [
        source(f"data/pems/future_{index:02d}.gz", "future", f"2026-05-{4 + index:02d}")
        for index in range(7)
    ]
    inventory = [
        metadata_source,
        *training_sources,
        *validation_sources,
        *future_sources,
    ]
    for record in inventory:
        raw_path = repository.joinpath(*Path(record["path"]).parts)
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(f'{record["path"]}:{record["role"]}'.encode())

    training_record = write_manifest(
        boundary / "training_graph_input/manifest.json",
        boundary,
        {
            "schema": MODULE.TRAINING_SCHEMA,
            "scale_id": MODULE.EXPECTED_SCALE_ID,
            "full_materializer_identity_included": False,
            "source_files": [metadata_source, *training_sources],
            "source_observation_identity_counts": {
                "training": 14,
                "validation": 0,
                "future": 0,
            },
            "validation_observation_identity_included": False,
            "future_observation_identity_included": False,
            "artifacts": train_artifacts,
            "permitted_use": "training_graph_fit_and_training_only_spectral_structure",
            "scientific_jobs_started": False,
        },
    )
    validation_record = write_manifest(
        boundary / "validation_visible/manifest.json",
        boundary,
        {
            "schema": MODULE.VALIDATION_SCHEMA,
            "scale_id": MODULE.EXPECTED_SCALE_ID,
            "full_materializer_identity_included": False,
            "source_files": [metadata_source, *training_sources, *validation_sources],
            "source_observation_identity_counts": {
                "training": 14,
                "validation": 7,
                "future": 0,
            },
            "future_observation_identity_included": False,
            "training_graph_input_manifest": training_record,
            "training_artifacts": train_artifacts,
            "validation_artifacts": validation_artifacts,
            "future_evaluation_permitted": False,
            "validation_selection_permitted": True,
            "os_level_future_isolation_established": False,
            "formal_runner_allowed_input_directories": [
                "training_graph_input",
                "validation_visible",
            ],
            "sealed_future_directory_must_not_be_mounted": True,
            "scientific_jobs_started": False,
        },
    )
    future_record = write_manifest(
        boundary / "sealed_future_preparatory/manifest.json",
        boundary,
        {
            "schema": MODULE.FUTURE_SCHEMA,
            "scale_id": MODULE.EXPECTED_SCALE_ID,
            "materializer_sha256": materializer_sha,
            "source_files": future_sources,
            "source_observation_identity_counts": {
                "training": 0,
                "validation": 0,
                "future": 7,
            },
            "future_observation_identity_included": True,
            "frozen_training_graph_manifest_sha256": training_record["file_sha256"],
            "artifacts": future_artifacts,
            "preparatory_only": True,
            "future_evaluation_started": False,
            "authorization_for_test_once": False,
            "os_level_isolation_established": False,
        },
    )
    audit_record = write_manifest(
        boundary / "audit_not_for_model_process/source_inventory_manifest.json",
        boundary,
        {
            "schema": MODULE.AUDIT_SCHEMA,
            "scale_id": MODULE.EXPECTED_SCALE_ID,
            "materializer_sha256": materializer_sha,
            "full_source_inventory": inventory,
            "full_source_inventory_sha256": MODULE._raw_boundary_canonical_sha256(
                {"schema": "stage2_fixed_source_inventory_v1", "files": inventory}
            ),
            "validation_visible_manifest": validation_record,
            "sealed_future_preparatory_manifest": future_record,
            "overwrite_or_resume_performed": False,
            "os_level_isolation_established": False,
            "scientific_jobs_started": False,
            "no_pickle_used": True,
        },
    )
    complete_record = write_manifest(
        boundary / "complete.json",
        boundary,
        {
            "schema": MODULE.COMPLETE_SCHEMA,
            "scale_id": MODULE.EXPECTED_SCALE_ID,
            "validation_visible_manifest": validation_record,
            "sealed_future_preparatory_manifest": future_record,
            "audit_manifest": audit_record,
            "canonical_manifest_published_last": True,
            "overwrite_or_resume_performed": False,
            "scientific_jobs_started": False,
            "future_evaluation_started": False,
            "os_level_isolation_established": False,
        },
    )
    policy = {
        "schema": MODULE.POLICY_SCHEMA,
        "repository_root": str(repository.resolve()),
        "boundary_root": str(boundary.resolve()),
        "boundary_manifests": {
            "training_sha256": training_record["file_sha256"],
            "validation_sha256": validation_record["file_sha256"],
            "complete_sha256": complete_record["file_sha256"],
            "source_inventory_sha256": MODULE._raw_boundary_canonical_sha256(
                {"schema": "stage2_fixed_source_inventory_v1", "files": inventory}
            ),
        },
        "materializer_script": declared_file(materializer),
        "model_entry_script": declared_file(model),
        "code_files": [
            declared_file(model, virtual="/scope/code/formal_model_entry.py"),
            declared_file(helper, virtual="/scope/code/formal_helper.py"),
        ],
        "runtime_files": [
            declared_file(
                runtime_file,
                virtual="/scope/runtime/python-runtime-sentinel.bin",
            )
        ],
        "run_identity": {"uid": 1001, "gid": 1001},
    }
    policy_path = tmp_path / "policy.json"
    policy_path.write_bytes(canonical_bytes(policy))
    return SimpleNamespace(
        repository=repository,
        boundary=boundary,
        policy=policy,
        policy_path=policy_path,
        policy_sha=sha256(policy_path.read_bytes()),
        verifier_sha=sha256(MODULE_PATH.read_bytes()),
        model=model,
        future_file=future_file,
        raw_file=repository / metadata_source["path"],
    )


def run_static(fixture: SimpleNamespace) -> Any:
    return MODULE.static_preflight(
        fixture.policy_path,
        expected_policy_sha256=fixture.policy_sha,
        expected_verifier_sha256=fixture.verifier_sha,
        verify_repository=False,
    )


def test_static_preflight_is_exact_and_never_authorizes(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    preflight = run_static(fixture)
    record = MODULE.static_preflight_record(preflight)

    assert len(preflight.bindings) == 31
    assert {binding.role for binding in preflight.bindings} == {
        "code",
        "runtime",
        "training_graph_input",
        "validation_visible",
    }
    assert not any("sealed_future" in binding.virtual_path for binding in preflight.bindings)
    assert str(fixture.future_file.resolve()) not in {
        binding.source_path for binding in preflight.bindings
    }
    assert record["os_level_future_isolation_proven"] is False
    assert record["scientific_launch_permitted"] is False
    assert record["scientific_command_included"] is False
    assert record["proof_execution_performed"] is False
    assert len(preflight.forbidden_files) == 38
    assert len(preflight.guarded_directories) == 2


def test_every_raw_source_is_size_and_hash_audited(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    with fixture.raw_file.open("ab") as stream:
        stream.write(b"tampered")
    with pytest.raises(MODULE.IsolationContractError, match="raw source file"):
        run_static(fixture)


@pytest.mark.parametrize(
    ("relative_directory", "extra_name"),
    [
        ("sealed_future_preparatory", "unexpected.npy"),
        ("audit_not_for_model_process", "unexpected.json"),
    ],
)
def test_sealed_and_audit_directories_are_exact_closed_sets(
    case_dir: Path,
    relative_directory: str,
    extra_name: str,
) -> None:
    fixture = build_fixture(case_dir)
    extra = fixture.boundary / relative_directory / extra_name
    extra.write_bytes(b"not reviewed")
    with pytest.raises(MODULE.IsolationContractError, match="exact closed file set"):
        run_static(fixture)


def test_raw_inode_hardlink_cannot_enter_code_allowlist(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    alias = fixture.repository / "scripts/revision/raw_alias.bin"
    try:
        os.link(fixture.raw_file, alias)
    except OSError as exc:
        pytest.skip(f"hard links are unavailable: {exc}")
    fixture.policy["code_files"].append(
        declared_file(alias, virtual="/scope/code/raw_alias.bin")
    )
    fixture.policy_path.write_bytes(canonical_bytes(fixture.policy))
    fixture.policy_sha = sha256(fixture.policy_path.read_bytes())
    with pytest.raises(MODULE.IsolationContractError, match="forbidden inode"):
        run_static(fixture)


def test_copied_future_content_cannot_enter_code_allowlist(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    copied = fixture.repository / "scripts/revision/copied_future.bin"
    copied.write_bytes(fixture.future_file.read_bytes())
    assert os.stat(copied).st_ino != os.stat(fixture.future_file).st_ino
    fixture.policy["code_files"].append(
        declared_file(copied, virtual="/scope/code/copied_future.bin")
    )
    fixture.policy_path.write_bytes(canonical_bytes(fixture.policy))
    fixture.policy_sha = sha256(fixture.policy_path.read_bytes())
    with pytest.raises(MODULE.IsolationContractError, match="copies forbidden content"):
        run_static(fixture)


def test_anchored_file_audit_rejects_symlink_and_symlink_parent(case_dir: Path) -> None:
    real_directory = case_dir / "real"
    real_directory.mkdir()
    real_file = real_directory / "source.bin"
    real_file.write_bytes(b"source")
    linked_directory = case_dir / "linked-directory"
    linked_file = case_dir / "linked-file.bin"
    try:
        linked_directory.symlink_to(real_directory, target_is_directory=True)
        linked_file.symlink_to(real_file)
    except OSError as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")
    for candidate in (linked_directory / real_file.name, linked_file):
        with pytest.raises(MODULE.IsolationContractError, match="symlink"):
            MODULE.audit_regular_file(candidate, "raw source")


def test_child_forbidden_reaudit_detects_toctou_change(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    preflight = run_static(fixture)
    with fixture.raw_file.open("ab") as stream:
        stream.write(b"changed after static preflight")
    with pytest.raises(MODULE.IsolationContractError, match="changed after static"):
        MODULE._reaudit_forbidden_files(preflight.forbidden_files)


def test_guarded_directory_reaudit_detects_late_extra_file(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    preflight = run_static(fixture)
    extra = fixture.boundary / "sealed_future_preparatory/late-extra.npy"
    extra.write_bytes(b"late")
    with pytest.raises(MODULE.IsolationContractError, match="exact closed file set"):
        MODULE._reaudit_directory(
            preflight.guarded_directories[0],
            "sealed future directory",
        )


def test_manifest_tampering_fails_closed(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    path = fixture.boundary / "validation_visible/manifest.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(MODULE.IsolationContractError, match="identity|SHA-256"):
        run_static(fixture)


def test_policy_hash_checked_before_json_decode(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    fixture.policy_path.write_bytes(b"not-json")
    with pytest.raises(MODULE.IsolationContractError, match="SHA-256"):
        run_static(fixture)


def test_model_entry_must_be_in_exact_code_allowlist(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    fixture.policy["code_files"] = fixture.policy["code_files"][1:]
    fixture.policy_path.write_bytes(canonical_bytes(fixture.policy))
    fixture.policy_sha = sha256(fixture.policy_path.read_bytes())
    with pytest.raises(MODULE.IsolationContractError, match="model entry"):
        run_static(fixture)


def test_sealed_future_cannot_be_smuggled_into_code_allowlist(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    fixture.policy["code_files"].append(
        declared_file(
            fixture.future_file,
            virtual="/scope/code/future_payload.npy",
        )
    )
    fixture.policy_path.write_bytes(canonical_bytes(fixture.policy))
    fixture.policy_sha = sha256(fixture.policy_path.read_bytes())
    with pytest.raises(MODULE.IsolationContractError, match="code file|forbidden|sealed"):
        run_static(fixture)


def test_noncanonical_virtual_path_fails_closed(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    fixture.policy["code_files"][0]["virtual_path"] = "/scope/code/../escaped.py"
    fixture.policy_path.write_bytes(canonical_bytes(fixture.policy))
    fixture.policy_sha = sha256(fixture.policy_path.read_bytes())
    with pytest.raises(MODULE.IsolationContractError, match="virtual path"):
        run_static(fixture)


def valid_proof(
    preflight: Any,
    backend: str = "root_mount_namespace",
    *,
    controller_python_sha256: str = "c" * 64,
    unshare_sha256: str = "d" * 64,
) -> dict[str, Any]:
    forbidden_count = len(preflight.forbidden_host_paths) + len(
        preflight.forbidden_virtual_paths
    )
    allowed_count = len(preflight.bindings)
    return {
        "schema": MODULE.PROOF_SCHEMA,
        "event": "stage2_os_isolation_mechanism_proved",
        "plan_sha256": preflight.plan_sha256,
        "verifier_sha256": preflight.verifier_sha256,
        "controller_python_sha256": controller_python_sha256,
        "unshare_sha256": unshare_sha256,
        "backend": backend,
        "allowed_file_count": allowed_count,
        "allowed_file_read_count": allowed_count,
        "allowed_file_read_only_count": allowed_count,
        "forbidden_path_count": forbidden_count,
        "forbidden_path_denied_count": forbidden_count,
        "forbidden_errno_set": [2, 13],
        "effective_capabilities": 0,
        "permitted_capabilities": 0,
        "inheritable_capabilities": 0,
        "ambient_capabilities": 0,
        "bounding_capabilities": 0,
        "no_new_privs": True,
        "mount_namespace_distinct": True,
        "user_namespace_distinct": False,
        "chroot_reentry_denied": True,
        "mount_reentry_denied": True,
        "run_uid": preflight.run_uid,
        "run_gid": preflight.run_gid,
        "supplementary_group_count": 0,
        "procfs_magic": MODULE.PROC_SUPER_MAGIC,
        "procfs_mount_id": 101,
        "proc_self_fd_mount_id": 101,
        "proc_self_fd_same_mount": True,
        "proc_mounted_inside_chroot": False,
        "scientific_command_included": False,
        "scientific_job_started": False,
        "runtime_execve_tested": False,
        "runtime_dependency_closure_proven": False,
        "network_namespace_isolated": False,
        "ipc_namespace_isolated": False,
        "os_level_future_isolation_proven": True,
        "scientific_launch_permitted": False,
    }


def test_proof_validation_rejects_incomplete_denial(case_dir: Path) -> None:
    preflight = run_static(build_fixture(case_dir))
    backend = "root_mount_namespace"
    forged = valid_proof(preflight, backend)
    forged["forbidden_path_denied_count"] -= 1
    with pytest.raises(MODULE.IsolationContractError, match="every forbidden"):
        MODULE.validate_proof_record(
            forged,
            preflight=preflight,
            backend=backend,
            controller_python_sha256="c" * 64,
            unshare_sha256="d" * 64,
        )


def test_proof_validation_rejects_retained_capability(case_dir: Path) -> None:
    preflight = run_static(build_fixture(case_dir))
    backend = "root_mount_namespace"
    forged = valid_proof(preflight, backend)
    forged["effective_capabilities"] = 1
    with pytest.raises(MODULE.IsolationContractError, match="capability"):
        MODULE.validate_proof_record(
            forged,
            preflight=preflight,
            backend=backend,
            controller_python_sha256="c" * 64,
            unshare_sha256="d" * 64,
        )


def test_execute_proof_uses_argv_no_shell_and_strips_environment(
    case_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    preflight = run_static(build_fixture(case_dir))
    backend = "root_mount_namespace"
    controller_sha = sha256(Path(sys.executable).resolve().read_bytes())
    unshare_path = case_dir / "unshare"
    unshare_path.write_bytes(b"reviewed unshare")
    unshare = MODULE.audit_regular_file(str(unshare_path), "test unshare")
    record = valid_proof(
        preflight,
        backend,
        controller_python_sha256=controller_sha,
        unshare_sha256=unshare.sha256,
    )
    captured: dict[str, Any] = {}

    monkeypatch.setattr(MODULE.sys, "platform", "linux")
    monkeypatch.setattr(MODULE.socket, "gethostname", lambda: "node006")
    monkeypatch.setattr(MODULE.os, "geteuid", lambda: 0, raising=False)
    monkeypatch.setattr(
        MODULE,
        "_locate_unshare",
        lambda: unshare,
    )
    monkeypatch.setattr(MODULE, "_procfs_identity", lambda: object())
    monkeypatch.setattr(MODULE, "_verify_unshare_support", lambda *_args: None)
    monkeypatch.setattr(MODULE, "_verify_proof_root_path_identity", lambda *_args, **_kwargs: None)

    opened: list[int] = []

    def fake_materialization(*_args: Any, **_kwargs: Any) -> Any:
        plan_path = case_dir / "plan.json"
        plan_path.write_bytes(b"{}")
        temp_path = case_dir / "temp.sentinel"
        temp_path.write_bytes(b"temp")
        root_path = case_dir / "root.sentinel"
        root_path.write_bytes(b"root")
        plan_fd = os.open(plan_path, os.O_RDONLY)
        temp_fd = os.open(temp_path, os.O_RDONLY)
        root_fd = os.open(root_path, os.O_RDONLY)
        opened.extend((plan_fd, temp_fd, root_fd))
        plan_identity = MODULE._identity_from_open_fd(
            plan_fd, "test plan", path=str(plan_path)
        )
        return MODULE.ProofMaterialization(
            proof_root=Path("/tmp/proof"),
            plan_path=Path("/tmp/proof.namespace_plan.json"),
            namespace_plan_sha256="b" * 64,
            temp_fd=temp_fd,
            root_fd=root_fd,
            plan_fd=plan_fd,
            plan_identity=plan_identity,
            root_device=1,
            root_inode=2,
        )

    monkeypatch.setattr(MODULE, "_prepare_proof_root", fake_materialization)

    def fake_run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(command, 0, json.dumps(record), "")

    monkeypatch.setattr(MODULE, "_run_proof_command", fake_run)
    result = MODULE.execute_mechanism_proof(
        preflight,
        proof_root="/tmp/proof",
        expected_verifier_sha256=preflight.verifier_sha256,
        expected_controller_python_sha256=controller_sha,
        expected_unshare_sha256=unshare.sha256,
    )

    assert captured["kwargs"]["environment"] == {
        "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C",
        "LC_ALL": "C",
        "PYTHONNOUSERSITE": "1",
    }
    assert captured["kwargs"]["timeout"] == 180
    assert "--user" not in captured["command"]
    assert "--map-root-user" not in captured["command"]
    assert "--kill-child=KILL" in captured["command"]
    assert captured["command"][0].startswith("/proc/self/fd/")
    assert captured["command"][5].startswith("/proc/self/fd/")
    assert captured["command"][6].startswith("/proc/self/fd/")
    assert set(captured["kwargs"]["pass_fds"]).issuperset((opened[0], opened[2]))
    assert opened[1] not in captured["kwargs"]["pass_fds"]
    assert result["os_level_future_isolation_proven"] is True
    assert result["scientific_launch_permitted"] is False
    assert result["mechanism_proof_only"] is True


def test_proof_subprocess_is_new_session_no_shell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class FakeProcess:
        pid = 43210
        returncode = 0

        def communicate(self, *, timeout: float) -> tuple[str, str]:
            captured["timeout"] = timeout
            return "out", "err"

    def fake_popen(command: list[str], **kwargs: Any) -> FakeProcess:
        captured["command"] = command
        captured["kwargs"] = kwargs
        return FakeProcess()

    monkeypatch.setattr(MODULE.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(MODULE, "_confirm_private_group_gone", lambda *_args, **_kwargs: None)
    completed = MODULE._run_proof_command(
        ["/proc/self/fd/9", "--help"],
        pass_fds=(9,),
        timeout=10,
        environment={"PATH": "/usr/bin", "LANG": "C", "LC_ALL": "C"},
        label="synthetic pinned tool",
    )

    assert completed.returncode == 0
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["start_new_session"] is True
    assert captured["kwargs"]["close_fds"] is True
    assert captured["kwargs"]["pass_fds"] == (9,)
    assert captured["timeout"] == 10


def test_execute_proof_requires_preexisting_root_context(
    case_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preflight = run_static(build_fixture(case_dir))
    monkeypatch.setattr(MODULE.sys, "platform", "linux")
    monkeypatch.setattr(MODULE.socket, "gethostname", lambda: "node006")
    monkeypatch.setattr(MODULE.os, "geteuid", lambda: 1001, raising=False)
    monkeypatch.setattr(
        MODULE,
        "_locate_unshare",
        lambda: MODULE.audit_regular_file(
            str(Path(sys.executable).resolve()), "test unshare stand-in"
        ),
    )

    def forbidden_materialization(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("non-root proof attempted to materialize a proof root")

    monkeypatch.setattr(MODULE, "_prepare_proof_root", forbidden_materialization)
    with pytest.raises(MODULE.IsolationContractError, match="root context"):
        MODULE.execute_mechanism_proof(
            preflight,
            proof_root="/tmp/proof",
            expected_verifier_sha256=preflight.verifier_sha256,
            expected_controller_python_sha256=sha256(
                Path(sys.executable).resolve().read_bytes()
            ),
            expected_unshare_sha256=sha256(Path(sys.executable).resolve().read_bytes()),
        )


def test_proof_tree_requires_exact_empty_placeholder_tree(case_dir: Path) -> None:
    proof_root = case_dir / "proof"
    target = proof_root / "scope/code/model.py"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"")
    binding = MODULE.Binding(
        role="code",
        source_path=str(case_dir / "source.py"),
        virtual_path="/scope/code/model.py",
        byte_count=1,
        sha256="a" * 64,
        device=1,
        inode=2,
    )
    MODULE._audit_proof_tree_exact(proof_root, (binding,))
    (proof_root / "scope/code/unexpected.py").write_bytes(b"")
    with pytest.raises(MODULE.IsolationContractError, match="exact mount-target tree"):
        MODULE._audit_proof_tree_exact(proof_root, (binding,))


def test_plan_hash_changes_with_any_allowed_file_identity(case_dir: Path) -> None:
    fixture = build_fixture(case_dir)
    first = run_static(fixture)
    altered = replace(first.bindings[0], sha256="f" * 64)
    assert altered.sha256 != first.bindings[0].sha256
    payload = MODULE._preflight_payload(first)
    payload["bindings"][0]["sha256"] = altered.sha256
    assert MODULE._canonical_sha256(payload) != MODULE._canonical_sha256(
        MODULE._preflight_payload(first)
    )


def test_training_source_scope_rejects_future_role() -> None:
    with pytest.raises(MODULE.IsolationContractError, match="disallowed source role"):
        MODULE._verify_source_scope(
            {
                "source_files": [
                    source("data/pems/future.gz", "future", "2026-05-04")
                ]
            },
            allowed_roles={"metadata", "training"},
            label="training",
        )


def test_proof_validation_rejects_wrong_run_identity(case_dir: Path) -> None:
    preflight = run_static(build_fixture(case_dir))
    backend = "root_mount_namespace"
    forged = valid_proof(preflight, backend)
    forged["run_uid"] += 1
    with pytest.raises(MODULE.IsolationContractError, match="run identity"):
        MODULE.validate_proof_record(
            forged,
            preflight=preflight,
            backend=backend,
            controller_python_sha256="c" * 64,
            unshare_sha256="d" * 64,
        )


def test_proof_validation_rejects_ambient_capability(case_dir: Path) -> None:
    preflight = run_static(build_fixture(case_dir))
    backend = "root_mount_namespace"
    forged = valid_proof(preflight, backend)
    forged["ambient_capabilities"] = 4
    with pytest.raises(MODULE.IsolationContractError, match="capability"):
        MODULE.validate_proof_record(
            forged,
            preflight=preflight,
            backend=backend,
            controller_python_sha256="c" * 64,
            unshare_sha256="d" * 64,
        )


def test_proof_validation_rejects_non_proc_fd_bridge(case_dir: Path) -> None:
    preflight = run_static(build_fixture(case_dir))
    forged = valid_proof(preflight)
    forged["procfs_magic"] = 0
    with pytest.raises(MODULE.IsolationContractError, match="/proc identity"):
        MODULE.validate_proof_record(
            forged,
            preflight=preflight,
            backend="root_mount_namespace",
            controller_python_sha256="c" * 64,
            unshare_sha256="d" * 64,
        )


def test_cli_default_never_calls_proof(
    case_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    preflight = run_static(build_fixture(case_dir))
    monkeypatch.setattr(MODULE, "static_preflight", lambda *_args, **_kwargs: preflight)

    def forbidden_proof(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("default CLI attempted a namespace proof")

    monkeypatch.setattr(MODULE, "execute_mechanism_proof", forbidden_proof)
    exit_code = MODULE.main(
        [
            "--policy",
            "unused.json",
            "--expected-policy-sha256",
            "a" * 64,
            "--expected-verifier-sha256",
            "b" * 64,
        ]
    )
    output = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert output["proof_execution_performed"] is False
    assert output["scientific_launch_permitted"] is False


def test_execute_proof_requires_explicit_new_root(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = MODULE.main(
        [
            "--policy",
            "unused.json",
            "--expected-policy-sha256",
            "a" * 64,
            "--expected-verifier-sha256",
            "b" * 64,
            "--execute-proof",
        ]
    )
    error = json.loads(capsys.readouterr().err)
    assert exit_code == 2
    assert "proof-root" in error["error"]
    assert error["scientific_launch_permitted"] is False


def test_execute_proof_requires_explicit_tool_hash_pins(
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = MODULE.main(
        [
            "--policy",
            "unused.json",
            "--expected-policy-sha256",
            "a" * 64,
            "--expected-verifier-sha256",
            "b" * 64,
            "--execute-proof",
            "--proof-root",
            "/tmp/new-proof-root",
        ]
    )
    error = json.loads(capsys.readouterr().err)
    assert exit_code == 2
    assert "caller-pinned" in error["error"]
    assert error["scientific_launch_permitted"] is False


@pytest.mark.skipif(
    sys.platform != "linux" or os.geteuid() != 0,
    reason="Linux root-owned dirfd identity regression",
)
def test_pinned_proof_root_rejects_parent_visible_swap(case_dir: Path) -> None:
    proof_root = case_dir / "proof-root"
    proof_root.mkdir()
    descriptor = os.open(proof_root, MODULE._directory_open_flags())
    try:
        info = os.fstat(descriptor)
        displaced = case_dir / "displaced-proof-root"
        proof_root.rename(displaced)
        proof_root.mkdir()
        with pytest.raises(MODULE.IsolationContractError, match="pinned identity"):
            MODULE._verify_proof_root_path_identity(
                proof_root,
                descriptor,
                expected_device=info.st_dev,
                expected_inode=info.st_ino,
            )
    finally:
        os.close(descriptor)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux proc-fd execution regression")
def test_pinned_tool_fd_survives_path_swap_without_following_replacement(
    case_dir: Path,
) -> None:
    tool = case_dir / "tool"
    tool.write_bytes(b"reviewed executable bytes")
    reviewed = MODULE.audit_regular_file(str(tool), "reviewed tool")
    descriptor = MODULE._open_reviewed_file(reviewed, "reviewed tool")
    try:
        displaced = case_dir / "reviewed-tool-original"
        tool.rename(displaced)
        tool.write_bytes(b"attacker replacement")
        MODULE._verify_open_file_identity(descriptor, reviewed, "pinned tool")
        assert MODULE.audit_regular_file(
            str(tool), "replacement tool"
        ).sha256 != reviewed.sha256
    finally:
        os.close(descriptor)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux process-group regression")
def test_proof_timeout_kills_only_private_group_and_confirms_children_absent() -> None:
    child_code = (
        "import subprocess,sys,time; "
        "subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); "
        "time.sleep(30)"
    )
    with pytest.raises(MODULE.IsolationContractError, match="private process group"):
        MODULE._run_proof_command(
            [sys.executable, "-c", child_code],
            pass_fds=(),
            timeout=0.2,
            environment={"PATH": os.environ.get("PATH", ""), "LANG": "C", "LC_ALL": "C"},
            label="synthetic timeout proof",
        )
