"""Prespecified original logical-layer removals at the saved main rank."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_layer_dropout_samek_20261020_r4"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
BASE_NAME = "stage1b_all_single_layer_samek_20261020_r2"
BASE_SOURCE = ROOT / "code_snapshots" / BASE_NAME / (BASE_NAME + ".py")
BASE_CONFIG = ROOT / "code_snapshots" / BASE_NAME / (BASE_NAME + ".json")
MEMORY_BYTES = 4 * 1024**3


def validate(config, base):
    if (config.get("schema") != NAME or config.get("root") != str(ROOT)
            or config.get("base_source") != str(BASE_SOURCE) or config.get("base_config") != str(BASE_CONFIG)
            or base.get("schema") != BASE_NAME or base.get("root") != str(ROOT)
            or list(config.get("cases", {})) != list(base["cases"]) or len(config["cases"]) != 11
            or config.get("primary_logical_coordinates") != 54 or config.get("new_dropout_eigensolves") != 54
            or sum(len(base["families"][item["family"]]["layers"]) for item in base["cases"].values()) != 54):
        raise ValueError("fixed eleven-fold,54-coordinate logical dropout definition differs")
    for case, frozen in config["cases"].items():
        item = base["cases"][case]
        group = config["original_construction_groups"][item["family"]]
        if (frozen["graph_task"] != item["graph_task"] or frozen["primary_task"] != item["primary_task"]
                or group["singleton_logical_names"] != base["families"][item["family"]]["layers"]):
            raise ValueError("original fitted graph, main K or primary logical layer mapping differs")


def input_paths(config, base, case, single):
    item = single.case_definition(base, case)
    _, graph, _, _, _ = single.paths_for(base, case)
    paths = single.input_paths(base, case) + [str(BASE_SOURCE), str(BASE_CONFIG), str(graph / "normalized_node_operator.npz")]
    if item["reused_layer"] is not None:
        paths.append(str(graph / (item["reused_layer"] + ".npz")))
    return sorted(set(paths))


def logical_weights(construction, names):
    """Consume existing entry weights; never deduplicate, reweight or hash again."""
    result = {}
    for group in construction["components"]:
        aliases = group["logical_component_names"]
        entries = group["logical_component_weights"]
        if (len(aliases) != group["replica_count"] or set(aliases) != {row["logical_component_name"] for row in entries}
                or len(entries) != len(aliases)):
            raise ValueError("recorded physical-component/logical-alias definition is incomplete")
        total = float.fromhex(group["effective_weight_hex"])
        weights = [float.fromhex(row["effective_weight_hex"]) for row in entries]
        if (not all(math.isfinite(value) and value > 0 for value in weights)
                or not math.isclose(math.fsum(weights), total, rel_tol=0, abs_tol=1e-15)):
            raise ValueError("original logical weights do not sum to their saved component weight")
        for entry, weight in zip(entries, weights):
            name = entry["logical_component_name"]
            if name in result:
                raise ValueError("a primary logical name occurs in more than one saved component")
            result[name] = dict(weight=weight, weight_hex=entry["effective_weight_hex"],
                component_weight=total, component_names=list(aliases),
                remaining_component_weight=total - weight)
    if set(result) != set(names) or not math.isclose(math.fsum(row["weight"] for row in result.values()), 1, abs_tol=1e-15):
        raise ValueError("original primary logical weight set differs")
    return {name: result[name] for name in names}


def normalized_component(adjacency, *, controls, np):
    """Original normalized-L formula without a repeated old component eigenaudit."""
    weights = np.array(adjacency.toarray(), dtype=np.float64, copy=True)
    scale = max(1.0, float(np.max(np.abs(weights))))
    if (not np.isfinite(weights).all()
            or np.max(np.abs(weights - weights.T)) > controls.SYMMETRY_TOLERANCE * scale
            or np.min(weights) < -controls.SYMMETRY_TOLERANCE * scale):
        raise ValueError("original component adjacency is not finite symmetric nonnegative")
    weights[weights < 0] = 0
    np.fill_diagonal(weights, 0)
    weights = (weights + weights.T) * .5
    degree = weights.sum(axis=1)
    positive = degree > 0
    inverse = np.zeros(len(weights), dtype=np.float64)
    inverse[positive] = 1 / np.sqrt(degree[positive])
    return np.diag(positive.astype(np.float64)) - inverse[:, None] * weights * inverse[None, :]


def operator_control(signal, operator, rank, denominator, main_fraction, *, controls, np):
    """Same original complete-block score, directly on the new dropout operator.

    Adjacency normalization is deliberately absent here: the saved normalized
    main operator already contains its original logical component weights.
    """
    values, vectors = np.linalg.eigh(operator)
    scale = max(1.0, float(np.max(np.abs(operator))))
    if values[0] < -controls.PSD_TOLERANCE * scale:
        raise ValueError("new dropout operator is not positive semidefinite")
    values[np.abs(values) <= controls.PSD_TOLERANCE * scale] = 0
    gram = vectors.T @ vectors
    if not np.allclose(gram, np.eye(len(values)), rtol=controls.ORTHOGONALITY_TOLERANCE,
                       atol=controls.ORTHOGONALITY_TOLERANCE):
        raise ValueError("new dropout basis fails the original Gram tolerance")
    gram_error = float(np.linalg.norm(gram - np.eye(len(values)), ord=2))
    residual = operator @ vectors - vectors * values[None, :]
    maximum = float(np.max(np.linalg.norm(residual, axis=0) / np.maximum(1, np.abs(values))))
    if not np.isfinite(maximum) or maximum > controls.RESIDUAL_LIMIT:
        raise ValueError("new dropout basis fails the original residual limit")
    perturbation = float(np.linalg.norm(residual)) + max(1.0, float(np.max(np.abs(values)))) * gram_error
    ends = [index for index in range(1, len(values)) if values[index] - values[index - 1]
        > controls.EIGENSPACE_TOLERANCE * max(1.0, abs(float(values[index - 1])), abs(float(values[index]))) + 2 * perturbation]
    ends.append(len(values))
    lower = max([0] + [end for end in ends if end <= rank])
    upper = min(end for end in ends if end >= rank)
    low = controls.projection_fraction(signal, vectors[:, :lower], denominator)
    high = controls.projection_fraction(signal, vectors[:, :upper], denominator)
    identified = lower == upper
    return dict(exact_rank_K_status="identified" if identified else "not_identified", fixed_K=rank,
        lower_complete_block_rank=lower, upper_complete_block_rank=upper,
        captured_fraction_lower=low, captured_fraction_upper=high,
        captured_fraction_at_fixed_K=low if identified else None,
        delta_main_minus_dropout_at_fixed_K=main_fraction - low if identified else None,
        delta_main_minus_dropout_bounds=[main_fraction - high, main_fraction - low],
        complete_spectrum=True, maximum_relative_residual=maximum, basis_orthogonality_error=gram_error,
        spectral_perturbation_bound=perturbation, certified_complete_block_ends=ends,
        normalization="original_weighted_normalized_components_without_remaining_weight_renormalization")


def score_dropouts(signal, main_operator, components, weights, *, item, primary, controls, np):
    denominator, fraction = float(primary["held_operational_input_energy"]), float(primary["captured_fraction_at_fixed_K"])
    total = float(np.einsum("ij,ij->", signal, signal))
    if (signal.dtype != np.float64 or signal.shape != (item["rows"], item["N"])
            or not np.isfinite(signal).all() or not np.isfinite(total) or total <= 0
            or not np.isclose(total, denominator, rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE)
            or not 0 <= fraction <= 1 or list(components) != item["layers"] or list(weights) != item["layers"]):
        raise ValueError("dropouts must share the original complete held denominator, main K and primary coordinates")
    records = {}
    for layer in item["layers"]:
        # If aliases share L_g, subtract only this entry's alpha; the other
        # aliases' weight remains in main_operator. No whole-group deletion.
        operator = main_operator - weights[layer]["weight"] * components[layer]
        result = operator_control(signal, operator, item["K"], denominator, fraction, controls=controls, np=np)
        records[layer] = dict(removed_logical_layer=layer, original_component=weights[layer],
            remaining_total_weight=1.0 - weights[layer]["weight"], other_component_weights_changed=False,
            remaining_weights_renormalized=False, result=result)
    return dict(physical_nodes=item["N"], fixed_K=item["K"], held_rows=item["rows"],
        accepted_main_fraction=fraction, accepted_full_held_denominator=denominator,
        new_computed_full_held_energy=total, dropouts=records, new_dropout_eigensolves=len(records))


def load_inputs(config, base, case, *, single, controls, node_math, pems_helper, np, sp):
    item = single.case_definition(base, case)
    _, graph_path, _, _, _ = single.paths_for(base, case)
    signal, primary, old, adjacencies = single.read_inputs(base, case, np=np, sp=sp,
        node_math=node_math, pems_helper=pems_helper)
    graph = json.loads(Path(graph_path / "complete.json").read_text(encoding="utf-8"))
    construction = graph["summary"]["operator_construction"]
    weights = logical_weights(construction, item["layers"])
    frozen = config["original_construction_groups"][item["family"]]
    if any(weights[layer]["component_names"] != [layer] or weights[layer]["weight_hex"] != frozen["weight_hex"]
           for layer in frozen["singleton_logical_names"]):
        raise ValueError("recorded eleven-fold logical component grouping changed; do not silently remove a shared group")
    def sparse_file(name):
        value = sp.load_npz(Path(graph_path / name))
        expected = graph["artifacts"][name]
        if (expected.get("format") != "scipy_csr_npz" or expected.get("shape") != list(value.shape)
                or expected.get("dtype") != str(value.dtype) or expected.get("nnz") != value.nnz
                or value.shape != (item["N"], item["N"])):
            raise ValueError("original operator/component metadata or axes differ")
        return value
    if item["reused_layer"] is not None:
        adjacencies[item["reused_layer"]] = sparse_file(item["reused_layer"] + ".npz")
    components = {layer: normalized_component(adjacencies[layer], controls=controls, np=np) for layer in item["layers"]}
    main_operator = sparse_file("normalized_node_operator.npz").toarray()
    if not np.isfinite(main_operator).all() or np.max(np.abs(main_operator - main_operator.T)) > controls.SYMMETRY_TOLERANCE:
        raise ValueError("saved main operator shape/finite/symmetry differs")
    if old["accepted_full_held_denominator"] != primary["held_operational_input_energy"]:
        raise ValueError("original control and primary held denominator differ")
    return item, signal, primary, main_operator, components, weights


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="LAYER_DROPOUT_SAME_K_NOT_EXECUTED", case=args.case)))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual Scheduleurm fixed one-CPU source/runtime context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if available < MEMORY_BYTES // 1024 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("one CPU and4GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("original scientific runtime differs")
    config = json.loads(Path(BINDING).read_text(encoding="utf-8"))
    base = json.loads(Path(BASE_CONFIG).read_text(encoding="utf-8"))
    validate(config, base)
    spec = importlib.util.spec_from_file_location("accepted_single_layer_input_core", Path(BASE_SOURCE))
    single = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(single)
    output = Path(ROOT / "data" / (NAME + "__" + args.case))
    output.mkdir()
    controls = single.load_module("original_dropout_control_math", single.OLD_CORE)
    node_math = single.load_module("original_dropout_temporal_math", single.NODE_MATH)
    pems_helper = single.load_module("original_dropout_pems_transform", single.PEMS_HELPER) if base["cases"][args.case]["family"] == "pems_l0" else None
    item, signal, primary, main, components, weights = load_inputs(config, base, args.case,
        single=single, controls=controls, node_math=node_math, pems_helper=pems_helper, np=np, sp=sp)
    report = score_dropouts(signal, main, components, weights, item=item, primary=primary, controls=controls, np=np)
    source, graph, primary_path, _, _ = single.paths_for(base, args.case)
    report.update(schema=NAME, state="ALL_PRIMARY_LOGICAL_DROPOUTS_SAME_K_PUBLISHED_ONLY", case=args.case,
        family=item["family"], panel=item["panel"], view=item["view"], scale_id=item["scale_id"],
        original_graph_task=item["graph_task"], original_primary_task=item["primary_task"],
        original_graph_complete=str(graph / "complete.json"), original_primary_complete=str(primary_path),
        original_boundary_manifest=str(source / "manifest.json"), primary_layers=item["layers"],
        source_unit=item["source_unit"], model_domain=item["model_domain"], all_primary_logical_removals_reported=True,
        original_input_core=str(BASE_SOURCE), original_input_config=str(BASE_CONFIG),
        main_basis_or_projection_recomputed=False, graph_refit=False, main_K_reselected=False,
        held_mean_reestimated=False, remaining_weights_renormalized=False, removal_selected_using_held=False,
        physical_random_or_single_layer_controls_recomputed=False, new_hashes_computed=False,
        validation_or_future_read=False, arrays_returned_to_local=False, old_eight_and_new_three_fold_panels_pooled=False,
        formal_p_value_or_confidence_interval=False, complete_stage1b_mechanism=False,
        detector_quantity_or_service_performance=False, scientific_acceptance=False,
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__))
    body = json.dumps(report, sort_keys=True, allow_nan=False)
    if len(body.encode()) + 1 > 65536:
        raise RuntimeError("small dropout summary exceeds64KiB")
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        stream.write(body + "\n")
    print(body, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
