from __future__ import annotations

import base64
import copy
import hashlib
import importlib.util
import os
import sys
import uuid
from datetime import UTC, datetime
from importlib.machinery import (
    BuiltinImporter,
    FrozenImporter,
    PathFinder,
    SourceFileLoader,
)
from pathlib import Path, PurePosixPath
from types import ModuleType, SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import stage1_v10k_parallel_runner_v5 as runner  # noqa: E402
import stage1_v10k_parallel_v5_contract as contract  # noqa: E402


def encoded_lineage() -> tuple[str, str, dict[str, object]]:
    sequence3 = {
        "sequence": 3,
        "prefix": contract.RECOVERY_PREFIX,
        "lower": "1.05",
        "upper": "1.053125",
        "parent_prefix": "all4_w10_105000_105625",
        "parent_json_sha256": ("ed1249ca742fe150ad97f116d6e7ad94b2e6008a2e235f10cc9582fd1038ffa8"),
        "child_index": 1,
    }
    lineage = contract.runtime_lineage_for(sequence3, contract.PILOT_CAPACITY)
    payload = contract.canonical_bytes(lineage)
    return (
        base64.b64encode(payload).decode("ascii"),
        hashlib.sha256(payload).hexdigest(),
        lineage,
    )


def valid_control_arguments() -> tuple[list[str], dict[str, object]]:
    _encoded, _sha256, lineage = encoded_lineage()
    return (
        [
            "--execution-protocol",
            runner.EXECUTION_PROTOCOL,
            "--run-id",
            "pv5_10500000_10531250_20260908T000000Z_deadbeef",
            "--prefix",
            contract.RECOVERY_PREFIX,
            "--lower",
            "1.05",
            "--upper",
            "1.053125",
            "--expected-node",
            "node001",
            "--cpu-set",
            "0,1,2,3,4,5,6,7,8,9,10,11",
            "--expected-runner-sha256",
            "a" * 64,
            "--batch-id",
            runner.BATCH_ID,
            "--transition-id",
            "b" * 64,
            "--transition-evidence-sha256",
            "c" * 64,
            "--transition-generation",
            "1",
            "--transition-claim-payload-sha256",
            "d" * 64,
            "--transition-claim-path",
            str(
                runner.CANONICAL_ROOT / ".direct_transition_claims/stage1_v10k" / f"{'b' * 64}.json"
            ),
            "--launch-intent-sha256",
            "f" * 64,
            "--max-concurrent-executions",
            str(lineage["maximum_concurrent_executions"]),
        ],
        lineage,
    )


def test_launch_intent_matches_every_runner_claim_bundle_and_script_field() -> None:
    _encoded, _sha256, lineage = encoded_lineage()
    remaining, _lineage = valid_control_arguments()
    expected = runner._expected_launch_intent_identity(remaining, lineage)
    cpu_state = {
        "schema": "stage1_v10k_preintent_cpu_v1",
        "node": expected["node"],
        "selected_cpus": expected["cpu_set"],
        "logical_mean_busy": 0.1,
        "logical_max_busy": 0.2,
        "physical_core_mean_of_max": 0.2,
        "physical_core_max_of_max": 0.3,
        "load_1m": 2.0,
        "logical_cpus": 192,
    }
    paths = [
        str(runner.CANONICAL_ROOT / ".direct_locks/resources" / f"{expected['node']}.v10k.lock")
    ] + [
        str(
            runner.CANONICAL_ROOT
            / ".direct_locks/resources"
            / f"{expected['node']}.cpu{cpu:03d}.lock"
        )
        for cpu in expected["cpu_set"]
    ]
    locks = [
        {
            "schema": "stage1_v10k_preintent_lock_v1",
            "node": expected["node"],
            "path": path,
            "resource": (
                "global_v10k"
                if index == 0
                else f"{expected['node']}.cpu{expected['cpu_set'][index - 1]:03d}"
            ),
            "available": True,
            "expected_available": True,
            "owner": {"uid": 1000, "gid": 1000},
            "identity": {"device": 1, "inode": index + 1, "mode": 0o600, "size": 0},
            "read_only": True,
        }
        for index, path in enumerate(paths)
    ]
    intent = {
        **copy.deepcopy(expected),
        "created_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "preintent_cpu_state": cpu_state,
        "preintent_lock_state": locks,
    }
    intent["launch_intent_canonical_body_sha256"] = hashlib.sha256(
        runner._canonical_bytes(intent)
    ).hexdigest()
    intent_payload = runner._canonical_bytes(intent) + b"\n"
    remaining[remaining.index("--launch-intent-sha256") + 1] = hashlib.sha256(
        intent_payload
    ).hexdigest()
    claim = {
        "state": "TRANSITION_CLAIMED",
        "claimed_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "transition_id": expected["transition_id"],
        "transition_evidence_sha256": expected["transition_evidence_sha256"],
        "transition_generation": expected["transition_generation"],
        "batch_id": expected["batch_id"],
        "approved_batch_sha256": expected["approved_batch_sha256"],
        "prefix": expected["prefix"],
        "interval": expected["interval"],
        "run_id": expected["run_id"],
        "node": expected["node"],
        "cpu_set": expected["cpu_set"],
        "maximum_concurrent_executions": expected["maximum_concurrent_executions"],
        "execution_protocol": expected["execution_protocol"],
        "execution_policy": expected["execution_policy"],
        "resource_lock_protocol": expected["resource_lock_protocol"],
        "transition_claim_path": expected["transition_claim_path"],
        "transition_claim_prefix_index_path": expected["transition_claim_prefix_index_path"],
        "transition_facts_sha256": "e" * 64,
        "automatic_retry_forbidden": True,
        "dispatcher_control_protocol": expected["dispatcher_control_protocol"],
        "supersedes": expected["supersedes"],
        "lineage_contract": expected["lineage_contract"],
    }
    runner._validate_launch_intent(remaining, lineage, claim, intent_payload, intent)
    for key in expected:
        tampered = copy.deepcopy(intent)
        tampered[key] = None
        with pytest.raises(runner.RunnerContractError, match="exact runtime identity"):
            runner._validate_launch_intent(
                remaining,
                lineage,
                claim,
                runner._canonical_bytes(tampered) + b"\n",
                tampered,
            )
    for key in cpu_state:
        tampered = copy.deepcopy(intent)
        tampered["preintent_cpu_state"][key] = None
        body = dict(tampered)
        body.pop("launch_intent_canonical_body_sha256")
        tampered["launch_intent_canonical_body_sha256"] = hashlib.sha256(
            runner._canonical_bytes(body)
        ).hexdigest()
        with pytest.raises(runner.RunnerContractError, match="CPU"):
            runner._validate_launch_intent(
                remaining,
                lineage,
                claim,
                runner._canonical_bytes(tampered) + b"\n",
                tampered,
            )
    for key in locks[0]:
        tampered = copy.deepcopy(intent)
        tampered["preintent_lock_state"][0][key] = None
        body = dict(tampered)
        body.pop("launch_intent_canonical_body_sha256")
        tampered["launch_intent_canonical_body_sha256"] = hashlib.sha256(
            runner._canonical_bytes(body)
        ).hexdigest()
        with pytest.raises(runner.RunnerContractError, match="lock"):
            runner._validate_launch_intent(
                remaining,
                lineage,
                claim,
                runner._canonical_bytes(tampered) + b"\n",
                tampered,
            )
    for key in claim:
        tampered_claim = copy.deepcopy(claim)
        tampered_claim[key] = None
        with pytest.raises(runner.RunnerContractError, match="claim"):
            runner._validate_launch_intent(
                remaining, lineage, tampered_claim, intent_payload, intent
            )
    for container in ("owner", "identity"):
        for key in locks[0][container]:
            tampered = copy.deepcopy(intent)
            tampered["preintent_lock_state"][0][container][key] = None
            body = dict(tampered)
            body.pop("launch_intent_canonical_body_sha256")
            tampered["launch_intent_canonical_body_sha256"] = hashlib.sha256(
                runner._canonical_bytes(body)
            ).hexdigest()
            with pytest.raises(runner.RunnerContractError, match="lock"):
                runner._validate_launch_intent(
                    remaining,
                    lineage,
                    claim,
                    runner._canonical_bytes(tampered) + b"\n",
                    tampered,
                )
    with pytest.raises(runner.RunnerContractError, match="canonical bytes"):
        runner._validate_launch_intent(remaining, lineage, claim, intent_payload + b" ", intent)
    stale = copy.deepcopy(intent)
    stale["created_at_utc"] = "2020-01-01T00:00:00Z"
    stale_body = dict(stale)
    stale_body.pop("launch_intent_canonical_body_sha256")
    stale["launch_intent_canonical_body_sha256"] = hashlib.sha256(
        runner._canonical_bytes(stale_body)
    ).hexdigest()
    with pytest.raises(runner.RunnerContractError, match="stale"):
        runner._validate_launch_intent(
            remaining,
            lineage,
            claim,
            runner._canonical_bytes(stale) + b"\n",
            stale,
        )


def test_runner_accepts_only_canonical_lineage_envelope() -> None:
    encoded, sha256, lineage = encoded_lineage()
    assert runner._load_lineage(encoded, sha256) == lineage


def test_runner_rejects_lineage_fingerprint_mismatch() -> None:
    encoded, _sha256, _lineage = encoded_lineage()
    with pytest.raises(runner.RunnerContractError, match="fingerprint differs"):
        runner._load_lineage(encoded, "0" * 64)


def test_runner_rejects_ambiguous_extra_lineage_field() -> None:
    _encoded, _sha256, lineage = encoded_lineage()
    lineage["unbound_extra"] = True
    payload = contract.canonical_bytes(lineage)
    with pytest.raises(runner.RunnerContractError, match="schema or protocol differs"):
        runner._load_lineage(
            base64.b64encode(payload).decode("ascii"),
            hashlib.sha256(payload).hexdigest(),
        )


def test_runner_rejects_preloaded_numpy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "numpy", object())
    with pytest.raises(runner.RunnerContractError, match="preloaded"):
        runner._reject_numpy_pollution()


def _configure_synthetic_isolated_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    executable = Path(sys.executable).resolve(strict=True)
    monkeypatch.setattr(runner, "REMOTE_PYTHON", executable)
    monkeypatch.setattr(runner, "REMOTE_ENV_ROOT", executable.parent)
    monkeypatch.setattr(
        runner,
        "REMOTE_PYTHON_SHA256",
        hashlib.sha256(executable.read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(
        runner,
        "REMOTE_PYTHON_VERSION",
        ".".join(map(str, sys.version_info[:3])),
    )
    monkeypatch.setattr(runner, "SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "9" * 64)
    monkeypatch.setattr(
        runner.sys,
        "flags",
        SimpleNamespace(isolated=1, no_site=1, no_user_site=1),
    )
    monkeypatch.setattr(runner.sys, "dont_write_bytecode", True)
    monkeypatch.setattr(
        runner.sys,
        "meta_path",
        [BuiltinImporter, FrozenImporter, PathFinder],
    )
    monkeypatch.setattr(runner.sys, "path", [str(executable.parent)])
    monkeypatch.setattr(
        runner.os,
        "environ",
        {
            "HOME": "/home/zhengliang01",
            "USER": "zhengliang01",
            "LOGNAME": "zhengliang01",
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "LANG": "C",
            "DIRECT_EXECUTION_MODE": "guarded_direct_ssh",
        },
    )


def test_preexec_runtime_rejects_remote_python_fingerprint_tamper_before_numpy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_synthetic_isolated_runtime(monkeypatch)
    monkeypatch.setattr(runner, "REMOTE_PYTHON_SHA256", "0" * 64)
    monkeypatch.setattr(
        runner,
        "_verify_numpy_distribution_closure",
        lambda: pytest.fail("NumPy closure reached after Python fingerprint mismatch"),
    )
    allowed = [
        item
        for item in sys.meta_path
        if (getattr(item, "__module__", ""), getattr(item, "__name__", ""))
        in {
            ("_frozen_importlib", "BuiltinImporter"),
            ("_frozen_importlib", "FrozenImporter"),
            ("_frozen_importlib_external", "PathFinder"),
        }
    ]
    monkeypatch.setattr(sys, "meta_path", allowed)
    with pytest.raises(runner.RunnerContractError, match="fingerprint differs"):
        runner._verify_scientific_runtime_preexec()


def test_preexec_runtime_rejects_sitecustomize_before_numpy_or_v3(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_synthetic_isolated_runtime(monkeypatch)
    monkeypatch.setitem(sys.modules, "sitecustomize", ModuleType("sitecustomize"))
    monkeypatch.setattr(
        runner,
        "_verify_numpy_distribution_closure",
        lambda: pytest.fail("NumPy closure reached after sitecustomize pollution"),
    )
    with pytest.raises(runner.RunnerContractError, match="customization"):
        runner._verify_scientific_runtime_preexec()


def test_preexec_runtime_rejects_import_hook_without_invoking_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_synthetic_isolated_runtime(monkeypatch)
    invoked: list[str] = []

    class EvilFinder:
        @staticmethod
        def find_spec(fullname, path=None, target=None):
            invoked.append(fullname)
            return None

    monkeypatch.setattr(sys, "meta_path", [*sys.meta_path, EvilFinder])
    with pytest.raises(runner.RunnerContractError, match="import hooks"):
        runner._verify_scientific_runtime_preexec()
    assert invoked == []


def test_preexec_runtime_rejects_bundle_shadow_path_before_numpy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_synthetic_isolated_runtime(monkeypatch)
    allowed = [
        item
        for item in sys.meta_path
        if (getattr(item, "__module__", ""), getattr(item, "__name__", ""))
        in {
            ("_frozen_importlib", "BuiltinImporter"),
            ("_frozen_importlib", "FrozenImporter"),
            ("_frozen_importlib_external", "PathFinder"),
        }
    ]
    monkeypatch.setattr(sys, "meta_path", allowed)
    monkeypatch.setattr(sys, "path", [str(runner.CANONICAL_ROOT)])
    monkeypatch.setattr(
        runner,
        "_verify_numpy_distribution_closure",
        lambda: pytest.fail("NumPy closure reached after bundle shadow"),
    )
    with pytest.raises(runner.RunnerContractError, match="bundle/repository"):
        runner._verify_scientific_runtime_preexec()


def test_preexec_runtime_rejects_inherited_environment_before_numpy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configure_synthetic_isolated_runtime(monkeypatch)
    runner.os.environ["HPC_PASSWORD"] = "must-not-survive"
    monkeypatch.setattr(
        runner,
        "_verify_numpy_distribution_closure",
        lambda: pytest.fail("NumPy closure reached after environment pollution"),
    )
    with pytest.raises(runner.RunnerContractError, match="minimal closure"):
        runner._verify_scientific_runtime_preexec()


def test_anchored_control_reader_rejects_noncanonical_path_before_open() -> None:
    with pytest.raises(runner.RunnerContractError, match="canonical identity"):
        runner._open_anchored_json(
            Path("/tmp/attacker.json"),
            runner.CANONICAL_ROOT / ".direct_launch_intents/stage1_v10k/fixed.json",
            "launch intent",
        )


@pytest.mark.parametrize(
    ("argument", "value"),
    (
        ("--transition-id", "../escaped-claim"),
        ("--prefix", "../escaped-intent"),
        ("--transition-generation", "0"),
        ("--transition-generation", "+1"),
        ("--transition-evidence-sha256", "not-a-sha"),
        ("--transition-claim-payload-sha256", "d" * 63),
        ("--expected-runner-sha256", "A" * 64),
    ),
)
def test_preopen_control_validation_rejects_malicious_or_noncanonical_tokens(
    argument: str, value: str
) -> None:
    remaining, lineage = valid_control_arguments()
    remaining[remaining.index(argument) + 1] = value
    with pytest.raises(runner.RunnerContractError):
        runner._preopen_control_arguments(remaining, lineage)


def test_preopen_control_validation_preserves_v3_capacity_domain() -> None:
    remaining, lineage = valid_control_arguments()
    remaining[remaining.index("--max-concurrent-executions") + 1] = "9"
    lineage["maximum_concurrent_executions"] = 9
    with pytest.raises(runner.RunnerContractError, match="must be 3 or 6"):
        runner._preopen_control_arguments(remaining, lineage)


def test_preopen_control_validation_accepts_exact_v3_semantics() -> None:
    remaining, lineage = valid_control_arguments()
    observed = runner._preopen_control_arguments(remaining, lineage)
    assert observed.transition_id == "b" * 64
    assert observed.prefix == contract.RECOVERY_PREFIX
    assert observed.transition_generation == 1
    assert observed.max_concurrent_executions == contract.PILOT_CAPACITY


def test_duplicate_lineage_arguments_are_rejected_before_any_control_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    encoded, sha256, _lineage = encoded_lineage()
    remaining, _ = valid_control_arguments()
    monkeypatch.setattr(
        runner,
        "_open_anchored_json",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("must not open")),
    )
    with pytest.raises(runner.RunnerContractError, match="exactly once"):
        runner.main(
            [
                "--v5-lineage-base64",
                encoded,
                "--v5-lineage-base64",
                encoded,
                "--v5-lineage-sha256",
                sha256,
                *remaining,
            ]
        )


def _fake_numpy_package(monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType, Path]:
    root = REVISION.parents[1] / "output" / f"test_stage1_v5_numpy_identity_{uuid.uuid4().hex}"
    package = root / "lib/python3.10/site-packages/numpy"
    package.mkdir(parents=True)
    init = package / "__init__.py"
    init.write_text("# reviewed fixture\n", encoding="utf-8")
    loader = SourceFileLoader("numpy", str(init))
    specification = importlib.util.spec_from_loader("numpy", loader, is_package=True)
    assert specification is not None
    module = ModuleType("numpy")
    module.__version__ = runner.EXPECTED_NUMPY_VERSION
    module.__file__ = str(init)
    module.__loader__ = loader
    module.__spec__ = specification
    module.__path__ = [str(package)]
    monkeypatch.setattr(runner, "REMOTE_ENV_ROOT", root)
    monkeypatch.setattr(runner, "NUMPY_SITE_PACKAGES", package.parent)
    monkeypatch.setattr(runner, "NUMPY_PACKAGE_ROOT", package)
    monkeypatch.setattr(runner, "NUMPY_DIST_INFO", package.parent / "numpy-2.1.3.dist-info")
    monkeypatch.setitem(sys.modules, "numpy", module)
    return module, package


def test_numpy_identity_rejects_same_site_packages_fake_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module, package = _fake_numpy_package(monkeypatch)
    fake = package.parent / "fake_numpy.py"
    fake.write_text("# attacker\n", encoding="utf-8")
    module.__file__ = str(fake)
    module.__spec__.origin = str(fake)
    with pytest.raises(runner.RunnerContractError, match="package root"):
        runner._verify_numpy_origin_closure(module, SimpleNamespace())


def test_numpy_identity_rejects_loaded_child_outside_exact_package(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module, package = _fake_numpy_package(monkeypatch)
    escaped = package.parent / "escaped.py"
    escaped.write_text("# attacker\n", encoding="utf-8")
    child_loader = SourceFileLoader("numpy.escaped", str(escaped))
    child_spec = importlib.util.spec_from_loader("numpy.escaped", child_loader)
    child = ModuleType("numpy.escaped")
    child.__file__ = str(escaped)
    child.__spec__ = child_spec
    monkeypatch.setitem(sys.modules, "numpy.escaped", child)
    with pytest.raises(runner.RunnerContractError, match="escapes"):
        closure = SimpleNamespace(
            validate_loaded=lambda name, _value: (_ for _ in ()).throw(
                runner.RunnerContractError(f"NumPy module escapes the exact package root: {name}")
            )
        )
        runner._verify_numpy_origin_closure(module, closure)


@pytest.mark.parametrize("raises", [False, True])
def test_claim_and_intent_fds_remain_open_through_frozen_execution_then_close(
    monkeypatch: pytest.MonkeyPatch, raises: bool
) -> None:
    encoded, sha256, _lineage = encoded_lineage()
    remaining, _ = valid_control_arguments()
    pairs = [os.pipe(), os.pipe()]
    descriptors = [pair[0] for pair in pairs]
    for _reader, writer in pairs:
        os.close(writer)
    returned = iter(descriptors)

    def fake_open(*_args):
        descriptor = next(returned)
        return descriptor, b"{}", {}

    def fake_execute(**_kwargs):
        for descriptor in descriptors:
            os.fstat(descriptor)
        if raises:
            raise runner.RunnerContractError("fixture failure")
        return 0

    monkeypatch.setattr(runner, "_open_anchored_json", fake_open)
    monkeypatch.setattr(runner, "_execute_with_records", fake_execute)
    monkeypatch.setattr(runner, "_reject_numpy_pollution", lambda: None)
    arguments = [
        "--v5-lineage-base64",
        encoded,
        "--v5-lineage-sha256",
        sha256,
        *remaining,
    ]
    if raises:
        with pytest.raises(runner.RunnerContractError, match="fixture failure"):
            runner.main(arguments)
    else:
        assert runner.main(arguments) == 0
    for descriptor in descriptors:
        with pytest.raises(OSError):
            os.fstat(descriptor)


def _frozen_spawn_command() -> list[str]:
    solver = str(Path(runner.__file__).resolve().with_name("stage1_slepc_spectrum_slice.py"))
    return [
        "nice",
        "-n",
        "5",
        "taskset",
        "-c",
        "0,1,2,3,4,5,6,7,8,9,10,11",
        "/usr/bin/time",
        "-v",
        "-o",
        "/sealed/result.time.txt",
        str(runner.REMOTE_PYTHON),
        "-u",
        solver,
        "--registry",
        "configs/fullscale_systems_registry.csv",
        "--scale-id",
        "tamu_voltage_N10000",
        "--subset",
        "L1+L2+L3+L4",
        "--omega",
        "10",
        "--lower=1.05",
        "--upper=1.053125",
        "--tol",
        "1e-9",
        "--max-relative-residual",
        "1e-7",
        "--out-prefix",
        ".direct_runs/stage1_v10k/fixture/staging/fixture",
    ]


def _minimal_chain_manifest() -> dict[str, object]:
    return {
        "environment": runner._expected_science_environment(),
        "files": [
            {
                "path": "/sealed/runtime-member",
                "realpath": "/sealed/runtime-member",
                "bytes": 1,
                "sha256": "1" * 64,
                "roles": ["numpy_distribution"],
            }
        ],
    }


def test_real_solver_argv_is_replaced_by_exact_sealed_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "REMOTE_PYTHON_SHA256", "2" * 64)
    monkeypatch.setattr(runner, "SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "3" * 64)
    payload = b'{"reviewed":true}\n'
    command, wrapper, python = runner._sealed_science_argv(
        original_command=_frozen_spawn_command(),
        manifest=_minimal_chain_manifest(),
        manifest_payload=payload,
        manifest_path=Path("/sealed/runtime-manifest.json"),
        node="node001",
    )
    assert command[:6] == [
        runner.NICE_PATH,
        "-n",
        "5",
        runner.TASKSET_PATH,
        "-c",
        "0,1,2,3,4,5,6,7,8,9,10,11",
    ]
    assert wrapper[:6] == (
        runner.TIME_PATH,
        "-v",
        "-o",
        "/sealed/result.time.txt",
        runner.ENV_PATH,
        "-i",
    )
    bash_index = wrapper.index(runner.BASH_PATH)
    assert wrapper[bash_index : bash_index + 5] == (
        runner.BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        runner._SEALED_RUNTIME_FILE_VERIFIER,
    )
    assert python[:7] == (
        str(runner.REMOTE_PYTHON),
        "-I",
        "-B",
        "-S",
        "-u",
        "-c",
        runner._SEALED_RUNTIME_DRIVER,
    )
    assert 'exec -a "$python_path" "$python_path" "$@"' in runner._SEALED_RUNTIME_FILE_VERIFIER
    assert runner._SEALED_RUNTIME_FILE_VERIFIER.index(
        "python_observed="
    ) < runner._SEALED_RUNTIME_FILE_VERIFIER.index("exec -a")
    assert "unreviewed_loaded_module_before_science" in runner._SEALED_RUNTIME_DRIVER
    assert "path_identity_changed_during_science" in runner._SEALED_RUNTIME_DRIVER
    assert "HPC_PASSWORD" not in command
    assert "--force" not in command


def test_sealed_adapter_preserves_13_fds_and_scrubs_parent_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "REMOTE_PYTHON_SHA256", "2" * 64)
    monkeypatch.setattr(runner, "SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "3" * 64)

    class Base:
        DEVNULL = object()

        def __init__(self) -> None:
            self.calls: list[tuple[list[str], dict[str, object]]] = []

        def Popen(self, command, **kwargs):  # noqa: N802
            self.calls.append((list(command), dict(kwargs)))
            return object()

    base = Base()
    proxy = runner._SealedSubprocessProxy(
        base,
        _minimal_chain_manifest(),
        b'{"reviewed":true}\n',
        Path("/sealed/runtime-manifest.json"),
        "node001",
    )
    command = _frozen_spawn_command()
    inherited = {**runner._expected_science_environment(), "HPC_PASSWORD": "secret"}
    proxy.Popen(
        command,
        cwd=runner.CANONICAL_ROOT,
        env=inherited,
        stdin=base.DEVNULL,
        stdout=object(),
        stderr=object(),
        start_new_session=True,
        pass_fds=tuple(range(20, 33)),
    )
    assert proxy.popen_count == 1
    assert command == base.calls[0][0]
    forwarded = base.calls[0][1]
    assert forwarded["pass_fds"] == tuple(range(20, 33))
    assert forwarded["env"] == {
        key: runner._expected_science_environment()[key]
        for key in ("HOME", "USER", "LOGNAME", "PATH", "LC_ALL", "LANG", "DIRECT_EXECUTION_MODE")
    }
    assert "HPC_PASSWORD" not in forwarded["env"]
    with pytest.raises(runner.RunnerContractError, match="more than one"):
        proxy.Popen(
            _frozen_spawn_command(),
            cwd=runner.CANONICAL_ROOT,
            env={},
            stdin=base.DEVNULL,
            stdout=object(),
            stderr=object(),
            start_new_session=True,
            pass_fds=tuple(range(20, 33)),
        )


def test_sealed_adapter_rejects_bad_fd_contract_before_popen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "REMOTE_PYTHON_SHA256", "2" * 64)
    monkeypatch.setattr(runner, "SCIENTIFIC_RUNTIME_MANIFEST_SHA256", "3" * 64)
    base = SimpleNamespace(DEVNULL=object(), Popen=lambda *_a, **_k: pytest.fail("spawned"))
    proxy = runner._SealedSubprocessProxy(
        base,
        _minimal_chain_manifest(),
        b'{"reviewed":true}\n',
        Path("/sealed/runtime-manifest.json"),
        "node001",
    )
    with pytest.raises(runner.RunnerContractError, match="FD contract"):
        proxy.Popen(
            _frozen_spawn_command(),
            cwd=runner.CANONICAL_ROOT,
            env={},
            stdin=base.DEVNULL,
            stdout=object(),
            stderr=object(),
            start_new_session=True,
            pass_fds=tuple(range(12)),
        )


def _reviewed_manifest_fixture(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    monkeypatch.setattr(
        runner,
        "CANONICAL_ROOT",
        PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"),
    )
    monkeypatch.setattr(
        runner,
        "REMOTE_PYTHON",
        PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"),
    )
    monkeypatch.setattr(
        runner,
        "REMOTE_ENV_ROOT",
        PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310"),
    )
    monkeypatch.setattr(
        runner,
        "NUMPY_SITE_PACKAGES",
        PurePosixPath(
            "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/lib/python3.10/site-packages"
        ),
    )
    monkeypatch.setattr(
        runner,
        "NUMPY_PACKAGE_ROOT",
        runner.NUMPY_SITE_PACKAGES / "numpy",
    )
    monkeypatch.setattr(
        runner,
        "NUMPY_DIST_INFO",
        runner.NUMPY_SITE_PACKAGES / "numpy-2.1.3.dist-info",
    )
    monkeypatch.setattr(
        runner,
        "PETSC_VERSION_HEADER",
        PurePosixPath(f"{runner.PETSC_DIR}/include/petscversion.h"),
    )
    monkeypatch.setattr(
        runner,
        "SLEPC_VERSION_HEADER",
        PurePosixPath(f"{runner.SLEPC_DIR}/include/slepcversion.h"),
    )
    monkeypatch.setattr(
        runner,
        "SLEPC4PY_INIT",
        PurePosixPath(f"{runner.SLEPC_PYTHON}/slepc4py/__init__.py"),
    )
    pins = {
        "EXPECTED_NUMPY_INIT_SHA256": "1" * 64,
        "EXPECTED_NUMPY_METADATA_SHA256": "2" * 64,
        "EXPECTED_NUMPY_RECORD_SHA256": "3" * 64,
        "EXPECTED_PETSC_VERSION_HEADER_SHA256": "4" * 64,
        "EXPECTED_SLEPC_VERSION_HEADER_SHA256": "5" * 64,
        "EXPECTED_SLEPC4PY_INIT_SHA256": "6" * 64,
    }
    for name, value in pins.items():
        monkeypatch.setattr(runner, name, value)
    monkeypatch.setattr(runner, "REMOTE_PYTHON_SHA256", "7" * 64)
    monkeypatch.setattr(runner, "REMOTE_PYTHON_VERSION", "3.10.14")
    paths = {
        str(runner.NUMPY_PACKAGE_ROOT / "__init__.py"): (
            pins["EXPECTED_NUMPY_INIT_SHA256"],
            ["numpy_distribution"],
        ),
        str(runner.NUMPY_DIST_INFO / "METADATA"): (
            pins["EXPECTED_NUMPY_METADATA_SHA256"],
            ["numpy_distribution"],
        ),
        str(runner.NUMPY_DIST_INFO / "RECORD"): (
            pins["EXPECTED_NUMPY_RECORD_SHA256"],
            ["numpy_distribution"],
        ),
        str(runner.PETSC_VERSION_HEADER): (
            pins["EXPECTED_PETSC_VERSION_HEADER_SHA256"],
            ["petsc_header"],
        ),
        str(runner.SLEPC_VERSION_HEADER): (
            pins["EXPECTED_SLEPC_VERSION_HEADER_SHA256"],
            ["slepc_header"],
        ),
        str(runner.SLEPC4PY_INIT): (
            pins["EXPECTED_SLEPC4PY_INIT_SHA256"],
            ["slepc4py_distribution"],
        ),
        "/runtime/scipy/__init__.py": ("8" * 64, ["scipy_distribution"]),
        "/runtime/petsc4py/__init__.py": ("9" * 64, ["petsc4py_distribution"]),
        "/runtime/libpetsc.so": ("a" * 64, ["petsc_native"]),
        "/runtime/libslepc.so": ("b" * 64, ["slepc_native"]),
        "/runtime/libmpi.so": ("c" * 64, ["mpi_native"]),
        "/runtime/libopenblas.so": ("d" * 64, ["blas_lapack_native"]),
        str(runner.CANONICAL_ROOT / "sensingcompress/__init__.py"): (
            "f" * 64,
            ["project_science_source"],
        ),
        str(runner.REMOTE_ENV_ROOT / "lib/python3.10/argparse.py"): (
            "0" * 64,
            ["python_standard_library"],
        ),
    }
    files = [
        {"path": path, "realpath": path, "bytes": 1, "sha256": digest, "roles": roles}
        for path, (digest, roles) in sorted(paths.items())
    ]
    manifest: dict[str, object] = {
        "schema": "stage1_scientific_runtime_reviewed_v2",
        "human_review_approved": True,
        "infrastructure_trust_root": (
            "authenticated_hpc_os_sshd_login_shell_standard_system_tools_v1"
        ),
        "python": {
            "path": str(runner.REMOTE_PYTHON),
            "realpath": str(runner.REMOTE_PYTHON),
            "bytes": 1,
            "sha256": "7" * 64,
            "version": "3.10.14",
        },
        "standard_library_root": str(runner.REMOTE_ENV_ROOT / "lib/python3.10"),
        "environment": runner._expected_science_environment(),
        "python_paths": sorted(
            [str(runner.NUMPY_SITE_PACKAGES), runner.SLEPC_PYTHON, str(runner.CANONICAL_ROOT)]
        ),
        "modules": {
            "numpy": {
                "origin": str(runner.NUMPY_PACKAGE_ROOT / "__init__.py"),
                "version": runner.EXPECTED_NUMPY_VERSION,
            },
            "scipy": {"origin": "/runtime/scipy/__init__.py", "version": "1.14.1"},
            "petsc4py": {"origin": "/runtime/petsc4py/__init__.py", "version": "3.14.0"},
            "slepc4py": {"origin": str(runner.SLEPC4PY_INIT), "version": "3.14.0"},
        },
        "files": files,
        "native_dependencies": {
            "petsc": ["/runtime/libpetsc.so"],
            "slepc": ["/runtime/libslepc.so"],
            "mpi": ["/runtime/libmpi.so"],
            "blas_lapack": ["/runtime/libopenblas.so"],
        },
        "non_system_roots": sorted(
            [
                str(runner.REMOTE_ENV_ROOT),
                runner.PETSC_DIR,
                runner.SLEPC_DIR,
                runner.SLEPC_PYTHON,
                str(runner.CANONICAL_ROOT),
            ]
        ),
        "observed_hosts": ["login", *(f"node{index:03d}" for index in range(1, 8))],
        "collection_sha256": "e" * 64,
        "solver_sha256": runner.EXPECTED_SOLVER_SHA256,
    }
    return manifest


def test_reviewed_manifest_requires_every_native_dependency_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = _reviewed_manifest_fixture(monkeypatch)
    payload = runner._canonical_bytes(manifest) + b"\n"
    assert runner._validate_reviewed_runtime_manifest(manifest, payload, "node001") is manifest
    tampered = copy.deepcopy(manifest)
    tampered["native_dependencies"]["mpi"] = []
    with pytest.raises(runner.RunnerContractError, match="native dependency closure"):
        runner._validate_reviewed_runtime_manifest(
            tampered,
            runner._canonical_bytes(tampered) + b"\n",
            "node001",
        )


def test_frozen_v3_runner_bytes_remain_unchanged() -> None:
    assert (
        hashlib.sha256((REVISION / "stage1_v10k_parallel_runner_v3.py").read_bytes()).hexdigest()
        == runner.BASE_RUNNER_SHA256
    )
