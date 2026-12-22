from __future__ import annotations

import copy
import hashlib
import json
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import dispatch_stage1_v10k_runtime_v6 as dispatcher  # noqa: E402
import run_stage1_v10k_runtime_v6 as coordinator  # noqa: E402
import stage1_v10k_runtime_v6_contract as contract  # noqa: E402
import stage1_v10k_runtime_v6_driver as driver  # noqa: E402
import stage1_v10k_runtime_v6_root_helper as root_helper  # noqa: E402
import stage1_v10k_runtime_v6_supervisor as supervisor  # noqa: E402


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _entry(path: str, roles: list[str], *, executable: bool = False) -> dict:
    return {
        "kind": "file",
        "source_root": "sealed",
        "source_relpath": path,
        "runtime_relpath": path,
        "roles": sorted(roles),
        "bytes": len(path.encode()) + 100,
        "sha256": _digest(path),
        "executable": executable,
    }


def _fixture_documents() -> SimpleNamespace:
    rows = [
        _entry(
            "python/bin/python",
            ["python_executable", "python_runtime"],
            executable=True,
        ),
        _entry("python/lib/libblas.so", ["blas_lapack_native"]),
        _entry("python/lib/libmpi.so", ["mpi_native"]),
        _entry("python/lib/libpetsc.so", ["petsc_native"]),
        _entry("python/lib/libslepc.so", ["slepc_native"]),
        _entry("python/lib/python3.11/os.py", ["python_standard_library"]),
        _entry(
            "python/lib/python3.11/site-packages/numpy/__init__.py",
            ["numpy_distribution"],
        ),
        _entry(
            "python/lib/python3.11/site-packages/petsc4py/__init__.py",
            ["petsc4py_distribution"],
        ),
        _entry(
            "python/lib/python3.11/site-packages/scipy/__init__.py",
            ["scipy_distribution"],
        ),
        _entry(
            "python/lib/python3.11/site-packages/slepc4py/__init__.py",
            ["slepc4py_distribution"],
        ),
        _entry("project/sensingcompress/theory.py", ["project_science_source"]),
        _entry(
            "project/scripts/revision/stage1_slepc_spectrum_slice.py",
            ["stage1_solver"],
        ),
        _entry(
            "project/scripts/revision/stage1_v10k_runtime_v6_contract.py",
            ["stage1_runtime_contract"],
        ),
        _entry(
            "project/scripts/revision/stage1_v10k_runtime_v6_driver.py",
            ["stage1_runtime_driver"],
        ),
        _entry(
            "project/scripts/revision/stage1_v10k_runtime_v6_root_helper.py",
            ["stage1_root_helper"],
        ),
        _entry(
            "project/scripts/revision/stage1_v10k_runtime_v6_supervisor.py",
            ["stage1_supervisor"],
        ),
    ]
    rows.sort(key=lambda row: row["runtime_relpath"])
    index = {
        "schema": contract.INDEX_SCHEMA,
        "source_roots": [{"id": "sealed", "path": "/sealed/source", "realpath": "/sealed/source"}],
        "entries": rows,
    }
    index_payload = contract.canonical_document(index)
    by_path = {row["runtime_relpath"]: row for row in rows}

    bundle_native = [
        ("python/bin/python", ["python_runtime"]),
        ("python/lib/libblas.so", ["blas_lapack_native"]),
        ("python/lib/libmpi.so", ["mpi_native"]),
        ("python/lib/libpetsc.so", ["petsc_native"]),
        ("python/lib/libslepc.so", ["slepc_native"]),
    ]
    native_objects = [
        {
            "location": "bundle",
            "path": path,
            "sha256": by_path[path]["sha256"],
            "bytes": by_path[path]["bytes"],
            "soname": Path(path).name,
            "needed": [],
            "runpath": ["$ORIGIN"],
            "resolved_needed": [],
            "roles": roles,
        }
        for path, roles in bundle_native
    ]
    native_objects.extend(
        [
            {
                "location": "system",
                "path": "/lib64/ld-linux-x86-64.so.2",
                "sha256": _digest("loader"),
                "bytes": 201,
                "soname": "ld-linux-x86-64.so.2",
                "needed": [],
                "runpath": [],
                "resolved_needed": [],
                "roles": ["dynamic_loader"],
            },
            {
                "location": "system",
                "path": "/usr/lib64/libc.so.6",
                "sha256": _digest("libc"),
                "bytes": 202,
                "soname": "libc.so.6",
                "needed": [],
                "runpath": [],
                "resolved_needed": [],
                "roles": ["libc_runtime"],
            },
        ]
    )
    native_objects.sort(key=lambda row: (row["location"], row["path"]))

    mapping_source = [
        *[
            {
                "location": "bundle",
                "path": path,
                "sha256": by_path[path]["sha256"],
                "bytes": by_path[path]["bytes"],
                "required": True,
                "roles": roles,
            }
            for path, roles in bundle_native
        ],
        {
            "location": "system",
            "path": "/lib64/ld-linux-x86-64.so.2",
            "sha256": _digest("loader"),
            "bytes": 201,
            "required": True,
            "roles": ["dynamic_loader"],
        },
        {
            "location": "system",
            "path": "/usr/lib64/libc.so.6",
            "sha256": _digest("libc"),
            "bytes": 202,
            "required": True,
            "roles": ["libc_runtime"],
        },
    ]
    mapping_source.sort(key=lambda row: (row["location"], row["path"]))

    hosts = [
        {
            "host": node,
            "hostname": node,
            "arg_max": 2_097_152,
            "page_size": 4096,
            "rlimit_nofile_hard": 4096,
            "storage_filesystem": "xfs",
            "science_uid": 1001,
            "science_gid": 1001,
        }
        for node in contract.EXPECTED_NODES
    ]
    modules = [
        {
            "name": name,
            "runtime_relpath": f"python/lib/python3.11/site-packages/{name}/__init__.py",
            "sha256": by_path[f"python/lib/python3.11/site-packages/{name}/__init__.py"]["sha256"],
            "version": "1.2.3",
        }
        for name in contract.REQUIRED_MODULES
    ]

    def program(path: str) -> dict[str, str]:
        return {"runtime_relpath": path, "sha256": by_path[path]["sha256"]}

    collection = {
        "schema": contract.COLLECTION_SCHEMA,
        "collected_at_utc": "2026-09-11T00:00:00Z",
        "runtime_index_sha256": contract.sha256_bytes(index_payload),
        "runtime_index_bytes": len(index_payload),
        "runtime_index_entry_count": len(rows),
        "observed_hosts": hosts,
        "python": {
            "runtime_relpath": "python/bin/python",
            "sha256": by_path["python/bin/python"]["sha256"],
            "bytes": by_path["python/bin/python"]["bytes"],
            "version": "3.11.9",
        },
        "python_search_paths": [
            "python/lib/python3.11",
            "python/lib/python3.11/site-packages",
            "project",
        ],
        "modules": modules,
        "native_objects": native_objects,
        "mapping_pins_by_host": [
            {"host": node, "pins": copy.deepcopy(mapping_source)}
            for node in contract.EXPECTED_NODES
        ],
        "storage_policy": {
            "runtime_parent": "/var/lib/sensing-compressibility/runtime-v6",
            "mount_strategy": contract.MOUNT_TREE,
            "namespace_fallback": contract.MOUNT_NAMESPACE,
            "allowed_filesystems": ["ext4", "xfs"],
            "require_root_owned_ancestors": True,
            "require_no_write_acl": True,
        },
        "rlimit_nofile": 256,
        "science_environment": {
            "DIRECT_EXECUTION_MODE": "1",
            "HOME": "${RUNTIME_ROOT}/home",
            "LANG": "C",
            "LC_ALL": "C",
            "LD_LIBRARY_PATH": "${RUNTIME_ROOT}/python/lib",
            "LOGNAME": "science",
            "OMP_NUM_THREADS": "12",
            "OPENBLAS_NUM_THREADS": "1",
            "PATH": "/usr/bin:/bin",
            "PETSC_ARCH": "",
            "PETSC_DIR": "${RUNTIME_ROOT}/python",
            "PYTHONOPTIMIZE": "0",
            "SENSINGCOMPRESS_REPO_ROOT": "${RUNTIME_ROOT}/project",
            "SLEPC_DIR": "${RUNTIME_ROOT}/python",
            "USER": "science",
        },
        "runtime_contract": program("project/scripts/revision/stage1_v10k_runtime_v6_contract.py"),
        "solver": program("project/scripts/revision/stage1_slepc_spectrum_slice.py"),
        "runtime_driver": program("project/scripts/revision/stage1_v10k_runtime_v6_driver.py"),
        "supervisor": program("project/scripts/revision/stage1_v10k_runtime_v6_supervisor.py"),
        "root_helper": program("project/scripts/revision/stage1_v10k_runtime_v6_root_helper.py"),
    }
    collection_payload = contract.canonical_document(collection)
    review = {
        "schema": contract.REVIEW_SCHEMA,
        "decision": "approve",
        "reviewer_id": "independent_reviewer",
        "reviewed_at_utc": "2026-09-11T00:01:00Z",
        "collection_payload_sha256": contract.sha256_bytes(collection_payload),
        "runtime_index_sha256": contract.sha256_bytes(index_payload),
        "policy_id": "runtime_v6_policy",
    }
    review_payload = contract.canonical_document(review)
    manifest = contract.derive_reviewed_manifest(
        index=index,
        index_payload=index_payload,
        collection=collection,
        collection_payload=collection_payload,
        review=review,
        review_payload=review_payload,
    )
    manifest_payload = contract.canonical_document(manifest)
    return SimpleNamespace(
        index=index,
        index_payload=index_payload,
        collection=collection,
        collection_payload=collection_payload,
        review=review,
        review_payload=review_payload,
        manifest=manifest,
        manifest_payload=manifest_payload,
    )


def _fd_budget() -> dict:
    plan = contract.compute_rlimit_budget(baseline_fds=5)
    return {**plan, "configured_soft_hard_limit": 256, "observed_peak_fds": 20}


def _smoke_bundle(documents: SimpleNamespace, observed: str = "2026-09-11T00:05:00Z"):
    mapping = {
        "mapped_paths": ["/lib64/ld-linux-x86-64.so.2"],
        "dl_iterate_paths": ["/lib64/ld-linux-x86-64.so.2"],
        "mapping_count": 1,
    }
    base = {
        "petsc_slepc": {"converged_reason": 1, "eigenpair_count": 4},
        "result_validator": {"eigenpair_count": 3, "residual_scaled_ceiling": 1},
        "python_module_audit": {
            "path_module_count": 40,
            "unique_module_file_count": 35,
            "builtin_or_frozen_module_count": 20,
        },
    }
    manifest_sha = contract.sha256_bytes(documents.manifest_payload)
    index_sha = contract.sha256_bytes(documents.index_payload)
    payloads = {}
    for node in contract.EXPECTED_NODES:
        child = {
            "schema": "stage1_runtime_driver_selftest_v6",
            "node": node,
            "manifest_sha256": manifest_sha,
            "cpu_set": list(range(12)),
            "anonymous_lock_fd_count": 13,
            "base_selftest": copy.deepcopy(base),
            "solver_selftest": {"eigenpair_count": 4, "residual_scaled_ceiling": 1},
            "mappings": copy.deepcopy(mapping),
            "fd_budget": _fd_budget(),
            "science_started": False,
        }
        receipt = {
            "schema": contract.SMOKE_SCHEMA,
            "node": node,
            "observed_at_utc": observed,
            "manifest_sha256": manifest_sha,
            "runtime_index_sha256": index_sha,
            "cpu_set": list(range(12)),
            "outer_selftest": copy.deepcopy(base),
            "outer_mappings": copy.deepcopy(mapping),
            "child_selftest": child,
            "fd_budget": _fd_budget(),
            "lock_fd_protocol": "13_anonymous_memfd_no_persistent_lock",
            "read_only": True,
            "science_started": False,
            "claim_created": False,
            "intent_created": False,
        }
        payloads[node] = contract.canonical_document(receipt)
    aggregate = contract.derive_all_node_smoke_receipt(
        manifest_sha256=manifest_sha,
        runtime_index_sha256=index_sha,
        node_payloads=payloads,
    )
    return dispatcher.AllNodeSmokeBundle(
        aggregate=aggregate,
        aggregate_payload=contract.canonical_document(aggregate),
        node_payloads=payloads,
    )


def test_exact_documents_round_trip() -> None:
    docs = _fixture_documents()
    assert contract.validate_runtime_index_payload(docs.index, docs.index_payload) is docs.index
    assert (
        contract.validate_collection_payload(
            docs.collection,
            docs.collection_payload,
            index=docs.index,
            index_payload=docs.index_payload,
        )
        is docs.collection
    )
    assert (
        contract.validate_review_record(
            docs.review,
            docs.review_payload,
            collection_payload=docs.collection_payload,
            index_payload=docs.index_payload,
        )
        is docs.review
    )
    assert (
        contract.validate_reviewed_manifest(
            docs.manifest,
            docs.manifest_payload,
            derived=docs.manifest,
        )
        is docs.manifest
    )


@pytest.mark.parametrize("target", ["index", "collection", "review", "manifest"])
def test_every_document_rejects_extra_self_attestation_field(target: str) -> None:
    docs = _fixture_documents()
    value = copy.deepcopy(getattr(docs, target))
    value["self_declared_sha256"] = _digest("attacker")
    payload = contract.canonical_document(value)
    with pytest.raises(contract.ContractError):
        if target == "index":
            contract.validate_runtime_index_payload(value, payload)
        elif target == "collection":
            contract.validate_collection_payload(
                value, payload, index=docs.index, index_payload=docs.index_payload
            )
        elif target == "review":
            contract.validate_review_record(
                value,
                payload,
                collection_payload=docs.collection_payload,
                index_payload=docs.index_payload,
            )
        else:
            contract.validate_reviewed_manifest(value, payload, derived=docs.manifest)


def test_float_and_bool_integer_masquerade_are_rejected() -> None:
    docs = _fixture_documents()
    docs.collection["observed_hosts"][0]["arg_max"] = 2_097_152.0
    with pytest.raises(contract.ContractError, match="floating-point"):
        contract.canonical_document(docs.collection)
    docs = _fixture_documents()
    docs.collection["runtime_index_entry_count"] = True
    with pytest.raises(contract.ContractError, match="exact integer"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


def test_manifest_bool_equal_to_integer_is_still_rejected() -> None:
    docs = _fixture_documents()
    tampered = copy.deepcopy(docs.manifest)
    tampered["execution_contract"]["maximum_concurrent_v10k"] = True
    with pytest.raises(contract.ContractError, match="deterministic derivation"):
        contract.validate_reviewed_manifest(
            tampered,
            contract.canonical_document(tampered),
            derived=docs.manifest,
        )


def test_bytecode_and_escaping_symlink_are_rejected() -> None:
    docs = _fixture_documents()
    docs.index["entries"][0]["runtime_relpath"] = "python/__pycache__/attack.pyc"
    docs.index["entries"].sort(key=lambda row: row["runtime_relpath"])
    with pytest.raises(contract.ContractError, match="bytecode"):
        contract.validate_runtime_index(docs.index)

    docs = _fixture_documents()
    docs.index["entries"].append(
        {
            "kind": "symlink",
            "source_root": "sealed",
            "source_relpath": "zz-link",
            "runtime_relpath": "zz-link",
            "roles": ["project_science_source"],
            "target": "../outside",
        }
    )
    with pytest.raises(contract.ContractError, match="escapes"):
        contract.validate_runtime_index(docs.index)


def test_needed_and_runpath_preserve_semantic_order() -> None:
    docs = _fixture_documents()
    native = docs.collection["native_objects"][0]
    native["needed"] = ["libblas.so", "libmpi.so"]
    native["resolved_needed"] = [
        {
            "name": "libblas.so",
            "location": "bundle",
            "path": "python/lib/libblas.so",
            "sha256": _digest("python/lib/libblas.so"),
        },
        {
            "name": "libmpi.so",
            "location": "bundle",
            "path": "python/lib/libmpi.so",
            "sha256": _digest("python/lib/libmpi.so"),
        },
    ]
    contract.validate_collection(
        docs.collection, index=docs.index, index_payload=docs.index_payload
    )
    native["resolved_needed"].reverse()
    with pytest.raises(contract.ContractError, match="order"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


def test_unbound_native_roles_and_relative_runpath_are_rejected() -> None:
    docs = _fixture_documents()
    docs.collection["native_objects"][0]["roles"] = ["libc_runtime"]
    with pytest.raises(contract.ContractError, match="runtime index"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )
    docs = _fixture_documents()
    docs.collection["native_objects"][0]["runpath"] = ["relative/lib"]
    with pytest.raises(contract.ContractError, match="runpath"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


def test_every_node_requires_explicit_system_and_scientific_mapping_roles() -> None:
    docs = _fixture_documents()
    docs.collection["mapping_pins_by_host"][0]["pins"] = [
        pin
        for pin in docs.collection["mapping_pins_by_host"][0]["pins"]
        if "dynamic_loader" not in pin["roles"]
    ]
    with pytest.raises(contract.ContractError, match="role closure|native closure"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


def test_runtime_environment_template_avoids_manifest_self_reference() -> None:
    docs = _fixture_documents()
    root = "/var/lib/sensing-compressibility/runtime-v6/" + _digest("manifest")
    materialized = contract.materialize_science_environment(
        docs.collection["science_environment"], root
    )
    assert materialized["SENSINGCOMPRESS_REPO_ROOT"] == f"{root}/project"
    assert all("${RUNTIME_ROOT}" not in value for value in materialized.values())
    docs.collection["science_environment"]["HOME"] = "/tmp/unbound"
    with pytest.raises(contract.ContractError, match="runtime-root-bound"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LD_LIBRARY_PATH", "${RUNTIME_ROOT}/python/lib:/tmp/attacker"),
        ("SENSINGCOMPRESS_REPO_ROOT", "${RUNTIME_ROOT}/project/../../tmp/attacker"),
        ("HOME", "prefix-${RUNTIME_ROOT}/home"),
    ],
)
def test_runtime_environment_rejects_escape_and_prefix_injection(name: str, value: str) -> None:
    docs = _fixture_documents()
    docs.collection["science_environment"][name] = value
    with pytest.raises(contract.ContractError, match="runtime-root-bound|canonical"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


def test_native_dependencies_and_mapping_pins_are_one_exact_closure() -> None:
    docs = _fixture_documents()
    native = docs.collection["native_objects"][0]
    native["needed"] = ["libattacker.so"]
    native["runpath"] = ["$ORIGIN/../../../../tmp/attacker"]
    native["resolved_needed"] = [
        {
            "name": "libattacker.so",
            "location": "system",
            "path": "/tmp/attacker/libattacker.so",
            "sha256": _digest("attacker"),
        }
    ]
    with pytest.raises(contract.ContractError, match="canonical|native closure"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )

    docs = _fixture_documents()
    libc_pin = next(
        pin
        for pin in docs.collection["mapping_pins_by_host"][0]["pins"]
        if pin["path"] == "/usr/lib64/libc.so.6"
    )
    libc_pin["roles"] = ["dynamic_loader"]
    with pytest.raises(contract.ContractError, match="native closure"):
        contract.validate_collection(
            docs.collection, index=docs.index, index_payload=docs.index_payload
        )


def test_rlimit_formula_is_exact_and_bool_closed() -> None:
    plan = contract.compute_rlimit_budget(baseline_fds=5)
    assert plan == {
        "baseline_fds": 5,
        "resource_locks": 13,
        "control_fds": 2,
        "runtime_fds": 2,
        "solver_log_fds": 3,
        "popen_transient_fds": 4,
        "result_validation_fds": 3,
        "native_loader_transient_fds": 16,
        "fixed_peak_bound": 48,
        "safety_margin": 32,
        "required_rlimit_nofile": 128,
    }
    with pytest.raises(contract.ContractError, match="exact integer"):
        contract.compute_rlimit_budget(baseline_fds=True)


def test_smoke_fd_peak_must_leave_the_reviewed_margin() -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    node = "node001"
    receipt = json.loads(bundle.node_payloads[node])
    receipt["fd_budget"]["observed_peak_fds"] = 250
    payload = contract.canonical_document(receipt)
    with pytest.raises(contract.ContractError, match="exhausts"):
        contract.validate_node_smoke_receipt(
            receipt,
            payload,
            node=node,
            manifest_sha256=bundle.aggregate["manifest_sha256"],
            runtime_index_sha256=bundle.aggregate["runtime_index_sha256"],
        )


def test_exec_budget_enforces_linux_single_argument_and_short_control_cap() -> None:
    with pytest.raises(contract.ContractError, match="MAX_ARG_STRLEN"):
        contract.validate_linux_exec_budget(
            ["/bin/tool", "x" * (32 * 4096)],
            {},
            arg_max=2_097_152,
            page_size=4096,
        )
    with pytest.raises(contract.ContractError, match="non-short"):
        contract.validate_linux_exec_budget(
            ["/bin/tool", "x" * 20_000],
            {},
            arg_max=2_097_152,
            page_size=4096,
        )


def test_root_helper_argv_is_constant_size_and_never_expands_file_closure(monkeypatch) -> None:
    for name, value in (
        ("RUNTIME_INDEX_SHA256", "1" * 64),
        ("RUNTIME_COLLECTION_SHA256", "2" * 64),
        ("EXTERNAL_REVIEW_SHA256", "3" * 64),
        ("REVIEWED_MANIFEST_SHA256", "4" * 64),
    ):
        monkeypatch.setattr(dispatcher, name, value)
    paths = {
        "index": "/sealed/admission/index.json",
        "collection": "/sealed/admission/collection.json",
        "review": "/sealed/admission/review.json",
        "manifest": "/sealed/admission/manifest.json",
    }
    command = dispatcher.build_root_helper_argv(action="prepare", document_paths=paths)
    assert len(command) == 32
    assert all("runtime_relpath" not in argument for argument in command)
    assert max(len(argument.encode()) + 1 for argument in command) < 16_384
    paths["index"] = "/sealed/../escape.json"
    with pytest.raises(dispatcher.DispatchError, match="canonical"):
        dispatcher.build_root_helper_argv(action="prepare", document_paths=paths)


def test_root_helper_command_is_blocked_while_any_formal_pin_is_empty() -> None:
    paths = {
        "index": "/sealed/admission/index.json",
        "collection": "/sealed/admission/collection.json",
        "review": "/sealed/admission/review.json",
        "manifest": "/sealed/admission/manifest.json",
    }
    with pytest.raises(dispatcher.DispatchError, match="not formally pinned"):
        dispatcher.build_root_helper_argv(action="prepare", document_paths=paths)


def test_root_helper_bootstrap_binds_exact_path_ancestry_and_code(monkeypatch, tmp_path) -> None:
    helper_path = tmp_path / "stage1_v10k_runtime_v6_root_helper.py"
    contract_path = tmp_path / "stage1_v10k_runtime_v6_contract.py"
    helper_path.write_bytes(b"helper")
    contract_path.write_bytes(b"contract")
    helper_digest = hashlib.sha256(b"helper").hexdigest()
    contract_digest = hashlib.sha256(b"contract").hexdigest()
    monkeypatch.setattr(root_helper, "APPROVED_ROOT_HELPER", helper_path)
    monkeypatch.setattr(root_helper, "CONTRACT_FILE", contract_path)
    monkeypatch.setattr(root_helper, "CONTRACT_SHA256", contract_digest)
    monkeypatch.setattr(root_helper, "__file__", str(helper_path))
    monkeypatch.setattr(root_helper.sys, "argv", [str(helper_path)])
    calls = []
    monkeypatch.setattr(
        root_helper,
        "_verify_root_owned_ancestry",
        lambda path: calls.append(("ancestry", path)),
    )
    monkeypatch.setattr(
        root_helper,
        "_verify_bootstrap_file",
        lambda path, digest, **kwargs: calls.append(
            ("file", path, digest, kwargs["expected_mode"])
        ),
    )
    root_helper._verify_privileged_bootstrap(
        SimpleNamespace(
            expected_root_helper_sha256=helper_digest,
            expected_contract_sha256=contract_digest,
        )
    )
    assert calls == [
        ("ancestry", tmp_path),
        ("file", helper_path, helper_digest, 0o555),
        ("file", contract_path, contract_digest, 0o444),
    ]


def test_root_helper_bootstrap_rejects_non_single_link_file(monkeypatch, tmp_path) -> None:
    path = tmp_path / "helper.py"
    payload = b"reviewed helper"
    path.write_bytes(payload)
    actual_fstat = root_helper.os.fstat

    def forged_fstat(descriptor):
        observed = actual_fstat(descriptor)
        return SimpleNamespace(
            st_mode=stat.S_IFREG | 0o555,
            st_uid=0,
            st_gid=0,
            st_nlink=2,
            st_dev=observed.st_dev,
            st_ino=observed.st_ino,
            st_size=observed.st_size,
        )

    monkeypatch.setattr(root_helper.os, "fstat", forged_fstat)
    monkeypatch.setattr(root_helper, "_reject_posix_acl_fd", lambda *_args: None)
    with pytest.raises(root_helper.HelperError, match="metadata differs"):
        root_helper._verify_bootstrap_file(
            path,
            hashlib.sha256(payload).hexdigest(),
            expected_mode=0o555,
            label="root helper",
        )


def test_stable_document_read_rejects_inode_change(monkeypatch, tmp_path) -> None:
    path = tmp_path / "review.json"
    payload = b"{}\n"
    path.write_bytes(payload)
    actual_fstat = root_helper.os.fstat
    calls = 0

    def changing_fstat(descriptor):
        nonlocal calls
        calls += 1
        observed = actual_fstat(descriptor)
        if calls == 1:
            return observed
        return SimpleNamespace(
            st_mode=observed.st_mode,
            st_dev=observed.st_dev,
            st_ino=observed.st_ino + 1,
            st_size=observed.st_size,
        )

    monkeypatch.setattr(root_helper.os, "fstat", changing_fstat)
    with pytest.raises(root_helper.HelperError, match="changed during read"):
        root_helper._stable_read(path, hashlib.sha256(payload).hexdigest())


def test_supervisor_argv_is_exact_clean_chain(monkeypatch) -> None:
    docs = _fixture_documents()
    manifest_sha = contract.sha256_bytes(docs.manifest_payload)
    index_sha = contract.sha256_bytes(docs.index_payload)
    monkeypatch.setattr(dispatcher, "REVIEWED_MANIFEST_SHA256", manifest_sha)
    monkeypatch.setattr(dispatcher, "RUNTIME_INDEX_SHA256", index_sha)
    wrapped = dispatcher.RuntimeDocuments(
        docs.index,
        docs.index_payload,
        docs.collection,
        docs.collection_payload,
        docs.review,
        docs.review_payload,
        docs.manifest,
        docs.manifest_payload,
    )
    command = dispatcher.build_supervisor_argv(
        contract, wrapped, node="node001", cpu_set=tuple(range(12))
    )
    assert command[:11] == (
        "/usr/bin/nice",
        "-n",
        "5",
        "/usr/bin/taskset",
        "-c",
        "0,1,2,3,4,5,6,7,8,9,10,11",
        "/usr/bin/time",
        "-v",
        "-o",
        "/dev/null",
        "/usr/bin/env",
    )
    assert command.count("-i") == 1
    python_position = command.index("-I") - 1
    assert command[python_position + 1 : python_position + 4] == ("-I", "-B", "-S")
    assert "--force" not in command
    assert not any("runtime_relpath" in argument for argument in command)


def test_empty_hostkey_pin_fails_before_any_transport(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(dispatcher, "verify_local_component_closure", lambda: contract)
    monkeypatch.setattr(dispatcher, "HOSTKEY_INVENTORY_SHA256", "")
    with pytest.raises(dispatcher.DispatchError, match="connection is forbidden"):
        dispatcher.require_collection_trust_root()
    assert calls == []


def test_smoke_receipts_are_exact_and_cover_all_nodes() -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    derived = contract.derive_all_node_smoke_receipt(
        manifest_sha256=bundle.aggregate["manifest_sha256"],
        runtime_index_sha256=bundle.aggregate["runtime_index_sha256"],
        node_payloads=bundle.node_payloads,
    )
    assert derived == bundle.aggregate
    missing = dict(bundle.node_payloads)
    missing.pop("node007")
    with pytest.raises(contract.ContractError, match="every compute node"):
        contract.derive_all_node_smoke_receipt(
            manifest_sha256=bundle.aggregate["manifest_sha256"],
            runtime_index_sha256=bundle.aggregate["runtime_index_sha256"],
            node_payloads=missing,
        )


def test_unknown_smoke_state_is_not_downgraded_or_retried(monkeypatch) -> None:
    docs = _fixture_documents()
    manifest_sha = contract.sha256_bytes(docs.manifest_payload)
    index_sha = contract.sha256_bytes(docs.index_payload)
    wrapped = dispatcher.RuntimeDocuments(
        docs.index,
        docs.index_payload,
        docs.collection,
        docs.collection_payload,
        docs.review,
        docs.review_payload,
        docs.manifest,
        docs.manifest_payload,
    )
    hostkeys = {
        node: {
            "algorithm": "ssh-ed25519",
            "public_key": "A" * 43 + "=",
            "fingerprint_sha256": "SHA256:" + "A" * 43,
        }
        for node in contract.EXPECTED_NODES
    }
    monkeypatch.setattr(dispatcher, "require_collection_trust_root", lambda: hostkeys)
    monkeypatch.setattr(dispatcher, "load_reviewed_documents", lambda: (contract, wrapped))
    monkeypatch.setattr(dispatcher, "REVIEWED_MANIFEST_SHA256", manifest_sha)
    monkeypatch.setattr(dispatcher, "RUNTIME_INDEX_SHA256", index_sha)

    calls = []

    class UnknownTransport:
        def invoke(self, request):
            calls.append(request.node)
            payload = contract.canonical_document(
                {
                    "schema": "stage1_runtime_preclaim_smoke_unknown_v6",
                    "error": "child remains active",
                    "smoke_state": "UNKNOWN_SMOKE_ACTIVE",
                    "retry_allowed": False,
                    "claim_created": False,
                    "intent_created": False,
                    "science_started": False,
                }
            )
            return dispatcher.InvocationResult(
                3,
                payload,
                b"",
                request.hostkey_fingerprint_sha256,
                request.pre_exec_file_pins,
            )

    with pytest.raises(dispatcher.UnknownSmokeActiveError, match="retry is forbidden"):
        dispatcher.run_all_node_preclaim_smoke(
            UnknownTransport(),
            cpu_sets={node: tuple(range(12)) for node in contract.EXPECTED_NODES},
        )
    assert calls == ["node001"]


def test_ambiguous_smoke_transport_is_unknown_and_called_once(monkeypatch) -> None:
    docs = _fixture_documents()
    manifest_sha = contract.sha256_bytes(docs.manifest_payload)
    index_sha = contract.sha256_bytes(docs.index_payload)
    wrapped = dispatcher.RuntimeDocuments(
        docs.index,
        docs.index_payload,
        docs.collection,
        docs.collection_payload,
        docs.review,
        docs.review_payload,
        docs.manifest,
        docs.manifest_payload,
    )
    monkeypatch.setattr(
        dispatcher,
        "require_collection_trust_root",
        lambda: {
            node: {
                "algorithm": "ssh-ed25519",
                "public_key": "A" * 43 + "=",
                "fingerprint_sha256": "SHA256:" + "A" * 43,
            }
            for node in contract.EXPECTED_NODES
        },
    )
    monkeypatch.setattr(dispatcher, "load_reviewed_documents", lambda: (contract, wrapped))
    monkeypatch.setattr(dispatcher, "REVIEWED_MANIFEST_SHA256", manifest_sha)
    monkeypatch.setattr(dispatcher, "RUNTIME_INDEX_SHA256", index_sha)
    calls = []

    class LostTransport:
        def invoke(self, request):
            calls.append(request.node)
            raise OSError("transport closed after dispatch")

    with pytest.raises(dispatcher.UnknownSmokeActiveError, match="UNKNOWN_SMOKE_ACTIVE"):
        dispatcher.run_all_node_preclaim_smoke(
            LostTransport(),
            cpu_sets={node: tuple(range(12)) for node in contract.EXPECTED_NODES},
        )
    assert calls == ["node001"]


def test_node_smoke_rejects_extra_fields_and_boolean_cpu_ids() -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    node = "node001"
    receipt = json.loads(bundle.node_payloads[node])
    receipt["self_declared_approval"] = True
    with pytest.raises(contract.ContractError, match="keys differ"):
        contract.validate_node_smoke_receipt(
            receipt,
            contract.canonical_document(receipt),
            node=node,
            manifest_sha256=bundle.aggregate["manifest_sha256"],
            runtime_index_sha256=bundle.aggregate["runtime_index_sha256"],
        )
    receipt.pop("self_declared_approval")
    receipt["cpu_set"][0] = False
    with pytest.raises(contract.ContractError, match="CPU set"):
        contract.validate_node_smoke_receipt(
            receipt,
            contract.canonical_document(receipt),
            node=node,
            manifest_sha256=bundle.aggregate["manifest_sha256"],
            runtime_index_sha256=bundle.aggregate["runtime_index_sha256"],
        )


def _claim(smoke: str) -> dict:
    return {
        "schema": "stage1_v10k_runtime_claim_v6",
        "smoke_sha256": smoke,
        "maximum_concurrent_v10k": 1,
        "resource_lock_count": 13,
        "force_allowed": False,
        "claim_created": True,
    }


def _transition(_claim_value: object, smoke: str) -> dict:
    return {
        "schema": "stage1_v10k_runtime_transition_v6",
        "smoke_sha256": smoke,
        "maximum_concurrent_v10k": 1,
        "resource_lock_count": 13,
        "force_allowed": False,
        "transition_created": True,
        "intent_created": True,
    }


def test_coordinator_orders_smoke_before_every_persistent_callback() -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    events = []

    def preclaim():
        events.append("smoke")
        return bundle

    def claim(smoke):
        events.append("claim")
        return _claim(smoke)

    def transition(claim_value, smoke):
        events.append("transition")
        return _transition(claim_value, smoke)

    def invoke(_transition_value):
        events.append("invoke")
        return "returned"

    outcome = coordinator.sequence_preclaim_before_persistence(
        contract,
        preclaim_action=preclaim,
        claim_action=claim,
        transition_action=transition,
        invocation_action=invoke,
        now=datetime(2026, 9, 11, 0, 6, tzinfo=UTC),
    )
    assert events == ["smoke", "claim", "transition", "invoke"]
    assert outcome.invocation_result == "returned"
    assert outcome.claim["smoke_sha256"] == outcome.smoke_sha256


def test_coordinator_samples_freshness_clock_only_after_smoke(monkeypatch) -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    events = []

    class AuditedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            events.append("clock")
            return cls(2026, 9, 11, 0, 6, tzinfo=tz)

    monkeypatch.setattr(coordinator, "datetime", AuditedDateTime)

    def preclaim():
        events.append("smoke")
        return bundle

    coordinator.sequence_preclaim_before_persistence(
        contract,
        preclaim_action=preclaim,
        claim_action=_claim,
        transition_action=_transition,
        invocation_action=lambda _value: None,
    )
    assert events == ["smoke", "clock"]


def test_invalid_or_stale_smoke_never_reaches_a_persistent_callback() -> None:
    docs = _fixture_documents()
    stale = _smoke_bundle(docs, observed="2026-09-10T00:00:00Z")
    events = []
    with pytest.raises(coordinator.CoordinationError, match="stale"):
        coordinator.sequence_preclaim_before_persistence(
            contract,
            preclaim_action=lambda: stale,
            claim_action=lambda _smoke: events.append("claim"),
            transition_action=lambda *_args: events.append("transition"),
            invocation_action=lambda *_args: events.append("invoke"),
            now=datetime(2026, 9, 11, 0, 6, tzinfo=UTC),
        )
    assert events == []


def test_invocation_exception_is_unknown_active_and_never_retried() -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    calls = []

    def invoke(_transition_value):
        calls.append("invoke")
        raise OSError("ambiguous transport loss")

    with pytest.raises(coordinator.UnknownActiveError, match="UNKNOWN_ACTIVE"):
        coordinator.sequence_preclaim_before_persistence(
            contract,
            preclaim_action=lambda: bundle,
            claim_action=_claim,
            transition_action=_transition,
            invocation_action=invoke,
            now=datetime(2026, 9, 11, 0, 6, tzinfo=UTC),
        )
    assert calls == ["invoke"]


@pytest.mark.parametrize("failure_at", ["claim", "transition"])
def test_any_ambiguous_persistent_callback_failure_is_unknown_active(failure_at: str) -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)
    events = []

    def claim(smoke):
        events.append("claim")
        if failure_at == "claim":
            raise OSError("ambiguous claim write")
        return _claim(smoke)

    def transition(claim_value, smoke):
        events.append("transition")
        if failure_at == "transition":
            raise OSError("ambiguous intent write")
        return _transition(claim_value, smoke)

    with pytest.raises(coordinator.UnknownActiveError, match="UNKNOWN_ACTIVE"):
        coordinator.sequence_preclaim_before_persistence(
            contract,
            preclaim_action=lambda: bundle,
            claim_action=claim,
            transition_action=transition,
            invocation_action=lambda _value: events.append("invoke"),
            now=datetime(2026, 9, 11, 0, 6, tzinfo=UTC),
        )
    assert events == (["claim"] if failure_at == "claim" else ["claim", "transition"])


def test_bool_masquerade_cannot_enable_force_or_concurrency() -> None:
    docs = _fixture_documents()
    bundle = _smoke_bundle(docs)

    def bad_claim(smoke):
        value = _claim(smoke)
        value["maximum_concurrent_v10k"] = True
        return value

    with pytest.raises(coordinator.UnknownActiveError, match="durable claim"):
        coordinator.sequence_preclaim_before_persistence(
            contract,
            preclaim_action=lambda: bundle,
            claim_action=bad_claim,
            transition_action=_transition,
            invocation_action=lambda _value: None,
            now=datetime(2026, 9, 11, 0, 6, tzinfo=UTC),
        )


def test_runtime_programs_expose_no_science_path_and_forbid_force(capsys) -> None:
    assert dispatcher.main([]) == 2
    assert coordinator.main([]) == 2
    assert driver.main(["--force"]) == 2
    assert supervisor.main(["--force"]) == 2
    output = capsys.readouterr().out
    assert '"science_started":false' in output


def test_sealed_help_and_local_cross_hash_closure(capsys) -> None:
    loaded_contract = dispatcher.verify_local_component_closure()
    coordinator_contract, coordinator_dispatcher = coordinator.load_local_closure()
    assert loaded_contract.MANIFEST_SCHEMA == contract.MANIFEST_SCHEMA
    assert coordinator_contract.MANIFEST_SCHEMA == contract.MANIFEST_SCHEMA
    assert coordinator_dispatcher.DRIVER_SHA256 == dispatcher.DRIVER_SHA256
    assert dispatcher.main(["--sealed-help"]) == 0
    assert coordinator.main(["--sealed-help"]) == 0
    output = capsys.readouterr().out
    assert '"science_launch_available":false' in output


def test_formal_launch_entry_fails_closed_before_connection_or_claim(capsys) -> None:
    assert dispatcher.main(["--preclaim-smoke-all-nodes"]) == 2
    assert coordinator.main(["--launch-next"]) == 2
    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(records) == 2
    assert all(record["connection_attempted"] is False for record in records)
    assert all(record["claim_created"] is False for record in records)
    assert all(record["intent_created"] is False for record in records)
    assert all(record["science_started"] is False for record in records)


def test_v6_source_uses_normal_path_import_and_root_owned_publish_primitives() -> None:
    helper_source = Path(root_helper.__file__).read_text(encoding="utf-8")
    supervisor_source = Path(supervisor.__file__).read_text(encoding="utf-8")
    driver_source = Path(driver.__file__).read_text(encoding="utf-8")
    assert "RENAME_NOREPLACE" in helper_source
    assert "os.O_EXCL" in helper_source
    assert "st_nlink != 1" in helper_source
    assert "system.posix_acl_access" in helper_source
    assert "ExtensionFileLoader" not in supervisor_source + driver_source
    assert "spec_from_file_location" in driver_source
    assert "solve_interval(matrix, 0.0, 5.0, 1e-9)" in driver_source
    assert "expected_root_helper_sha256" in helper_source
    assert "st_nlink != 1" in helper_source
    assert "_isolate_failed_staging" in helper_source
    assert "os.fchmod(descriptor, 0o000)" in helper_source
    assert helper_source.count("os.fsync(destination)") == 2
    assert (
        '_reject_posix_acl_fd(descriptor, "internal runtime document")\n'
        "        os.fsync(descriptor)" in helper_source
    )


def test_solver_diagnostics_are_isolated_from_receipt_stdout(monkeypatch, capfd) -> None:
    import numpy as np
    import scipy.sparse as sparse

    class NoisySolver:
        @staticmethod
        def solve_interval(_matrix, _lower, _upper, _tol):
            print('{"event":"solver diagnostic"}', flush=True)
            return (
                np.arange(4.0),
                np.eye(4),
                np.full(4, 1e-10),
                0.0,
                0.0,
                1,
                1,
            )

    monkeypatch.setattr(driver, "_load_solver_module", lambda *_args: NoisySolver)
    monkeypatch.setitem(sys.modules, "numpy", np)
    monkeypatch.setitem(sys.modules, "scipy.sparse", sparse)
    result = driver._solver_selftest(
        object(),
        {"solver": {"runtime_relpath": "solver.py", "sha256": _digest("solver")}},
        Path("/sealed"),
    )
    assert result == {"eigenpair_count": 4, "residual_scaled_ceiling": 1}
    assert capfd.readouterr().out == ""


def test_external_review_pin_rejects_a_fully_rehashed_document_chain(tmp_path, monkeypatch) -> None:
    docs = _fixture_documents()
    paths = {
        "RUNTIME_INDEX_PATH": tmp_path / "index.json",
        "RUNTIME_COLLECTION_PATH": tmp_path / "collection.json",
        "EXTERNAL_REVIEW_PATH": tmp_path / "review.json",
        "REVIEWED_MANIFEST_PATH": tmp_path / "manifest.json",
    }
    payloads = {
        "RUNTIME_INDEX_PATH": docs.index_payload,
        "RUNTIME_COLLECTION_PATH": docs.collection_payload,
        "EXTERNAL_REVIEW_PATH": docs.review_payload,
        "REVIEWED_MANIFEST_PATH": docs.manifest_payload,
    }
    for name, path in paths.items():
        path.write_bytes(payloads[name])
        monkeypatch.setattr(dispatcher, name, path)
    monkeypatch.setattr(
        dispatcher, "RUNTIME_INDEX_SHA256", contract.sha256_bytes(docs.index_payload)
    )
    monkeypatch.setattr(
        dispatcher,
        "RUNTIME_COLLECTION_SHA256",
        contract.sha256_bytes(docs.collection_payload),
    )
    original_review_pin = contract.sha256_bytes(docs.review_payload)
    monkeypatch.setattr(dispatcher, "EXTERNAL_REVIEW_SHA256", original_review_pin)
    monkeypatch.setattr(
        dispatcher,
        "REVIEWED_MANIFEST_SHA256",
        contract.sha256_bytes(docs.manifest_payload),
    )
    dispatcher.load_reviewed_documents()

    collection = copy.deepcopy(docs.collection)
    collection["collected_at_utc"] = "2026-09-11T00:02:00Z"
    collection_payload = contract.canonical_document(collection)
    review = copy.deepcopy(docs.review)
    review["collection_payload_sha256"] = contract.sha256_bytes(collection_payload)
    review_payload = contract.canonical_document(review)
    manifest = contract.derive_reviewed_manifest(
        index=docs.index,
        index_payload=docs.index_payload,
        collection=collection,
        collection_payload=collection_payload,
        review=review,
        review_payload=review_payload,
    )
    manifest_payload = contract.canonical_document(manifest)
    paths["RUNTIME_COLLECTION_PATH"].write_bytes(collection_payload)
    paths["EXTERNAL_REVIEW_PATH"].write_bytes(review_payload)
    paths["REVIEWED_MANIFEST_PATH"].write_bytes(manifest_payload)
    monkeypatch.setattr(
        dispatcher, "RUNTIME_COLLECTION_SHA256", contract.sha256_bytes(collection_payload)
    )
    monkeypatch.setattr(
        dispatcher, "REVIEWED_MANIFEST_SHA256", contract.sha256_bytes(manifest_payload)
    )
    with pytest.raises(dispatcher.DispatchError, match="external review fingerprint differs"):
        dispatcher.load_reviewed_documents()


def test_formal_evidence_pins_intentionally_remain_empty() -> None:
    assert dispatcher.HOSTKEY_INVENTORY_SHA256 == ""
    assert dispatcher.RUNTIME_INDEX_SHA256 == ""
    assert dispatcher.RUNTIME_COLLECTION_SHA256 == ""
    assert dispatcher.EXTERNAL_REVIEW_SHA256 == ""
    assert dispatcher.REVIEWED_MANIFEST_SHA256 == ""


def test_sudo_transport_interface_has_no_secret_field() -> None:
    fields = set(dispatcher.InvocationRequest.__dataclass_fields__)
    assert fields == {
        "node",
        "argv",
        "hostkey_algorithm",
        "hostkey_public_key",
        "hostkey_fingerprint_sha256",
        "pre_exec_file_pins",
        "pre_exec_verification",
        "credential_channel",
        "expected_stdout_schema",
        "read_only",
        "persistent_effect_allowed",
    }
    assert not any("password" in field or "secret" in field for field in fields)
