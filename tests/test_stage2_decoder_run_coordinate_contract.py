from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import types
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_decoder_run_coordinate_contract as contract
from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking

V3_SOURCE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts/revision/stage2_decoder_run_coordinate_contract.py"
)
EXPECTED_V3_SOURCE_SHA256 = "491430c989272df7ee5dc66db68e9af41b409c684de6caedab0b841a502ccbda"


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def formal_case(*, decoder_ids: tuple[str, ...] = tuple(service.DECODER_CONTRACTS)) -> dict:
    generator = np.random.default_rng(911)
    basis, _ = np.linalg.qr(generator.normal(size=(20, 5)))
    split = service.ValidationSplitContract(
        source_row_count=18,
        policy_id="synthetic_chronological_three_way",
        policy_sha256=digest("split-policy"),
        train_indices=np.arange(10),
        validation_indices=np.arange(10, 14),
        future_holdout_indices=np.arange(14, 18),
    )
    graph_identity = digest("training-graph")
    node_order_identity = digest("node-order")
    bandwidth_identity = digest("actionable-bandwidth")
    identities = ranking.TrainingBasisIdentities(
        scale_id="synthetic_scale",
        basis_content_sha256=ranking.basis_content_sha256(basis),
        training_partition_sha256=service.index_sha256(
            split.train_indices, domain="training_indices_v2"
        ),
        node_order_sha256=node_order_identity,
        graph_sha256=graph_identity,
        actionable_bandwidth_sha256=bandwidth_identity,
    )
    guided = ranking.build_stage1_guided_complete_ranking(
        basis,
        identities=identities,
        reserved_nodes=(18, 19),
    )
    manifest = service.build_validation_manifest(
        scale_id="synthetic_scale",
        ranking=guided.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        split=split,
        source_identity_sha256=digest("validation-visible-source"),
        stage1_guided_result=guided,
        stage1_guided_basis=basis,
        expected_node_order_sha256=node_order_identity,
        expected_actionable_bandwidth_sha256=bandwidth_identity,
        budget_design=service.FORMAL_BUDGET_DESIGN,
        model_seeds=(0,),
        decoder_ids=decoder_ids,
        sentinel=service.SentinelInterface((18, 19)),
        train_graph_identity_sha256=graph_identity,
        train_spectral_feature_identity_sha256=digest("spectral-features"),
    )
    manifest_bytes = service.canonical_json_bytes(manifest)
    return {
        "service_manifest_bytes": manifest_bytes,
        "fixed_v3_source_bytes": V3_SOURCE_PATH.read_bytes(),
        "expected_service_manifest_file_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "expected_service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
        "expected_service_plan_identity_sha256": manifest["plan_identity_sha256"],
        "stage1_guided_basis": basis,
        "expected_node_order_sha256": node_order_identity,
        "expected_actionable_bandwidth_sha256": bandwidth_identity,
        "expected_v3_source_sha256": EXPECTED_V3_SOURCE_SHA256,
        "decoder_run_specifications": [
            {
                "decoder_id": decoder_id,
                "decoder_stochasticity": contract.STOCHASTIC_DECODER,
                "model_run_coordinates": [3, 7],
            }
            for decoder_id in service.DECODER_CONTRACTS
        ]
        + [
            {
                "decoder_id": "train_only_sample_lmmse",
                "decoder_stochasticity": contract.DETERMINISTIC_DECODER,
                "model_run_coordinates": [0],
            }
        ],
        "additional_decoder_contracts": contract.registered_additional_decoder_contracts(),
    }


def build(case: dict | None = None) -> dict:
    values = formal_case() if case is None else case
    payload = values["service_manifest_bytes"]
    implementation = externally_verified_v3_module(values)
    arguments = {
        key: value
        for key, value in values.items()
        if key
        not in {
            "service_manifest_bytes",
            "fixed_v3_source_bytes",
            "expected_v3_source_sha256",
        }
    }
    try:
        return implementation._build_decoder_run_coordinate_contract_from_source_assertion(
            payload,
            asserted_v3_source_sha256=EXPECTED_V3_SOURCE_SHA256,
            source_assertion_origin="external_fixed_source_consumer",
            **arguments,
        )
    except implementation.ContractError as exc:
        raise contract.ContractError(str(exc)) from exc


def verify(value: dict, case: dict) -> None:
    payload = case["service_manifest_bytes"]
    implementation = externally_verified_v3_module(case)
    arguments = {
        key: item
        for key, item in case.items()
        if key
        not in {
            "service_manifest_bytes",
            "fixed_v3_source_bytes",
            "expected_v3_source_sha256",
        }
    }
    try:
        implementation._verify_decoder_run_coordinate_contract_from_source_assertion(
            value,
            payload,
            asserted_v3_source_sha256=EXPECTED_V3_SOURCE_SHA256,
            source_assertion_origin="external_fixed_source_consumer",
            **arguments,
        )
    except implementation.ContractError as exc:
        raise contract.ContractError(str(exc)) from exc


def externally_verified_v3_module(case: dict) -> types.ModuleType:
    source = case["fixed_v3_source_bytes"]
    expected = case["expected_v3_source_sha256"]
    if type(source) is not bytes:
        raise ValueError("external v3 source must be immutable bytes")
    if expected != EXPECTED_V3_SOURCE_SHA256:
        raise ValueError("external v3 source identity differs before execution")
    # This is the independent trust decision and must happen before compile/exec.
    if hashlib.sha256(source).hexdigest() != EXPECTED_V3_SOURCE_SHA256:
        raise ValueError("external v3 source identity differs before execution")
    name = f"_fixed_stage2_decoder_v3_{EXPECTED_V3_SOURCE_SHA256[:16]}"
    filename = f"<fixed-stage2-decoder-v3-{EXPECTED_V3_SOURCE_SHA256[:16]}>"
    implementation = types.ModuleType(name)
    implementation.__file__ = filename
    previous = sys.modules.get(name)
    sys.modules[name] = implementation
    try:
        exec(compile(source, filename, "exec", dont_inherit=True), implementation.__dict__)
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
    implementation.REPOSITORY_ROOT = V3_SOURCE_PATH.parents[2]
    return implementation


def caller_asserted_build(case: dict) -> dict:
    payload = case["service_manifest_bytes"]
    arguments = {key: value for key, value in case.items() if key != "service_manifest_bytes"}
    return contract.build_decoder_run_coordinate_contract(payload, **arguments)


def ambient_build(case: dict) -> dict:
    payload = case["service_manifest_bytes"]
    excluded = {
        "service_manifest_bytes",
        "fixed_v3_source_bytes",
        "expected_v3_source_sha256",
    }
    arguments = {key: value for key, value in case.items() if key not in excluded}
    return contract.build_ambient_decoder_run_coordinate_contract(payload, **arguments)


def rehash_outer(value: dict) -> None:
    value.pop("contract_identity_sha256", None)
    value["contract_identity_sha256"] = contract.canonical_sha256(value)


def rehash_v2_manifest(value: dict) -> None:
    plan = dict(value)
    plan.pop("manifest_identity_sha256", None)
    plan.pop("plan_identity_sha256", None)
    plan.pop("runs", None)
    plan_identity = service.canonical_sha256(plan)
    value["plan_identity_sha256"] = plan_identity
    grid = tuple(
        service.FormalRetentionPoint(
            k=point["k"],
            realized_q=point["realized_q"],
            realized_n_s_over_k_op=point["realized_n_s_over_K_op"],
            prefix_sha256=point["prefix_sha256"],
            sources=tuple(point["sources"]),
        )
        for point in value["retention_grid"]
    )
    value["runs"] = service._build_run_records(
        plan_identity_sha256=plan_identity,
        scale_id=value["scale_id"],
        decoder_ids=tuple(item["decoder_id"] for item in value["decoder_contracts"]),
        model_seeds=tuple(value["model_seeds"]),
        grid=grid,
    )
    outer = dict(value)
    outer.pop("manifest_identity_sha256", None)
    value["manifest_identity_sha256"] = service.canonical_sha256(outer)


def test_build_inherits_all_v2_arms_and_fixed_lmmse_with_decoder_specific_coordinates() -> None:
    case = formal_case()
    value = build(case)
    decoder_records = value["decoder_contracts"]
    assert [item["decoder_id"] for item in decoder_records] == [
        *service.DECODER_CONTRACTS,
        "train_only_sample_lmmse",
    ]
    assert [item["provenance"]["kind"] for item in decoder_records] == [
        "inherited_v2_transformer_arm",
        "inherited_v2_transformer_arm",
        "inherited_v2_transformer_arm",
        "fixed_additional_decoder",
    ]
    assert decoder_records[-1]["decoder_stochasticity"] == contract.DETERMINISTIC_DECODER
    assert decoder_records[-1]["model_run_coordinates"] == [0]
    budget_count = len(value["formal_budgets"])
    assert len(value["runs"]) == budget_count * (3 * 2 + 1)
    assert value["execution_scope"] == {
        "contract_generation_only": True,
        "file_write": False,
        "model_execution": False,
        "process_launch": False,
        "network_access": False,
    }
    assert value["formal_source_execution"] == {
        "asserted_v3_source_sha256": EXPECTED_V3_SOURCE_SHA256,
        "assertion_origin": "external_fixed_source_consumer",
        "authenticated": False,
        "authority_scope": "external_consumer_required",
        "mode": "unprivileged_core_contract_generation",
        "submission_eligible": False,
    }
    verify(value, case)


def test_ambient_builder_is_explicitly_unauthenticated_and_formal_verify_rejects_it() -> None:
    case = formal_case()
    value = ambient_build(case)
    assert value["formal_source_execution"] == {
        "asserted_v3_source_sha256": None,
        "assertion_origin": "ambient_import",
        "authenticated": False,
        "authority_scope": "external_consumer_required",
        "mode": "unprivileged_core_contract_generation",
        "submission_eligible": False,
    }
    assert value["implementation_sources"]["run_coordinate_v3_source_sha256"] is None
    with pytest.raises(contract.ContractError, match="independent reconstruction"):
        verify(value, case)

    arguments = {
        key: item
        for key, item in case.items()
        if key
        not in {
            "service_manifest_bytes",
            "fixed_v3_source_bytes",
            "expected_v3_source_sha256",
        }
    }
    asserted = contract._build_decoder_run_coordinate_contract_from_source_assertion(
        case["service_manifest_bytes"],
        asserted_v3_source_sha256=case["expected_v3_source_sha256"],
        source_assertion_origin="external_fixed_source_consumer",
        **arguments,
    )
    assert asserted["formal_source_execution"]["authenticated"] is False
    assert asserted["formal_source_execution"]["submission_eligible"] is False


def test_module_metadata_and_zero_digest_cannot_mint_core_authority(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = formal_case()
    arguments = {
        key: item
        for key, item in case.items()
        if key
        not in {
            "service_manifest_bytes",
            "fixed_v3_source_bytes",
            "expected_v3_source_sha256",
        }
    }
    forged_digest = "0" * 64
    monkeypatch.setattr(contract, "__name__", f"_fixed_stage2_decoder_v3_{forged_digest[:16]}")
    monkeypatch.setattr(contract, "__file__", f"<fixed-stage2-decoder-v3-{forged_digest[:16]}>")
    value = contract._build_decoder_run_coordinate_contract_from_source_assertion(
        case["service_manifest_bytes"],
        asserted_v3_source_sha256=forged_digest,
        source_assertion_origin="external_fixed_source_consumer",
        **arguments,
    )
    assert value["implementation_sources"]["run_coordinate_v3_source_sha256"] == forged_digest
    assert value["formal_source_execution"] == {
        "asserted_v3_source_sha256": forged_digest,
        "assertion_origin": "external_fixed_source_consumer",
        "authenticated": False,
        "authority_scope": "external_consumer_required",
        "mode": "unprivileged_core_contract_generation",
        "submission_eligible": False,
    }


def test_caller_asserted_builder_never_executes_the_caller_supplied_source_bytes() -> None:
    case = formal_case()
    source = case["fixed_v3_source_bytes"] + (
        b"\nraise RuntimeError('caller-supplied bytes must never execute')\n"
    )
    case["fixed_v3_source_bytes"] = source
    case["expected_v3_source_sha256"] = hashlib.sha256(source).hexdigest()
    value = caller_asserted_build(case)
    assert value["formal_source_execution"] == {
        "asserted_v3_source_sha256": case["expected_v3_source_sha256"],
        "assertion_origin": "caller_supplied_bytes",
        "authenticated": False,
        "authority_scope": "external_consumer_required",
        "mode": "unprivileged_core_contract_generation",
        "submission_eligible": False,
    }
    assert (
        value["implementation_sources"]["run_coordinate_v3_source_sha256"]
        == case["expected_v3_source_sha256"]
    )
    with pytest.raises(ValueError, match="identity differs before execution"):
        externally_verified_v3_module(case)


def test_public_verifier_is_limited_to_caller_asserted_nonformal_drafts() -> None:
    case = formal_case()
    payload = case["service_manifest_bytes"]
    arguments = {key: value for key, value in case.items() if key != "service_manifest_bytes"}
    draft = caller_asserted_build(case)
    contract.verify_decoder_run_coordinate_contract(draft, payload, **arguments)
    with pytest.raises(contract.ContractError, match="independent reconstruction"):
        verify(draft, case)

    formal = build(case)
    with pytest.raises(contract.ContractError, match="independent reconstruction"):
        contract.verify_decoder_run_coordinate_contract(formal, payload, **arguments)


def test_formal_builder_ignores_synchronized_ambient_path_and_reader_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = formal_case()
    fake = tmp_path / "scripts/revision/stage2_decoder_run_coordinate_contract.py"
    fake.parent.mkdir(parents=True)
    fake.write_bytes(case["fixed_v3_source_bytes"])
    monkeypatch.setattr(contract, "REPOSITORY_ROOT", tmp_path)
    monkeypatch.setattr(
        contract,
        "SELF_SOURCE_RELATIVE_PATH",
        Path("scripts/revision/stage2_decoder_run_coordinate_contract.py"),
    )
    monkeypatch.setattr(contract, "__file__", str(fake))

    def forged_reader(*_args: object, **_kwargs: object) -> bytes:
        return b"ambient-reader-replacement"

    monkeypatch.setattr(contract, "_stable_source_bytes", forged_reader)
    value = build(case)
    assert value["formal_source_execution"]["authenticated"] is False
    assert value["formal_source_execution"]["submission_eligible"] is False
    assert (
        value["implementation_sources"]["run_coordinate_v3_source_sha256"]
        == case["expected_v3_source_sha256"]
    )


def test_every_run_binds_full_v2_lineage_ranking_budget_prefix_and_unique_artifacts() -> None:
    value = build()
    budget_by_index = {item["budget_index"]: item for item in value["formal_budgets"]}
    checkpoint_ids: set[str] = set()
    prediction_ids: set[str] = set()
    for run in value["runs"]:
        budget = budget_by_index[run["budget_index"]]
        assert run["service_manifest_file_sha256"] == value["service_manifest"]["file_sha256"]
        assert (
            run["service_manifest_identity_sha256"]
            == value["service_manifest"]["manifest_identity_sha256"]
        )
        assert (
            run["service_plan_identity_sha256"] == value["service_manifest"]["plan_identity_sha256"]
        )
        assert run["complete_ranking_sha256"] == value["complete_ranking_sha256"]
        assert run["budget_identity_sha256"] == budget["budget_identity_sha256"]
        assert run["prefix_sha256"] == budget["service_budget"]["prefix_sha256"]
        assert budget["selected_node_indices"] == value["complete_ranking"][: run["k"]]
        checkpoint_ids.add(run["checkpoint_artifact_identity_sha256"])
        prediction_ids.add(run["prediction_artifact_identity_sha256"])
    assert len(checkpoint_ids) == len(value["runs"])
    assert len(prediction_ids) == len(value["runs"])
    assert checkpoint_ids.isdisjoint(prediction_ids)


@pytest.mark.parametrize(
    ("decoder_id", "coordinates", "message"),
    [
        ("true_none", [4], "at least two"),
        ("true_none", [4, 4], "strictly increasing"),
        ("true_none", [7, 3], "strictly increasing"),
        ("true_none", [-1, 3], "non-negative"),
        ("true_none", [False, 3], "non-negative"),
        ("train_only_sample_lmmse", [0, 1], "exactly coordinate"),
        ("train_only_sample_lmmse", [1], "exactly coordinate"),
    ],
)
def test_coordinate_semantics_reject_invalid_or_nondeterministic_assignments(
    decoder_id: str, coordinates: list, message: str
) -> None:
    case = formal_case()
    record = next(
        item for item in case["decoder_run_specifications"] if item["decoder_id"] == decoder_id
    )
    record["model_run_coordinates"] = coordinates
    with pytest.raises(contract.ContractError, match=message):
        build(case)


def test_inherited_transformer_arm_cannot_be_relabelled_deterministic() -> None:
    case = formal_case()
    record = case["decoder_run_specifications"][0]
    record["decoder_stochasticity"] = contract.DETERMINISTIC_DECODER
    record["model_run_coordinates"] = [0]
    with pytest.raises(contract.ContractError, match="Transformer decoder arms require stochastic"):
        build(case)


def test_stage1_basis_shape_and_size_preflight_runs_before_any_copy() -> None:
    class CoercionProbe:
        called = False

        def __array__(self) -> np.ndarray:
            self.called = True
            return np.eye(2)

    probe = CoercionProbe()
    list_case = formal_case()
    list_case["stage1_guided_basis"] = probe
    huge_case = formal_case()
    huge_case["stage1_guided_basis"] = np.lib.stride_tricks.as_strided(
        np.zeros(1, dtype=np.float64),
        shape=(contract.MAX_STAGE1_GUIDANCE_COPY_BYTES // 8 + 1, 1),
        strides=(0, 0),
    )
    with pytest.raises(contract.ContractError, match="exact NumPy array before copy"):
        build(list_case)
    assert probe.called is False

    with pytest.raises(contract.ContractError, match="pre-copy memory limit"):
        build(huge_case)


def test_coordinate_and_total_run_limits_precede_run_expansion() -> None:
    too_many_coordinates = formal_case()
    too_many_coordinates["decoder_run_specifications"][0]["model_run_coordinates"] = list(
        range(contract.MAX_MODEL_RUN_COORDINATES + 1)
    )
    with pytest.raises(contract.ContractError, match="coordinate-count limit"):
        build(too_many_coordinates)

    excessive_runs = formal_case()
    for record in excessive_runs["decoder_run_specifications"][:3]:
        record["model_run_coordinates"] = list(range(512))
    with pytest.raises(contract.ContractError, match="run count exceeds"):
        build(excessive_runs)


def test_total_run_preflight_precedes_sources_basis_copy_and_budget_expansion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = formal_case()
    manifest = json.loads(case["service_manifest_bytes"])
    coordinate_count = sum(
        len(record["model_run_coordinates"]) for record in case["decoder_run_specifications"]
    )
    oversized_budget_count = contract.MAX_FORMAL_RUN_RECORDS // coordinate_count + 1
    manifest["retention_grid"] = [
        deepcopy(manifest["retention_grid"][0]) for _ in range(oversized_budget_count)
    ]
    case["service_manifest_bytes"] = service.canonical_json_bytes(manifest)

    touched: list[str] = []

    def forbidden(label: str):
        def fail(*_args: object, **_kwargs: object) -> object:
            touched.append(label)
            raise AssertionError(f"{label} must not run before total-run rejection")

        return fail

    monkeypatch.setattr(contract, "_verify_frozen_implementations", forbidden("source loading"))
    monkeypatch.setattr(contract, "_preflight_stage1_guided_basis", forbidden("basis copy"))
    monkeypatch.setattr(contract, "_formal_budgets", forbidden("budget expansion"))
    with pytest.raises(contract.ContractError, match="run count exceeds"):
        ambient_build(case)
    assert touched == []


def test_registry_cardinality_is_rejected_before_record_copy_or_source_loading(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("later parsing, copying, or source loading must not occur")

    original_exact_dict = contract._exact_dict
    additions = contract.registered_additional_decoder_contracts()
    additions.append(deepcopy(additions[0]))
    monkeypatch.setattr(contract, "_exact_dict", forbidden)
    with pytest.raises(contract.ContractError, match="additional decoder contract count"):
        contract._validated_additional_contracts(additions)

    case = formal_case()
    case["decoder_run_specifications"].pop()
    decoder_ids = [*contract.TRANSFORMER_DECODER_IDS, "train_only_sample_lmmse"]
    fixed = {"train_only_sample_lmmse": contract.registered_additional_decoder_contracts()[0]}
    with pytest.raises(contract.ContractError, match="run specifications count"):
        contract._validated_run_specs(
            case["decoder_run_specifications"],
            decoder_ids=decoder_ids,
            fixed_additional=fixed,
        )

    monkeypatch.setattr(contract, "_exact_dict", original_exact_dict)
    monkeypatch.setattr(contract, "_verify_frozen_implementations", forbidden)
    with pytest.raises(contract.ContractError, match="run specifications count"):
        ambient_build(case)


def test_run_specifications_reject_missing_duplicate_reordered_and_unknown_decoders() -> None:
    for mutation in ("missing", "duplicate", "reordered", "unknown"):
        case = formal_case()
        specs = case["decoder_run_specifications"]
        if mutation == "missing":
            specs.pop()
        elif mutation == "duplicate":
            specs[-1] = deepcopy(specs[0])
        elif mutation == "reordered":
            specs[0], specs[1] = specs[1], specs[0]
        else:
            specs[0]["decoder_id"] = "free_form_decoder"
        with pytest.raises(contract.ContractError, match="decoder run specifications"):
            build(case)


def test_v2_manifest_must_contain_all_three_transformer_arms_in_frozen_order() -> None:
    case = formal_case(decoder_ids=("true_none", "spectral_only"))
    with pytest.raises(contract.ContractError, match="inherited exactly"):
        build(case)


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("scientific_label", "invented baseline"),
        ("decoder_contract_schema", "rewrapped_v2"),
        ("decoder_source_sha256", "0" * 64),
        ("stage1_role", "uses_validation_to_place"),
        ("decoder_stochasticity", "stochastic_fixed_seed_ensemble"),
        ("model_run_coordinates", [0, 1]),
    ],
)
def test_additional_decoder_registration_is_content_fixed(field: str, replacement: object) -> None:
    case = formal_case()
    case["additional_decoder_contracts"][0][field] = replacement
    with pytest.raises(contract.ContractError, match="frozen registry"):
        build(case)


def test_additional_decoder_registry_rejects_omission_and_free_injection() -> None:
    missing = formal_case()
    missing["additional_decoder_contracts"] = []
    with pytest.raises(contract.ContractError, match="frozen registry"):
        build(missing)

    injected = formal_case()
    extra = deepcopy(injected["additional_decoder_contracts"][0])
    extra["decoder_id"] = "free_form_decoder"
    injected["additional_decoder_contracts"].append(extra)
    with pytest.raises(contract.ContractError, match="frozen registry"):
        build(injected)


@pytest.mark.parametrize(
    "field",
    [
        "expected_service_manifest_file_sha256",
        "expected_service_manifest_identity_sha256",
        "expected_service_plan_identity_sha256",
        "expected_node_order_sha256",
        "expected_actionable_bandwidth_sha256",
    ],
)
def test_all_expected_v2_and_stage1_identities_are_external_and_mandatory(field: str) -> None:
    case = formal_case()
    case[field] = digest(f"wrong-{field}")
    with pytest.raises(contract.ContractError):
        build(case)


def test_service_manifest_parser_rejects_noncanonical_duplicate_and_nonfinite_json() -> None:
    case = formal_case()
    canonical = case["service_manifest_bytes"]
    parsed = json.loads(canonical)

    noncanonical = json.dumps(parsed, indent=2).encode("utf-8")
    case["service_manifest_bytes"] = noncanonical
    case["expected_service_manifest_file_sha256"] = hashlib.sha256(noncanonical).hexdigest()
    with pytest.raises(contract.ContractError, match="canonical representation"):
        build(case)

    duplicate = b'{"schema":"x","schema":"y"}\n'
    with pytest.raises(contract.ContractError, match="duplicate JSON member"):
        contract._parse_canonical_service_manifest(duplicate)
    with pytest.raises(contract.ContractError, match="non-finite JSON constant"):
        contract._parse_canonical_service_manifest(b'{"value":NaN}\n')


def test_self_consistent_v2_rewrap_is_rejected_by_private_frozen_semantic_verifier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = formal_case()
    manifest = json.loads(case["service_manifest_bytes"])
    manifest["decoder_contracts"][0]["scientific_label"] = "rewrapped-label"
    rehash_v2_manifest(manifest)
    payload = service.canonical_json_bytes(manifest)
    case.update(
        {
            "service_manifest_bytes": payload,
            "expected_service_manifest_file_sha256": hashlib.sha256(payload).hexdigest(),
            "expected_service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
            "expected_service_plan_identity_sha256": manifest["plan_identity_sha256"],
        }
    )
    monkeypatch.setattr(service, "verify_manifest_identity", lambda *_args, **_kwargs: None)
    with pytest.raises(contract.ContractError, match="full semantic verification"):
        build(case)


def test_formal_only_rejects_a_valid_legacy_v2_manifest() -> None:
    ranking_value = service.build_complete_ranking(100, method="random", ranking_seed=17)
    split = service.ValidationSplitContract(
        source_row_count=30,
        policy_id="legacy",
        policy_sha256=digest("legacy-split"),
        train_indices=np.arange(20),
        validation_indices=np.arange(20, 25),
        future_holdout_indices=np.arange(25, 30),
    )
    manifest = service.build_validation_manifest(
        scale_id="legacy",
        ranking=ranking_value,
        placement_method="random",
        ranking_seed=17,
        split=split,
        source_identity_sha256=digest("source"),
        model_seeds=(0,),
        train_graph_identity_sha256=digest("graph"),
        train_spectral_feature_identity_sha256=digest("spectral"),
    )
    payload = service.canonical_json_bytes(manifest)
    case = formal_case()
    case.update(
        {
            "service_manifest_bytes": payload,
            "expected_service_manifest_file_sha256": hashlib.sha256(payload).hexdigest(),
            "expected_service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
            "expected_service_plan_identity_sha256": manifest["plan_identity_sha256"],
        }
    )
    with pytest.raises(contract.ContractError, match="formal v2 budget"):
        build(case)


def test_self_consistent_v3_rewrap_cannot_replace_or_omit_run_coordinates() -> None:
    case = formal_case()
    original = build(case)
    for mutation in ("coordinate", "omit", "duplicate"):
        forged = deepcopy(original)
        if mutation == "coordinate":
            forged["runs"][0]["model_run_coordinate"] = 999
            run_basis = dict(forged["runs"][0])
            run_basis.pop("checkpoint_artifact_identity_sha256")
            run_basis.pop("prediction_artifact_identity_sha256")
            forged["runs"][0]["checkpoint_artifact_identity_sha256"] = contract.canonical_sha256(
                {"artifact_kind": "decoder_checkpoint", **run_basis}
            )
            forged["runs"][0]["prediction_artifact_identity_sha256"] = contract.canonical_sha256(
                {
                    "artifact_kind": "observation_indexed_validation_prediction",
                    **run_basis,
                }
            )
        elif mutation == "omit":
            forged["runs"].pop(0)
        else:
            forged["runs"].append(deepcopy(forged["runs"][0]))
        rehash_outer(forged)
        with pytest.raises(contract.ContractError, match="independent reconstruction"):
            verify(forged, case)


@pytest.mark.parametrize("field", ["future_rmse", "test_error", "holdout_values"])
def test_future_or_test_numeric_fields_are_rejected_even_after_outer_rehash(field: str) -> None:
    case = formal_case()
    forged = build(case)
    forged["runs"][0][field] = 0.01
    rehash_outer(forged)
    with pytest.raises(contract.ContractError, match="future/test numeric"):
        verify(forged, case)


def test_fixed_v3_bytes_isolate_formal_build_from_ambient_dependency_pin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(contract, "SERVICE_SOURCE_SHA256", "0" * 64)
    value = build()
    assert value["implementation_sources"]["service_v2_source_sha256"] == (
        "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68"
    )


def test_dependency_pin_inside_fixed_v3_bytes_fails_closed() -> None:
    case = formal_case()
    original = case["fixed_v3_source_bytes"]
    altered = original.replace(contract.SERVICE_SOURCE_SHA256.encode(), b"0" * 64)
    assert altered != original
    case["fixed_v3_source_bytes"] = altered
    case["expected_v3_source_sha256"] = hashlib.sha256(altered).hexdigest()
    with pytest.raises(ValueError, match="identity differs before execution"):
        build(case)


def test_v3_source_identity_is_external_and___file___does_not_self_attest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = formal_case()
    case["expected_v3_source_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="identity differs before execution"):
        build(case)

    fake = tmp_path / "not-the-executing-contract.py"
    fake.write_text("not executing source\n", encoding="utf-8")
    monkeypatch.setattr(contract, "__file__", str(fake))
    value = build(formal_case())
    assert (
        value["implementation_sources"]["run_coordinate_v3_source_sha256"]
        == EXPECTED_V3_SOURCE_SHA256
    )


def test_stable_source_reader_rejects_same_size_mtime_restored_rewrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    revision = tmp_path / "scripts/revision"
    revision.mkdir(parents=True)
    probe = revision / "probe.py"
    original_payload = b"A" * (2 * 1024 * 1024)
    probe.write_bytes(original_payload)
    original_status = probe.stat()
    original_read = contract.os.read
    changed = False

    def rewrite_already_read_bytes(descriptor: int, count: int) -> bytes:
        nonlocal changed
        data = original_read(descriptor, count)
        if data and not changed:
            changed = True
            with probe.open("r+b") as stream:
                stream.seek(0)
                stream.write(b"B")
                stream.flush()
                os.fsync(stream.fileno())
            os.utime(probe, ns=(original_status.st_atime_ns, original_status.st_mtime_ns))
        return data

    monkeypatch.setattr(contract.os, "read", rewrite_already_read_bytes)
    with pytest.raises(contract.ContractError, match="changed during stable read"):
        contract._stable_source_bytes(
            Path("scripts/revision/probe.py"),
            hashlib.sha256(original_payload).hexdigest(),
            root=tmp_path,
        )


def test_source_reader_does_not_compare_ctime_across_path_and_descriptor_apis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    revision = tmp_path / "scripts/revision"
    revision.mkdir(parents=True)
    probe = revision / "probe.py"
    payload = b"stable source\n"
    probe.write_bytes(payload)
    original_stat = contract.os.stat
    original_fstat = contract.os.fstat

    def path_ctime(value: object, *args: object, **kwargs: object) -> os.stat_result:
        observed = original_stat(value, *args, **kwargs)
        if Path(value) == probe:
            fields = list(observed)
            fields[9] += 10.0
            return os.stat_result(fields)
        return observed

    def descriptor_ctime(descriptor: int) -> os.stat_result:
        observed = original_fstat(descriptor)
        fields = list(observed)
        fields[9] += 20.0
        return os.stat_result(fields)

    monkeypatch.setattr(contract.os, "stat", path_ctime)
    monkeypatch.setattr(contract.os, "fstat", descriptor_ctime)
    assert (
        contract._stable_source_bytes(
            Path("scripts/revision/probe.py"),
            hashlib.sha256(payload).hexdigest(),
            root=tmp_path,
        )
        == payload
    )


def test_builder_does_not_mutate_caller_inputs() -> None:
    case = formal_case()
    manifest_before = bytes(case["service_manifest_bytes"])
    specs_before = deepcopy(case["decoder_run_specifications"])
    additions_before = deepcopy(case["additional_decoder_contracts"])
    build(case)
    assert case["service_manifest_bytes"] == manifest_before
    assert case["decoder_run_specifications"] == specs_before
    assert case["additional_decoder_contracts"] == additions_before


def test_default_module_entry_is_zero_action_and_creates_no_files(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    before = sorted(path.name for path in tmp_path.iterdir())
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(root)
    result = subprocess.run(
        [sys.executable, "-m", "scripts.revision.stage2_decoder_run_coordinate_contract"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "schema": contract.SCHEMA,
        "status": "zero_action",
        "file_write": False,
        "model_execution": False,
        "process_launch": False,
        "network_access": False,
    }
    assert sorted(path.name for path in tmp_path.iterdir()) == before


def test_cli_has_no_production_or_execution_mode() -> None:
    with pytest.raises(contract.ContractError, match="no production or execution CLI"):
        contract.main(["--production"])
