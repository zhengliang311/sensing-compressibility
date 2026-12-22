from __future__ import annotations

import ast
import copy
import hashlib
import importlib
import sys
import types
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_service_constrained_minimum_deployment as minimum

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
SOURCE = ROOT / "scripts/revision/stage2_service_constrained_minimum_deployment.py"
SERVICE_SOURCE = ROOT / "scripts/revision/stage2_retention_service_validation.py"
GUIDED_SOURCE = ROOT / "scripts/revision/stage2_stage1_guided_complete_ranking.py"


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def metric_vector(*, r2_pooled: float = 0.90, rmse_original: float = 1.0) -> dict[str, float]:
    return {
        "r2_mean": r2_pooled,
        "r2_median": r2_pooled,
        "r2_pooled": r2_pooled,
        "negative_r2_fraction": 0.0,
        "rmse_original": rmse_original,
        "mae_original": rmse_original * 0.8,
        "worst_decile_rmse_original": rmse_original * 1.2,
        "worst_decile_mae_original": rmse_original,
    }


def seal(bundle: dict[str, object]) -> dict[str, object]:
    bundle.pop("bundle_identity_sha256", None)
    bundle["bundle_identity_sha256"] = minimum.canonical_sha256(bundle)
    return bundle


def make_bundle(
    pass_pattern: tuple[bool, bool, bool, bool] = (True, False, True, True),
    *,
    replicate_count: int = 199,
) -> dict[str, object]:
    ranking = np.arange(6, dtype=np.int64)
    grid, _ = service.formal_dual_retention_grid(
        ranking,
        K_op=2,
        deployable_capacity=5,
    )
    assert len(grid) == len(pass_pattern) == 4
    requirements = [
        {"metric": "r2_pooled", "direction": "at_least", "threshold": 0.8},
        {"metric": "rmse_original", "direction": "at_most", "threshold": 2.0},
    ]
    budget_points = []
    bootstrap_values = []
    point_values: list[tuple[float, float]] = []
    for point, passed in zip(grid, pass_pattern, strict=True):
        r2 = 0.9 if passed else 0.7
        rmse = 1.0 if passed else 3.0
        point_values.append((r2, rmse))
        budget_points.append(
            {
                "k": point.k,
                "ordered_evaluation_identity_sha256s": [
                    digest(f"evaluation-{point.k}-seed-{seed}") for seed in range(5)
                ],
                "point_metrics": metric_vector(r2_pooled=r2, rmse_original=rmse),
                "prefix_sha256": point.prefix_sha256,
                "realized_n_s_over_K_op": point.realized_n_s_over_k_op,
                "realized_q": point.realized_q,
            }
        )
    for _ in range(replicate_count):
        bootstrap_values.append([[r2, rmse] for r2, rmse in point_values])
    replicate_ids = [digest(f"replicate-{index}") for index in range(replicate_count)]
    resample_plan = digest("resample-plan")
    bundle: dict[str, object] = {
        "K_op": 2,
        "bootstrap_metric_tensor": {
            "axis_order": list(minimum.TENSOR_AXIS_ORDER),
            "metric_names": ["r2_pooled", "rmse_original"],
            "shape": [replicate_count, len(grid), len(requirements)],
            "values": bootstrap_values,
        },
        "budget_design": {
            "mode": service.FORMAL_BUDGET_DESIGN,
            "n_s_over_K_op_grid": list(service.DEFAULT_K_RATIO_GRID),
            "q_grid": list(service.DEFAULT_Q_GRID),
            "rounding_policy": service.BUDGET_ROUNDING_POLICY,
        },
        "budget_points": budget_points,
        "decoder_id": "train_only_graph_support",
        "deployable_capacity": 5,
        "n_nodes": 6,
        "ordered_evaluation_identity_collection_sha256": (
            minimum.evaluation_identity_collection_sha256(budget_points)
        ),
        "partition": "validation",
        "placement_id": "stage1_guided_primary",
        "ranking": ranking.tolist(),
        "ranking_sha256": service.index_sha256(ranking, domain="complete_ranking_v2"),
        "requirements": requirements,
        "resampling": {
            "block_definition_sha256": digest("block-definition"),
            "paired_across_all_budgets": True,
            "replicate_count": replicate_count,
            "replicate_ids": replicate_ids,
            "replicate_ids_sha256": minimum.canonical_sha256(
                {
                    "domain": "paired_validation_bootstrap_replicate_ids_v1",
                    "ids": replicate_ids,
                }
            ),
            "resample_plan_sha256": resample_plan,
            "resampling_unit": "continuous_time_blocks",
            "scheme": "paired_moving_time_block_bootstrap",
            "seed_estimand": minimum.SEED_ESTIMAND,
        },
        "scale_id": "synthetic_scale",
        "schema": minimum.INPUT_SCHEMA,
        "sealed_holdout_index_sha256": digest("sealed-holdout"),
        "service_manifest_identity_sha256": digest("service-manifest"),
        "service_plan_identity_sha256": digest("service-plan"),
        "source_identity_sha256": digest("source"),
        "split_identity_sha256": digest("split"),
        "stage1_guidance_identity_sha256": digest("stage1-guidance"),
    }
    return seal(bundle)


def arguments(bundle: dict[str, object]) -> dict[str, object]:
    resampling = bundle["resampling"]
    assert isinstance(resampling, dict)
    service_manifest = bundle["service_manifest_identity_sha256"]
    stage1_guidance = bundle["stage1_guidance_identity_sha256"]
    sealed_holdout = bundle["sealed_holdout_index_sha256"]
    return {
        "expected_bundle_identity_sha256": bundle["bundle_identity_sha256"],
        "expected_service_manifest_identity_sha256": service_manifest,
        "expected_service_plan_identity_sha256": bundle["service_plan_identity_sha256"],
        "expected_stage1_guidance_identity_sha256": stage1_guidance,
        "expected_ranking_sha256": bundle["ranking_sha256"],
        "expected_split_identity_sha256": bundle["split_identity_sha256"],
        "expected_source_identity_sha256": bundle["source_identity_sha256"],
        "expected_sealed_holdout_index_sha256": sealed_holdout,
        "expected_resample_plan_sha256": resampling["resample_plan_sha256"],
        "expected_evaluation_identity_collection_sha256": bundle[
            "ordered_evaluation_identity_collection_sha256"
        ],
    }


def select(bundle: dict[str, object], **overrides: object) -> dict[str, object]:
    kwargs = arguments(bundle)
    kwargs.update(overrides)
    return minimum.select_minimum_sufficient_deployment(bundle, **kwargs)  # type: ignore[arg-type]


def test_persistent_nonmonotone_selection_and_future_commitment() -> None:
    bundle = make_bundle()
    original = copy.deepcopy(bundle)
    result = select(bundle)

    assert [point["joint_pass"] for point in result["curve"]] == [True, False, True, True]
    assert [point["persistent_pass"] for point in result["curve"]] == [False, False, True, True]
    assert result["selection"] == {
        "continuous_minimum_claimed": False,
        "grid_bracket": {"lower_tested_k": 2, "selected_tested_k": 3},
        "k": 3,
        "prefix_sha256": bundle["budget_points"][2]["prefix_sha256"],
        "previous_tested_k": 2,
        "realized_n_s_over_K_op": 1.5,
        "realized_q": 0.5,
        "status": "selected",
    }
    commitment = result["future_confirmation_commitment"]
    assert commitment["status"] == "frozen"
    assert commitment["k"] == 3
    assert commitment["future_budget_reselection_allowed"] is False
    assert commitment["future_error_guarantee"] is False
    assert commitment["sealed_holdout_index_sha256"] == digest("sealed-holdout")
    assert bundle == original
    minimum.verify_minimum_deployment_record(result, bundle, **arguments(bundle))


def test_not_identified_when_no_persistent_tail_passes() -> None:
    result = select(make_bundle((True, True, True, False)))
    assert result["selection"]["status"] == "not_identified"
    assert result["selection"]["k"] is None
    assert result["future_confirmation_commitment"]["status"] == "not_available"


def test_first_point_selection_has_open_lower_grid_edge() -> None:
    result = select(make_bundle((True, True, True, True)))
    assert result["selection"]["k"] == 1
    assert result["selection"]["previous_tested_k"] is None
    assert result["selection"]["grid_bracket"] == {
        "lower_tested_k": None,
        "selected_tested_k": 1,
    }


def test_discrete_bonferroni_bounds_use_directional_extreme_order_statistics() -> None:
    bundle = make_bundle((True, True, True, True))
    tensor = bundle["bootstrap_metric_tensor"]
    assert isinstance(tensor, dict)
    values = tensor["values"]
    assert isinstance(values, list)
    values[0][0][0] = 0.4
    values[-1][0][1] = 4.0
    seal(bundle)
    result = select(bundle)

    uncertainty = result["uncertainty"]
    assert uncertainty["family_size"] == 8
    assert uncertainty["lower_order_rank_1based"] == 1
    assert uncertainty["upper_order_rank_1based"] == 199
    first_bounds = result["curve"][0]["simultaneous_one_sided_bounds"]
    assert first_bounds[0]["tail"] == "lower"
    assert first_bounds[0]["bound"] == pytest.approx(0.4)
    assert first_bounds[1]["tail"] == "upper"
    assert first_bounds[1]["bound"] == pytest.approx(4.0)
    assert result["curve"][0]["joint_pass"] is False


def test_insufficient_replicates_fail_before_tail_interpolation() -> None:
    bundle = make_bundle(replicate_count=20)
    with pytest.raises(minimum.MinimumDeploymentError, match="replicate count is insufficient"):
        select(bundle)


def test_duplicate_replicate_identity_is_rejected_even_after_rehash() -> None:
    bundle = make_bundle()
    resampling = bundle["resampling"]
    assert isinstance(resampling, dict)
    ids = resampling["replicate_ids"]
    assert isinstance(ids, list)
    ids[1] = ids[0]
    resampling["replicate_ids_sha256"] = minimum.canonical_sha256(
        {"domain": "paired_validation_bootstrap_replicate_ids_v1", "ids": ids}
    )
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="contain duplicates"):
        select(bundle)


def test_model_seed_axis_cannot_be_declared_as_bootstrap_unit() -> None:
    bundle = make_bundle()
    resampling = bundle["resampling"]
    assert isinstance(resampling, dict)
    resampling["seed_estimand"] = "seeds_are_independent_replicates"
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="cannot be used"):
        select(bundle)


def test_familywise_alpha_is_a_fixed_contract_not_a_runtime_choice() -> None:
    bundle = make_bundle()
    result = select(bundle)
    assert result["uncertainty"]["familywise_alpha"] == minimum.FAMILYWISE_ALPHA == 0.05
    with pytest.raises(TypeError, match="familywise_alpha"):
        select(bundle, familywise_alpha=0.10)

    bundle["familywise_alpha"] = 0.10
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="frozen schema"):
        select(bundle)


@pytest.mark.parametrize(
    ("metric", "wrong_direction"),
    [
        ("r2_mean", "at_most"),
        ("r2_median", "at_most"),
        ("r2_pooled", "at_most"),
        ("negative_r2_fraction", "at_least"),
        ("rmse_original", "at_least"),
        ("mae_original", "at_least"),
        ("worst_decile_rmse_original", "at_least"),
        ("worst_decile_mae_original", "at_least"),
    ],
)
def test_metric_direction_cannot_contradict_scientific_semantics(
    metric: str,
    wrong_direction: str,
) -> None:
    bundle = make_bundle()
    bundle["requirements"][0] = {
        "metric": metric,
        "direction": wrong_direction,
        "threshold": 0.8,
    }
    bundle["bootstrap_metric_tensor"]["metric_names"][0] = metric
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="contradicts metric semantics"):
        select(bundle)


def test_ordered_evaluation_references_are_independently_bound() -> None:
    bundle = make_bundle()
    kwargs = arguments(bundle)
    references = bundle["budget_points"][0]["ordered_evaluation_identity_sha256s"]
    references[0], references[1] = references[1], references[0]
    bundle["ordered_evaluation_identity_collection_sha256"] = (
        minimum.evaluation_identity_collection_sha256(bundle["budget_points"])
    )
    seal(bundle)
    kwargs["expected_bundle_identity_sha256"] = bundle["bundle_identity_sha256"]
    with pytest.raises(minimum.MinimumDeploymentError, match="independent expectation"):
        minimum.select_minimum_sufficient_deployment(bundle, **kwargs)


def test_evaluation_reference_binding_does_not_claim_payload_verification() -> None:
    result = select(make_bundle())
    limits = result["scientific_claim_limits"]
    assert limits["evaluation_identity_binding_scope"] == "ordered_references_only"
    assert limits["evaluation_payloads_verified_by_this_selector"] is False


def test_input_is_frozen_before_validation_and_never_re_read(monkeypatch) -> None:
    baseline_bundle = make_bundle()
    baseline = select(baseline_bundle)
    mutable_bundle = make_bundle()
    original_binding = minimum._binding_arguments

    def mutate_caller_after_freeze(frozen_record, **kwargs):
        mutable_bundle["bootstrap_metric_tensor"]["values"][0][0][0] = 0.0
        return original_binding(frozen_record, **kwargs)

    monkeypatch.setattr(minimum, "_binding_arguments", mutate_caller_after_freeze)
    assert select(mutable_bundle) == baseline


def test_upstream_service_is_stable_read_from_the_approved_source() -> None:
    payload = minimum._stable_reviewed_source_bytes()
    assert hashlib.sha256(payload).hexdigest() == minimum.REVIEWED_SERVICE_SOURCE_SHA256
    assert minimum.REVIEWED_SERVICE_SOURCE_SHA256 == (
        "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68"
    )
    assert hashlib.sha256(SERVICE_SOURCE.read_bytes()).hexdigest() == (
        minimum.REVIEWED_SERVICE_SOURCE_SHA256
    )
    guided_payload = minimum._stable_reviewed_guided_source_bytes()
    assert hashlib.sha256(guided_payload).hexdigest() == minimum.REVIEWED_GUIDED_SOURCE_SHA256
    assert minimum.REVIEWED_GUIDED_SOURCE_SHA256 == (
        "3227c0732aa94139c8f9913142e813381929f9ac9bad028819eb1ed568178b1d"
    )
    assert hashlib.sha256(GUIDED_SOURCE.read_bytes()).hexdigest() == (
        minimum.REVIEWED_GUIDED_SOURCE_SHA256
    )
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    assert not any(
        isinstance(node, ast.ImportFrom)
        and (
            node.module == "scripts.revision.stage2_retention_service_validation"
            or (
                node.module == "scripts.revision"
                and any(alias.name == "stage2_retention_service_validation" for alias in node.names)
            )
        )
        for node in ast.walk(tree)
    )


def test_stable_service_reader_rejects_an_alternate_path(tmp_path: Path) -> None:
    alternate = tmp_path / "stage2_retention_service_validation.py"
    alternate.write_bytes(SERVICE_SOURCE.read_bytes())
    with pytest.raises(minimum.MinimumDeploymentError, match="approved regular file"):
        minimum._stable_reviewed_source_bytes(alternate)


def test_stable_service_loader_rejects_unapproved_source_hash(monkeypatch) -> None:
    monkeypatch.setattr(minimum, "REVIEWED_SERVICE_SOURCE_SHA256", "0" * 64)
    with pytest.raises(minimum.MinimumDeploymentError, match="SHA-256 is not approved"):
        minimum._load_reviewed_service()


def test_fake_cached_guided_module_cannot_enter_reviewed_service(monkeypatch) -> None:
    fake = types.ModuleType(minimum.GUIDED_MODULE_NAME)
    fake.__file__ = "attacker-controlled.py"
    package = importlib.import_module("scripts.revision")
    attribute = "stage2_stage1_guided_complete_ranking"
    monkeypatch.setitem(sys.modules, minimum.GUIDED_MODULE_NAME, fake)
    monkeypatch.setattr(package, attribute, fake)

    loaded = minimum._load_reviewed_service()

    assert loaded.guided_ranking is not fake
    assert loaded.guided_ranking.__approved_source_sha256__ == (
        minimum.REVIEWED_GUIDED_SOURCE_SHA256
    )
    assert Path(loaded.guided_ranking.__file__).resolve() == GUIDED_SOURCE.resolve()
    assert loaded.guided_ranking.np.__version__ == minimum.EXPECTED_NUMPY_VERSION == "2.4.4"
    assert sys.modules[minimum.GUIDED_MODULE_NAME] is fake
    assert getattr(package, attribute) is fake


def test_guided_dependency_has_no_repository_import_closure() -> None:
    tree = ast.parse(GUIDED_SOURCE.read_text(encoding="utf-8"))
    repository_imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("scripts"):
            repository_imports.append(node.module)
        elif isinstance(node, ast.Import):
            repository_imports.extend(
                alias.name for alias in node.names if alias.name.startswith("scripts")
            )
    assert repository_imports == []


def test_same_version_fake_numpy_cannot_change_ranking_or_prefix_identity(monkeypatch) -> None:
    real_numpy = np
    fake_numpy = types.ModuleType("numpy")
    fake_numpy.__dict__.update(real_numpy.__dict__)
    real_asarray = real_numpy.asarray

    def poisoned_asarray(value, *args, **kwargs):
        result = real_asarray(value, *args, **kwargs)
        requested_dtype = kwargs.get("dtype", args[0] if args else None)
        if requested_dtype is not None and real_numpy.dtype(requested_dtype) == real_numpy.dtype(
            "<i8"
        ):
            result = result.copy()
            if result.size:
                result.reshape(-1)[0] += 1
        return result

    fake_numpy.asarray = poisoned_asarray
    fake_numpy.__version__ = minimum.EXPECTED_NUMPY_VERSION
    monkeypatch.setitem(sys.modules, "numpy", fake_numpy)
    poisoned_service = minimum._load_reviewed_service()
    assert poisoned_service.np is fake_numpy
    monkeypatch.setattr(minimum, "service", poisoned_service)

    with pytest.raises(minimum.MinimumDeploymentError, match="reviewed numerical path"):
        select(make_bundle())


def test_pure_int64_identities_cover_complete_ranking_and_every_formal_prefix() -> None:
    ranking = [0, 1, 2, 3, 4, 5]
    assert (
        minimum._canonical_int64_vector_sha256(
            ranking,
            domain=minimum.COMPLETE_RANKING_DOMAIN,
        )
        == "420f7e3a393b6670587b22e9f198e866f61694c1a9f13c98dae32069a24ffce9"
    )
    grid = minimum._independent_formal_grid(ranking, K_op=2, deployable_capacity=5)
    assert [point["k"] for point in grid] == [1, 2, 3, 4]
    assert [point["prefix_sha256"] for point in grid] == [
        "5700ce271f13cc9257cc0cd97d6836ab783321a07b0aa0f5f5ff0d01bcfe2d2e",
        "a9900d2ae02163e8c5359bbc7e35d5c709e7a57cd61e6e4095b0377c105e006e",
        "49864c100086cd39b6ea7e2fb5a7152c312b9c497cc5f1601ed36884542807ca",
        "f130e693d426c121e5ec89d0818b4648e8b641b428b9b2ffd2ab4bc299267d60",
    ]
    assert "reviewed_numpy_version" not in select(make_bundle())["identities"]


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (
            lambda bundle: bundle["budget_design"].update(mode="diagnostic_legacy_q_grid"),
            "formal dual grid",
        ),
        (lambda bundle: bundle["budget_points"][1].update(k=5), "point k"),
        (lambda bundle: bundle["budget_points"].pop(), "complete formal dual grid"),
    ],
)
def test_formal_grid_drift_is_rejected_after_bundle_rehash(mutation, message: str) -> None:
    bundle = make_bundle()
    mutation(bundle)
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match=message):
        select(bundle)


def test_ranking_rehash_attack_fails_against_independent_expected_identity() -> None:
    bundle = make_bundle()
    old_ranking_sha = bundle["ranking_sha256"]
    bundle["ranking"] = [1, 0, 2, 3, 4, 5]
    changed_ranking = bundle["ranking"]
    bundle["ranking_sha256"] = service.index_sha256(changed_ranking, domain="complete_ranking_v2")
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="independent expectation"):
        select(bundle, expected_ranking_sha256=old_ranking_sha)


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), True, "0.9"])
def test_bootstrap_tensor_requires_finite_exact_real_values(bad_value: object) -> None:
    bundle = make_bundle()
    bundle["bootstrap_metric_tensor"]["values"][0][0][0] = bad_value
    if type(bad_value) is float and not np.isfinite(bad_value):
        with pytest.raises(minimum.MinimumDeploymentError, match="non-finite"):
            seal(bundle)
        return
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="finite real"):
        select(bundle)


def test_tensor_shape_and_requirement_order_are_exact() -> None:
    bundle = make_bundle()
    bundle["bootstrap_metric_tensor"]["metric_names"].reverse()
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="metric order"):
        select(bundle)

    bundle = make_bundle()
    bundle["bootstrap_metric_tensor"]["shape"][-1] = 3
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="declared shape"):
        select(bundle)


@pytest.mark.parametrize(
    ("target", "index", "replacement", "message"),
    [
        ("ratio_grid", 2, True, "formal dual grid"),
        ("ratio_grid", 2, 1, "formal dual grid"),
        ("tensor_shape", 0, 199.0, "declared shape"),
        ("tensor_shape", 2, 2.0, "declared shape"),
    ],
)
def test_numeric_equality_cannot_bypass_exact_grid_or_shape_types(
    target: str,
    index: int,
    replacement: object,
    message: str,
) -> None:
    bundle = make_bundle()
    if target == "ratio_grid":
        bundle["budget_design"]["n_s_over_K_op_grid"][index] = replacement
    else:
        bundle["bootstrap_metric_tensor"]["shape"][index] = replacement
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match=message):
        select(bundle)


def test_extra_future_payload_is_rejected_by_exact_input_schema() -> None:
    bundle = make_bundle()
    bundle["future_values"] = [1.0, 2.0]
    seal(bundle)
    with pytest.raises(minimum.MinimumDeploymentError, match="frozen schema"):
        select(bundle)


def test_tampered_record_fails_complete_recomputation() -> None:
    bundle = make_bundle()
    result = select(bundle)
    result["selection"]["k"] = 4
    body = dict(result)
    body.pop("record_identity_sha256")
    result["record_identity_sha256"] = minimum.canonical_sha256(body)
    with pytest.raises(minimum.MinimumDeploymentError, match="differs from recomputation"):
        minimum.verify_minimum_deployment_record(result, bundle, **arguments(bundle))


@pytest.mark.parametrize(
    "raw",
    [
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{ "a":1}',
        b"[1,2,3]",
    ],
)
def test_strict_json_loader_rejects_duplicate_nonfinite_noncanonical_or_nonobject(
    raw: bytes,
) -> None:
    with pytest.raises(minimum.MinimumDeploymentError):
        minimum.load_canonical_json_bytes(raw)
    valid = {"a": 1, "b": [True, None, 2.0]}
    encoded = minimum.canonical_json_bytes(valid)
    assert minimum.load_canonical_json_bytes(encoded) == valid


def test_default_entry_is_zero_action_and_source_has_no_io_or_network_imports() -> None:
    assert minimum.default_local_plan() == {
        "input_schema": minimum.INPUT_SCHEMA,
        "network_access": False,
        "output_schema": minimum.OUTPUT_SCHEMA,
        "scientific_computation_started": False,
        "selection_performed": False,
        "writes_performed": False,
    }
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    imported = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported.update(
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    )
    assert imported.isdisjoint({"paramiko", "requests", "socket", "subprocess", "urllib"})
