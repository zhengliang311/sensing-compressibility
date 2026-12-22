"""Frozen EPA representative: new supra spectra, saved physical-node reference."""
import argparse
import itertools
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1_t0_epa_representative_20261020_r3"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
BINDING = SNAPSHOT / (NAME + ".json")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SINGLE = ROOT / "code_snapshots/stage1b_all_single_layer_samek_20261020_r2/stage1b_all_single_layer_samek_20261020_r2.py"
DROPOUT = ROOT / "code_snapshots/stage1b_layer_dropout_samek_20261020_r4/stage1b_layer_dropout_samek_20261020_r4.py"
MEMORY_BYTES = 4 * 1024**3
OMEGAS = (0.0, 0.001, 1.0, 100.0)
LAYERS = ("W_dist", "W_corr", "W_mi", "W_gran", "stable_W_layer5")


def path_laplacian(count, np):
    adjacency = np.zeros((count, count), dtype=np.float64)
    for index in range(count - 1):
        adjacency[index, index + 1] = adjacency[index + 1, index] = 1
    return np.diag(adjacency.sum(axis=1)) - adjacency


def lift(count, nodes, np):
    return np.tile(np.eye(nodes), (count, 1)) / math.sqrt(count)


def supra(components, order, omega, np, coupling=None):
    nodes, count = len(components[0]), len(order)
    result = np.zeros((nodes * count, nodes * count), dtype=np.float64)
    for position, index in enumerate(order):
        start = position * nodes
        result[start:start + nodes, start:start + nodes] = components[index]
    coupling = path_laplacian(count, np) if coupling is None else coupling
    return result + omega * np.kron(coupling, np.eye(nodes))


def path_representatives(count):
    """A path reflection conjugates p and reversed(p), fixing uniform J."""
    return [order for order in itertools.permutations(range(count)) if order < order[::-1]]


def decompose(operator, controls, np):
    values, vectors = np.linalg.eigh(operator)
    scale = max(1.0, float(np.max(np.abs(operator))))
    gram = vectors.T @ vectors
    gram_error = float(np.linalg.norm(gram - np.eye(len(values)), ord=2))
    positive = bool(values[0] >= -controls.PSD_TOLERANCE * scale)
    values[np.abs(values) <= controls.PSD_TOLERANCE * scale] = 0
    residual = operator @ vectors - vectors * values[None, :]
    maximum = float(np.max(np.linalg.norm(residual, axis=0) / np.maximum(1, np.abs(values))))
    quality = positive and bool(np.allclose(gram, np.eye(len(values)), rtol=controls.ORTHOGONALITY_TOLERANCE,
        atol=controls.ORTHOGONALITY_TOLERANCE)) and math.isfinite(maximum) and maximum <= controls.RESIDUAL_LIMIT
    perturbation = float(np.linalg.norm(residual)) + max(1.0, float(np.max(np.abs(values)))) * gram_error
    ends = [index for index in range(1, len(values)) if values[index] - values[index - 1]
        > controls.EIGENSPACE_TOLERANCE * max(1.0, abs(float(values[index - 1])), abs(float(values[index]))) + 2 * perturbation]
    ends.append(len(values))
    record = dict(status="numerically_qualified_new_spectrum" if quality else "new_spectrum_quality_failed",
        maximum_relative_residual=maximum, basis_orthogonality_error=gram_error,
        spectral_perturbation_bound=perturbation, minimum_eigenvalue=float(values[0]),
        maximum_eigenvalue=float(values[-1]), complete_block_ends=ends)
    return values, vectors, record


def rank_metrics(vectors, rank, J, node_basis, covariance, denominator, node_fraction, np):
    nodes, K = node_basis.shape
    selected = vectors[:, :rank]
    projected = J.T @ selected
    H = projected @ projected.T
    Pnode = node_basis @ node_basis.T
    overlap = selected.T @ (J @ node_basis)
    singular = np.clip(np.linalg.svd(overlap, compute_uv=False), 0, 1)
    angles = np.arccos(singular)
    if rank == K:
        supra_norm = math.sqrt(max(0.0, 1 - float(singular[-1]) ** 2))
    else:
        supra_norm = 1.0
    energy = float(np.einsum("ij,ji->", H, covariance) / denominator)
    kernel_norm = float(np.max(np.abs(np.linalg.eigvalsh(H - Pnode))))
    return dict(rank=rank, node_rank=K, unmatched_rank=abs(rank - K),
        principal_angle_count=len(angles), maximum_principal_angle_radians=float(angles.max()) if len(angles) else None,
        rms_principal_angle_radians=float(np.sqrt(np.mean(angles**2))) if len(angles) else None,
        supra_projector_operator_norm=supra_norm,
        supra_projector_frobenius_norm_over_sqrt_2K=math.sqrt(max(0.0, rank + K - 2 * float(np.sum(overlap**2)))) / math.sqrt(2 * K),
        node_kernel_operator_difference=kernel_norm, node_kernel_trace=float(np.trace(H)),
        nonsynchronous_subspace_fraction=1 - float(np.trace(H)) / rank if rank else None,
        captured_training_energy_fraction=energy, accepted_node_fraction=node_fraction,
        supra_minus_node_energy_fraction=energy - node_fraction,
        energy_kernel_bound_slack=kernel_norm - abs(energy - node_fraction),
        kernel_compression_bound_slack=supra_norm - kernel_norm)


def score(operator, *, J, node_basis, covariance, node_fraction, controls, np):
    values, vectors, quality = decompose(operator, controls, np)
    if quality["status"] != "numerically_qualified_new_spectrum":
        return dict(spectrum=quality, primary=dict(status="not_identified_numerical_failure"), secondary=None)
    denominator, K = float(np.trace(covariance)), node_basis.shape[1]
    quality["supra_gap_at_fixed_rank"] = float(values[K] - values[K - 1])
    ends = quality["complete_block_ends"]
    low, high = max([0] + [end for end in ends if end <= K]), min(end for end in ends if end >= K)
    metrics = lambda rank: rank_metrics(vectors, rank, J, node_basis, covariance, denominator, node_fraction, np)
    primary = dict(status="identified" if low == high else "not_identified", fixed_rank=K,
        lower_complete_block_rank=low, upper_complete_block_rank=high,
        at_fixed_rank=metrics(K) if low == high else None,
        lower_endpoint=None if low == high else metrics(low), upper_endpoint=None if low == high else metrics(high))
    if low != high:
        primary["captured_training_energy_fraction_bounds"] = [primary["lower_endpoint"]["captured_training_energy_fraction"],
            primary["upper_endpoint"]["captured_training_energy_fraction"]]
        primary["angle_endpoints_are_bounds"] = False
    B = J.T @ vectors
    modal = np.einsum("ij,ij->j", B, covariance @ B)
    parseval = float(modal.sum() / denominator)
    minimum_modal = float(modal.min())
    energy_valid = minimum_modal >= -controls.ENERGY_TOLERANCE * denominator and bool(np.isclose(parseval, 1,
        rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE))
    if energy_valid:
        cumulative = np.cumsum(np.maximum(modal, 0)) / denominator
        rank = next((end for end in ends if cumulative[end - 1] >= .95), None)
        secondary = dict(status="identified" if rank is not None else "not_identified", epsilon=.05,
            r_sup_star=rank, r_sup_star_over_layers_descriptive_only=rank / (len(vectors) // len(covariance)) if rank is not None else None,
            metrics=metrics(rank) if rank is not None else None, full_parseval_fraction=parseval,
            minimum_modal_energy=minimum_modal)
    else:
        secondary = dict(status="not_identified_energy_failure", epsilon=.05, r_sup_star=None,
            full_parseval_fraction=parseval, minimum_modal_energy=minimum_modal)
    return dict(spectrum=quality, primary=primary, secondary=secondary)


def validate(config):
    if (config.get("schema") != NAME or config.get("root") != str(ROOT)
            or config["representative"]["N"] != 81 or config["representative"]["K"] != 69
            or config["representative"]["graph_task"] != "t7161"
            or config["coupling"]["omega_grid"] != list(OMEGAS)
            or config["representative"]["layers"] != ["W_dist", "W_corr", "W_mi", "W_gran", "W_layer5"]):
        raise ValueError("frozen EPA representative/omega/rank definition differs")


def input_paths(config):
    item, refs = config["representative"], config["source_refs"]
    graph, boundary = PurePosixPath(refs["graph_directory"]), PurePosixPath(refs["boundary_directory"])
    paths = [str(PYTHON), str(SINGLE), str(DROPOUT), str(ROOT / refs["control_core"]), str(ROOT / refs["node_math"]),
        refs["boundary_root_complete"],
        str(boundary / "manifest.json"), str(boundary / "train_model_input_z.npy"),
        str(boundary / "train_timestamps_us.npy"), str(boundary / "node_ids.npy")]
    paths += [str(graph / name) for name in ("complete.json", "node_ids.npy", "analysis_center_z.npy", "node_basis.npy",
        "eigenvalues.npy", "training_modal_energy.npy", "normalized_node_operator.npz", "W_dist.npz", "W_corr.npz", "W_mi.npz", "W_gran.npz")]
    paths += [str(graph / f"W_layer5__{year}-{month:02d}.npz") for year in range(2018, 2022) for month in range(1, 13)]
    return sorted(set(paths))


def load_inputs(config, *, single, dropout, controls, node_math, np, sp):
    item = config["representative"]
    refs = config["source_refs"]
    graph_path, source = Path(refs["graph_directory"]), Path(refs["boundary_directory"])
    graph = json.loads((graph_path / "complete.json").read_text(encoding="utf-8"))
    boundary = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    boundary_root = json.loads(Path(refs["boundary_root_complete"]).read_text(encoding="utf-8"))
    if (graph.get("scheduler_task_id") != item["graph_task"] or graph.get("view") != "full_training"
            or graph.get("schema") != item["graph_schema"] or graph.get("source_unit") != item["source_unit"]
            or graph.get("source_view") != str(source) or graph.get("scale_id") != item["scale_id"]
            or graph["summary"].get("K_op") != item["K"] or graph["summary"].get("physical_node_count") != item["N"]
            or boundary.get("schema") != item["boundary_schema"] or boundary.get("scale_id") != item["scale_id"]
            or boundary["summary"].get("name") != "full_training" or boundary_root.get("scheduler_task_id") != item["boundary_task"]):
        raise ValueError("accepted full-training graph/source binding differs")
    def saved(directory, name, declarations):
        value = np.load(directory / name, mmap_mode="r", allow_pickle=False)
        if declarations.get(name) != dict(shape=list(value.shape), dtype=str(value.dtype)):
            raise ValueError("saved input declaration differs: " + name)
        return value
    arrays = boundary["artifacts"]
    signal = saved(source, "train_model_input_z.npy", arrays)
    dates = saved(source, "train_timestamps_us.npy", arrays)
    ids = saved(source, "node_ids.npy", arrays)
    graph_ids = saved(graph_path, "node_ids.npy", graph["artifacts"])
    center = saved(graph_path, "analysis_center_z.npy", graph["artifacts"])
    basis = saved(graph_path, "node_basis.npy", graph["artifacts"])
    eigenvalues = saved(graph_path, "eigenvalues.npy", graph["artifacts"])
    modal = saved(graph_path, "training_modal_energy.npy", graph["artifacts"])
    if (signal.shape != (35064, 81) or signal.dtype != np.float64 or dates.shape != (35064,)
            or dates.dtype != np.int64 or int(dates[0]) != 1514764800000000 or int(dates[-1]) != 1640991600000000
            or not np.all(np.diff(dates) == 3600000000)
            or str(ids.dtype) != "<U11" or not np.array_equal(ids, graph_ids) or center.shape != (81,)
            or basis.shape != (81, 81) or eigenvalues.shape != (81,) or modal.shape != (81,)
            or not np.isfinite(signal).all() or not np.isfinite(center).all()):
        raise ValueError("EPA fitting domain, physical axis or saved reference differs")
    weights = dropout.logical_weights(graph["summary"]["operator_construction"], ["W_dist", "W_corr", "W_mi", "W_gran", "W_layer5"])
    if any(value["component_names"] != [name] or value["weight_hex"] != "0x1.999999999999ap-3" for name, value in weights.items()):
        raise ValueError("uniform-J compression requires the five accepted unique one-fifth logical weights")
    def sparse(name):
        value = sp.load_npz(graph_path / name)
        expected = graph["artifacts"][name]
        if (expected.get("format") != "scipy_csr_npz" or expected.get("shape") != list(value.shape)
                or expected.get("dtype") != str(value.dtype) or expected.get("nnz") != value.nnz or value.shape != (81, 81)):
            raise ValueError("saved adjacency declaration differs: " + name)
        return value
    adjacencies = [sparse(name + ".npz") for name in LAYERS[:4]]
    slices = [sparse(f"W_layer5__{year}-{month:02d}.npz") for year in range(2018, 2022) for month in range(1, 13)]
    adjacencies.append(single.stable_adjacency(slices, node_math=node_math, sp=sp))
    components = [dropout.normalized_component(value, controls=controls, np=np) for value in adjacencies]
    mean = sum(components) / 5
    saved_operator = sparse("normalized_node_operator.npz").toarray()
    input_join_error = float(np.max(np.abs(mean - saved_operator)))
    if input_join_error > controls.SYMMETRY_TOLERANCE:
        raise ValueError("new supra components do not reproduce the saved node operator")
    centered = np.asarray(signal) - center
    covariance = centered.T @ centered
    total = float(np.trace(covariance))
    saved_total = float(np.sum(modal))
    if not math.isfinite(total) or total <= 0 or not np.isclose(total, saved_total,
            rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE):
        raise ValueError("fitting covariance and saved full-training modal denominator differ")
    reference = dict(graph_task=item["graph_task"], N=81, K=69, fitting_rows=35064, physical_axis_dtype=str(ids.dtype),
        covariance_trace=total, saved_modal_energy_total=saved_total, accepted_node_fraction=float(modal[:69].sum() / saved_total),
        saved_node_gap_at_K=float(eigenvalues[69] - eigenvalues[68]), component_to_saved_node_operator_maximum_error=input_join_error,
        layer_heterogeneity_operator_norm=max(float(np.max(np.abs(np.linalg.eigvalsh(value - mean)))) for value in components),
        old_node_basis_recomputed=False, graph_refit=False, covariance_computations_this_shard=1,
        source_boundary_manifest=str(source / "manifest.json"), original_graph_complete=str(graph_path / "complete.json"))
    return components, np.asarray(basis[:, :69]), covariance, reference


def algebraic_checks(components, omega_index, np):
    nodes = len(components[0])
    original = tuple(range(5))
    mean = sum(components) / 5
    result = {}
    if omega_index == 3:
        permutation = (1, 2, 3, 4, 0)
        indices = np.concatenate([np.arange(index * nodes, (index + 1) * nodes) for index in permutation])
        coupling = path_laplacian(5, np)
        original_supra = supra(components, original, OMEGAS[3], np)
        relabeled = supra(components, permutation, OMEGAS[3], np, coupling=coupling[np.ix_(permutation, permutation)])
        result["simultaneous_cyclic_relabel_conjugacy_maximum_error"] = float(np.max(np.abs(relabeled - original_supra[np.ix_(indices, indices)])))
    else:
        result["simultaneous_cyclic_relabel_observation_shard"] = 3
    if omega_index == 0:
        errors = {}
        for removed in range(5):
            split = sum(.2 * value for index, value in enumerate(components) if index != removed)
            split = split + .1 * components[removed] + .1 * components[removed]
            errors[LAYERS[removed]] = float(np.max(np.abs(split - mean)))
        result["individual_logical_weight_split_node_operator_errors"] = errors
    else:
        result["individual_weight_split_observation_shard"] = 0
    result["algebraic_identities_are_independent_trials"] = False
    result["additional_eigensolves"] = 0
    return result


def aggregate(records):
    qualified = [row for row in records if row["spectrum"]["status"] == "numerically_qualified_new_spectrum"]
    identified = [row for row in qualified if row["primary"]["status"] == "identified"]
    measures = ("supra_projector_operator_norm", "supra_projector_frobenius_norm_over_sqrt_2K",
        "node_kernel_operator_difference", "supra_minus_node_energy_fraction", "maximum_principal_angle_radians")
    ranges = {}
    for name in measures:
        pairs = [(row["representative_order"], row["primary"]["at_fixed_rank"][name]) for row in identified]
        if pairs:
            low, high = min(pairs, key=lambda row: row[1]), max(pairs, key=lambda row: row[1])
            ranges[name] = dict(minimum=low[1], maximum=high[1], minimum_order=list(low[0]), maximum_order=list(high[0]))
        else:
            ranges[name] = None
    return dict(actual_path_spectra=len(records), represented_layer_orders=2 * len(records),
        numerically_qualified_spectra=len(qualified), numerical_failures=len(records) - len(qualified),
        exact_K_identified=len(identified), exact_K_not_identified=len(qualified) - len(identified),
        primary_identified_order_ranges=ranges, best_order_selected=False, independent_trial_count=None)


def write_json(path, value, ceiling):
    body = json.dumps(value, sort_keys=True, allow_nan=False) + "\n"
    if len(body.encode("utf-8")) > ceiling:
        raise RuntimeError("frozen scalar output size exceeded: " + path.name)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(body)


def run(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--omega-index", type=int, choices=range(4), required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="T0_EPA_NOT_EXECUTED", omega_index=args.omega_index)))
        return 0
    task, node = os.environ.get("SCHEDULEURM_TASK_ID", ""), socket.gethostname().split(".")[0]
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "2" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed two-CPU Scheduleurm source/runtime context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if available < MEMORY_BYTES // 1024 or len(os.sched_getaffinity(0)) < 2:
        raise RuntimeError("two CPUs and4GiB available required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("accepted scientific runtime differs")
    config = json.loads(Path(BINDING).read_text(encoding="utf-8"))
    validate(config)
    import importlib.util
    spec = importlib.util.spec_from_file_location("accepted_t0_single_layer_helpers", Path(SINGLE))
    single = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(single)
    dropout = single.load_module("accepted_t0_normalized_component", DROPOUT)
    controls = single.load_module("accepted_t0_numerical_rules", ROOT / config["source_refs"]["control_core"])
    node_math = single.load_module("accepted_t0_stable_adjacency", ROOT / config["source_refs"]["node_math"])
    output = Path(ROOT / "data" / (NAME + "__omega" + str(args.omega_index)))
    output.mkdir()
    write_json(output / "intent.json", dict(state="CONSUMED_BEFORE_NEW_SUPRA_SCIENCE", scheduler_task_id=task,
        omega_index=args.omega_index, omega=OMEGAS[args.omega_index]), 4096)
    components, basis, covariance, reference = load_inputs(config, single=single, dropout=dropout,
        controls=controls, node_math=node_math, np=np, sp=sp)
    omega, J = OMEGAS[args.omega_index], lift(5, len(basis), np)
    records = []
    for order in path_representatives(5):
        operator = supra(components, order, omega, np)
        row = score(operator, J=J, node_basis=basis, covariance=covariance,
            node_fraction=reference["accepted_node_fraction"], controls=controls, np=np)
        row.update(representative_order=list(order), reverse_order_derived=list(order[::-1]),
            reverse_conjugacy="path_reflection_preserves_uniform_J_and_projectors_not_an_independent_trial")
        row["compression_identity_maximum_error"] = float(np.max(np.abs(J.T @ operator @ J - sum(components) / 5)))
        records.append(row)
        print(json.dumps(dict(state="T0_PATH_REPRESENTATIVE_FINISHED", omega_index=args.omega_index,
            representative_order=list(order), spectrum_status=row["spectrum"]["status"])), flush=True)
    repeated_order = tuple(range(5)) * 2
    repeated = supra(components, repeated_order, omega, np)
    J10 = lift(10, len(basis), np)
    replication = score(repeated, J=J10, node_basis=basis, covariance=covariance,
        node_fraction=reference["accepted_node_fraction"], controls=controls, np=np)
    replication.update(order=list(repeated_order), primary_rank=69,
        compression_identity_maximum_error=float(np.max(np.abs(J10.T @ repeated @ J10 - sum(components) / 5))),
        path5_gap=2 - 2 * math.cos(math.pi / 5), path10_gap=2 - 2 * math.cos(math.pi / 10),
        same_coupling_topology=False, added_middle_edge="stable_W_layer5_to_W_dist", mechanical_sensor_count=False)
    details = dict(schema=NAME, omega_index=args.omega_index, omega=omega, path_orders=records, whole_replication=replication)
    write_json(output / "details.json", details, 1048576)
    original = next(row for row in records if row["representative_order"] == list(range(5)))
    report = dict(schema=NAME, state="FROZEN_EPA_T0_OMEGA_SCALARS_PUBLISHED_ONLY", omega_index=args.omega_index, omega=omega,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, reference=reference,
        path5_lambda2=2 - 2 * math.cos(math.pi / 5), path5_transverse_coupling_gap=omega * (2 - 2 * math.cos(math.pi / 5)),
        path_order_sensitivity=aggregate(records), original_layer_order=original, whole_replication=replication,
        algebraic_checks=algebraic_checks(components, args.omega_index, np), actual_new_sup_spectra=61,
        full_details_server_only=str(output / "details.json"), all_four_shards_required_for_panel=True,
        omega_or_order_selected_using_result=False, supra_normalized_again=False, new_node_basis_eigensolves=0,
        held_validation_future_read=False, main_K_or_weights_changed=False, new_hashes_computed=False,
        arrays_returned_to_local=False, scientific_acceptance=False, global_stage_counts_changed=False,
        sensor_count_or_service_performance_claim=False, runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__))
    write_json(output / "complete.json", report, 65536)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
