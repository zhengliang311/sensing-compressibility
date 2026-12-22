from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import pickle
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "revision" / "stage2_train_only_multilayer_parallel_v1.py"
CONFIG = REPO / "configs" / "stage2_train_only_multilayer_parallel_v1.json"
BUILDER = REPO / "scripts" / "revision" / "stage2_train_only_multilayer_v2.py"
EXPECTED_BUILDER_SHA256 = "a7b4f07dd4bf5f2c9e0a9cac020a1b8ff6579e7409758764fab4b77e405bac69"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def parallel_module():
    name = "stage2_parallel_v1_under_test"
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def reviewed(parallel_module):
    config, config_sha = parallel_module.load_config(CONFIG, file_sha256(CONFIG))
    runtime = parallel_module.verify_runtime(config)
    builder = parallel_module.load_reviewed_builder(REPO, config)
    return config, config_sha, runtime, builder


def synthetic_context(module, builder, mode: str, *, observations: int = 150):
    rng = np.random.default_rng(42017 if mode == "deployment_all_train" else 42018)
    ids = np.asarray([1101, 1103, 1107, 1111, 1117, 1123], dtype=np.int64)
    drivers = rng.normal(size=(observations, 3))
    signal = np.column_stack(
        (
            drivers[:, 0],
            0.75 * drivers[:, 0] + rng.normal(scale=0.20, size=observations),
            drivers[:, 1],
            0.65 * drivers[:, 1] + rng.normal(scale=0.25, size=observations),
            drivers[:, 2],
            np.roll(drivers[:, 0], 1) + rng.normal(scale=0.25, size=observations),
        )
    )
    signal = np.ascontiguousarray(signal, dtype=np.float64)
    candidates = tuple(
        np.asarray([index for index in range(ids.size) if index != target], dtype=np.int64)
        for target in range(ids.size)
    )
    candidate_sha = builder.canonical_sha256(
        {
            "ids": ids.tolist(),
            "candidates": [row.tolist() for row in candidates],
        }
    )
    upstream = {}
    plans = {}
    graph_policy = {
        "mi_neighbors": 5,
        "granger_lag": 2,
    }
    for layer in module.LAYERS:
        upstream[layer] = builder.dependence_upstream_identity(
            signal,
            ids,
            candidates,
            layer=layer,
            algorithm_policy=module._algorithm_policy(layer, graph_policy),
        )
        plans[layer] = builder.make_target_shards(
            ids,
            layer=layer,
            shard_count=6,
            upstream_identity_sha256=upstream[layer],
        )
    return module.DependenceContext(mode, ids, signal, candidates, candidate_sha, upstream, plans)


def synthetic_cpu_evidence(module, marker: str = "a"):
    assignments = {
        wave: {node: (2 * index,) for index, node in enumerate(module.NODES)} for wave in range(4)
    }
    unsigned = {
        "contract": module.CPU_EVIDENCE_CONTRACT,
        "cpu_assignment_sha256": marker * 64,
        "resource_snapshot_sha256": "b" * 64,
        "stage1_exclusion_sha256": "c" * 64,
        "resource_snapshot_captured_at_utc": "2026-09-09T00:00:00Z",
        "resource_snapshot_valid_until_utc": "2026-09-09T01:00:00Z",
        "stage1_exclusion_captured_at_utc": "2026-09-09T00:00:01Z",
        "stage1_exclusion_valid_until_utc": "2026-09-09T00:59:59Z",
        "stage1_active_set_identity_sha256": "d" * 64,
        "cpu_assignment_map_identity_sha256": module._cpu_assignment_map_identity(assignments),
        "cpus_per_worker": 1,
        "derivation": "first_sorted_available_cpu_after_stage1_reserved_exclusion",
    }
    return {**unsigned, "evidence_bundle_identity_sha256": module.canonical_sha256(unsigned)}


def write_cpu_evidence_bundle(
    module,
    directory: Path,
    *,
    inventory_marker: str = "e",
    load_hex: str = "0x1.0000000000000p+0",
    reserved_by_node=None,
    assigned_by_node=None,
    captured: str = "2026-09-09T00:00:00Z",
    valid_until: str = "2026-09-09T01:00:00Z",
):
    directory.mkdir()
    reserved_by_node = reserved_by_node or {}
    snapshot = {
        "contract": module.RESOURCE_SNAPSHOT_CONTRACT,
        "captured_at_utc": captured,
        "valid_until_utc": valid_until,
        "nodes": [
            {
                "node": node,
                "online": True,
                "logical_cpu_ids": [2 * index, 2 * index + 1],
                "available_cpu_ids": [2 * index, 2 * index + 1],
                "load1_float64_hex": load_hex,
                "process_inventory_sha256": inventory_marker * 64,
            }
            for index, node in enumerate(module.NODES)
        ],
    }
    snapshot_payload = module.canonical_json_bytes(snapshot)
    snapshot_sha = hashlib.sha256(snapshot_payload).hexdigest()
    exclusion_nodes = [
        {
            "node": node,
            "reserved_cpu_ids": list(reserved_by_node.get(node, ())),
            "active_stage1_process_identity_sha256": (
                [str(index + 1) * 64] if reserved_by_node.get(node) else []
            ),
        }
        for index, node in enumerate(module.NODES)
    ]
    active_set_identity = module.canonical_sha256(
        {"contract": "stage2_parallel_stage1_active_set_v1", "nodes": exclusion_nodes}
    )
    exclusion = {
        "contract": module.STAGE1_EXCLUSION_CONTRACT,
        "captured_at_utc": "2026-09-09T00:00:01Z",
        "valid_until_utc": "2026-09-09T00:59:59Z",
        "resource_snapshot_sha256": snapshot_sha,
        "active_stage1_set_identity_sha256": active_set_identity,
        "nodes": exclusion_nodes,
    }
    exclusion_payload = module.canonical_json_bytes(exclusion)
    exclusion_sha = hashlib.sha256(exclusion_payload).hexdigest()
    if assigned_by_node is None:
        assigned_by_node = {
            node: [
                min(
                    set(snapshot["nodes"][index]["available_cpu_ids"])
                    - set(reserved_by_node.get(node, ()))
                )
            ]
            for index, node in enumerate(module.NODES)
        }
    assignment = {
        "contract": module.CPU_ASSIGNMENT_CONTRACT,
        "resource_snapshot_file": "resource_snapshot.json",
        "read_only_resource_snapshot_sha256": snapshot_sha,
        "stage1_exclusion_file": "stage1_exclusion.json",
        "stage1_active_identity_exclusion_sha256": exclusion_sha,
        "cpus_per_worker": 1,
        "waves": [
            {
                "wave_index": wave,
                "assignments": [
                    {"node": node, "cpus": list(assigned_by_node[node])} for node in module.NODES
                ],
            }
            for wave in range(4)
        ],
    }
    assignment_payload = module.canonical_json_bytes(assignment)
    (directory / "resource_snapshot.json").write_bytes(snapshot_payload)
    (directory / "stage1_exclusion.json").write_bytes(exclusion_payload)
    assignment_path = directory / "cpu_assignment.json"
    assignment_path.write_bytes(assignment_payload)
    return assignment_path, hashlib.sha256(assignment_payload).hexdigest()


def fake_plan(parallel_module, reviewed, monkeypatch):
    config, config_sha, runtime, builder = reviewed
    contexts = {
        mode: synthetic_context(parallel_module, builder, mode) for mode in parallel_module.MODES
    }
    monkeypatch.setattr(
        parallel_module,
        "build_dependence_context",
        lambda _builder, _boundary, _config, *, mode: contexts[mode],
    )
    boundary = SimpleNamespace(manifest_file_sha256="1" * 64, manifest_payload_sha256="2" * 64)
    cpu_assignments = {
        wave: {node: (2 * node_index,) for node_index, node in enumerate(parallel_module.NODES)}
        for wave in range(4)
    }
    plan, observed_contexts = parallel_module.make_parallel_plan(
        builder,
        boundary,
        config,
        parallel_script_sha256="3" * 64,
        config_sha256=config_sha,
        runtime=runtime,
        cpu_assignments=cpu_assignments,
        cpu_evidence=synthetic_cpu_evidence(parallel_module),
    )
    return plan, observed_contexts


def assert_same_csr(builder, left, right):
    left = left.tocsr()
    right = right.tocsr()
    assert left.has_canonical_format and left.has_sorted_indices
    assert right.has_canonical_format and right.has_sorted_indices
    assert np.array_equal(left.indptr, right.indptr)
    assert np.array_equal(left.indices, right.indices)
    assert np.array_equal(left.data, right.data)
    assert builder.sparse_matrix_sha256(left) == builder.sparse_matrix_sha256(right)


def test_frozen_builder_and_config_are_exact(reviewed):
    config, _config_sha, runtime, _builder = reviewed
    assert file_sha256(BUILDER) == EXPECTED_BUILDER_SHA256
    assert config["builder"]["sha256"] == EXPECTED_BUILDER_SHA256
    assert runtime["profile"] == "local_synthetic_review"
    assert runtime["python"] == config["runtime_profiles"]["local_synthetic_review"]["python"]
    assert config["runtime_profiles"]["hpc_formal"]["collected"] is False
    assert tuple(config["nodes"]) == tuple(f"node00{i}" for i in range(1, 7))
    assert config["execution"]["launch_surface_implemented"] is False


def test_default_surface_has_no_remote_or_launch_action(parallel_module):
    actions = parallel_module.build_parser()._actions
    option_strings = {option for action in actions for option in action.option_strings}
    assert "--launch" not in option_strings
    assert "--force" not in option_strings
    source = SCRIPT.read_text(encoding="utf-8")
    assert "paramiko" not in source
    assert 'node007_used": False' in source


def test_default_action_emits_read_only_plan_only(parallel_module, monkeypatch):
    manifest = {
        "manifest_payload_sha256": "4" * 64,
        "detector_contract": {"count": 13},
    }
    config = {
        "shard_count": 6,
        "scheduling": {"wave_order": ["a", "b", "c", "d"]},
    }
    monkeypatch.setattr(
        parallel_module,
        "_load_static",
        lambda _args: (
            object(),
            manifest,
            config,
            "2" * 64,
            "3" * 64,
        ),
    )
    emitted = []
    monkeypatch.setattr(
        parallel_module,
        "_emit",
        lambda value, *, mutation_entered=False: emitted.append((value, mutation_entered)),
    )
    assert (
        parallel_module.main(
            [
                "--input-directory",
                "unused",
                "--expected-input-manifest-sha256",
                "1" * 64,
            ]
        )
        == 0
    )
    value, mutation_entered = emitted[0]
    assert value["action"] == "read_only_static_plan"
    assert value["remote_connection_performed"] is False
    assert value["remote_write_performed"] is False
    assert value["launch_performed"] is False
    assert value["dependence_row_computation_performed"] is False
    assert value["static_plan"]["numeric_arrays_loaded"] is False
    assert value["static_plan"]["physical_layers_computed"] is False
    assert value["static_plan"]["target_partition_sizes"] == [3, 2, 2, 2, 2, 2]
    assert mutation_entered is False


def test_plan_is_four_sequential_six_node_waves(parallel_module, reviewed, monkeypatch):
    plan, _contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    assert len(plan["jobs"]) == 24
    assert len(plan["waves"]) == 4
    assert plan["nodes"] == [f"node00{i}" for i in range(1, 7)]
    assert plan["node007_used"] is False
    assert plan["cpu_sets_resolved"] is True
    assert plan["launch_surface_implemented"] is False
    seen = set()
    for expected_index, wave in enumerate(plan["waves"]):
        assert wave["wave_index"] == expected_index
        assert wave["assigned_nodes"] == plan["nodes"]
        assert len(wave["job_plan_sha256"]) == 6
        assert wave["concurrent_with_other_wave"] is False
        assert not seen.intersection(wave["job_plan_sha256"])
        seen.update(wave["job_plan_sha256"])
    for item in plan["jobs"]:
        assert item["job_plan_sha256"] == parallel_module.canonical_sha256(item["record"])
        assert item["record"]["assigned_cpu_set"]
        assert item["record"]["automatic_retry_supported"] is False


def test_prepare_is_exact_nonoverwriting_25_file_closure(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    plan, _contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    builder = reviewed[3]
    path, created = parallel_module.prepare_plan_exclusive(builder, tmp_path, plan)
    assert created is True
    assert path.is_file()
    directory = path.parent
    assert len(list(directory.iterdir())) == 26
    genesis = [path for path in directory.iterdir() if "genesis" in path.name]
    assert len(genesis) == 1
    receipt = json.loads(genesis[0].read_bytes())
    assert receipt["released_wave_index"] == 0
    assert receipt["all_later_waves_released"] is False
    same_path, created_again = parallel_module.prepare_plan_exclusive(builder, tmp_path, plan)
    assert same_path == path
    assert created_again is False
    extra = directory / "unexpected.json"
    extra.write_text("{}", encoding="utf-8")
    with pytest.raises(parallel_module.ContractError, match="exact closure"):
        parallel_module.prepare_plan_exclusive(builder, tmp_path, plan)


def test_prepare_does_not_fill_preserved_empty_partial(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    plan, _contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    builder = reviewed[3]
    plan_sha = parallel_module.canonical_sha256(plan)
    output_root = tmp_path / "preserved"
    output_root.mkdir()
    (output_root / f"parallel-plan-{plan_sha}").mkdir()
    with pytest.raises(parallel_module.ContractError, match="preserved partial"):
        parallel_module.prepare_plan_exclusive(builder, output_root, plan)
    assert not any((output_root / f"parallel-plan-{plan_sha}").iterdir())


@pytest.mark.parametrize("mode", ["deployment_all_train", "mechanism_w1_to_w2"])
@pytest.mark.parametrize("layer", ["mutual_information", "granger"])
def test_parallel_six_shards_equal_frozen_sequential_reference(
    parallel_module, reviewed, layer, mode
):
    config, _config_sha, _runtime, builder = reviewed
    context = synthetic_context(parallel_module, builder, mode)
    if layer == "mutual_information":
        shards = tuple(
            builder.compute_mutual_information_row_shard(
                context.fit_signal,
                context.detector_ids,
                context.candidates,
                shard,
                neighbors=5,
                random_state=0,
            )
            for shard in context.plans[layer]
        )
        merged, audit = parallel_module.merge_layer_shards(
            builder, context, shards, config, layer=layer
        )
        reference = builder.mutual_information_graph(
            context.fit_signal,
            context.detector_ids,
            context.candidates,
            neighbors=5,
            k=8,
            random_state=0,
            shard_count=6,
        )
        assert audit["multiple_testing"] is None
    else:
        shards = tuple(
            builder.compute_granger_row_shard(
                context.fit_signal,
                context.detector_ids,
                context.candidates,
                shard,
                lag=2,
            )
            for shard in context.plans[layer]
        )
        merged, audit = parallel_module.merge_layer_shards(
            builder, context, shards, config, layer=layer
        )
        reference, reference_audit = builder.granger_graph(
            context.fit_signal,
            context.detector_ids,
            context.candidates,
            lag=2,
            alpha=0.05,
            k=8,
            shard_count=6,
        )
        assert audit == reference_audit
        assert audit["multiple_testing"].startswith("benjamini_hochberg_global")
        assert audit["hypothesis_count"] == 30
    assert_same_csr(builder, merged, reference)


def test_pearson_boundary_ties_are_id_deterministic_and_canonical(reviewed):
    builder = reviewed[3]
    ids = np.asarray([101, 103, 107, 109, 113, 127], dtype=np.int64)
    scores = np.ones((6, 6), dtype=np.float64)
    np.fill_diagonal(scores, 0.0)
    primary, primary_audit = builder.topk_adjacency_by_detector_id(scores, ids, k=2)
    all_ties, all_ties_audit = builder.topk_adjacency_by_detector_id(
        scores, ids, k=2, include_all_boundary_ties=True
    )
    assert primary_audit["boundary_tie_node_count"] == 6
    assert all_ties_audit["extra_directed_edge_count"] == 18
    assert primary.has_canonical_format and primary.has_sorted_indices
    assert all_ties.has_canonical_format and all_ties.has_sorted_indices
    assert (primary != primary.T).nnz == 0
    assert (all_ties != all_ties.T).nnz == 0
    repeated, _ = builder.topk_adjacency_by_detector_id(scores, ids, k=2)
    assert_same_csr(builder, primary, repeated)


def _write_result(directory: Path, module, record):
    payload = module.canonical_json_bytes(record)
    path = directory / f"{hashlib.sha256(payload).hexdigest()}.json"
    path.write_bytes(payload)
    return path


def test_worker_result_collection_requires_exact_six_unique_shards(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    plan, contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    builder = reviewed[3]
    mode = "deployment_all_train"
    layer = "granger"
    directory = tmp_path / mode / layer
    directory.mkdir(parents=True)
    selected = [
        item
        for item in plan["jobs"]
        if item["record"]["artifact_mode"] == mode and item["record"]["layer"] == layer
    ]
    paths = []
    for item in selected:
        result, _sha = parallel_module.compute_worker_result(
            builder,
            item["record"],
            item["job_plan_sha256"],
            contexts[mode],
        )
        paths.append(_write_result(directory, parallel_module, result))
    shards = parallel_module.collect_exact_result_shards(
        builder, directory, plan, contexts[mode], mode=mode, layer=layer
    )
    assert [shard.shard_index for shard in shards] == list(range(6))
    missing = paths.pop()
    missing.unlink()
    with pytest.raises(parallel_module.ContractError, match="six-file closure"):
        parallel_module.collect_exact_result_shards(
            builder, directory, plan, contexts[mode], mode=mode, layer=layer
        )
    missing.write_bytes(b"{}\n")
    with pytest.raises(parallel_module.ContractError):
        parallel_module.collect_exact_result_shards(
            builder, directory, plan, contexts[mode], mode=mode, layer=layer
        )


def test_result_lineage_rejects_wrong_manifest(parallel_module, reviewed, monkeypatch):
    plan, contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    builder = reviewed[3]
    item = plan["jobs"][0]
    result, _sha = parallel_module.compute_worker_result(
        builder, item["record"], item["job_plan_sha256"], contexts["deployment_all_train"]
    )
    changed = dict(result)
    changed["training_graph_input_manifest_sha256"] = "f" * 64
    with pytest.raises(parallel_module.ContractError, match="manifest"):
        parallel_module.deserialize_result_shard(
            builder,
            changed,
            item["record"],
            item["job_plan_sha256"],
            contexts["deployment_all_train"],
        )


def test_exclusive_write_conflict_and_partial_latch(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    builder = reviewed[3]
    latch = parallel_module.MutationLatch()
    path = parallel_module.publish_canonical_file_exclusive(
        builder, tmp_path, "fixed.json", b"{}\n", latch
    )
    assert path.read_bytes() == b"{}\n"
    with pytest.raises(parallel_module.ContractError, match="conflict"):
        parallel_module.publish_canonical_file_exclusive(
            builder, tmp_path, "fixed.json", b'{"x":1}\n', parallel_module.MutationLatch()
        )

    def fail_write(_descriptor, _payload):
        raise OSError("synthetic partial write")

    monkeypatch.setattr(parallel_module, "_write_all", fail_write)
    with pytest.raises(parallel_module.PartialOutputError, match="do not retry"):
        parallel_module.publish_canonical_file_exclusive(
            builder,
            tmp_path,
            "partial.json",
            b'{"partial":true}\n',
            parallel_module.MutationLatch(),
        )
    assert (tmp_path / "partial.json").exists()


def test_merge_rejects_duplicate_shard_before_global_bh(parallel_module, reviewed):
    config, _config_sha, _runtime, builder = reviewed
    context = synthetic_context(parallel_module, builder, "deployment_all_train")
    shards = [
        builder.compute_granger_row_shard(
            context.fit_signal,
            context.detector_ids,
            context.candidates,
            plan,
            lag=2,
        )
        for plan in context.plans["granger"]
    ]
    shards[-1] = shards[0]
    with pytest.raises(Exception, match="duplicate"):
        parallel_module.merge_layer_shards(builder, context, shards, config, layer="granger")


def test_no_builder_modification_occurred():
    assert file_sha256(BUILDER) == EXPECTED_BUILDER_SHA256


def test_worker_hostname_thread_environment_and_affinity_are_exact(
    parallel_module, reviewed, monkeypatch
):
    plan, _contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    job = copy.deepcopy(plan["jobs"][0]["record"])
    job["assigned_cpu_set"] = [2, 4, 6]
    job["worker_runtime_attestation"] = parallel_module._worker_runtime_attestation(
        job["runtime"],
        job["cpu_evidence"],
        node=job["assigned_node"],
        cpus=job["assigned_cpu_set"],
        wave_index=job["wave_index"],
    )
    for key, value in job["thread_environment"].items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(parallel_module.socket, "gethostname", lambda: "node001")
    monkeypatch.setattr(
        parallel_module.os, "sched_getaffinity", lambda _pid: {2, 4, 6}, raising=False
    )
    parallel_module.verify_worker_host_environment(job)
    monkeypatch.setattr(parallel_module.socket, "gethostname", lambda: "node007")
    with pytest.raises(parallel_module.ContractError, match="hostname"):
        parallel_module.verify_worker_host_environment(job)
    monkeypatch.setattr(parallel_module.socket, "gethostname", lambda: "node001")
    monkeypatch.setattr(parallel_module.os, "sched_getaffinity", lambda _pid: {2, 4}, raising=False)
    with pytest.raises(parallel_module.ContractError, match="affinity"):
        parallel_module.verify_worker_host_environment(job)


def test_cpu_assignment_is_exact_three_file_derived_evidence(parallel_module, reviewed, tmp_path):
    builder = reviewed[3]
    path, expected_sha = write_cpu_evidence_bundle(parallel_module, tmp_path / "cpu-evidence")
    assignments, evidence = parallel_module.load_cpu_assignments(
        builder,
        path,
        expected_sha,
        cpus_per_worker=1,
        now_utc=datetime(2026, 9, 9, 0, 30, tzinfo=UTC),
    )
    assert set(assignments) == {0, 1, 2, 3}
    assert assignments[0]["node001"] == (0,)
    assert evidence["cpu_assignment_sha256"] == expected_sha
    assert evidence["resource_snapshot_sha256"] != evidence["stage1_exclusion_sha256"]
    assert parallel_module._validate_cpu_evidence(evidence) == evidence


def test_cpu_evidence_same_cpus_different_observation_changes_plan_identity(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    builder = reviewed[3]
    first_path, first_sha = write_cpu_evidence_bundle(
        parallel_module, tmp_path / "evidence-a", inventory_marker="e"
    )
    second_path, second_sha = write_cpu_evidence_bundle(
        parallel_module, tmp_path / "evidence-b", inventory_marker="f"
    )
    now = datetime(2026, 9, 9, 0, 30, tzinfo=UTC)
    first_assignments, first_evidence = parallel_module.load_cpu_assignments(
        builder, first_path, first_sha, cpus_per_worker=1, now_utc=now
    )
    second_assignments, second_evidence = parallel_module.load_cpu_assignments(
        builder, second_path, second_sha, cpus_per_worker=1, now_utc=now
    )
    assert first_assignments == second_assignments
    assert (
        first_evidence["evidence_bundle_identity_sha256"]
        != second_evidence["evidence_bundle_identity_sha256"]
    )
    config, config_sha, runtime, _builder = reviewed
    contexts = {
        mode: synthetic_context(parallel_module, builder, mode) for mode in parallel_module.MODES
    }
    monkeypatch.setattr(
        parallel_module,
        "build_dependence_context",
        lambda _builder, _boundary, _config, *, mode: contexts[mode],
    )
    boundary = SimpleNamespace(manifest_file_sha256="1" * 64, manifest_payload_sha256="2" * 64)
    plans = []
    for assignments, evidence in (
        (first_assignments, first_evidence),
        (second_assignments, second_evidence),
    ):
        plan, _ = parallel_module.make_parallel_plan(
            builder,
            boundary,
            config,
            parallel_script_sha256="3" * 64,
            config_sha256=config_sha,
            runtime=runtime,
            cpu_assignments=assignments,
            cpu_evidence=evidence,
        )
        plans.append(plan)
    assert parallel_module.canonical_sha256(plans[0]) != parallel_module.canonical_sha256(plans[1])
    for plan in plans:
        assert plan["cpu_evidence"] == plan["jobs"][0]["record"]["cpu_evidence"]
        assert plan["cpu_evidence"] == plan["waves"][0]["cpu_evidence"]
        assert (
            plan["jobs"][0]["record"]["worker_runtime_attestation"][
                "cpu_evidence_bundle_identity_sha256"
            ]
            == plan["cpu_evidence"]["evidence_bundle_identity_sha256"]
        )


def test_cpu_evidence_fake_hash_without_files_is_blocked(parallel_module, reviewed, tmp_path):
    directory = tmp_path / "missing-evidence"
    directory.mkdir()
    record = {
        "contract": parallel_module.CPU_ASSIGNMENT_CONTRACT,
        "resource_snapshot_file": "resource_snapshot.json",
        "read_only_resource_snapshot_sha256": "a" * 64,
        "stage1_exclusion_file": "stage1_exclusion.json",
        "stage1_active_identity_exclusion_sha256": "b" * 64,
        "cpus_per_worker": 1,
        "waves": [],
    }
    payload = parallel_module.canonical_json_bytes(record)
    path = directory / "cpu_assignment.json"
    path.write_bytes(payload)
    with pytest.raises(parallel_module.ContractError, match="three-file closure"):
        parallel_module.load_cpu_assignments(
            reviewed[3],
            path,
            hashlib.sha256(payload).hexdigest(),
            cpus_per_worker=1,
            now_utc=datetime(2026, 9, 9, 0, 30, tzinfo=UTC),
        )


def test_cpu_evidence_wrong_content_duplicate_and_stale_are_blocked(
    parallel_module, reviewed, tmp_path
):
    builder = reviewed[3]
    wrong_path, wrong_sha = write_cpu_evidence_bundle(parallel_module, tmp_path / "wrong")
    assignment = json.loads(wrong_path.read_bytes())
    assignment["read_only_resource_snapshot_sha256"] = "f" * 64
    wrong_payload = parallel_module.canonical_json_bytes(assignment)
    wrong_path.write_bytes(wrong_payload)
    with pytest.raises(parallel_module.ContractError, match="evidence binding"):
        parallel_module.load_cpu_assignments(
            builder,
            wrong_path,
            hashlib.sha256(wrong_payload).hexdigest(),
            cpus_per_worker=1,
            now_utc=datetime(2026, 9, 9, 0, 30, tzinfo=UTC),
        )

    duplicate_path, duplicate_sha = write_cpu_evidence_bundle(
        parallel_module, tmp_path / "duplicate"
    )
    snapshot_path = duplicate_path.parent / "resource_snapshot.json"
    snapshot = json.loads(snapshot_path.read_bytes())
    snapshot["nodes"][1]["node"] = "node001"
    snapshot_payload = parallel_module.canonical_json_bytes(snapshot)
    snapshot_path.write_bytes(snapshot_payload)
    assignment = json.loads(duplicate_path.read_bytes())
    assignment["read_only_resource_snapshot_sha256"] = hashlib.sha256(snapshot_payload).hexdigest()
    duplicate_payload = parallel_module.canonical_json_bytes(assignment)
    duplicate_path.write_bytes(duplicate_payload)
    with pytest.raises(parallel_module.ContractError, match="node order"):
        parallel_module.load_cpu_assignments(
            builder,
            duplicate_path,
            hashlib.sha256(duplicate_payload).hexdigest(),
            cpus_per_worker=1,
            now_utc=datetime(2026, 9, 9, 0, 30, tzinfo=UTC),
        )

    stale_path, stale_sha = write_cpu_evidence_bundle(parallel_module, tmp_path / "stale")
    with pytest.raises(parallel_module.ContractError, match="stale"):
        parallel_module.load_cpu_assignments(
            builder,
            stale_path,
            stale_sha,
            cpus_per_worker=1,
            now_utc=datetime(2026, 9, 9, 2, 0, tzinfo=UTC),
        )


def test_cpu_assignment_cannot_claim_stage1_reserved_cpu(parallel_module, reviewed, tmp_path):
    path, expected_sha = write_cpu_evidence_bundle(
        parallel_module,
        tmp_path / "stage1-conflict",
        reserved_by_node={"node001": [0]},
        assigned_by_node={node: [2 * index] for index, node in enumerate(parallel_module.NODES)},
    )
    with pytest.raises(parallel_module.ContractError, match="not derived"):
        parallel_module.load_cpu_assignments(
            reviewed[3],
            path,
            expected_sha,
            cpus_per_worker=1,
            now_utc=datetime(2026, 9, 9, 0, 30, tzinfo=UTC),
        )


def test_result_exact_types_and_float_hex_roundtrip(parallel_module, reviewed, monkeypatch):
    plan, contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    builder = reviewed[3]
    item = plan["jobs"][0]
    result, _sha = parallel_module.compute_worker_result(
        builder,
        item["record"],
        item["job_plan_sha256"],
        contexts["deployment_all_train"],
    )
    bad_type = copy.deepcopy(result)
    bad_type["rows"][0][0]["candidate_detector_id"] = str(
        bad_type["rows"][0][0]["candidate_detector_id"]
    )
    with pytest.raises(parallel_module.ContractError, match="field types"):
        parallel_module.deserialize_result_shard(
            builder,
            bad_type,
            item["record"],
            item["job_plan_sha256"],
            contexts["deployment_all_train"],
        )
    bad_hex = copy.deepcopy(result)
    value = bad_hex["rows"][0][0]["metric_float64_hex"]
    bad_hex["rows"][0][0]["metric_float64_hex"] = value.upper()
    with pytest.raises(parallel_module.ContractError, match="non-canonical"):
        parallel_module.deserialize_result_shard(
            builder,
            bad_hex,
            item["record"],
            item["job_plan_sha256"],
            contexts["deployment_all_train"],
        )


def test_close_failure_after_first_mutation_is_partial(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    builder = reviewed[3]
    original_open = builder._DirectoryAnchor.open_exclusive
    original_close = os.close
    target = {"fd": None, "raised": False}

    def capture_open(anchor, name, *, mode):
        descriptor = original_open(anchor, name, mode=mode)
        target["fd"] = descriptor
        return descriptor

    def close_then_fail(descriptor):
        if descriptor == target["fd"] and not target["raised"]:
            target["raised"] = True
            original_close(descriptor)
            raise OSError("synthetic close failure")
        return original_close(descriptor)

    monkeypatch.setattr(builder._DirectoryAnchor, "open_exclusive", capture_open)
    monkeypatch.setattr(parallel_module.os, "close", close_then_fail)
    with pytest.raises(parallel_module.PartialOutputError, match="do not retry"):
        parallel_module.publish_canonical_file_exclusive(
            builder,
            tmp_path,
            "close-failure.json",
            b'{"closed":true}\n',
            parallel_module.MutationLatch(),
        )
    assert (tmp_path / "close-failure.json").exists()


def test_emit_failure_after_publish_is_partial(parallel_module, monkeypatch):
    class BrokenBuffer:
        def write(self, _payload):
            raise OSError("synthetic stdout failure")

        def flush(self):  # pragma: no cover - write fails first
            raise AssertionError("unreachable")

    monkeypatch.setattr(parallel_module.sys, "stdout", SimpleNamespace(buffer=BrokenBuffer()))
    with pytest.raises(parallel_module.PartialOutputError, match="do not retry"):
        parallel_module._emit({"status": "published"}, mutation_entered=True)


def test_parent_child_swap_before_binding_is_blocked_without_mutation(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    builder = reviewed[3]
    root = tmp_path / "root"
    child = root / "child"
    root.mkdir()
    child.mkdir()
    original = builder._open_directory_anchor
    attacked = {"done": False}

    @contextmanager
    def swapping_open(path, *, allow_child_mutation=False):
        candidate = Path(path).absolute()
        if candidate == child.absolute() and not attacked["done"]:
            attacked["done"] = True
            try:
                child.rename(root / "displaced")
                child.mkdir()
            except OSError as exc:
                raise parallel_module.ContractError("swap blocked by held root") from exc
        with original(path, allow_child_mutation=allow_child_mutation) as anchor:
            yield anchor

    monkeypatch.setattr(builder, "_open_directory_anchor", swapping_open)
    latch = parallel_module.MutationLatch()
    with pytest.raises(parallel_module.ContractError):
        parallel_module.publish_canonical_file_exclusive(
            builder, child, "forbidden.json", b"{}\n", latch
        )
    assert latch.entered is False


def _computed_completion(parallel_module, builder, config, plan, contexts, wave_index):
    wave = plan["waves"][wave_index]
    context = contexts[wave["artifact_mode"]]
    layer = wave["layer"]
    if layer == "mutual_information":
        shards = tuple(
            builder.compute_mutual_information_row_shard(
                context.fit_signal,
                context.detector_ids,
                context.candidates,
                shard,
                neighbors=5,
                random_state=0,
            )
            for shard in context.plans[layer]
        )
    else:
        shards = tuple(
            builder.compute_granger_row_shard(
                context.fit_signal,
                context.detector_ids,
                context.candidates,
                shard,
                lag=2,
            )
            for shard in context.plans[layer]
        )
    adjacency, audit = parallel_module.merge_layer_shards(
        builder, context, shards, config, layer=layer
    )
    return parallel_module.make_completion_receipt(
        builder,
        plan,
        wave_index=wave_index,
        worker_result_file_sha256=[str(index) * 64 for index in range(1, 7)],
        adjacency=adjacency,
        audit=audit,
    )


def test_only_wave_zero_is_initially_released_and_receipts_release_in_order(
    parallel_module, reviewed, monkeypatch, tmp_path
):
    plan, contexts = fake_plan(parallel_module, reviewed, monkeypatch)
    config, _config_sha, _runtime, builder = reviewed
    genesis = parallel_module.genesis_receipt(plan)
    assert genesis["cpu_evidence"] == plan["cpu_evidence"]
    genesis_payload = parallel_module.canonical_json_bytes(genesis)
    genesis_path = tmp_path / f"wave-00-genesis-{hashlib.sha256(genesis_payload).hexdigest()}.json"
    genesis_path.write_bytes(genesis_payload)
    wave0_job = plan["jobs"][0]["record"]
    parallel_module.validate_worker_eligibility(builder, wave0_job, plan, genesis_path)
    wave1_job = next(item["record"] for item in plan["jobs"] if item["record"]["wave_index"] == 1)
    with pytest.raises(parallel_module.ContractError):
        parallel_module.validate_worker_eligibility(builder, wave1_job, plan, genesis_path)

    receipt_directory = tmp_path / "receipts"
    receipt_directory.mkdir()
    receipts = []
    for wave_index in range(4):
        receipt = _computed_completion(parallel_module, builder, config, plan, contexts, wave_index)
        path, created = parallel_module.publish_completion_receipt_exclusive(
            builder, receipt_directory, plan, receipt
        )
        assert created is True
        receipts.append((receipt, path))
        assert receipt["cpu_evidence"] == plan["cpu_evidence"]
        if wave_index < 3:
            next_job = next(
                item["record"]
                for item in plan["jobs"]
                if item["record"]["wave_index"] == wave_index + 1
            )
            parallel_module.validate_worker_eligibility(builder, next_job, plan, path)
    completed = parallel_module.collect_complete_wave_receipts(builder, receipt_directory, plan)
    assert set(completed) == {0, 1, 2, 3}
    for wave_index, (receipt, adjacency) in completed.items():
        assert receipt == receipts[wave_index][0]
        assert (
            builder.sparse_matrix_sha256(adjacency)
            == receipt["merged_adjacency"]["adjacency_sha256"]
        )


def test_formal_runtime_is_blocked_until_identity_collection(parallel_module, reviewed):
    config = reviewed[0]
    with pytest.raises(parallel_module.ContractError, match="uncollected"):
        parallel_module.verify_runtime(config, "hpc_formal")


def test_explicit_action_rejects_missing_or_forged_bootstrap_attestation(
    parallel_module, reviewed, monkeypatch
):
    config, config_sha, _runtime, _builder = reviewed
    monkeypatch.delattr(parallel_module, "SEALED_BOOTSTRAP_ATTESTATION", raising=False)
    with pytest.raises(parallel_module.ContractError, match="sealed"):
        parallel_module._require_sealed_attestation(
            config,
            profile_name="local_synthetic_review",
            self_sha256="a" * 64,
            config_sha256=config_sha,
        )
    monkeypatch.setattr(
        parallel_module,
        "SEALED_BOOTSTRAP_ATTESTATION",
        {"contract": "forged"},
        raising=False,
    )
    with pytest.raises(parallel_module.ContractError, match="sealed"):
        parallel_module._require_sealed_attestation(
            config,
            profile_name="local_synthetic_review",
            self_sha256="a" * 64,
            config_sha256=config_sha,
        )


def test_sealed_bootstrap_accepts_reviewed_local_help_and_rejects_pollution():
    bootstrap = (
        REPO / "scripts" / "revision" / "stage2_train_only_multilayer_parallel_v1_bootstrap.py"
    )
    executable = REPO / ".venv" / "Scripts" / "python.exe"
    base = [
        str(executable),
        "-I",
        "-B",
        "-S",
        str(bootstrap),
        "--expected-bootstrap-sha256",
        file_sha256(bootstrap),
        "--expected-script-sha256",
        file_sha256(SCRIPT),
        "--config",
        str(CONFIG),
        "--expected-config-sha256",
        file_sha256(CONFIG),
        "--runtime-profile",
        "local_synthetic_review",
        "--",
        "--help",
    ]
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("PYTHON")
        and key.upper() not in {"VIRTUAL_ENV", "CONDA_PREFIX"}
    }
    passed = subprocess.run(base, check=False, capture_output=True, env=environment, timeout=90)
    assert passed.returncode == 0
    polluted_environment = dict(environment)
    polluted_environment["PYTHONPATH"] = str(REPO / "untrusted-shadow")
    blocked = subprocess.run(
        base, check=False, capture_output=True, env=polluted_environment, timeout=30
    )
    assert blocked.returncode == 2
    assert b"BLOCKED" in blocked.stderr
    preload_code = (
        "import runpy,sys,types;"
        "sys.modules['numpy']=types.ModuleType('numpy');"
        f"sys.argv={[str(bootstrap), *base[5:]]!r};"
        f"runpy.run_path({str(bootstrap)!r},run_name='__main__')"
    )
    preloaded = subprocess.run(
        [str(executable), "-I", "-B", "-S", "-c", preload_code],
        check=False,
        capture_output=True,
        env=environment,
        timeout=30,
    )
    assert preloaded.returncode == 2
    assert b"BLOCKED" in preloaded.stderr


@pytest.mark.parametrize("mode", ["deployment_all_train", "mechanism_w1_to_w2"])
def test_complete_parallel_artifact_bytes_equal_frozen_reference(
    parallel_module, reviewed, monkeypatch, mode
):
    config, _config_sha, _runtime, builder = reviewed
    rows = builder.TRAINING_ROWS
    ids = np.asarray([101, 103, 107, 109, 113, 127], dtype=np.int64)
    time = np.arange(rows, dtype=np.float64)
    daily = np.sin(2.0 * np.pi * time / 288.0)
    target = np.column_stack(
        [
            80.0
            + (index + 1) * 3.0 * np.roll(daily, index)
            + 0.2 * np.cos(2.0 * np.pi * time / (70.0 + index))
            for index in range(ids.size)
        ]
    )
    timestamps = (
        np.datetime64("2026-04-13T00:00:00", "us").astype(np.int64)
        + np.arange(rows, dtype=np.int64) * builder.SAMPLING_SECONDS * 1_000_000
    )
    boundary = builder.TrainingBoundary(
        Path("synthetic-training-graph-input"),
        {},
        "a" * 64,
        "b" * 64,
        {
            "detector_ids.npy": ids,
            "detector_freeway.npy": np.full(ids.shape, 80, dtype=np.int64),
            "detector_direction.npy": np.asarray(["N"] * ids.size),
            "detector_absolute_postmile.npy": np.asarray(
                [0.0, 0.5, 1.0, 1.0, 1.5, 2.0], dtype=np.float64
            ),
            "detector_latitude.npy": np.asarray(
                [37.0, 37.005, 37.01, 37.01, 37.015, 37.02], dtype=np.float64
            ),
            "detector_longitude.npy": np.asarray(
                [-122.0, -122.0, -122.0, -121.995, -122.0, -122.0],
                dtype=np.float64,
            ),
            "train_target_flow.npy": np.ascontiguousarray(target),
            "train_observation_mask.npy": np.ones(target.shape, dtype=np.bool_),
            "train_timestamps_us.npy": timestamps,
        },
    )
    monkeypatch.setattr(builder, "validate_boundary_semantics", lambda _boundary: None)
    reference = builder.build_graph_artifact(
        boundary,
        mode=mode,
        graph_policy=builder.GraphPolicy(**dict(config["graph_policy"])),
        physical_policy=builder.PhysicalPolicy(**dict(config["physical_policy"])),
    )
    context = parallel_module.build_dependence_context(builder, boundary, config, mode=mode)
    merged = {}
    audits = {}
    for layer in parallel_module.LAYERS:
        if layer == "mutual_information":
            shards = tuple(
                builder.compute_mutual_information_row_shard(
                    context.fit_signal,
                    context.detector_ids,
                    context.candidates,
                    shard,
                    neighbors=5,
                    random_state=0,
                )
                for shard in context.plans[layer]
            )
        else:
            shards = tuple(
                builder.compute_granger_row_shard(
                    context.fit_signal,
                    context.detector_ids,
                    context.candidates,
                    shard,
                    lag=2,
                )
                for shard in context.plans[layer]
            )
        merged[layer], audits[layer] = parallel_module.merge_layer_shards(
            builder, context, shards, config, layer=layer
        )
    parallel = parallel_module.build_artifact_with_merged_dependence(
        builder,
        boundary,
        config,
        context,
        merged["mutual_information"],
        merged["granger"],
        audits["granger"],
    )
    assert pickle.dumps(parallel, protocol=pickle.HIGHEST_PROTOCOL) == pickle.dumps(
        reference, protocol=pickle.HIGHEST_PROTOCOL
    )
