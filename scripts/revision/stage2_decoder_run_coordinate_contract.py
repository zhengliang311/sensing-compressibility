"""Pure Stage 2 decoder-specific run-coordinate contract (v3).

This module upgrades the frozen retention--service v2 plan without changing it.
It re-verifies one canonical v2 manifest, inherits every v2 Transformer arm,
admits only explicitly frozen additional decoder contracts, and derives fresh
checkpoint and observation-indexed prediction identities for every
decoder-specific run coordinate and every formal sensor budget.  Its public
builders create non-submission-eligible drafts only.  A formal consumer may
independently pin and stable-read this source before execution and privately
load those bytes, but the resulting core record remains an unprivileged source
assertion.  Any authority or submission eligibility must be established and
wrapped by a separately fixed consumer outside this module.

There is deliberately no file writer, model runner, process launcher, or
network interface.  The command-line default is a zero-action description.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import sys
import types
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA = "stage2_decoder_run_coordinate_contract_v3"
PHASE = "validation_only_nonexecuting_contract"

STOCHASTIC_DECODER = "stochastic_fixed_seed_ensemble"
DETERMINISTIC_DECODER = "deterministic_single_run"
TRANSFORMER_DECODER_IDS = ("true_none", "spectral_only", "train_only_graph_support")

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SELF_SOURCE_RELATIVE_PATH = Path("scripts/revision/stage2_decoder_run_coordinate_contract.py")
SERVICE_SOURCE_RELATIVE_PATH = Path("scripts/revision/stage2_retention_service_validation.py")
SERVICE_SOURCE_SHA256 = "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68"
RANKING_SOURCE_RELATIVE_PATH = Path("scripts/revision/stage2_stage1_guided_complete_ranking.py")
RANKING_SOURCE_SHA256 = "3227c0732aa94139c8f9913142e813381929f9ac9bad028819eb1ed568178b1d"
SAMPLE_LMMSE_SOURCE_RELATIVE_PATH = Path(
    "scripts/revision/stage2_train_only_sample_lmmse_validation.py"
)
# Independently reviewed train-only sample-LMMSE decoder implementation.
SAMPLE_LMMSE_SOURCE_SHA256 = "3155021828cf1c014eeceb6744f42e7578c65f53e2c2c02936e03a1102bc51bd"

MAX_SOURCE_BYTES = 8 * 2**20
MAX_SERVICE_MANIFEST_BYTES = 64 * 2**20
MAX_STAGE1_GUIDANCE_COPY_BYTES = 8 * 2**30
MAX_MODEL_RUN_COORDINATES = 1024
MAX_FORMAL_RUN_RECORDS = 4096
_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_PROTECTED_PARTITION_TOKENS = frozenset({"future", "test", "holdout", "heldout"})
_TOKEN_RE = re.compile(r"[a-z0-9]+")


class ContractError(ValueError):
    """The proposed v3 run-coordinate contract is unsafe or inconsistent."""


def _canonical_json_bytes(value: object) -> bytes:
    _require_plain_json(value)
    try:
        payload = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:  # pragma: no cover - guarded above
        raise ContractError("value is not canonical finite JSON") from exc
    return payload.encode("utf-8") + b"\n"


def canonical_sha256(value: object) -> str:
    return hashlib.sha256(_canonical_json_bytes(value)).hexdigest()


def _require_plain_json(value: object, *, path: str = "$") -> None:
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ContractError(f"non-finite number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _require_plain_json(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ContractError(f"non-string object key at {path}")
            _require_plain_json(item, path=f"{path}.{key}")
        return
    raise ContractError(f"non-plain JSON value at {path}: {type(value).__name__}")


def _require_sha256(value: object, *, label: str) -> str:
    if type(value) is not str or _SHA256_RE.fullmatch(value) is None:
        raise ContractError(f"{label} must be a lowercase SHA-256 digest")
    return value


def _exact_dict(value: object, keys: set[str], *, label: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise ContractError(f"{label} must be a plain object")
    observed = set(value)
    if observed != keys:
        raise ContractError(
            f"{label} fields differ: missing={sorted(keys - observed)}, "
            f"extra={sorted(observed - keys)}"
        )
    _require_plain_json(value, path=label)
    return dict(value)


def _reject_duplicate_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"duplicate JSON member: {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ContractError(f"non-finite JSON constant is forbidden: {value}")


def _parse_canonical_service_manifest(payload: bytes) -> dict[str, Any]:
    if type(payload) is not bytes or not payload:
        raise ContractError("v2 service manifest must be non-empty immutable bytes")
    if len(payload) > MAX_SERVICE_MANIFEST_BYTES:
        raise ContractError("v2 service manifest exceeds the fixed memory budget")
    try:
        value = json.loads(
            payload.decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicate_object,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("v2 service manifest is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise ContractError("v2 service manifest root must be a plain object")
    _require_plain_json(value, path="v2_service_manifest")
    if payload != _canonical_json_bytes(value):
        raise ContractError("v2 service manifest bytes are not its canonical representation")
    return value


def _is_reparse(status: os.stat_result) -> bool:
    return bool(int(getattr(status, "st_file_attributes", 0) or 0) & 0x400)


def _stat_signature(status: os.stat_result) -> tuple[int, ...]:
    mtime_ns = getattr(status, "st_mtime_ns", None)
    ctime_ns = getattr(status, "st_ctime_ns", None)
    return (
        int(status.st_dev),
        int(status.st_ino),
        int(status.st_mode),
        int(status.st_nlink),
        int(status.st_uid),
        int(status.st_gid),
        int(status.st_size),
        int(status.st_mtime * 1_000_000_000 if mtime_ns is None else mtime_ns),
        int(status.st_ctime * 1_000_000_000 if ctime_ns is None else ctime_ns),
    )


def _directory_signature(status: os.stat_result) -> tuple[int, ...]:
    mtime_ns = getattr(status, "st_mtime_ns", None)
    ctime_ns = getattr(status, "st_ctime_ns", None)
    return (
        int(status.st_dev),
        int(status.st_ino),
        int(status.st_mode),
        int(status.st_nlink),
        int(status.st_uid),
        int(status.st_gid),
        int(status.st_mtime * 1_000_000_000 if mtime_ns is None else mtime_ns),
        int(status.st_ctime * 1_000_000_000 if ctime_ns is None else ctime_ns),
    )


def _same_source_identity(left: os.stat_result, right: os.stat_result) -> bool:
    return (
        int(left.st_dev),
        int(left.st_ino),
        stat.S_IFMT(left.st_mode),
        int(left.st_size),
    ) == (
        int(right.st_dev),
        int(right.st_ino),
        stat.S_IFMT(right.st_mode),
        int(right.st_size),
    )


def _source_path(
    root: Path, relative_path: Path
) -> tuple[Path, list[tuple[Path, tuple[int, ...]]]]:
    candidate = Path(root)
    if not candidate.is_absolute():
        raise ContractError("frozen source root must be absolute")
    root_status = candidate.lstat()
    if (
        stat.S_ISLNK(root_status.st_mode)
        or _is_reparse(root_status)
        or not stat.S_ISDIR(root_status.st_mode)
    ):
        raise ContractError("frozen source root must be a real directory")
    if relative_path.is_absolute() or any(part in {"", ".", ".."} for part in relative_path.parts):
        raise ContractError("frozen source path must be canonical and relative")
    path = candidate.joinpath(*relative_path.parts)
    chain: list[tuple[Path, tuple[int, ...]]] = []
    directory = candidate
    for part in relative_path.parts[:-1]:
        status = directory.lstat()
        if stat.S_ISLNK(status.st_mode) or _is_reparse(status) or not stat.S_ISDIR(status.st_mode):
            raise ContractError(f"frozen source directory is not real: {directory}")
        chain.append((directory, _directory_signature(status)))
        directory = directory / part
    status = directory.lstat()
    if stat.S_ISLNK(status.st_mode) or _is_reparse(status) or not stat.S_ISDIR(status.st_mode):
        raise ContractError(f"frozen source directory is not real: {directory}")
    chain.append((directory, _directory_signature(status)))
    return path, chain


def _verify_source_directories(chain: Sequence[tuple[Path, tuple[int, ...]]]) -> None:
    for directory, expected in chain:
        observed = directory.lstat()
        if (
            stat.S_ISLNK(observed.st_mode)
            or _is_reparse(observed)
            or not stat.S_ISDIR(observed.st_mode)
            or _directory_signature(observed) != expected
        ):
            raise ContractError(f"frozen source directory changed during read: {directory}")


def _read_source_descriptor(descriptor: int, size: int, relative_path: Path) -> bytes:
    os.lseek(descriptor, 0, os.SEEK_SET)
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        chunk = os.read(descriptor, min(1024 * 1024, remaining))
        if not chunk:
            raise ContractError(f"short read from frozen source: {relative_path}")
        chunks.append(chunk)
        remaining -= len(chunk)
    if os.read(descriptor, 1):
        raise ContractError(f"frozen source grew during read: {relative_path}")
    return b"".join(chunks)


def _stable_source_bytes(
    relative_path: Path,
    expected_sha256: str,
    *,
    root: Path | None = None,
) -> bytes:
    root = REPOSITORY_ROOT if root is None else root
    expected = _require_sha256(expected_sha256, label="expected frozen source identity")
    path, chain = _source_path(root, relative_path)
    before_path = os.stat(path, follow_symlinks=False)
    if stat.S_ISLNK(before_path.st_mode) or _is_reparse(before_path):
        raise ContractError(f"frozen source is a symbolic link: {relative_path.as_posix()}")
    if not stat.S_ISREG(before_path.st_mode) or before_path.st_size > MAX_SOURCE_BYTES:
        raise ContractError(f"frozen source is not an admissible regular file: {relative_path}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ContractError(f"cannot open frozen source: {relative_path.as_posix()}") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or not _same_source_identity(before, before_path)
            or before.st_size > MAX_SOURCE_BYTES
        ):
            raise ContractError(f"frozen source is not an admissible regular file: {relative_path}")
        first = _read_source_descriptor(descriptor, int(before.st_size), relative_path)
        middle = os.fstat(descriptor)
        second = _read_source_descriptor(descriptor, int(before.st_size), relative_path)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    path_after = os.stat(path, follow_symlinks=False)
    if (
        _stat_signature(before) != _stat_signature(middle)
        or _stat_signature(middle) != _stat_signature(after)
        or _stat_signature(before_path) != _stat_signature(path_after)
        or not _same_source_identity(after, path_after)
        or first != second
    ):
        raise ContractError(f"frozen source changed during stable read: {relative_path}")
    _verify_source_directories(chain)
    if hashlib.sha256(second).hexdigest() != expected:
        raise ContractError(f"frozen source identity differs: {relative_path.as_posix()}")
    return second


def _private_module(source: bytes, *, name: str, filename: str) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__ = filename
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        code = compile(source, filename, "exec", dont_inherit=True)
        exec(code, module.__dict__)
    except (SyntaxError, ValueError) as exc:
        raise ContractError(f"frozen source cannot be loaded: {filename}") from exc
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
    return module


def _verify_frozen_implementations(
    *, asserted_v3_source_sha256: str | None
) -> tuple[types.ModuleType, types.ModuleType, dict[str, Any]]:
    service_bytes = _stable_source_bytes(SERVICE_SOURCE_RELATIVE_PATH, SERVICE_SOURCE_SHA256)
    ranking_bytes = _stable_source_bytes(RANKING_SOURCE_RELATIVE_PATH, RANKING_SOURCE_SHA256)
    lmmse_bytes = _stable_source_bytes(
        SAMPLE_LMMSE_SOURCE_RELATIVE_PATH, SAMPLE_LMMSE_SOURCE_SHA256
    )
    if asserted_v3_source_sha256 is not None:
        _require_sha256(
            asserted_v3_source_sha256,
            label="asserted v3 source identity",
        )
    ranking_impl = _private_module(
        ranking_bytes,
        name=f"_frozen_stage2_ranking_{RANKING_SOURCE_SHA256[:16]}",
        filename=f"<frozen-stage2-ranking-{RANKING_SOURCE_SHA256[:16]}>",
    )
    service_impl = _private_module(
        service_bytes,
        name=f"_frozen_stage2_service_{SERVICE_SOURCE_SHA256[:16]}",
        filename=f"<frozen-stage2-service-{SERVICE_SOURCE_SHA256[:16]}>",
    )
    service_impl.guided_ranking = ranking_impl
    if service_impl.CONTRACT != "stage2_retention_service_validation_only_v2":
        raise ContractError("loaded v2 service contract schema differs")
    if ranking_impl.SCHEMA != "stage2_stage1_guided_complete_ranking_v1":
        raise ContractError("loaded Stage 1 ranking contract schema differs")
    if tuple(service_impl.DECODER_CONTRACTS) != TRANSFORMER_DECODER_IDS:
        raise ContractError("frozen v2 Transformer decoder registry differs")
    identities = {
        "service_v2_source_sha256": hashlib.sha256(service_bytes).hexdigest(),
        "ranking_v1_source_sha256": hashlib.sha256(ranking_bytes).hexdigest(),
        "sample_lmmse_source_sha256": hashlib.sha256(lmmse_bytes).hexdigest(),
        "run_coordinate_v3_source_sha256": asserted_v3_source_sha256,
    }
    return service_impl, ranking_impl, identities


def _sample_lmmse_registry_basis() -> dict[str, Any]:
    return {
        "decoder_id": "train_only_sample_lmmse",
        "scientific_label": "train-only sample-LMMSE",
        "decoder_contract_schema": "stage2_train_only_sample_lmmse_validation_v1",
        "decoder_source_relative_path": SAMPLE_LMMSE_SOURCE_RELATIVE_PATH.as_posix(),
        "decoder_source_sha256": SAMPLE_LMMSE_SOURCE_SHA256,
        "decoder_stochasticity": DETERMINISTIC_DECODER,
        "model_run_coordinates": [0],
        "stage1_role": "placement_and_budget_only",
        "prediction_semantics": ("decoder_prediction_before_observed_retained_truth_substitution"),
        "partition_scope": "training_and_validation_visible_only",
    }


def registered_additional_decoder_contracts() -> list[dict[str, Any]]:
    """Return the complete content-fixed additional-decoder registry."""

    basis = _sample_lmmse_registry_basis()
    return [{**basis, "decoder_contract_identity_sha256": canonical_sha256(basis)}]


_ADDITIONAL_KEYS = set(_sample_lmmse_registry_basis()) | {"decoder_contract_identity_sha256"}
_RUN_SPEC_KEYS = {"decoder_id", "decoder_stochasticity", "model_run_coordinates"}


def _validated_additional_contracts(value: object) -> list[dict[str, Any]]:
    if type(value) is not list:
        raise ContractError("additional decoder contracts must be an ordered plain list")
    expected = registered_additional_decoder_contracts()
    if len(value) != len(expected):
        raise ContractError("additional decoder contract count differs from the frozen registry")
    observed = [
        _exact_dict(item, _ADDITIONAL_KEYS, label=f"additional decoder contract {index}")
        for index, item in enumerate(value)
    ]
    if _canonical_json_bytes(observed) != _canonical_json_bytes(expected):
        raise ContractError("additional decoder contracts differ from the frozen registry")
    return observed


def _validated_coordinates(value: object, *, stochasticity: str, label: str) -> list[int]:
    if type(value) is not list or not value:
        raise ContractError(f"{label} must be a non-empty ordered plain list")
    if len(value) > MAX_MODEL_RUN_COORDINATES:
        raise ContractError(f"{label} exceeds the fixed coordinate-count limit")
    if any(type(item) is not int or item < 0 for item in value):
        raise ContractError(f"{label} must contain non-negative exact integers")
    coordinates = list(value)
    if coordinates != sorted(set(coordinates)):
        raise ContractError(f"{label} must be strictly increasing and unique")
    if stochasticity == DETERMINISTIC_DECODER:
        if coordinates != [0]:
            raise ContractError("deterministic decoder requires exactly coordinate (0,)")
    elif stochasticity == STOCHASTIC_DECODER:
        if len(coordinates) < 2:
            raise ContractError("stochastic decoder requires at least two run coordinates")
    else:
        raise ContractError("decoder stochasticity uses an unsupported explicit value")
    return coordinates


def _validated_run_specs(
    value: object,
    *,
    decoder_ids: list[str],
    fixed_additional: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    if type(value) is not list:
        raise ContractError("decoder run specifications must be an ordered plain list")
    if len(value) != len(decoder_ids) or len(value) > len(TRANSFORMER_DECODER_IDS) + 1:
        raise ContractError(
            "decoder run specifications count differs from the exact decoder registry"
        )
    specs: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        record = _exact_dict(item, _RUN_SPEC_KEYS, label=f"decoder run specification {index}")
        decoder_id = record["decoder_id"]
        stochasticity = record["decoder_stochasticity"]
        if type(decoder_id) is not str or type(stochasticity) is not str:
            raise ContractError("decoder id and stochasticity must be strings")
        if decoder_id in TRANSFORMER_DECODER_IDS and stochasticity != STOCHASTIC_DECODER:
            raise ContractError(
                "inherited Transformer decoder arms require stochastic fixed-seed ensembles"
            )
        coordinates = _validated_coordinates(
            record["model_run_coordinates"],
            stochasticity=stochasticity,
            label=f"model run coordinates for {decoder_id!r}",
        )
        specs.append(
            {
                "decoder_id": decoder_id,
                "decoder_stochasticity": stochasticity,
                "model_run_coordinates": coordinates,
            }
        )
    observed_ids = [record["decoder_id"] for record in specs]
    if observed_ids != decoder_ids:
        raise ContractError(
            "decoder run specifications must match the inherited-plus-registered decoder order"
        )
    if len(set(observed_ids)) != len(observed_ids):
        raise ContractError("decoder run specifications contain duplicate decoder ids")
    for record in specs:
        fixed = fixed_additional.get(record["decoder_id"])
        if fixed is not None and (
            record["decoder_stochasticity"] != fixed["decoder_stochasticity"]
            or record["model_run_coordinates"] != fixed["model_run_coordinates"]
        ):
            raise ContractError(
                "registered decoder run coordinates differ from its frozen contract"
            )
    return specs


def _preflight_service_run_count(
    service_manifest_bytes: bytes,
    *,
    run_specs: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], int]:
    """Reject an oversized run product before sources, basis copies, or budgets."""

    manifest = _parse_canonical_service_manifest(service_manifest_bytes)
    retention_grid = manifest.get("retention_grid")
    if type(retention_grid) is not list or not retention_grid:
        raise ContractError("v2 service manifest retention grid must be a non-empty plain list")
    coordinate_count = sum(len(record["model_run_coordinates"]) for record in run_specs)
    if coordinate_count <= 0:
        raise ContractError("formal decoder coordinate count must be positive")
    budget_count = len(retention_grid)
    if budget_count > MAX_FORMAL_RUN_RECORDS // coordinate_count:
        raise ContractError("formal decoder run count exceeds the fixed expansion limit")
    run_count = budget_count * coordinate_count
    if run_count <= 0:
        raise ContractError("formal decoder run count must be positive")
    return manifest, run_count


def _reject_protected_partition_fields(value: object, *, path: str = "$") -> None:
    if type(value) is dict:
        for key, item in value.items():
            tokens = set(_TOKEN_RE.findall(key.casefold().replace("held_out", "heldout")))
            if tokens & _PROTECTED_PARTITION_TOKENS:
                if not (
                    key.endswith("_sha256")
                    and type(item) is str
                    and _SHA256_RE.fullmatch(item) is not None
                ):
                    raise ContractError(
                        f"future/test numeric or payload field is forbidden at {path}.{key}"
                    )
            _reject_protected_partition_fields(item, path=f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _reject_protected_partition_fields(item, path=f"{path}[{index}]")


def _frozen_copy(value: object) -> Any:
    return json.loads(_canonical_json_bytes(value))


def _preflight_stage1_guided_basis(value: object) -> np.ndarray:
    """Check the caller-owned array without coercion or allocation before copying it."""

    if type(value) is not np.ndarray:
        raise ContractError("Stage 1 guided basis must be an exact NumPy array before copy")
    if value.ndim != 2 or min(value.shape, default=0) <= 0:
        raise ContractError("Stage 1 guided basis must be a non-empty matrix")
    if value.dtype.kind != "f" or value.dtype.hasobject:
        raise ContractError("Stage 1 guided basis must contain real floating-point values")
    canonical_bytes = math.prod(value.shape) * np.dtype(np.float64).itemsize
    if (
        canonical_bytes <= 0
        or canonical_bytes > MAX_STAGE1_GUIDANCE_COPY_BYTES
        or int(value.nbytes) > MAX_STAGE1_GUIDANCE_COPY_BYTES
    ):
        raise ContractError("Stage 1 guided basis exceeds the fixed pre-copy memory limit")
    return value


def _service_manifest(
    payload: bytes,
    *,
    preparsed_manifest: dict[str, Any],
    service_impl: types.ModuleType,
    ranking_impl: types.ModuleType,
    expected_file_sha256: str,
    expected_manifest_identity_sha256: str,
    expected_plan_identity_sha256: str,
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
) -> tuple[dict[str, Any], str]:
    _require_sha256(expected_file_sha256, label="expected v2 manifest file identity")
    _require_sha256(
        expected_manifest_identity_sha256, label="expected v2 manifest content identity"
    )
    _require_sha256(expected_plan_identity_sha256, label="expected v2 plan identity")
    _require_sha256(expected_node_order_sha256, label="expected node-order identity")
    _require_sha256(
        expected_actionable_bandwidth_sha256,
        label="expected actionable-bandwidth identity",
    )
    actual_file_sha256 = hashlib.sha256(payload).hexdigest()
    if actual_file_sha256 != expected_file_sha256:
        raise ContractError("v2 manifest file identity differs from independent expectation")
    manifest = preparsed_manifest
    if manifest.get("manifest_identity_sha256") != expected_manifest_identity_sha256:
        raise ContractError("v2 manifest content identity differs from independent expectation")
    if manifest.get("plan_identity_sha256") != expected_plan_identity_sha256:
        raise ContractError("v2 plan identity differs from independent expectation")
    budget_design = manifest.get("budget_design")
    if (
        type(budget_design) is not dict
        or budget_design.get("mode") != service_impl.FORMAL_BUDGET_DESIGN
        or budget_design.get("submission_eligible") is not True
    ):
        raise ContractError("v3 accepts only a submission-eligible formal v2 budget design")
    source_basis = _preflight_stage1_guided_basis(stage1_guided_basis)
    basis = np.array(source_basis, dtype=np.float64, order="C", copy=True)
    basis.setflags(write=False)
    try:
        service_impl.verify_manifest_identity(
            manifest,
            stage1_guided_basis=basis,
            expected_node_order_sha256=expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        )
    except (
        service_impl.ContractError,
        ranking_impl.RankingContractError,
        KeyError,
        TypeError,
        IndexError,
    ) as exc:
        raise ContractError("frozen v2 service manifest failed full semantic verification") from exc
    return manifest, actual_file_sha256


def _formal_budgets(
    manifest: Mapping[str, Any],
    *,
    service_impl: types.ModuleType,
    service_binding: Mapping[str, str],
) -> tuple[list[int], str, list[dict[str, Any]]]:
    placement = manifest["placement"]
    ranking = service_impl.validate_complete_ranking(placement["ranking"])
    ranking_list = ranking.tolist()
    ranking_sha256 = service_impl.index_sha256(ranking, domain="complete_ranking_v2")
    if placement.get("ranking_sha256") != ranking_sha256:
        raise ContractError("complete ranking identity differs after v3 recomputation")
    budgets: list[dict[str, Any]] = []
    previous_k = 0
    for index, raw in enumerate(manifest["retention_grid"]):
        point = _exact_dict(
            raw,
            {"k", "realized_q", "realized_n_s_over_K_op", "prefix_sha256", "sources"},
            label=f"formal budget {index}",
        )
        k = point["k"]
        if type(k) is not int or not previous_k < k < len(ranking_list):
            raise ContractError("formal budgets must have strictly increasing interior integer k")
        previous_k = k
        prefix = ranking[:k]
        prefix_sha256 = service_impl.index_sha256(prefix, domain="ordered_ranking_prefix_v2")
        if point["prefix_sha256"] != prefix_sha256:
            raise ContractError("formal budget prefix identity differs after v3 recomputation")
        basis = {
            "service_manifest_file_sha256": service_binding["file_sha256"],
            "service_manifest_identity_sha256": service_binding["manifest_identity_sha256"],
            "service_plan_identity_sha256": service_binding["plan_identity_sha256"],
            "complete_ranking_sha256": ranking_sha256,
            "budget_index": index,
            "service_budget": point,
            "selected_node_indices": prefix.tolist(),
        }
        budgets.append({**basis, "budget_identity_sha256": canonical_sha256(basis)})
    if not budgets:
        raise ContractError("formal v2 service manifest contains no available budget")
    return ranking_list, ranking_sha256, budgets


def _build_decoder_run_coordinate_contract_from_source_assertion(
    service_manifest_bytes: bytes,
    *,
    expected_service_manifest_file_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    asserted_v3_source_sha256: str | None,
    source_assertion_origin: str,
    decoder_run_specifications: list[dict[str, Any]],
    additional_decoder_contracts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build an unprivileged core record from an explicitly labelled assertion.

    This module cannot authenticate its own source.  Even an external consumer's
    assertion is recorded only as provenance and never grants authority or
    submission eligibility.  A separately fixed consumer must authenticate and
    wrap the reconstructed result outside this module.
    """

    if source_assertion_origin not in {
        "ambient_import",
        "caller_supplied_bytes",
        "external_fixed_source_consumer",
    }:
        raise ContractError("source assertion origin is invalid")
    if source_assertion_origin == "ambient_import":
        if asserted_v3_source_sha256 is not None:
            raise ContractError("ambient source assertion cannot carry a digest")
    else:
        _require_sha256(asserted_v3_source_sha256, label="asserted v3 source identity")

    # These exact, tiny registries are validated before source loading, manifest
    # parsing, or the potentially large Stage 1 basis copy.  In particular, an
    # oversized caller list cannot make the later comprehensions or run
    # expansion allocate first and reject second.
    additions = _validated_additional_contracts(additional_decoder_contracts)
    inherited_ids = list(TRANSFORMER_DECODER_IDS)
    addition_ids = [record["decoder_id"] for record in additions]
    decoder_ids = inherited_ids + addition_ids
    if len(set(decoder_ids)) != len(decoder_ids):
        raise ContractError("inherited and registered decoder ids must be globally unique")
    fixed_additions = {record["decoder_id"]: record for record in additions}
    run_specs = _validated_run_specs(
        decoder_run_specifications,
        decoder_ids=decoder_ids,
        fixed_additional=fixed_additions,
    )
    preparsed_manifest, preflight_run_count = _preflight_service_run_count(
        service_manifest_bytes,
        run_specs=run_specs,
    )

    service_impl, ranking_impl, implementation = _verify_frozen_implementations(
        asserted_v3_source_sha256=asserted_v3_source_sha256
    )
    manifest, file_sha256 = _service_manifest(
        service_manifest_bytes,
        preparsed_manifest=preparsed_manifest,
        service_impl=service_impl,
        ranking_impl=ranking_impl,
        expected_file_sha256=expected_service_manifest_file_sha256,
        expected_manifest_identity_sha256=expected_service_manifest_identity_sha256,
        expected_plan_identity_sha256=expected_service_plan_identity_sha256,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
    )
    inherited = _frozen_copy(manifest["decoder_contracts"])
    observed_inherited_ids = [record.get("decoder_id") for record in inherited]
    expected_inherited_ids = list(TRANSFORMER_DECODER_IDS)
    if observed_inherited_ids != expected_inherited_ids:
        raise ContractError(
            "v2 Transformer decoder arms must be inherited exactly and without omission"
        )

    service_binding = {
        "schema": service_impl.CONTRACT,
        "file_sha256": file_sha256,
        "manifest_identity_sha256": manifest["manifest_identity_sha256"],
        "plan_identity_sha256": manifest["plan_identity_sha256"],
    }
    ranking, ranking_sha256, budgets = _formal_budgets(
        manifest,
        service_impl=service_impl,
        service_binding=service_binding,
    )
    decoder_records: list[dict[str, Any]] = []
    inherited_by_id = {record["decoder_id"]: record for record in inherited}
    specs_by_id = {record["decoder_id"]: record for record in run_specs}
    for decoder_id in decoder_ids:
        if decoder_id in inherited_by_id:
            contract_record = inherited_by_id[decoder_id]
            provenance = {
                "kind": "inherited_v2_transformer_arm",
                "service_decoder_contract": contract_record,
                "service_decoder_contract_sha256": canonical_sha256(contract_record),
            }
        else:
            contract_record = fixed_additions[decoder_id]
            provenance = {
                "kind": "fixed_additional_decoder",
                "additional_decoder_contract": contract_record,
                "additional_decoder_contract_sha256": canonical_sha256(contract_record),
            }
        record_basis = {
            **specs_by_id[decoder_id],
            "provenance": provenance,
        }
        decoder_records.append(
            {**record_basis, "decoder_run_contract_sha256": canonical_sha256(record_basis)}
        )

    run_count = len(budgets) * sum(
        len(record["model_run_coordinates"]) for record in decoder_records
    )
    if run_count != preflight_run_count:
        raise ContractError("formal decoder run count differs after semantic verification")

    plan: dict[str, Any] = {
        "schema": SCHEMA,
        "phase": PHASE,
        "implementation_sources": implementation,
        "formal_source_execution": {
            "asserted_v3_source_sha256": asserted_v3_source_sha256,
            "assertion_origin": source_assertion_origin,
            "authenticated": False,
            "authority_scope": "external_consumer_required",
            "mode": "unprivileged_core_contract_generation",
            "submission_eligible": False,
        },
        "service_manifest": service_binding,
        "scale_id": manifest["scale_id"],
        "complete_ranking": ranking,
        "complete_ranking_sha256": ranking_sha256,
        "budget_design": _frozen_copy(manifest["budget_design"]),
        "formal_budgets": budgets,
        "decoder_contracts": decoder_records,
        "execution_scope": {
            "contract_generation_only": True,
            "file_write": False,
            "model_execution": False,
            "process_launch": False,
            "network_access": False,
        },
    }
    plan_identity = canonical_sha256(plan)
    runs: list[dict[str, Any]] = []
    for decoder in decoder_records:
        for coordinate in decoder["model_run_coordinates"]:
            for budget in budgets:
                run_basis = {
                    "schema": SCHEMA,
                    "plan_identity_sha256": plan_identity,
                    "service_manifest_file_sha256": file_sha256,
                    "service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
                    "service_plan_identity_sha256": manifest["plan_identity_sha256"],
                    "scale_id": manifest["scale_id"],
                    "decoder_id": decoder["decoder_id"],
                    "decoder_stochasticity": decoder["decoder_stochasticity"],
                    "decoder_run_contract_sha256": decoder["decoder_run_contract_sha256"],
                    "model_run_coordinate": coordinate,
                    "complete_ranking_sha256": ranking_sha256,
                    "budget_identity_sha256": budget["budget_identity_sha256"],
                    "budget_index": budget["budget_index"],
                    "k": budget["service_budget"]["k"],
                    "realized_q": budget["service_budget"]["realized_q"],
                    "realized_n_s_over_K_op": budget["service_budget"]["realized_n_s_over_K_op"],
                    "prefix_sha256": budget["service_budget"]["prefix_sha256"],
                }
                runs.append(
                    {
                        **run_basis,
                        "checkpoint_artifact_identity_sha256": canonical_sha256(
                            {"artifact_kind": "decoder_checkpoint", **run_basis}
                        ),
                        "prediction_artifact_identity_sha256": canonical_sha256(
                            {
                                "artifact_kind": "observation_indexed_validation_prediction",
                                **run_basis,
                            }
                        ),
                    }
                )
    contract = {**plan, "plan_identity_sha256": plan_identity, "runs": runs}
    contract["contract_identity_sha256"] = canonical_sha256(contract)
    _reject_protected_partition_fields(contract)
    return contract


def build_ambient_decoder_run_coordinate_contract(
    service_manifest_bytes: bytes,
    *,
    expected_service_manifest_file_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    decoder_run_specifications: list[dict[str, Any]],
    additional_decoder_contracts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build an explicitly unauthenticated local draft from the imported module."""

    return _build_decoder_run_coordinate_contract_from_source_assertion(
        service_manifest_bytes,
        expected_service_manifest_file_sha256=expected_service_manifest_file_sha256,
        expected_service_manifest_identity_sha256=expected_service_manifest_identity_sha256,
        expected_service_plan_identity_sha256=expected_service_plan_identity_sha256,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        asserted_v3_source_sha256=None,
        source_assertion_origin="ambient_import",
        decoder_run_specifications=decoder_run_specifications,
        additional_decoder_contracts=additional_decoder_contracts,
    )


def _verify_decoder_run_coordinate_contract_from_source_assertion(
    contract: Mapping[str, Any],
    service_manifest_bytes: bytes,
    *,
    expected_service_manifest_file_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    asserted_v3_source_sha256: str | None,
    source_assertion_origin: str,
    decoder_run_specifications: list[dict[str, Any]],
    additional_decoder_contracts: list[dict[str, Any]],
) -> None:
    """Reconstruct an unprivileged record under the same source assertion."""

    if type(contract) is not dict:
        raise ContractError("v3 contract must be a plain object")
    _require_plain_json(contract, path="v3_contract")
    _reject_protected_partition_fields(contract)
    expected = _build_decoder_run_coordinate_contract_from_source_assertion(
        service_manifest_bytes,
        expected_service_manifest_file_sha256=expected_service_manifest_file_sha256,
        expected_service_manifest_identity_sha256=expected_service_manifest_identity_sha256,
        expected_service_plan_identity_sha256=expected_service_plan_identity_sha256,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        asserted_v3_source_sha256=asserted_v3_source_sha256,
        source_assertion_origin=source_assertion_origin,
        decoder_run_specifications=decoder_run_specifications,
        additional_decoder_contracts=additional_decoder_contracts,
    )
    if _canonical_json_bytes(contract) != _canonical_json_bytes(expected):
        raise ContractError("v3 contract differs from independent reconstruction")


def build_decoder_run_coordinate_contract(
    service_manifest_bytes: bytes,
    *,
    fixed_v3_source_bytes: bytes,
    expected_v3_source_sha256: str,
    expected_service_manifest_file_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    stage1_guided_basis: object,
    expected_node_order_sha256: str,
    expected_actionable_bandwidth_sha256: str,
    decoder_run_specifications: list[dict[str, Any]],
    additional_decoder_contracts: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build a caller-asserted draft; this public API is never formal.

    ``fixed_v3_source_bytes`` and its matching digest are checked only as one
    caller assertion.  The bytes are deliberately never executed.  An external
    fixed-pin consumer may privately load independently authenticated source and
    call the ``*_from_source_assertion`` functions, but it must establish and
    wrap any authority outside this core module.
    """

    expected_v3 = _require_sha256(
        expected_v3_source_sha256,
        label="independently expected v3 source identity",
    )
    if (
        type(fixed_v3_source_bytes) is not bytes
        or not fixed_v3_source_bytes
        or len(fixed_v3_source_bytes) > MAX_SOURCE_BYTES
        or hashlib.sha256(fixed_v3_source_bytes).hexdigest() != expected_v3
    ):
        raise ContractError("fixed v3 source bytes differ from the caller-asserted identity")
    return _build_decoder_run_coordinate_contract_from_source_assertion(
        service_manifest_bytes,
        expected_service_manifest_file_sha256=expected_service_manifest_file_sha256,
        expected_service_manifest_identity_sha256=expected_service_manifest_identity_sha256,
        expected_service_plan_identity_sha256=expected_service_plan_identity_sha256,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        asserted_v3_source_sha256=expected_v3,
        source_assertion_origin="caller_supplied_bytes",
        decoder_run_specifications=decoder_run_specifications,
        additional_decoder_contracts=additional_decoder_contracts,
    )


def verify_decoder_run_coordinate_contract(
    contract: Mapping[str, Any],
    service_manifest_bytes: bytes,
    **build_arguments: Any,
) -> None:
    """Verify only the non-formal caller-asserted public draft."""

    if type(contract) is not dict:
        raise ContractError("v3 contract must be a plain object")
    _require_plain_json(contract, path="v3_contract")
    _reject_protected_partition_fields(contract)
    expected = build_decoder_run_coordinate_contract(service_manifest_bytes, **build_arguments)
    if _canonical_json_bytes(contract) != _canonical_json_bytes(expected):
        raise ContractError("v3 contract differs from independent reconstruction")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments:
        raise ContractError("this module has no production or execution CLI")
    print(
        json.dumps(
            {
                "schema": SCHEMA,
                "status": "zero_action",
                "file_write": False,
                "model_execution": False,
                "process_launch": False,
                "network_access": False,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
