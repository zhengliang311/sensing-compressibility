"""Identity-closed target-shard execution for the frozen Stage-2 graph builder.

This module has no network or launch implementation.  Its default action emits
one zero-numeric, read-only static plan.  ``--prepare`` publishes immutable job plans,
``--run-worker`` computes exactly one reviewed target shard, and ``--merge``
accepts an exact six-shard closure before the frozen builder performs the final
artifact construction and publication.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import socket
import stat
import subprocess
import sys
import types
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

CONTRACT = "stage2_train_only_multilayer_parallel_v1"
CONFIG_CONTRACT = "stage2_train_only_multilayer_parallel_config_v1"
PLAN_CONTRACT = "stage2_train_only_multilayer_parallel_plan_v1"
JOB_CONTRACT = "stage2_train_only_multilayer_target_job_v1"
RESULT_CONTRACT = "stage2_train_only_multilayer_target_result_v1"
GENESIS_RECEIPT_CONTRACT = "stage2_train_only_multilayer_wave_genesis_v1"
COMPLETION_RECEIPT_CONTRACT = "stage2_train_only_multilayer_wave_completion_v1"
CPU_ASSIGNMENT_CONTRACT = "stage2_parallel_cpu_assignment_v2"
RESOURCE_SNAPSHOT_CONTRACT = "stage2_parallel_read_only_resource_snapshot_v1"
STAGE1_EXCLUSION_CONTRACT = "stage2_parallel_stage1_exclusion_v1"
CPU_EVIDENCE_CONTRACT = "stage2_parallel_cpu_evidence_bundle_v1"
WORKER_RUNTIME_ATTESTATION_CONTRACT = "stage2_parallel_worker_runtime_attestation_v1"
BUILDER_SHA256 = "a7b4f07dd4bf5f2c9e0a9cac020a1b8ff6579e7409758764fab4b77e405bac69"
DEFAULT_CONFIG = "configs/stage2_train_only_multilayer_parallel_v1.json"
MODES = ("deployment_all_train", "mechanism_w1_to_w2")
LAYERS = ("mutual_information", "granger")
NODES = tuple(f"node00{index}" for index in range(1, 7))
CPU_ASSIGNMENT_CONTRACT = "stage2_parallel_cpu_assignment_v2"
RESOURCE_SNAPSHOT_CONTRACT = "stage2_parallel_read_only_resource_snapshot_v1"
STAGE1_EXCLUSION_CONTRACT = "stage2_parallel_stage1_exclusion_v1"
CPU_EVIDENCE_CONTRACT = "stage2_parallel_cpu_evidence_bundle_v1"
WORKER_RUNTIME_ATTESTATION_CONTRACT = "stage2_parallel_worker_runtime_attestation_v1"


class ContractError(RuntimeError):
    """A local identity, scheduling, or scientific contract was violated."""


class PartialOutputError(ContractError):
    """A local output may exist; reconciliation is required and retry is forbidden."""


@dataclass(slots=True)
class MutationLatch:
    entered: bool = False

    def enter(self) -> None:
        self.entered = True


@dataclass(frozen=True, slots=True)
class DependenceContext:
    mode: str
    detector_ids: np.ndarray
    fit_signal: np.ndarray
    candidates: tuple[np.ndarray, ...]
    candidate_sets_sha256: str
    upstream: Mapping[str, str]
    plans: Mapping[str, tuple[Any, ...]]


def canonical_json_bytes(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractError("value is not canonical JSON") from exc


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def canonical_sha256(value: object) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def require_sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ContractError(f"{label} is not a lowercase SHA-256")
    return value


def stable_regular_bytes(path: Path) -> bytes:
    absolute = path.absolute()
    try:
        before = os.lstat(absolute)
    except OSError as exc:
        raise ContractError("required local object is absent") from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise ContractError("required local object is not a non-symlink regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(absolute, flags)
    except OSError as exc:
        raise ContractError("required local object cannot be opened safely") from exc
    chunks: list[bytes] = []
    try:
        opened = os.fstat(descriptor)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino, opened.st_size) != identity
        ):
            raise ContractError("local object identity changed before read")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
        final = os.lstat(absolute)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    if (
        stat.S_ISLNK(final.st_mode)
        or not stat.S_ISREG(final.st_mode)
        or (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or len(payload) != before.st_size
    ):
        raise ContractError("local object changed during stable read")
    return payload


def verify_repository(repo_root: Path) -> None:
    expected = repo_root.resolve(strict=True)
    if Path.cwd().resolve(strict=True) != expected:
        raise ContractError("cwd is not the canonical repository")
    completed = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=expected,
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    if completed.returncode != 0:
        raise ContractError("git root cannot be verified")
    observed = Path(completed.stdout.strip()).resolve(strict=True)
    if observed != expected:
        raise ContractError("git root is not the canonical repository")


def exact_keys(value: object, expected: set[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != expected:
        raise ContractError(f"{label} does not have its exact key closure")
    return value


def load_config(path: Path, expected_sha256: str | None) -> tuple[Mapping[str, Any], str]:
    payload = stable_regular_bytes(path)
    observed_sha = sha256_bytes(payload)
    if expected_sha256 is not None and observed_sha != require_sha256(
        expected_sha256, "expected config SHA-256"
    ):
        raise ContractError("config SHA-256 differs")
    try:
        config = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("config is not strict JSON") from exc
    config = exact_keys(
        config,
        {
            "contract",
            "builder",
            "runtime_profiles",
            "graph_policy",
            "physical_policy",
            "modes",
            "layers",
            "shard_count",
            "nodes",
            "thread_environment",
            "scheduling",
            "execution",
        },
        "parallel config",
    )
    if config["contract"] != CONFIG_CONTRACT:
        raise ContractError("parallel config contract differs")
    builder = exact_keys(config["builder"], {"relative_path", "sha256"}, "builder pin")
    if (
        builder["relative_path"] != "scripts/revision/stage2_train_only_multilayer_v2.py"
        or builder["sha256"] != BUILDER_SHA256
    ):
        raise ContractError("builder pin differs from the frozen builder")
    profiles = exact_keys(
        config["runtime_profiles"],
        {"local_synthetic_review", "hpc_formal"},
        "runtime profiles",
    )
    local_profile = exact_keys(
        profiles["local_synthetic_review"],
        {
            "collected",
            "python",
            "python_executable",
            "python_executable_sha256",
            "site_packages",
            "distributions",
            "native_runtime_files",
            "scientific_use",
        },
        "local synthetic runtime profile",
    )
    if (
        local_profile["collected"] is not True
        or local_profile["scientific_use"] is not False
        or not isinstance(local_profile["python"], str)
        or not isinstance(local_profile["python_executable"], str)
        or not isinstance(local_profile["site_packages"], str)
    ):
        raise ContractError("local synthetic runtime profile is invalid")
    require_sha256(local_profile["python_executable_sha256"], "Python executable SHA-256")
    distributions = exact_keys(
        local_profile["distributions"],
        {"numpy", "scipy", "scikit-learn", "joblib", "threadpoolctl"},
        "local distribution closure",
    )
    for name, raw_record in distributions.items():
        record = exact_keys(raw_record, {"version", "record_sha256"}, f"{name} pin")
        if not isinstance(record["version"], str) or not record["version"]:
            raise ContractError("distribution version pin is invalid")
        require_sha256(record["record_sha256"], f"{name} RECORD SHA-256")
    native = local_profile["native_runtime_files"]
    if not isinstance(native, Mapping) or not native:
        raise ContractError("local native runtime closure is empty")
    for relative, digest in native.items():
        if (
            not isinstance(relative, str)
            or relative.startswith(("/", "\\"))
            or ".." in Path(relative).parts
        ):
            raise ContractError("native runtime path is unsafe")
        require_sha256(digest, "native runtime SHA-256")
    formal_profile = exact_keys(
        profiles["hpc_formal"],
        {
            "collected",
            "python_executable",
            "python",
            "site_packages",
            "distributions",
            "native_runtime_files",
            "scientific_use",
            "blocked_reason",
        },
        "formal HPC runtime profile",
    )
    if (
        formal_profile["collected"] is not False
        or formal_profile["scientific_use"] is not True
        or any(
            formal_profile[key] is not None
            for key in ("python", "site_packages", "distributions", "native_runtime_files")
        )
        or not isinstance(formal_profile["blocked_reason"], str)
    ):
        raise ContractError("formal HPC profile must remain fail-closed until reviewed")
    graph_policy = exact_keys(
        config["graph_policy"],
        {
            "layer_k",
            "pearson_screen_k",
            "mi_neighbors",
            "granger_lag",
            "granger_alpha",
            "layer5_period",
            "layer5_min_samples",
        },
        "graph policy",
    )
    if graph_policy != {
        "layer_k": 8,
        "pearson_screen_k": 100,
        "mi_neighbors": 5,
        "granger_lag": 2,
        "granger_alpha": 0.05,
        "layer5_period": "week",
        "layer5_min_samples": 96,
    }:
        raise ContractError("graph policy differs from the frozen reviewed policy")
    physical_policy = exact_keys(
        config["physical_policy"],
        {"road_half_window", "road_sigma_pm", "spatial_k", "spatial_sigma_km"},
        "physical policy",
    )
    if physical_policy != {
        "road_half_window": 8,
        "road_sigma_pm": 1.0,
        "spatial_k": 8,
        "spatial_sigma_km": 2.0,
    }:
        raise ContractError("physical policy differs from the frozen reviewed policy")
    if (
        tuple(config["modes"]) != MODES
        or tuple(config["layers"]) != LAYERS
        or config["shard_count"] != 6
        or tuple(config["nodes"]) != NODES
    ):
        raise ContractError("mode/layer/shard/node closure differs")
    thread_environment = exact_keys(
        config["thread_environment"],
        {"OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"},
        "thread environment",
    )
    if set(thread_environment.values()) != {"1"}:
        raise ContractError("worker thread policy is not single-threaded")
    scheduling = exact_keys(
        config["scheduling"],
        {
            "node007_forbidden",
            "fresh_live_read_only_snapshot_required",
            "stage1_process_and_cpu_identity_exclusion_required",
            "cpus_per_worker",
            "cpu_sets_in_plan",
            "one_job_per_node_per_wave",
            "wave_order",
        },
        "scheduling policy",
    )
    expected_waves = [f"{mode}/{layer}" for mode in MODES for layer in LAYERS]
    if (
        scheduling["node007_forbidden"] is not True
        or scheduling["fresh_live_read_only_snapshot_required"] is not True
        or scheduling["stage1_process_and_cpu_identity_exclusion_required"] is not True
        or type(scheduling["cpus_per_worker"]) is not int
        or scheduling["cpus_per_worker"] != 1
        or scheduling["cpu_sets_in_plan"] is not None
        or scheduling["one_job_per_node_per_wave"] is not True
        or scheduling["wave_order"] != expected_waves
    ):
        raise ContractError("scheduling policy is unsafe or differs")
    execution = exact_keys(
        config["execution"],
        {
            "remote_transport_implemented",
            "launch_surface_implemented",
            "force_supported",
            "automatic_retry_supported",
            "ambiguous_post_intent_state",
            "independent_review_required_before_remote_write_or_launch",
            "worker_requires_sealed_bootstrap",
            "prepare_releases_only_wave_zero",
            "later_wave_requires_predecessor_completion_receipt",
        },
        "execution policy",
    )
    if execution != {
        "remote_transport_implemented": False,
        "launch_surface_implemented": False,
        "force_supported": False,
        "automatic_retry_supported": False,
        "ambiguous_post_intent_state": "UNKNOWN_ACTIVE_NO_RETRY",
        "independent_review_required_before_remote_write_or_launch": True,
        "worker_requires_sealed_bootstrap": True,
        "prepare_releases_only_wave_zero": True,
        "later_wave_requires_predecessor_completion_receipt": True,
    }:
        raise ContractError("execution policy differs or enables remote execution")
    return config, observed_sha


def runtime_identity() -> dict[str, str]:
    return {
        "python": ".".join(map(str, sys.version_info[:3])),
        "numpy": importlib.metadata.version("numpy"),
        "scipy": importlib.metadata.version("scipy"),
        "scikit_learn": importlib.metadata.version("scikit-learn"),
    }


def verify_runtime(
    config: Mapping[str, Any], profile_name: str = "local_synthetic_review"
) -> Mapping[str, Any]:
    profiles = config["runtime_profiles"]
    if profile_name not in profiles:
        raise ContractError("runtime profile is unknown")
    profile = profiles[profile_name]
    if profile["collected"] is not True:
        raise ContractError("formal HPC runtime profile is uncollected and blocked")
    observed = runtime_identity()
    expected = {
        "python": profile["python"],
        "numpy": profile["distributions"]["numpy"]["version"],
        "scipy": profile["distributions"]["scipy"]["version"],
        "scikit_learn": profile["distributions"]["scikit-learn"]["version"],
    }
    if observed != expected:
        raise ContractError("runtime version identity differs from the reviewed config")
    executable = Path(sys.executable).resolve(strict=True)
    expected_executable = Path(profile["python_executable"]).resolve(strict=True)
    if executable != expected_executable:
        raise ContractError("Python executable path differs from the runtime profile")
    if sha256_bytes(stable_regular_bytes(executable)) != profile["python_executable_sha256"]:
        raise ContractError("Python executable bytes differ from the runtime profile")
    return {
        "profile": profile_name,
        **observed,
        "python_executable": executable.as_posix(),
        "python_executable_sha256": profile["python_executable_sha256"],
        "distribution_record_sha256": {
            name: record["record_sha256"]
            for name, record in sorted(profile["distributions"].items())
        },
        "native_runtime_files": dict(profile["native_runtime_files"]),
        "scientific_use": profile["scientific_use"],
    }


def load_reviewed_builder(repo_root: Path, config: Mapping[str, Any]) -> Any:
    relative = Path(config["builder"]["relative_path"])
    path = (repo_root / relative).absolute()
    if path.parent.resolve(strict=True) != (repo_root / relative.parent).resolve(strict=True):
        raise ContractError("builder path escapes its reviewed directory")
    payload = stable_regular_bytes(path)
    if sha256_bytes(payload) != BUILDER_SHA256:
        raise ContractError("frozen builder SHA-256 differs before execution")
    name = "_stage2_reviewed_multilayer_builder_a7b4f07d"
    if name in sys.modules:
        raise ContractError("reviewed builder module name is already populated")
    module = types.ModuleType(name)
    module.__file__ = str(path)
    module.__package__ = ""
    sys.modules[name] = module
    try:
        code = compile(payload, str(path), "exec", dont_inherit=True, optimize=0)
        exec(code, module.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    sys.modules.pop(name, None)
    # Normalize all pre-mutation structural failures into this coordinator's
    # one public contract event type without modifying the reviewed bytes.
    module.ContractError = ContractError
    return module


def verify_self(path: Path, expected_sha256: str) -> str:
    payload = stable_regular_bytes(path)
    observed = sha256_bytes(payload)
    if observed != require_sha256(expected_sha256, "expected parallel-script SHA-256"):
        raise ContractError("parallel script SHA-256 differs")
    return observed


def _filled_fit_signal(target: np.ndarray, mask: np.ndarray, fit_rows: np.ndarray) -> np.ndarray:
    log_signal = np.full(target.shape, np.nan, dtype=np.float64)
    log_signal[mask] = np.log1p(target[mask])
    with np.errstate(invalid="ignore"):
        impute = np.nanmedian(log_signal[fit_rows], axis=0)
    if not np.isfinite(impute).all():
        raise ContractError("a detector lacks a finite graph-fit observation")
    result = np.where(mask[fit_rows], log_signal[fit_rows], impute[None, :])
    if not np.isfinite(result).all():
        raise ContractError("fit-signal preprocessing produced a non-finite value")
    return np.ascontiguousarray(result, dtype=np.float64)


def _algorithm_policy(layer: str, graph_policy: Mapping[str, Any]) -> dict[str, Any]:
    if layer == "mutual_information":
        return {
            "estimator": "sklearn_mutual_info_regression_ksg_average_both_directions",
            "neighbors": graph_policy["mi_neighbors"],
            "random_state": 0,
        }
    if layer == "granger":
        return {
            "test": "pairwise_linear_f_test_with_intercept",
            "lag": graph_policy["granger_lag"],
            "multiple_testing": "global_bh_deferred_to_exact_shard_merge",
        }
    raise ContractError("unsupported dependence layer")


def build_dependence_context(
    builder: Any,
    boundary: Any,
    config: Mapping[str, Any],
    *,
    mode: str,
) -> DependenceContext:
    if mode not in MODES:
        raise ContractError("unsupported artifact mode")
    builder.validate_boundary_semantics(boundary)
    arrays = boundary.arrays
    ids = np.ascontiguousarray(arrays["detector_ids.npy"], dtype=np.int64)
    if ids.size < config["shard_count"]:
        raise ContractError("detector universe is smaller than the fixed shard count")
    all_rows = np.arange(builder.TRAINING_ROWS, dtype=np.int64)
    week1 = np.arange(builder.WEEK_ROWS, dtype=np.int64)
    fit_rows = all_rows if mode == "deployment_all_train" else week1
    fit_signal = _filled_fit_signal(
        arrays["train_target_flow.npy"], arrays["train_observation_mask.npy"], fit_rows
    )
    physical_policy = builder.PhysicalPolicy(**dict(config["physical_policy"]))
    road, spatial = builder.build_physical_layers(
        ids,
        arrays["detector_freeway.npy"],
        arrays["detector_direction.npy"],
        arrays["detector_absolute_postmile.npy"],
        arrays["detector_latitude.npy"],
        arrays["detector_longitude.npy"],
        policy=physical_policy,
    )
    candidates, candidate_sha = builder.candidate_sets(
        fit_signal,
        ids,
        (road, spatial),
        pearson_screen_k=config["graph_policy"]["pearson_screen_k"],
    )
    upstream: dict[str, str] = {}
    plans: dict[str, tuple[Any, ...]] = {}
    for layer in LAYERS:
        upstream[layer] = builder.dependence_upstream_identity(
            fit_signal,
            ids,
            candidates,
            layer=layer,
            algorithm_policy=_algorithm_policy(layer, config["graph_policy"]),
        )
        plans[layer] = builder.make_target_shards(
            ids,
            layer=layer,
            shard_count=config["shard_count"],
            upstream_identity_sha256=upstream[layer],
        )
    return DependenceContext(
        mode,
        ids,
        fit_signal,
        tuple(candidates),
        candidate_sha,
        upstream,
        plans,
    )


def load_verified_boundary(
    builder: Any, input_directory: Path, expected_manifest_sha256: str
) -> Any:
    expected = require_sha256(expected_manifest_sha256, "input manifest SHA-256")
    boundary = builder.load_training_boundary(input_directory)
    if boundary.manifest_file_sha256 != expected:
        raise ContractError("training input manifest SHA-256 differs")
    return boundary


def load_static_manifest(
    builder: Any, input_directory: Path, expected_manifest_sha256: str
) -> Mapping[str, Any]:
    expected = require_sha256(expected_manifest_sha256, "input manifest SHA-256")
    supplied = input_directory.absolute()
    if supplied.name != "training_graph_input":
        raise ContractError("input directory must be named training_graph_input")
    with builder._open_directory_anchor(supplied) as anchor:
        expected_entries = set(builder.TRAINING_ARRAY_NAMES) | {"manifest.json"}
        if anchor.list_regular_names() != expected_entries:
            raise ContractError("static training-input object closure differs")
        payload = anchor.read_regular("manifest.json")
        if sha256_bytes(payload) != expected:
            raise ContractError("training input manifest SHA-256 differs")
        try:
            manifest = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractError("training input manifest is invalid JSON") from exc
        if canonical_json_bytes(manifest) != payload:
            raise ContractError("training input manifest is not canonical JSON")
        builder._validate_manifest_static(manifest)
        stored_payload_sha = require_sha256(
            manifest["manifest_payload_sha256"], "manifest payload SHA-256"
        )
        unsigned = dict(manifest)
        del unsigned["manifest_payload_sha256"]
        if canonical_sha256(unsigned) != stored_payload_sha:
            raise ContractError("training input manifest self-identity differs")
        records = manifest.get("artifacts")
        if not isinstance(records, Mapping) or set(records) != set(builder.TRAINING_ARRAY_NAMES):
            raise ContractError("training manifest artifact inventory is not exact")
        detector_contract = manifest.get("detector_contract")
        if (
            not isinstance(detector_contract, Mapping)
            or type(detector_contract.get("count")) is not int
            or detector_contract["count"] < 6
        ):
            raise ContractError("static detector count cannot form six target shards")
        if anchor.list_regular_names() != expected_entries:
            raise ContractError("static training-input closure changed during inspection")
        anchor.assert_path_identity()
    return manifest


def _target_plan_record(plan: Any) -> dict[str, Any]:
    return {
        "layer": plan.layer,
        "shard_index": plan.shard_index,
        "shard_count": plan.shard_count,
        "target_detector_ids": list(plan.target_detector_ids),
        "target_shard_identity_sha256": plan.identity_sha256,
    }


def _cpu_assignment_map_identity(
    assignments: Mapping[int, Mapping[str, Sequence[int]]],
) -> str:
    if set(assignments) != set(range(4)):
        raise ContractError("CPU assignment wave closure differs")
    waves: list[dict[str, Any]] = []
    for wave_index in range(4):
        by_node = assignments[wave_index]
        if set(by_node) != set(NODES):
            raise ContractError("CPU assignment node closure differs")
        rows = []
        for node in NODES:
            cpus = by_node[node]
            if (
                not isinstance(cpus, (list, tuple))
                or len(cpus) != 1
                or any(type(cpu) is not int or cpu < 0 for cpu in cpus)
                or list(cpus) != sorted(set(cpus))
            ):
                raise ContractError("CPU assignment map is not an exact one-CPU set")
            rows.append({"node": node, "cpus": list(cpus)})
        waves.append({"wave_index": wave_index, "assignments": rows})
    return canonical_sha256({"contract": "stage2_parallel_derived_cpu_map_v1", "waves": waves})


def _validate_cpu_evidence(value: Mapping[str, Any]) -> dict[str, Any]:
    evidence = dict(
        exact_keys(
            value,
            {
                "contract",
                "cpu_assignment_sha256",
                "resource_snapshot_sha256",
                "stage1_exclusion_sha256",
                "resource_snapshot_captured_at_utc",
                "resource_snapshot_valid_until_utc",
                "stage1_exclusion_captured_at_utc",
                "stage1_exclusion_valid_until_utc",
                "stage1_active_set_identity_sha256",
                "cpu_assignment_map_identity_sha256",
                "cpus_per_worker",
                "derivation",
                "evidence_bundle_identity_sha256",
            },
            "CPU evidence bundle",
        )
    )
    if evidence["contract"] != CPU_EVIDENCE_CONTRACT:
        raise ContractError("CPU evidence contract differs")
    for key in (
        "cpu_assignment_sha256",
        "resource_snapshot_sha256",
        "stage1_exclusion_sha256",
        "stage1_active_set_identity_sha256",
        "cpu_assignment_map_identity_sha256",
    ):
        require_sha256(evidence[key], key)
    if (
        type(evidence["cpus_per_worker"]) is not int
        or evidence["cpus_per_worker"] != 1
        or evidence["derivation"] != "first_sorted_available_cpu_after_stage1_reserved_exclusion"
    ):
        raise ContractError("CPU evidence derivation differs")
    identity = require_sha256(evidence["evidence_bundle_identity_sha256"], "CPU evidence identity")
    unsigned = dict(evidence)
    del unsigned["evidence_bundle_identity_sha256"]
    if canonical_sha256(unsigned) != identity:
        raise ContractError("CPU evidence identity differs")
    return evidence


def _worker_runtime_attestation(
    runtime: Mapping[str, Any],
    cpu_evidence: Mapping[str, Any],
    *,
    node: str,
    cpus: Sequence[int],
    wave_index: int,
) -> dict[str, Any]:
    evidence = _validate_cpu_evidence(cpu_evidence)
    unsigned = {
        "contract": WORKER_RUNTIME_ATTESTATION_CONTRACT,
        "runtime_identity_sha256": canonical_sha256(runtime),
        "cpu_evidence_bundle_identity_sha256": evidence["evidence_bundle_identity_sha256"],
        "cpu_assignment_sha256": evidence["cpu_assignment_sha256"],
        "resource_snapshot_sha256": evidence["resource_snapshot_sha256"],
        "stage1_exclusion_sha256": evidence["stage1_exclusion_sha256"],
        "stage1_active_set_identity_sha256": evidence["stage1_active_set_identity_sha256"],
        "cpu_assignment_map_identity_sha256": evidence["cpu_assignment_map_identity_sha256"],
        "assigned_node": node,
        "assigned_cpu_set": list(cpus),
        "wave_index": wave_index,
    }
    return {**unsigned, "identity_sha256": canonical_sha256(unsigned)}


def make_parallel_plan(
    builder: Any,
    boundary: Any,
    config: Mapping[str, Any],
    *,
    parallel_script_sha256: str,
    config_sha256: str,
    runtime: Mapping[str, Any],
    cpu_assignments: Mapping[int, Mapping[str, tuple[int, ...]]] | None = None,
    cpu_evidence: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, DependenceContext]]:
    script_sha = require_sha256(parallel_script_sha256, "parallel script SHA-256")
    config_sha = require_sha256(config_sha256, "config SHA-256")
    if (cpu_assignments is None) != (cpu_evidence is None):
        raise ContractError("CPU assignments and their evidence must be supplied together")
    resolved_evidence = None if cpu_evidence is None else _validate_cpu_evidence(cpu_evidence)
    if (
        cpu_assignments is not None
        and resolved_evidence is not None
        and _cpu_assignment_map_identity(cpu_assignments)
        != resolved_evidence["cpu_assignment_map_identity_sha256"]
    ):
        raise ContractError("CPU assignment map differs from its evidence identity")
    contexts = {
        mode: build_dependence_context(builder, boundary, config, mode=mode) for mode in MODES
    }
    jobs: list[dict[str, Any]] = []
    waves: list[dict[str, Any]] = []
    wave_index = 0
    for mode in MODES:
        context = contexts[mode]
        for layer in LAYERS:
            wave_jobs: list[str] = []
            target_union: list[int] = []
            for shard_index, node in enumerate(NODES):
                shard = context.plans[layer][shard_index]
                assigned_cpus = (
                    None if cpu_assignments is None else list(cpu_assignments[wave_index][node])
                )
                record = {
                    "contract": JOB_CONTRACT,
                    "parallel_script_sha256": script_sha,
                    "builder_sha256": BUILDER_SHA256,
                    "config_sha256": config_sha,
                    "training_graph_input_manifest_sha256": boundary.manifest_file_sha256,
                    "training_graph_input_manifest_payload_sha256": (
                        boundary.manifest_payload_sha256
                    ),
                    "artifact_mode": mode,
                    "layer": layer,
                    "wave_index": wave_index,
                    "assigned_node": node,
                    "assigned_cpu_set": assigned_cpus,
                    "cpu_evidence": resolved_evidence,
                    "worker_runtime_attestation": (
                        None
                        if resolved_evidence is None or assigned_cpus is None
                        else _worker_runtime_attestation(
                            runtime,
                            resolved_evidence,
                            node=node,
                            cpus=assigned_cpus,
                            wave_index=wave_index,
                        )
                    ),
                    "fresh_live_resource_snapshot_required_before_launch": True,
                    "stage1_process_and_cpu_identity_exclusion_required": True,
                    "thread_environment": dict(config["thread_environment"]),
                    "runtime": dict(runtime),
                    "graph_policy": dict(config["graph_policy"]),
                    "physical_policy": dict(config["physical_policy"]),
                    "candidate_sets_sha256": context.candidate_sets_sha256,
                    "upstream_identity_sha256": context.upstream[layer],
                    "target_shard": _target_plan_record(shard),
                    "eligibility": {
                        "receipt_contract": (
                            GENESIS_RECEIPT_CONTRACT
                            if wave_index == 0
                            else COMPLETION_RECEIPT_CONTRACT
                        ),
                        "required_completed_wave_index": (
                            None if wave_index == 0 else wave_index - 1
                        ),
                    },
                    "force_supported": False,
                    "automatic_retry_supported": False,
                    "post_intent_ambiguity": "UNKNOWN_ACTIVE_NO_RETRY",
                }
                job_sha = canonical_sha256(record)
                jobs.append(
                    {
                        "job_plan_sha256": job_sha,
                        "relative_path": f"{job_sha}.json",
                        "record": record,
                    }
                )
                wave_jobs.append(job_sha)
                target_union.extend(shard.target_detector_ids)
            if target_union != list(map(int, context.detector_ids)):
                raise ContractError("wave target shards do not preserve detector-ID order")
            waves.append(
                {
                    "wave_index": wave_index,
                    "artifact_mode": mode,
                    "layer": layer,
                    "job_plan_sha256": wave_jobs,
                    "assigned_nodes": list(NODES),
                    "exact_target_detector_ids": target_union,
                    "cpu_evidence": resolved_evidence,
                    "concurrent_with_other_wave": False,
                }
            )
            wave_index += 1
    plan = {
        "contract": PLAN_CONTRACT,
        "parallel_script_sha256": script_sha,
        "builder_sha256": BUILDER_SHA256,
        "config_sha256": config_sha,
        "training_graph_input_manifest_sha256": boundary.manifest_file_sha256,
        "training_graph_input_manifest_payload_sha256": boundary.manifest_payload_sha256,
        "runtime": dict(runtime),
        "cpu_evidence": resolved_evidence,
        "shard_count": config["shard_count"],
        "nodes": list(NODES),
        "node007_used": False,
        "cpu_sets_resolved": cpu_assignments is not None,
        "remote_transport_implemented": False,
        "launch_surface_implemented": False,
        "independent_review_required_before_remote_write_or_launch": True,
        "prepare_releases_only_wave_index": 0,
        "later_wave_release_source": "canonical_predecessor_completion_receipt",
        "wave_count": len(waves),
        "waves": waves,
        "jobs": jobs,
    }
    return plan, contexts


def _parse_utc_second(value: object, label: str) -> datetime:
    if not isinstance(value, str):
        raise ContractError(f"{label} is not an exact UTC timestamp")
    try:
        observed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise ContractError(f"{label} is not an exact UTC timestamp") from exc
    if observed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ContractError(f"{label} is not canonical")
    return observed


def _canonical_object(payload: bytes, label: str) -> Mapping[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"{label} is invalid JSON") from exc
    if not isinstance(value, Mapping) or canonical_json_bytes(value) != payload:
        raise ContractError(f"{label} is not a canonical JSON object")
    return value


def _validate_resource_snapshot(
    record: Mapping[str, Any], *, now_utc: datetime
) -> tuple[dict[str, dict[str, Any]], str, str]:
    exact_keys(
        record,
        {"contract", "captured_at_utc", "valid_until_utc", "nodes"},
        "resource snapshot",
    )
    if record["contract"] != RESOURCE_SNAPSHOT_CONTRACT:
        raise ContractError("resource snapshot contract differs")
    captured = _parse_utc_second(record["captured_at_utc"], "snapshot capture time")
    valid_until = _parse_utc_second(record["valid_until_utc"], "snapshot validity time")
    if now_utc.tzinfo is None or not captured <= now_utc <= valid_until:
        raise ContractError("resource snapshot is stale or not yet valid")
    raw_nodes = record["nodes"]
    if not isinstance(raw_nodes, list) or len(raw_nodes) != len(NODES):
        raise ContractError("resource snapshot node closure differs")
    nodes: dict[str, dict[str, Any]] = {}
    for expected_node, raw_node in zip(NODES, raw_nodes, strict=True):
        node = dict(
            exact_keys(
                raw_node,
                {
                    "node",
                    "online",
                    "logical_cpu_ids",
                    "available_cpu_ids",
                    "load1_float64_hex",
                    "process_inventory_sha256",
                },
                "resource snapshot node",
            )
        )
        if node["node"] != expected_node or node["node"] in nodes or node["online"] is not True:
            raise ContractError("resource snapshot node order or identity differs")
        logical = node["logical_cpu_ids"]
        available = node["available_cpu_ids"]
        if (
            not isinstance(logical, list)
            or not logical
            or any(type(cpu) is not int or cpu < 0 for cpu in logical)
            or logical != sorted(set(logical))
            or not isinstance(available, list)
            or not available
            or any(type(cpu) is not int or cpu < 0 for cpu in available)
            or available != sorted(set(available))
            or not set(available).issubset(logical)
        ):
            raise ContractError("resource snapshot CPU inventory differs")
        load_hex = node["load1_float64_hex"]
        if not isinstance(load_hex, str):
            raise ContractError("resource snapshot load is not float64 hex")
        try:
            load = float.fromhex(load_hex)
        except ValueError as exc:
            raise ContractError("resource snapshot load is invalid") from exc
        if not math.isfinite(load) or load < 0.0 or load.hex() != load_hex:
            raise ContractError("resource snapshot load is not canonical")
        require_sha256(node["process_inventory_sha256"], "process inventory SHA-256")
        nodes[expected_node] = node
    return nodes, record["captured_at_utc"], record["valid_until_utc"]


def _validate_stage1_exclusion(
    record: Mapping[str, Any],
    *,
    snapshot_sha256: str,
    snapshot_nodes: Mapping[str, Mapping[str, Any]],
    snapshot_captured_at: str,
    snapshot_valid_until: str,
    now_utc: datetime,
) -> tuple[dict[str, dict[str, Any]], str, str, str]:
    exact_keys(
        record,
        {
            "contract",
            "captured_at_utc",
            "valid_until_utc",
            "resource_snapshot_sha256",
            "active_stage1_set_identity_sha256",
            "nodes",
        },
        "Stage-1 exclusion",
    )
    if record["contract"] != STAGE1_EXCLUSION_CONTRACT:
        raise ContractError("Stage-1 exclusion contract differs")
    if record["resource_snapshot_sha256"] != snapshot_sha256:
        raise ContractError("Stage-1 exclusion is bound to a different resource snapshot")
    captured = _parse_utc_second(record["captured_at_utc"], "Stage-1 capture time")
    valid_until = _parse_utc_second(record["valid_until_utc"], "Stage-1 validity time")
    snapshot_captured = _parse_utc_second(snapshot_captured_at, "snapshot capture time")
    snapshot_valid = _parse_utc_second(snapshot_valid_until, "snapshot validity time")
    if (
        now_utc.tzinfo is None
        or not snapshot_captured <= captured <= now_utc <= valid_until <= snapshot_valid
    ):
        raise ContractError("Stage-1 exclusion is stale or outside snapshot validity")
    raw_nodes = record["nodes"]
    if not isinstance(raw_nodes, list) or len(raw_nodes) != len(NODES):
        raise ContractError("Stage-1 exclusion node closure differs")
    nodes: dict[str, dict[str, Any]] = {}
    for expected_node, raw_node in zip(NODES, raw_nodes, strict=True):
        node = dict(
            exact_keys(
                raw_node,
                {"node", "reserved_cpu_ids", "active_stage1_process_identity_sha256"},
                "Stage-1 exclusion node",
            )
        )
        if node["node"] != expected_node or node["node"] in nodes:
            raise ContractError("Stage-1 exclusion node order or identity differs")
        reserved = node["reserved_cpu_ids"]
        identities = node["active_stage1_process_identity_sha256"]
        if (
            not isinstance(reserved, list)
            or any(type(cpu) is not int or cpu < 0 for cpu in reserved)
            or reserved != sorted(set(reserved))
            or not set(reserved).issubset(snapshot_nodes[expected_node]["logical_cpu_ids"])
            or not isinstance(identities, list)
            or identities != sorted(set(identities))
        ):
            raise ContractError("Stage-1 exclusion inventory differs")
        for identity in identities:
            require_sha256(identity, "active Stage-1 process identity")
        nodes[expected_node] = node
    active_set_identity = require_sha256(
        record["active_stage1_set_identity_sha256"], "active Stage-1 set identity"
    )
    identity_payload = {
        "contract": "stage2_parallel_stage1_active_set_v1",
        "nodes": raw_nodes,
    }
    if canonical_sha256(identity_payload) != active_set_identity:
        raise ContractError("active Stage-1 set identity differs")
    return nodes, record["captured_at_utc"], record["valid_until_utc"], active_set_identity


def load_cpu_assignments(
    builder: Any,
    path: Path,
    expected_sha256: str,
    *,
    cpus_per_worker: int,
    now_utc: datetime | None = None,
) -> tuple[dict[int, dict[str, tuple[int, ...]]], dict[str, Any]]:
    if path.name != "cpu_assignment.json":
        raise ContractError("CPU-assignment filename differs")
    if type(cpus_per_worker) is not int or cpus_per_worker != 1:
        raise ContractError("CPU-assignment derivation width differs")
    expected_entries = {
        "cpu_assignment.json",
        "resource_snapshot.json",
        "stage1_exclusion.json",
    }
    with builder._open_directory_anchor(path.absolute().parent) as anchor:
        if anchor.list_regular_names() != expected_entries:
            raise ContractError("CPU evidence directory is not the exact three-file closure")
        payload = anchor.read_regular("cpu_assignment.json")
        snapshot_payload = anchor.read_regular("resource_snapshot.json")
        exclusion_payload = anchor.read_regular("stage1_exclusion.json")
        observed_sha = sha256_bytes(payload)
        if observed_sha != require_sha256(expected_sha256, "CPU-assignment SHA-256"):
            raise ContractError("CPU-assignment file SHA-256 differs")
        record = _canonical_object(payload, "CPU assignment")
        snapshot = _canonical_object(snapshot_payload, "resource snapshot")
        exclusion = _canonical_object(exclusion_payload, "Stage-1 exclusion")
        if anchor.list_regular_names() != expected_entries:
            raise ContractError("CPU evidence closure changed during inspection")
        anchor.assert_path_identity()
    snapshot_sha = sha256_bytes(snapshot_payload)
    exclusion_sha = sha256_bytes(exclusion_payload)
    exact_keys(
        record,
        {
            "contract",
            "resource_snapshot_file",
            "read_only_resource_snapshot_sha256",
            "stage1_exclusion_file",
            "stage1_active_identity_exclusion_sha256",
            "cpus_per_worker",
            "waves",
        },
        "CPU assignment",
    )
    if record["contract"] != CPU_ASSIGNMENT_CONTRACT:
        raise ContractError("CPU-assignment contract differs")
    if (
        record["resource_snapshot_file"] != "resource_snapshot.json"
        or record["stage1_exclusion_file"] != "stage1_exclusion.json"
        or record["read_only_resource_snapshot_sha256"] != snapshot_sha
        or record["stage1_active_identity_exclusion_sha256"] != exclusion_sha
        or type(record["cpus_per_worker"]) is not int
        or record["cpus_per_worker"] != cpus_per_worker
    ):
        raise ContractError("CPU-assignment evidence binding differs")
    observed_now = datetime.now(UTC) if now_utc is None else now_utc
    snapshot_nodes, snapshot_captured, snapshot_valid = _validate_resource_snapshot(
        snapshot, now_utc=observed_now
    )
    exclusion_nodes, exclusion_captured, exclusion_valid, active_set_identity = (
        _validate_stage1_exclusion(
            exclusion,
            snapshot_sha256=snapshot_sha,
            snapshot_nodes=snapshot_nodes,
            snapshot_captured_at=snapshot_captured,
            snapshot_valid_until=snapshot_valid,
            now_utc=observed_now,
        )
    )
    derived: dict[str, tuple[int, ...]] = {}
    for node in NODES:
        available = set(snapshot_nodes[node]["available_cpu_ids"])
        reserved = set(exclusion_nodes[node]["reserved_cpu_ids"])
        eligible = sorted(available - reserved)
        if len(eligible) < cpus_per_worker:
            raise ContractError("resource evidence has no eligible CPU for a worker")
        derived[node] = tuple(eligible[:cpus_per_worker])
    raw_waves = record["waves"]
    if not isinstance(raw_waves, list) or len(raw_waves) != 4:
        raise ContractError("CPU assignment must contain exactly four waves")
    result: dict[int, dict[str, tuple[int, ...]]] = {}
    for expected_wave, raw_wave in enumerate(raw_waves):
        wave = exact_keys(raw_wave, {"wave_index", "assignments"}, "CPU wave")
        if type(wave["wave_index"]) is not int or wave["wave_index"] != expected_wave:
            raise ContractError("CPU wave index differs")
        assignments = wave["assignments"]
        if not isinstance(assignments, list) or len(assignments) != 6:
            raise ContractError("CPU wave must assign exactly six nodes")
        by_node: dict[str, tuple[int, ...]] = {}
        for raw_assignment in assignments:
            assignment = exact_keys(raw_assignment, {"node", "cpus"}, "CPU node assignment")
            node = assignment["node"]
            cpus = assignment["cpus"]
            if node not in NODES or node in by_node or node == "node007":
                raise ContractError("CPU assignment node closure differs")
            if (
                not isinstance(cpus, list)
                or not cpus
                or any(type(cpu) is not int or cpu < 0 for cpu in cpus)
                or cpus != sorted(set(cpus))
            ):
                raise ContractError("CPU assignment is not a unique sorted nonnegative set")
            if tuple(cpus) != derived[node]:
                raise ContractError("CPU assignment was not derived from the evidence bundle")
            by_node[node] = tuple(cpus)
        if set(by_node) != set(NODES):
            raise ContractError("CPU assignment omits a required CPU node")
        result[expected_wave] = by_node
    evidence_unsigned = {
        "contract": CPU_EVIDENCE_CONTRACT,
        "cpu_assignment_sha256": observed_sha,
        "resource_snapshot_sha256": snapshot_sha,
        "stage1_exclusion_sha256": exclusion_sha,
        "resource_snapshot_captured_at_utc": snapshot_captured,
        "resource_snapshot_valid_until_utc": snapshot_valid,
        "stage1_exclusion_captured_at_utc": exclusion_captured,
        "stage1_exclusion_valid_until_utc": exclusion_valid,
        "stage1_active_set_identity_sha256": active_set_identity,
        "cpu_assignment_map_identity_sha256": _cpu_assignment_map_identity(result),
        "cpus_per_worker": cpus_per_worker,
        "derivation": "first_sorted_available_cpu_after_stage1_reserved_exclusion",
    }
    evidence = {
        **evidence_unsigned,
        "evidence_bundle_identity_sha256": canonical_sha256(evidence_unsigned),
    }
    return result, evidence


def verify_worker_host_environment(job: Mapping[str, Any]) -> None:
    node = job["assigned_node"]
    if node not in NODES or node == "node007":
        raise ContractError("worker assigned node is outside node001-node006")
    observed_host = socket.gethostname().split(".", 1)[0].lower()
    if observed_host != node:
        raise ContractError("actual hostname differs from the assigned worker node")
    expected_environment = job["thread_environment"]
    for key, expected in expected_environment.items():
        if os.environ.get(key) != expected:
            raise ContractError("worker thread environment differs")
    raw_cpus = job["assigned_cpu_set"]
    if (
        not isinstance(raw_cpus, list)
        or not raw_cpus
        or any(type(cpu) is not int or cpu < 0 for cpu in raw_cpus)
        or raw_cpus != sorted(set(raw_cpus))
    ):
        raise ContractError("worker CPU set was not resolved by reviewed admission")
    if not hasattr(os, "sched_getaffinity"):
        raise ContractError("worker platform cannot prove exact CPU affinity")
    if set(os.sched_getaffinity(0)) != set(raw_cpus):
        raise ContractError("actual worker CPU affinity differs from the assigned set")
    evidence = _validate_cpu_evidence(job["cpu_evidence"])
    expected_attestation = _worker_runtime_attestation(
        job["runtime"],
        evidence,
        node=node,
        cpus=raw_cpus,
        wave_index=job["wave_index"],
    )
    if job.get("worker_runtime_attestation") != expected_attestation:
        raise ContractError("worker runtime attestation differs from its exact evidence")


def genesis_receipt(plan: Mapping[str, Any]) -> dict[str, Any]:
    first_wave = plan["waves"][0]
    return {
        "contract": GENESIS_RECEIPT_CONTRACT,
        "parallel_plan_sha256": canonical_sha256(plan),
        "cpu_evidence": _validate_cpu_evidence(plan["cpu_evidence"]),
        "released_wave_index": 0,
        "artifact_mode": first_wave["artifact_mode"],
        "layer": first_wave["layer"],
        "exact_job_plan_sha256": list(first_wave["job_plan_sha256"]),
        "predecessor_completion_receipt_sha256": None,
        "all_later_waves_released": False,
    }


def _dependence_result_record(
    builder: Any,
    job_record: Mapping[str, Any],
    job_plan_sha256: str,
    shard: Any,
) -> dict[str, Any]:
    rows = [
        [
            {
                "candidate_detector_id": int(candidate_id),
                "metric_float64_hex": float(metric).hex(),
            }
            for candidate_id, metric in row
        ]
        for row in shard.rows
    ]
    record = {
        "contract": RESULT_CONTRACT,
        "job_plan_sha256": require_sha256(job_plan_sha256, "job-plan SHA-256"),
        "parallel_script_sha256": job_record["parallel_script_sha256"],
        "builder_sha256": BUILDER_SHA256,
        "config_sha256": job_record["config_sha256"],
        "training_graph_input_manifest_sha256": job_record["training_graph_input_manifest_sha256"],
        "training_graph_input_manifest_payload_sha256": job_record[
            "training_graph_input_manifest_payload_sha256"
        ],
        "artifact_mode": job_record["artifact_mode"],
        "layer": shard.layer,
        "shard_index": shard.shard_index,
        "shard_count": shard.shard_count,
        "assigned_node": job_record["assigned_node"],
        "cpu_evidence": job_record["cpu_evidence"],
        "worker_runtime_attestation": job_record["worker_runtime_attestation"],
        "target_shard_identity_sha256": shard.target_shard_identity_sha256,
        "upstream_identity_sha256": shard.upstream_identity_sha256,
        "target_detector_ids": list(shard.target_detector_ids),
        "rows": rows,
        "dependence_result_identity_sha256": shard.identity_sha256,
        "canonical_csr_deferred_to_exact_merge": True,
        "global_bh_performed": False,
    }
    # Rebuild through the reviewed constructor before any publication.
    plan = builder.TargetShard(
        shard.layer,
        shard.shard_index,
        shard.shard_count,
        tuple(),
        tuple(shard.target_detector_ids),
        shard.target_shard_identity_sha256,
    )
    # The result identity is already checked by the frozen worker.  The target
    # indices are intentionally not serialized because detector IDs are the
    # stable cross-node axis and are rederived at collection.
    if not plan.target_detector_ids:
        raise ContractError("worker result has an empty target shard")
    return record


def deserialize_result_shard(
    builder: Any,
    record: Mapping[str, Any],
    expected_job: Mapping[str, Any],
    expected_job_sha256: str,
    context: DependenceContext,
) -> Any:
    expected_keys = {
        "contract",
        "job_plan_sha256",
        "parallel_script_sha256",
        "builder_sha256",
        "config_sha256",
        "training_graph_input_manifest_sha256",
        "training_graph_input_manifest_payload_sha256",
        "artifact_mode",
        "layer",
        "shard_index",
        "shard_count",
        "assigned_node",
        "cpu_evidence",
        "worker_runtime_attestation",
        "target_shard_identity_sha256",
        "upstream_identity_sha256",
        "target_detector_ids",
        "rows",
        "dependence_result_identity_sha256",
        "canonical_csr_deferred_to_exact_merge",
        "global_bh_performed",
    }
    exact_keys(record, expected_keys, "worker result")
    plan_record = expected_job["target_shard"]
    direct_pairs = {
        "contract": RESULT_CONTRACT,
        "job_plan_sha256": expected_job_sha256,
        "parallel_script_sha256": expected_job["parallel_script_sha256"],
        "builder_sha256": BUILDER_SHA256,
        "config_sha256": expected_job["config_sha256"],
        "training_graph_input_manifest_sha256": expected_job[
            "training_graph_input_manifest_sha256"
        ],
        "training_graph_input_manifest_payload_sha256": expected_job[
            "training_graph_input_manifest_payload_sha256"
        ],
        "artifact_mode": expected_job["artifact_mode"],
        "layer": expected_job["layer"],
        "shard_index": plan_record["shard_index"],
        "shard_count": plan_record["shard_count"],
        "assigned_node": expected_job["assigned_node"],
        "cpu_evidence": expected_job["cpu_evidence"],
        "worker_runtime_attestation": expected_job["worker_runtime_attestation"],
        "target_shard_identity_sha256": plan_record["target_shard_identity_sha256"],
        "upstream_identity_sha256": expected_job["upstream_identity_sha256"],
        "target_detector_ids": plan_record["target_detector_ids"],
        "canonical_csr_deferred_to_exact_merge": True,
        "global_bh_performed": False,
    }
    for key, expected in direct_pairs.items():
        if record.get(key) != expected:
            raise ContractError(f"worker result {key} differs from its exact job")
    raw_rows = record.get("rows")
    if not isinstance(raw_rows, list) or len(raw_rows) != len(plan_record["target_detector_ids"]):
        raise ContractError("worker result rows are invalid")
    rows: list[tuple[tuple[int, float], ...]] = []
    for raw_row in raw_rows:
        if not isinstance(raw_row, list):
            raise ContractError("worker result row is invalid")
        row: list[tuple[int, float]] = []
        for item in raw_row:
            item = exact_keys(
                item,
                {"candidate_detector_id", "metric_float64_hex"},
                "worker metric",
            )
            candidate_id = item["candidate_detector_id"]
            metric_hex = item["metric_float64_hex"]
            if type(candidate_id) is not int or not isinstance(metric_hex, str):
                raise ContractError("worker metric field types are not exact")
            try:
                metric = float.fromhex(metric_hex)
            except (TypeError, ValueError) as exc:
                raise ContractError("worker metric is not an exact float64 hex value") from exc
            if not math.isfinite(metric) or metric.hex() != metric_hex:
                raise ContractError("worker metric float64 hex is non-canonical")
            row.append((candidate_id, metric))
        rows.append(tuple(row))
    plan = context.plans[expected_job["layer"]][plan_record["shard_index"]]
    rebuilt = builder.make_dependence_row_shard(
        plan,
        upstream_identity_sha256=context.upstream[expected_job["layer"]],
        rows=rows,
    )
    result_identity = require_sha256(
        record["dependence_result_identity_sha256"], "dependence-result SHA-256"
    )
    if rebuilt.identity_sha256 != result_identity:
        raise ContractError("worker dependence-result identity differs")
    return rebuilt


def validate_job_against_plan(
    job_record: Mapping[str, Any],
    job_plan_sha256: str,
    plan: Mapping[str, Any],
) -> None:
    if canonical_sha256(job_record) != require_sha256(job_plan_sha256, "job-plan SHA-256"):
        raise ContractError("job-plan bytes and identity differ")
    matches = [item for item in plan["jobs"] if item["job_plan_sha256"] == job_plan_sha256]
    if len(matches) != 1 or matches[0]["record"] != job_record:
        raise ContractError("job is absent from the exact complete parallel plan")


def compute_worker_result(
    builder: Any,
    job_record: Mapping[str, Any],
    job_plan_sha256: str,
    context: DependenceContext,
) -> tuple[dict[str, Any], str]:
    layer = job_record["layer"]
    plan_record = job_record["target_shard"]
    shard_plan = context.plans[layer][plan_record["shard_index"]]
    if _target_plan_record(shard_plan) != plan_record:
        raise ContractError("worker target plan differs from rederived complete partition")
    if layer == "mutual_information":
        result = builder.compute_mutual_information_row_shard(
            context.fit_signal,
            context.detector_ids,
            context.candidates,
            shard_plan,
            neighbors=job_record["graph_policy"]["mi_neighbors"],
            random_state=0,
        )
    elif layer == "granger":
        result = builder.compute_granger_row_shard(
            context.fit_signal,
            context.detector_ids,
            context.candidates,
            shard_plan,
            lag=job_record["graph_policy"]["granger_lag"],
        )
    else:  # pragma: no cover - plan construction prevents it
        raise ContractError("worker layer is unsupported")
    record = _dependence_result_record(builder, job_record, job_plan_sha256, result)
    return record, canonical_sha256(record)


def _write_all(descriptor: int, payload: bytes) -> None:
    view = memoryview(payload)
    written = 0
    while written < len(view):
        count = os.write(descriptor, view[written:])
        if count <= 0:
            raise OSError("exclusive write made no progress")
        written += count


@contextmanager
def _open_child_anchor(
    builder: Any, parent_anchor: Any, child_name: str, *, allow_child_mutation: bool
):
    info = parent_anchor.stat_child(child_name)
    if info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise ContractError("anchored child directory is absent or unsafe")
    path = parent_anchor.path / child_name
    if parent_anchor.fd is None:
        with builder._open_directory_anchor(
            path, allow_child_mutation=allow_child_mutation
        ) as anchor:
            if anchor.identity != (info.st_dev, info.st_ino):
                raise ContractError("child directory changed before anchored use")
            yield anchor
            current = parent_anchor.stat_child(child_name)
            if current is None or (current.st_dev, current.st_ino) != anchor.identity:
                raise ContractError("child directory changed during anchored use")
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(child_name, flags, dir_fd=parent_anchor.fd)
    try:
        opened = os.fstat(descriptor)
        identity = (opened.st_dev, opened.st_ino)
        if not stat.S_ISDIR(opened.st_mode) or identity != (info.st_dev, info.st_ino):
            raise ContractError("child directory changed before dirfd binding")
        anchor = builder._DirectoryAnchor(path, identity, fd=descriptor)
        anchor.assert_path_identity()
        yield anchor
        anchor.assert_path_identity()
        current = parent_anchor.stat_child(child_name)
        if current is None or (current.st_dev, current.st_ino) != identity:
            raise ContractError("child directory changed during dirfd use")
    finally:
        os.close(descriptor)


def _write_with_anchor_exclusive(
    anchor: Any,
    filename: str,
    payload: bytes,
    latch: MutationLatch,
) -> bool:
    if Path(filename).name != filename or filename in {".", ".."}:
        raise ContractError("output filename is unsafe")
    descriptor = -1
    try:
        existing = anchor.stat_child(filename)
        if existing is not None:
            if stat.S_ISLNK(existing.st_mode) or not stat.S_ISREG(existing.st_mode):
                raise ContractError("existing output is not a regular file")
            if anchor.read_regular(filename) != payload:
                raise ContractError("existing output bytes conflict")
            anchor.assert_path_identity()
            return False
        latch.enter()
        descriptor = anchor.open_exclusive(filename, mode=0o600)
        created = os.fstat(descriptor)
        if not stat.S_ISREG(created.st_mode):
            raise ContractError("exclusive output is not a regular file")
        _write_all(descriptor, payload)
        os.fsync(descriptor)
        os.lseek(descriptor, 0, os.SEEK_SET)
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        if b"".join(chunks) != payload:
            raise ContractError("exclusive output readback differs")
        final = anchor.stat_child(filename)
        if (
            final is None
            or (final.st_dev, final.st_ino) != (created.st_dev, created.st_ino)
            or final.st_size != len(payload)
        ):
            raise ContractError("exclusive output inode or size differs")
        os.close(descriptor)
        descriptor = -1
        anchor.fsync()
        anchor.assert_path_identity()
        return True
    except BaseException as exc:
        close_error: BaseException | None = None
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException as observed_close_error:
                close_error = observed_close_error
            descriptor = -1
        if latch.entered:
            raise PartialOutputError(
                "UNKNOWN_OR_PARTIAL: local output intent was entered; do not retry"
            ) from (close_error or exc)
        raise


def publish_canonical_file_exclusive(
    builder: Any,
    directory: Path,
    filename: str,
    payload: bytes,
    latch: MutationLatch,
) -> Path:
    absolute = directory.absolute()
    try:
        with builder._open_directory_anchor(
            absolute.parent, allow_child_mutation=True
        ) as root_anchor:
            with _open_child_anchor(
                builder, root_anchor, absolute.name, allow_child_mutation=True
            ) as child_anchor:
                _write_with_anchor_exclusive(child_anchor, filename, payload, latch)
                child_anchor.assert_path_identity()
                root_anchor.assert_path_identity()
        return absolute / filename
    except BaseException as exc:
        if latch.entered and not isinstance(exc, PartialOutputError):
            raise PartialOutputError(
                "UNKNOWN_OR_PARTIAL: anchored publication entered mutation; do not retry"
            ) from exc
        raise


def prepare_plan_exclusive(
    builder: Any, output_root: Path, plan: Mapping[str, Any]
) -> tuple[Path, bool]:
    if plan.get("cpu_sets_resolved") is not True:
        raise ContractError("prepare requires reviewed exact CPU assignments")
    plan_payload = canonical_json_bytes(plan)
    plan_sha = sha256_bytes(plan_payload)
    directory_name = f"parallel-plan-{plan_sha}"
    master_name = f"parallel-plan-{plan_sha}.json"
    expected: dict[str, bytes] = {master_name: plan_payload}
    for item in plan["jobs"]:
        payload = canonical_json_bytes(item["record"])
        if sha256_bytes(payload) != item["job_plan_sha256"]:
            raise ContractError("prepared job bytes differ from their plan identity")
        expected[item["relative_path"]] = payload
    genesis = genesis_receipt(plan)
    genesis_payload = canonical_json_bytes(genesis)
    genesis_sha = sha256_bytes(genesis_payload)
    expected[f"wave-00-genesis-{genesis_sha}.json"] = genesis_payload
    if len(expected) != 26:
        raise ContractError(
            "prepared plan is not the exact 24-job, master, and wave-0 receipt closure"
        )
    latch = MutationLatch()
    plan_directory = output_root.absolute() / directory_name
    created_directory = False
    try:
        with builder._open_directory_anchor(
            output_root.absolute(), allow_child_mutation=True
        ) as root_anchor:
            observed = root_anchor.stat_child(directory_name)
            if observed is None:
                latch.enter()
                root_anchor.mkdir_child(directory_name, mode=0o700)
                created_directory = True
                root_anchor.fsync()
                observed = root_anchor.stat_child(directory_name)
                if observed is None or not stat.S_ISDIR(observed.st_mode):
                    raise ContractError("prepared plan directory was not created safely")
            elif stat.S_ISLNK(observed.st_mode) or not stat.S_ISDIR(observed.st_mode):
                raise ContractError("prepared plan target conflicts with a non-directory")
            with _open_child_anchor(
                builder,
                root_anchor,
                directory_name,
                allow_child_mutation=True,
            ) as plan_anchor:
                if (observed.st_dev, observed.st_ino) != plan_anchor.identity:
                    raise ContractError("prepared plan directory identity differs")
                names = plan_anchor.list_regular_names()
                if names:
                    if names != set(expected):
                        raise ContractError("existing plan directory is not the exact closure")
                    for name, payload in expected.items():
                        if plan_anchor.read_regular(name) != payload:
                            raise ContractError("existing prepared plan bytes conflict")
                    plan_anchor.assert_path_identity()
                    root_anchor.assert_path_identity()
                    return plan_directory / master_name, False
                if not created_directory:
                    raise ContractError(
                        "existing empty plan directory may be a preserved partial state"
                    )
                for name, payload in expected.items():
                    _write_with_anchor_exclusive(plan_anchor, name, payload, latch)
                if plan_anchor.list_regular_names() != set(expected):
                    raise ContractError("prepared plan final closure differs")
                for name, payload in expected.items():
                    if plan_anchor.read_regular(name) != payload:
                        raise ContractError("prepared plan final bytes differ")
                plan_anchor.assert_path_identity()
            root_anchor.assert_path_identity()
            return plan_directory / master_name, True
    except BaseException as exc:
        if latch.entered and not isinstance(exc, PartialOutputError):
            raise PartialOutputError(
                "UNKNOWN_OR_PARTIAL: plan preparation entered mutation; do not retry"
            ) from exc
        raise


def read_canonical_json(path: Path) -> tuple[Mapping[str, Any], bytes]:
    payload = stable_regular_bytes(path)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("JSON input is invalid") from exc
    if not isinstance(value, Mapping) or canonical_json_bytes(value) != payload:
        raise ContractError("JSON input is not canonical")
    return value, payload


def publish_worker_result(
    builder: Any, result_directory: Path, record: Mapping[str, Any]
) -> tuple[Path, bool]:
    payload = canonical_json_bytes(record)
    result_sha = sha256_bytes(payload)
    filename = f"{result_sha}.json"
    latch = MutationLatch()
    absolute = result_directory.absolute()
    try:
        with builder._open_directory_anchor(
            absolute.parent, allow_child_mutation=True
        ) as root_anchor:
            with _open_child_anchor(
                builder,
                root_anchor,
                absolute.name,
                allow_child_mutation=True,
            ) as result_anchor:
                created = _write_with_anchor_exclusive(result_anchor, filename, payload, latch)
                result_anchor.assert_path_identity()
                root_anchor.assert_path_identity()
        return absolute / filename, created
    except BaseException as exc:
        if latch.entered and not isinstance(exc, PartialOutputError):
            raise PartialOutputError(
                "UNKNOWN_OR_PARTIAL: worker result publication entered mutation; do not retry"
            ) from exc
        raise


def _result_jobs_for(
    plan: Mapping[str, Any], *, mode: str, layer: str
) -> dict[str, Mapping[str, Any]]:
    selected: dict[str, Mapping[str, Any]] = {}
    for item in plan["jobs"]:
        record = item["record"]
        if record["artifact_mode"] == mode and record["layer"] == layer:
            job_sha = item["job_plan_sha256"]
            if job_sha in selected:
                raise ContractError("parallel plan contains a duplicate job identity")
            selected[job_sha] = record
    if len(selected) != 6:
        raise ContractError("parallel plan does not contain exactly six layer jobs")
    return selected


def collect_exact_result_shards_and_files(
    builder: Any,
    result_directory: Path,
    plan: Mapping[str, Any],
    context: DependenceContext,
    *,
    mode: str,
    layer: str,
) -> tuple[tuple[Any, ...], tuple[str, ...]]:
    expected_jobs = _result_jobs_for(plan, mode=mode, layer=layer)
    by_job: dict[str, Any] = {}
    file_sha_by_job: dict[str, str] = {}
    absolute = result_directory.absolute()
    with builder._open_directory_anchor(absolute.parent) as root_anchor:
        with _open_child_anchor(
            builder, root_anchor, absolute.name, allow_child_mutation=False
        ) as anchor:
            names = anchor.list_regular_names()
            if len(names) != 6 or any(
                len(name) != 69 or not name.endswith(".json") for name in names
            ):
                raise ContractError("result directory is not an exact six-file closure")
            for name in sorted(names):
                payload = anchor.read_regular(name)
                if name != f"{sha256_bytes(payload)}.json":
                    raise ContractError("worker result filename is not content-addressed")
                try:
                    record = json.loads(payload)
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise ContractError("worker result is invalid JSON") from exc
                if not isinstance(record, Mapping) or canonical_json_bytes(record) != payload:
                    raise ContractError("worker result is not canonical JSON")
                job_sha = record.get("job_plan_sha256")
                if job_sha not in expected_jobs or job_sha in by_job:
                    raise ContractError("worker result is unexpected or duplicates a job")
                by_job[job_sha] = deserialize_result_shard(
                    builder, record, expected_jobs[job_sha], job_sha, context
                )
                file_sha_by_job[job_sha] = sha256_bytes(payload)
            anchor.assert_path_identity()
            root_anchor.assert_path_identity()
    if set(by_job) != set(expected_jobs):
        raise ContractError("worker result closure is missing an expected job")
    ordered = sorted(by_job.values(), key=lambda shard: shard.shard_index)
    if [shard.shard_index for shard in ordered] != list(range(6)):
        raise ContractError("worker result shard indices are not the exact partition")
    ordered_file_sha = tuple(
        file_sha_by_job[
            next(
                job_sha
                for job_sha, job in expected_jobs.items()
                if job["target_shard"]["shard_index"] == shard.shard_index
            )
        ]
        for shard in ordered
    )
    return tuple(ordered), ordered_file_sha


def collect_exact_result_shards(
    builder: Any,
    result_directory: Path,
    plan: Mapping[str, Any],
    context: DependenceContext,
    *,
    mode: str,
    layer: str,
) -> tuple[Any, ...]:
    shards, _file_sha = collect_exact_result_shards_and_files(
        builder,
        result_directory,
        plan,
        context,
        mode=mode,
        layer=layer,
    )
    return shards


def merge_layer_shards(
    builder: Any,
    context: DependenceContext,
    shards: Sequence[Any],
    config: Mapping[str, Any],
    *,
    layer: str,
) -> tuple[Any, Mapping[str, Any]]:
    kwargs: dict[str, Any] = {
        "layer": layer,
        "upstream_identity_sha256": context.upstream[layer],
        "k": config["graph_policy"]["layer_k"],
    }
    if layer == "granger":
        kwargs["granger_alpha"] = config["graph_policy"]["granger_alpha"]
    return builder.merge_dependence_row_shards(
        context.detector_ids, context.candidates, shards, **kwargs
    )


def serialize_canonical_csr(builder: Any, matrix: Any) -> dict[str, Any]:
    value = matrix.tocsr(copy=True)
    value.sum_duplicates()
    value.sort_indices()
    value.eliminate_zeros()
    if not value.has_canonical_format or not value.has_sorted_indices:
        raise ContractError("merged adjacency is not canonical CSR")
    return {
        "contract": "stage2_parallel_canonical_csr_v1",
        "shape": [int(value.shape[0]), int(value.shape[1])],
        "indptr": [int(item) for item in value.indptr],
        "indices": [int(item) for item in value.indices],
        "data_float64_hex": [float(item).hex() for item in value.data],
        "adjacency_sha256": builder.sparse_matrix_sha256(value),
    }


def deserialize_canonical_csr(builder: Any, record: Mapping[str, Any]) -> Any:
    exact_keys(
        record,
        {
            "contract",
            "shape",
            "indptr",
            "indices",
            "data_float64_hex",
            "adjacency_sha256",
        },
        "canonical CSR receipt",
    )
    if record["contract"] != "stage2_parallel_canonical_csr_v1":
        raise ContractError("canonical CSR contract differs")
    shape = record["shape"]
    indptr = record["indptr"]
    indices = record["indices"]
    data_hex = record["data_float64_hex"]
    if (
        not isinstance(shape, list)
        or len(shape) != 2
        or any(type(item) is not int or item < 1 for item in shape)
        or shape[0] != shape[1]
        or not isinstance(indptr, list)
        or len(indptr) != shape[0] + 1
        or any(type(item) is not int or item < 0 for item in indptr)
        or not isinstance(indices, list)
        or any(type(item) is not int or not 0 <= item < shape[1] for item in indices)
        or not isinstance(data_hex, list)
        or len(indices) != len(data_hex)
    ):
        raise ContractError("canonical CSR field types or axes differ")
    data: list[float] = []
    for raw in data_hex:
        if not isinstance(raw, str):
            raise ContractError("canonical CSR data hex type differs")
        try:
            value = float.fromhex(raw)
        except ValueError as exc:
            raise ContractError("canonical CSR data hex is invalid") from exc
        if not math.isfinite(value) or value <= 0.0 or value.hex() != raw:
            raise ContractError("canonical CSR data hex is non-canonical")
        data.append(value)
    import scipy.sparse as sparse

    matrix = sparse.csr_matrix(
        (
            np.asarray(data, dtype=np.float64),
            np.asarray(indices, dtype=np.int64),
            np.asarray(indptr, dtype=np.int64),
        ),
        shape=tuple(shape),
    )
    if not matrix.has_canonical_format or not matrix.has_sorted_indices:
        raise ContractError("receipt CSR storage is not canonical")
    if builder.sparse_matrix_sha256(matrix) != require_sha256(
        record["adjacency_sha256"], "receipt adjacency SHA-256"
    ):
        raise ContractError("receipt CSR bytes differ from their identity")
    return matrix


def make_completion_receipt(
    builder: Any,
    plan: Mapping[str, Any],
    *,
    wave_index: int,
    worker_result_file_sha256: Sequence[str],
    adjacency: Any,
    audit: Mapping[str, Any],
) -> dict[str, Any]:
    if type(wave_index) is not int or not 0 <= wave_index < 4:
        raise ContractError("completion wave index is invalid")
    wave = plan["waves"][wave_index]
    if len(worker_result_file_sha256) != 6:
        raise ContractError("completion receipt requires exactly six worker files")
    file_sha = [
        require_sha256(item, "worker-result file SHA-256") for item in worker_result_file_sha256
    ]
    receipt = {
        "contract": COMPLETION_RECEIPT_CONTRACT,
        "parallel_plan_sha256": canonical_sha256(plan),
        "cpu_evidence": _validate_cpu_evidence(plan["cpu_evidence"]),
        "completed_wave_index": wave_index,
        "artifact_mode": wave["artifact_mode"],
        "layer": wave["layer"],
        "exact_job_plan_sha256": list(wave["job_plan_sha256"]),
        "ordered_worker_result_file_sha256": file_sha,
        "merged_adjacency": serialize_canonical_csr(builder, adjacency),
        "merge_audit": dict(audit),
        "global_bh_performed": wave["layer"] == "granger",
        "released_next_wave_index": wave_index + 1 if wave_index < 3 else None,
    }
    # Canonical encoding is part of the receipt contract.
    canonical_json_bytes(receipt)
    return receipt


def validate_completion_receipt(
    builder: Any,
    receipt: Mapping[str, Any],
    plan: Mapping[str, Any],
    *,
    expected_wave_index: int,
) -> Any:
    exact_keys(
        receipt,
        {
            "contract",
            "parallel_plan_sha256",
            "cpu_evidence",
            "completed_wave_index",
            "artifact_mode",
            "layer",
            "exact_job_plan_sha256",
            "ordered_worker_result_file_sha256",
            "merged_adjacency",
            "merge_audit",
            "global_bh_performed",
            "released_next_wave_index",
        },
        "wave completion receipt",
    )
    if type(expected_wave_index) is not int or not 0 <= expected_wave_index < 4:
        raise ContractError("completion receipt wave index is outside the fixed range")
    wave = plan["waves"][expected_wave_index]
    expected_pairs = {
        "contract": COMPLETION_RECEIPT_CONTRACT,
        "parallel_plan_sha256": canonical_sha256(plan),
        "cpu_evidence": _validate_cpu_evidence(plan["cpu_evidence"]),
        "completed_wave_index": expected_wave_index,
        "artifact_mode": wave["artifact_mode"],
        "layer": wave["layer"],
        "exact_job_plan_sha256": wave["job_plan_sha256"],
        "global_bh_performed": wave["layer"] == "granger",
        "released_next_wave_index": (expected_wave_index + 1 if expected_wave_index < 3 else None),
    }
    for key, expected in expected_pairs.items():
        if receipt.get(key) != expected:
            raise ContractError(f"completion receipt {key} differs")
    file_sha = receipt["ordered_worker_result_file_sha256"]
    if not isinstance(file_sha, list) or len(file_sha) != 6:
        raise ContractError("completion receipt worker-file closure differs")
    for digest in file_sha:
        require_sha256(digest, "completion worker-file SHA-256")
    audit = receipt["merge_audit"]
    if not isinstance(audit, Mapping):
        raise ContractError("completion receipt merge audit is invalid")
    merge_identity = require_sha256(audit.get("merge_identity_sha256"), "completion merge identity")
    unsigned_audit = dict(audit)
    del unsigned_audit["merge_identity_sha256"]
    if canonical_sha256(unsigned_audit) != merge_identity:
        raise ContractError("completion merge audit identity differs")
    adjacency = deserialize_canonical_csr(builder, receipt["merged_adjacency"])
    if audit.get("adjacency_sha256") != builder.sparse_matrix_sha256(adjacency):
        raise ContractError("completion merge audit and CSR identity differ")
    if wave["layer"] == "granger" and not str(audit.get("multiple_testing", "")).startswith(
        "benjamini_hochberg_global"
    ):
        raise ContractError("Granger completion lacks one global BH audit")
    return adjacency


def validate_worker_eligibility(
    builder: Any,
    job: Mapping[str, Any],
    plan: Mapping[str, Any],
    receipt_path: Path,
) -> None:
    receipt, payload = read_canonical_json(receipt_path)
    receipt_digest = sha256_bytes(payload)
    if receipt_path.name not in {
        f"wave-00-genesis-{receipt_digest}.json",
        f"{receipt_digest}.json",
    }:
        raise ContractError("eligibility receipt filename is not content-addressed")
    wave_index = job["wave_index"]
    eligibility = job["eligibility"]
    if wave_index == 0:
        expected = genesis_receipt(plan)
        if (
            receipt_path.name != f"wave-00-genesis-{receipt_digest}.json"
            or receipt != expected
            or eligibility
            != {
                "receipt_contract": GENESIS_RECEIPT_CONTRACT,
                "required_completed_wave_index": None,
            }
        ):
            raise ContractError("wave-0 genesis eligibility differs")
        return
    if eligibility != {
        "receipt_contract": COMPLETION_RECEIPT_CONTRACT,
        "required_completed_wave_index": wave_index - 1,
    }:
        raise ContractError("later-wave eligibility contract differs")
    validate_completion_receipt(builder, receipt, plan, expected_wave_index=wave_index - 1)
    directory = receipt_path.absolute().parent
    with builder._open_directory_anchor(directory.parent) as root_anchor:
        with _open_child_anchor(
            builder, root_anchor, directory.name, allow_child_mutation=False
        ) as receipt_anchor:
            complete = _read_receipts_from_anchor(builder, receipt_anchor, plan)
            if set(complete) != set(range(wave_index)):
                raise ContractError("eligibility receipt directory is not the exact prefix closure")
            expected_receipt, expected_digest = complete[wave_index - 1]
            if expected_receipt != receipt or expected_digest != sha256_bytes(payload):
                raise ContractError("eligibility receipt differs from its anchored prefix")
            receipt_anchor.assert_path_identity()
            root_anchor.assert_path_identity()


def _read_receipts_from_anchor(
    builder: Any, anchor: Any, plan: Mapping[str, Any]
) -> dict[int, tuple[Mapping[str, Any], str]]:
    result: dict[int, tuple[Mapping[str, Any], str]] = {}
    for name in sorted(anchor.list_regular_names()):
        if len(name) != 69 or not name.endswith(".json"):
            raise ContractError("completion receipt directory contains an extra entry")
        payload = anchor.read_regular(name)
        digest = sha256_bytes(payload)
        if name != f"{digest}.json":
            raise ContractError("completion receipt filename is not content-addressed")
        try:
            receipt = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractError("completion receipt is invalid JSON") from exc
        if not isinstance(receipt, Mapping) or canonical_json_bytes(receipt) != payload:
            raise ContractError("completion receipt is not canonical JSON")
        wave_index = receipt.get("completed_wave_index")
        if type(wave_index) is not int or wave_index in result:
            raise ContractError("completion receipt wave identity is invalid or duplicate")
        validate_completion_receipt(builder, receipt, plan, expected_wave_index=wave_index)
        result[wave_index] = (receipt, digest)
    return result


def publish_completion_receipt_exclusive(
    builder: Any,
    receipt_directory: Path,
    plan: Mapping[str, Any],
    receipt: Mapping[str, Any],
) -> tuple[Path, bool]:
    payload = canonical_json_bytes(receipt)
    digest = sha256_bytes(payload)
    filename = f"{digest}.json"
    wave_index = receipt["completed_wave_index"]
    latch = MutationLatch()
    absolute = receipt_directory.absolute()
    try:
        with builder._open_directory_anchor(
            absolute.parent, allow_child_mutation=True
        ) as root_anchor:
            with _open_child_anchor(
                builder,
                root_anchor,
                absolute.name,
                allow_child_mutation=True,
            ) as receipt_anchor:
                existing = _read_receipts_from_anchor(builder, receipt_anchor, plan)
                if set(existing) == set(range(wave_index + 1)):
                    current = existing[wave_index]
                    if current[0] != receipt or current[1] != digest:
                        raise ContractError("existing wave completion receipt conflicts")
                    return absolute / filename, False
                if set(existing) != set(range(wave_index)):
                    raise ContractError(
                        "completion receipt directory is not the exact predecessor closure"
                    )
                created = _write_with_anchor_exclusive(receipt_anchor, filename, payload, latch)
                final = _read_receipts_from_anchor(builder, receipt_anchor, plan)
                if set(final) != set(range(wave_index + 1)):
                    raise ContractError("completion receipt final closure differs")
                receipt_anchor.assert_path_identity()
                root_anchor.assert_path_identity()
                return absolute / filename, created
    except BaseException as exc:
        if latch.entered and not isinstance(exc, PartialOutputError):
            raise PartialOutputError(
                "UNKNOWN_OR_PARTIAL: completion receipt mutation began; do not retry"
            ) from exc
        raise


def collect_complete_wave_receipts(
    builder: Any, receipt_directory: Path, plan: Mapping[str, Any]
) -> dict[int, tuple[Mapping[str, Any], Any]]:
    absolute = receipt_directory.absolute()
    with builder._open_directory_anchor(absolute.parent) as root_anchor:
        with _open_child_anchor(
            builder, root_anchor, absolute.name, allow_child_mutation=False
        ) as receipt_anchor:
            raw = _read_receipts_from_anchor(builder, receipt_anchor, plan)
            if set(raw) != set(range(4)):
                raise ContractError("final merge requires the exact four-wave receipt closure")
            result = {
                index: (
                    receipt,
                    deserialize_canonical_csr(builder, receipt["merged_adjacency"]),
                )
                for index, (receipt, _digest) in raw.items()
            }
            receipt_anchor.assert_path_identity()
            root_anchor.assert_path_identity()
            return result


def _same_candidates(left: Sequence[np.ndarray], right: Sequence[np.ndarray]) -> bool:
    return len(left) == len(right) and all(
        np.array_equal(np.asarray(a), np.asarray(b)) for a, b in zip(left, right, strict=True)
    )


def build_artifact_with_merged_dependence(
    builder: Any,
    boundary: Any,
    config: Mapping[str, Any],
    context: DependenceContext,
    mi: Any,
    granger: Any,
    granger_audit: Mapping[str, Any],
) -> Mapping[str, Any]:
    original_mi = builder.mutual_information_graph
    original_granger = builder.granger_graph

    def reviewed_mi(
        signal: np.ndarray,
        detector_ids: np.ndarray,
        candidates: Sequence[np.ndarray],
        *,
        neighbors: int,
        k: int,
        random_state: int = 0,
        shard_count: int = 1,
    ) -> Any:
        if (
            not np.array_equal(signal, context.fit_signal)
            or not np.array_equal(detector_ids, context.detector_ids)
            or not _same_candidates(candidates, context.candidates)
            or neighbors != config["graph_policy"]["mi_neighbors"]
            or k != config["graph_policy"]["layer_k"]
            or random_state != 0
            or shard_count != 6
        ):
            raise ContractError("builder MI callback differs from reviewed merged inputs")
        return mi.copy()

    def reviewed_granger(
        signal: np.ndarray,
        detector_ids: np.ndarray,
        candidates: Sequence[np.ndarray],
        *,
        lag: int,
        alpha: float,
        k: int | None = None,
        shard_count: int = 1,
    ) -> tuple[Any, Mapping[str, Any]]:
        if (
            not np.array_equal(signal, context.fit_signal)
            or not np.array_equal(detector_ids, context.detector_ids)
            or not _same_candidates(candidates, context.candidates)
            or lag != config["graph_policy"]["granger_lag"]
            or alpha != config["graph_policy"]["granger_alpha"]
            or k != config["graph_policy"]["layer_k"]
            or shard_count != 6
        ):
            raise ContractError("builder Granger callback differs from reviewed merged inputs")
        return granger.copy(), dict(granger_audit)

    builder.mutual_information_graph = reviewed_mi
    builder.granger_graph = reviewed_granger
    try:
        artifact = builder.build_graph_artifact(
            boundary,
            mode=context.mode,
            graph_policy=builder.GraphPolicy(**dict(config["graph_policy"])),
            physical_policy=builder.PhysicalPolicy(**dict(config["physical_policy"])),
        )
    finally:
        builder.mutual_information_graph = original_mi
        builder.granger_graph = original_granger
    if builder.sparse_matrix_sha256(artifact["W_mi"]) != builder.sparse_matrix_sha256(
        mi
    ) or builder.sparse_matrix_sha256(artifact["W_gran"]) != builder.sparse_matrix_sha256(granger):
        raise ContractError("final artifact dependence layers differ from exact merge")
    builder.validate_graph_artifact(artifact)
    return artifact


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--prepare", action="store_true")
    actions.add_argument("--run-worker", action="store_true")
    actions.add_argument("--complete-wave", action="store_true")
    actions.add_argument("--merge", action="store_true")
    parser.add_argument("--input-directory", type=Path, required=True)
    parser.add_argument("--expected-input-manifest-sha256", required=True)
    parser.add_argument("--config", type=Path, default=Path(DEFAULT_CONFIG))
    parser.add_argument("--expected-config-sha256")
    parser.add_argument("--expected-self-sha256")
    parser.add_argument(
        "--runtime-profile",
        choices=("local_synthetic_review", "hpc_formal"),
        default="hpc_formal",
    )
    parser.add_argument("--cpu-assignment", type=Path)
    parser.add_argument("--expected-cpu-assignment-sha256")
    parser.add_argument("--plan-output-root", type=Path)
    parser.add_argument("--job-plan", type=Path)
    parser.add_argument("--expected-job-plan-sha256")
    parser.add_argument("--result-directory", type=Path)
    parser.add_argument("--eligibility-receipt", type=Path)
    parser.add_argument("--receipt-directory", type=Path)
    parser.add_argument("--artifact-output-directory", type=Path)
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--wave-index", type=int, choices=range(4))
    return parser


def _require_explicit_identity_args(args: argparse.Namespace) -> None:
    if (
        args.expected_self_sha256 is None
        or args.expected_config_sha256 is None
        or args.cpu_assignment is None
        or args.expected_cpu_assignment_sha256 is None
    ):
        raise ContractError(
            "actions require expected self/config and reviewed CPU-assignment identities"
        )


def _require_sealed_attestation(
    config: Mapping[str, Any],
    *,
    profile_name: str,
    self_sha256: str,
    config_sha256: str,
) -> Mapping[str, Any]:
    attestation = globals().get("SEALED_BOOTSTRAP_ATTESTATION")
    expected_keys = {
        "contract",
        "bootstrap_sha256",
        "parallel_script_sha256",
        "config_sha256",
        "runtime_profile",
        "python_executable_sha256",
        "distribution_record_sha256",
        "native_runtime_files",
    }
    if not isinstance(attestation, Mapping) or set(attestation) != expected_keys:
        raise ContractError("explicit action requires the sealed isolated bootstrap")
    profile = config["runtime_profiles"][profile_name]
    expected_records = {
        name: pin["record_sha256"] for name, pin in sorted(profile["distributions"].items())
    }
    if (
        attestation["contract"] != "stage2_parallel_sealed_bootstrap_attestation_v1"
        or attestation["parallel_script_sha256"] != self_sha256
        or attestation["config_sha256"] != config_sha256
        or attestation["runtime_profile"] != profile_name
        or attestation["python_executable_sha256"] != profile["python_executable_sha256"]
        or attestation["distribution_record_sha256"] != expected_records
        or attestation["native_runtime_files"]
        != dict(sorted(profile["native_runtime_files"].items()))
    ):
        raise ContractError("sealed bootstrap attestation differs")
    require_sha256(attestation["bootstrap_sha256"], "bootstrap SHA-256")
    return attestation


def _emit(value: Mapping[str, Any], *, mutation_entered: bool = False) -> None:
    try:
        sys.stdout.buffer.write(canonical_json_bytes(value))
        sys.stdout.buffer.flush()
    except BaseException as exc:
        if mutation_entered:
            raise PartialOutputError(
                "UNKNOWN_OR_PARTIAL: output was published before reporting failed; do not retry"
            ) from exc
        raise


def _load_static(args: argparse.Namespace) -> tuple[Any, ...]:
    script_path = Path(__file__).absolute()
    repo_root = script_path.parents[2]
    verify_repository(repo_root)
    self_sha = sha256_bytes(stable_regular_bytes(script_path))
    if args.expected_self_sha256 is not None:
        verify_self(script_path, args.expected_self_sha256)
    config_path = args.config if args.config.is_absolute() else repo_root / args.config
    config, config_sha = load_config(config_path, args.expected_config_sha256)
    builder = load_reviewed_builder(repo_root, config)
    manifest = load_static_manifest(
        builder, args.input_directory, args.expected_input_manifest_sha256
    )
    return builder, manifest, config, config_sha, self_sha


def _load_all(args: argparse.Namespace) -> tuple[Any, ...]:
    builder, _manifest, config, config_sha, self_sha = _load_static(args)
    profile = config["runtime_profiles"][args.runtime_profile]
    if profile["scientific_use"] is not True:
        raise ContractError("local synthetic runtime profile cannot run formal actions")
    runtime = verify_runtime(config, args.runtime_profile)
    attestation = _require_sealed_attestation(
        config,
        profile_name=args.runtime_profile,
        self_sha256=self_sha,
        config_sha256=config_sha,
    )
    cpu_assignments, cpu_evidence = load_cpu_assignments(
        builder,
        args.cpu_assignment,
        args.expected_cpu_assignment_sha256,
        cpus_per_worker=config["scheduling"]["cpus_per_worker"],
    )
    boundary = load_verified_boundary(
        builder, args.input_directory, args.expected_input_manifest_sha256
    )
    runtime = {**runtime, "sealed_bootstrap_attestation": dict(attestation)}
    plan, contexts = make_parallel_plan(
        builder,
        boundary,
        config,
        parallel_script_sha256=self_sha,
        config_sha256=config_sha,
        runtime=runtime,
        cpu_assignments=cpu_assignments,
        cpu_evidence=cpu_evidence,
    )
    return (
        builder,
        boundary,
        config,
        config_sha,
        self_sha,
        runtime,
        plan,
        contexts,
        cpu_evidence,
    )


def _read_job_for_worker(
    args: argparse.Namespace, plan: Mapping[str, Any]
) -> tuple[Mapping[str, Any], str]:
    if args.job_plan is None or args.expected_job_plan_sha256 is None:
        raise ContractError("worker requires its exact job-plan identity")
    job_record, job_payload = read_canonical_json(args.job_plan)
    expected_job_sha = require_sha256(args.expected_job_plan_sha256, "expected job-plan SHA-256")
    if sha256_bytes(job_payload) != expected_job_sha:
        raise ContractError("job-plan file SHA-256 differs")
    validate_job_against_plan(job_record, expected_job_sha, plan)
    return job_record, expected_job_sha


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    explicit = args.prepare or args.run_worker or args.complete_wave or args.merge
    if not explicit:
        builder, manifest, config, config_sha, self_sha = _load_static(args)
        detector_count = manifest["detector_contract"]["count"]
        base_size, extra = divmod(detector_count, config["shard_count"])
        static_plan = {
            "contract": CONTRACT,
            "parallel_script_sha256": self_sha,
            "builder_sha256": BUILDER_SHA256,
            "config_sha256": config_sha,
            "training_graph_input_manifest_sha256": args.expected_input_manifest_sha256,
            "training_graph_input_manifest_payload_sha256": manifest["manifest_payload_sha256"],
            "shard_count": config["shard_count"],
            "wave_order": list(config["scheduling"]["wave_order"]),
            "nodes": list(NODES),
            "detector_count": detector_count,
            "target_partition_sizes": [
                base_size + (1 if index < extra else 0) for index in range(config["shard_count"])
            ],
            "target_detector_ids_status": "deferred_to_explicit_hpc_prepare",
            "numeric_arrays_loaded": False,
            "physical_layers_computed": False,
            "pearson_candidates_computed": False,
            "dependence_upstream_computed": False,
        }
        _emit(
            {
                "contract": CONTRACT,
                "action": "read_only_static_plan",
                "static_plan_sha256": canonical_sha256(static_plan),
                "job_count": 24,
                "wave_count": 4,
                "node007_used": False,
                "remote_connection_performed": False,
                "remote_write_performed": False,
                "launch_performed": False,
                "dependence_row_computation_performed": False,
                "static_plan": static_plan,
            }
        )
        return 0

    _require_explicit_identity_args(args)
    # Host/thread/affinity admission precedes boundary array loading and every
    # numerical graph operation.  The job is lineage-validated again below.
    if args.run_worker:
        if args.job_plan is None:
            raise ContractError("worker requires its job plan before host admission")
        early_job, _early_payload = read_canonical_json(args.job_plan)
        verify_worker_host_environment(early_job)
    (
        builder,
        boundary,
        config,
        _config_sha,
        _self_sha,
        _runtime,
        plan,
        contexts,
        cpu_evidence,
    ) = _load_all(args)
    plan_sha = canonical_sha256(plan)
    if args.prepare:
        if args.plan_output_root is None:
            raise ContractError("prepare requires a plan-output root")
        path, created = prepare_plan_exclusive(builder, args.plan_output_root, plan)
        _emit(
            {
                "contract": CONTRACT,
                "action": "prepare_local_plan_and_release_wave_zero",
                "parallel_plan_sha256": plan_sha,
                "cpu_evidence": cpu_evidence,
                "path": str(path),
                "created": created,
                "released_wave_indices": [0],
                "remote_connection_performed": False,
                "launch_performed": False,
            },
            mutation_entered=created,
        )
        return 0

    if args.run_worker:
        if args.result_directory is None or args.eligibility_receipt is None:
            raise ContractError("worker requires result directory and eligibility receipt")
        job_record, expected_job_sha = _read_job_for_worker(args, plan)
        validate_worker_eligibility(builder, job_record, plan, args.eligibility_receipt)
        context = contexts[job_record["artifact_mode"]]
        result, result_sha = compute_worker_result(builder, job_record, expected_job_sha, context)
        path, created = publish_worker_result(builder, args.result_directory, result)
        _emit(
            {
                "contract": CONTRACT,
                "action": "run_exact_target_worker",
                "job_plan_sha256": expected_job_sha,
                "worker_result_sha256": result_sha,
                "path": str(path),
                "created": created,
                "global_bh_performed": False,
                "remote_connection_performed": False,
                "launch_performed": False,
            },
            mutation_entered=created,
        )
        return 0

    if args.complete_wave:
        if (
            args.wave_index is None
            or args.result_directory is None
            or args.receipt_directory is None
            or args.eligibility_receipt is None
        ):
            raise ContractError("complete-wave arguments are incomplete")
        wave = plan["waves"][args.wave_index]
        first_job_sha = wave["job_plan_sha256"][0]
        first_job = next(
            item["record"] for item in plan["jobs"] if item["job_plan_sha256"] == first_job_sha
        )
        validate_worker_eligibility(builder, first_job, plan, args.eligibility_receipt)
        context = contexts[wave["artifact_mode"]]
        shards, result_file_sha = collect_exact_result_shards_and_files(
            builder,
            args.result_directory,
            plan,
            context,
            mode=wave["artifact_mode"],
            layer=wave["layer"],
        )
        adjacency, audit = merge_layer_shards(builder, context, shards, config, layer=wave["layer"])
        receipt = make_completion_receipt(
            builder,
            plan,
            wave_index=args.wave_index,
            worker_result_file_sha256=result_file_sha,
            adjacency=adjacency,
            audit=audit,
        )
        path, created = publish_completion_receipt_exclusive(
            builder, args.receipt_directory, plan, receipt
        )
        _emit(
            {
                "contract": CONTRACT,
                "action": "complete_exact_wave",
                "parallel_plan_sha256": plan_sha,
                "wave_index": args.wave_index,
                "completion_receipt_sha256": canonical_sha256(receipt),
                "path": str(path),
                "created": created,
                "global_bh_performed": wave["layer"] == "granger",
                "released_next_wave_index": receipt["released_next_wave_index"],
                "remote_connection_performed": False,
                "launch_performed": False,
            },
            mutation_entered=created,
        )
        return 0

    if (
        args.mode is None
        or args.receipt_directory is None
        or args.artifact_output_directory is None
    ):
        raise ContractError("merge requires mode, receipt directory, and artifact output")
    context = contexts[args.mode]
    receipts = collect_complete_wave_receipts(builder, args.receipt_directory, plan)
    first_wave = 0 if args.mode == "deployment_all_train" else 2
    mi_receipt, mi = receipts[first_wave]
    granger_receipt, granger = receipts[first_wave + 1]
    if mi_receipt["layer"] != "mutual_information" or granger_receipt["layer"] != "granger":
        raise ContractError("mode completion receipts have the wrong layer order")
    artifact = build_artifact_with_merged_dependence(
        builder,
        boundary,
        config,
        context,
        mi,
        granger,
        granger_receipt["merge_audit"],
    )
    try:
        artifact_path = builder.publish_artifact_exclusive(args.artifact_output_directory, artifact)
        _emit(
            {
                "contract": CONTRACT,
                "action": "publish_artifact_from_four_completed_waves",
                "artifact_mode": args.mode,
                "parallel_plan_sha256": plan_sha,
                "artifact_fingerprint": artifact["meta"]["graph_fingerprint"],
                "artifact_path": str(artifact_path),
                "mi_adjacency_sha256": builder.sparse_matrix_sha256(mi),
                "granger_adjacency_sha256": builder.sparse_matrix_sha256(granger),
                "granger_global_bh_reused_from_completion_receipt": True,
                "remote_connection_performed": False,
                "launch_performed": False,
            },
            mutation_entered=True,
        )
    except BaseException as exc:
        if isinstance(exc, PartialOutputError):
            raise
        raise PartialOutputError(
            "UNKNOWN_OR_PARTIAL: artifact publication entered mutation; do not retry"
        ) from exc
    return 0


def _structured_error(status: str, exc: BaseException) -> bytes:
    return canonical_json_bytes(
        {
            "contract": CONTRACT,
            "status": status,
            "error_type": type(exc).__name__,
            "retry_authorized": False,
        }
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PartialOutputError as exc:
        sys.stderr.buffer.write(_structured_error("UNKNOWN_OR_PARTIAL", exc))
        raise SystemExit(3) from None
    except ContractError as exc:
        sys.stderr.buffer.write(_structured_error("BLOCKED", exc))
        raise SystemExit(2) from None
    except Exception as exc:  # fail closed for an unclassified pre-mutation dependency error
        sys.stderr.buffer.write(_structured_error("BLOCKED", ContractError(type(exc).__name__)))
        raise SystemExit(2) from None
