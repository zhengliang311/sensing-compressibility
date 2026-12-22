"""TAMU L0 deterministic controls on the original constrained load-bus axis.

No paths, rankings, forecasts or budget choices are recomputed. The physical
kernel is not an electrical length matrix: it is used for degree and QR only.
"""
import numpy as np


N, K, CANDIDATES, FIXED = 1125, 951, 1012, 113
BUDGETS = [23, 56, 113, 169, 225, 338, 476, 563, 713, 788, 951]
KERNEL = dict(format="scipy_csr_npz", shape=[N, N], dtype="float64", nnz=6072)
POLICY = dict(topology="all_2000_buses_including_intermediate_nodes", distance="BR_X_shortest_path",
              parallel_branches="parallel_impedance", nonpositive_or_nonfinite_reactance=1e-3,
              k=4, sigma_pu=0.5, symmetrize="maximum")
BASE = ["multilayer_informed_primary", "physical_degree", "electrical_coverage"]
QR = "physical_only_QR"
CUT, RANK = "HOLD_K_CUTS_COMPLETE_EIGENSPACE", "HOLD_CANDIDATE_BASIS_RANK"


def bind_coverage(coverage, summary, sequence, ids, candidates):
    """Bind every BUS_I to its row, and the 11 published endpoints to the same order."""
    wanted = coverage.expected("t46111", "node002")
    coverage.check_counts(summary)
    if (any(summary[key] != value for key, value in wanted.items())
            or (sequence["case"], sequence["scheduler_task_id"], sequence["topology_task"],
                sequence["partition_task"], sequence["order_name"]) !=
               ("tamu_load_l0", "t46111", "t46079", "t30932", "electrical_coverage")):
        raise ValueError("wrong t46111 electrical coverage source")
    rows = np.asarray(sequence["rows"])
    if (rows.dtype != np.int64 or not np.array_equal(np.sort(rows), np.sort(candidates))
            or sequence["physical_ids"] != ids[rows].tolist()):
        raise ValueError("coverage order differs from candidate permutation or BUS_I axis")
    prefixes = [dict(budget=b, last_row=int(rows[b-1]), last_bus_id=int(ids[rows[b-1]])) for b in BUDGETS]
    if prefixes != summary["prefixes"]:
        raise ValueError("coverage endpoints differ from t46111")
    return rows


def check_qr(status, available):
    state, ends = status["state"], status["complete_block_ends"]
    if (status["fixed_K"] != K or not 0 <= status["maximum_residual"] <= 1e-7
            or ends[-1] != N or ends != sorted(set(ends)) or (K not in ends) != (state == CUT)):
        raise ValueError("wrong fixed K, physical blocks or residual")
    if available:
        if (state != "FIXED_K_PHYSICAL_ORDER_CREATED"
                or not 1e-12 < status["candidate_seed_minimum_singular_value"] < np.inf
                or status["candidate_complete_order_length"] != CANDIDATES
                or status["oversampling"] != "original_fixed_seed_D_optimal"):
            raise ValueError("physical QR seed or completion differs")
    elif state not in (CUT, RANK):
        raise ValueError("unexplained physical QR omission")


def make_orders(meta, axes, graph, coverage, europe, epa, core):
    topology = coverage.topology
    p = topology.bind_metadata(meta["raw"], meta["graph"], meta["partition"])
    ids, candidates = topology.bind_axis(p, axes)
    electrical = bind_coverage(coverage, meta["coverage"], meta["sequence"], ids, candidates)
    if (meta["graph"]["artifacts"]["W_dist.npz"] != KERNEL or meta["graph"]["graph_policy"]["physical"] != POLICY
            or graph.format != "csr" or graph.shape != (N, N) or graph.dtype != np.float64
            or graph.nnz != KERNEL["nnz"]):
        raise ValueError("t10578 W_dist.npz kernel or physical policy differs")
    weights = graph.toarray()
    if (not np.isfinite(weights).all() or np.count_nonzero(weights > 0) != graph.nnz
            or np.any(weights.diagonal()) or not np.array_equal(weights, weights.T)):
        raise ValueError("wrong physical affinity, symmetry or diagonal")
    # Count all non-diagonal nonzeros, including neighbors that cannot be retained.
    degree = np.count_nonzero(weights, axis=1)
    by_degree = candidates[np.lexsort((candidates, -degree[candidates]))]
    orders = dict(multilayer_informed_primary=candidates.tolist(), physical_degree=by_degree.tolist(),
                  electrical_coverage=electrical.tolist())
    physical, status, values, basis = europe.complete_physical_order(weights, candidates, K, epa, core, np)
    check_qr(status, physical is not None)
    held = {}
    if physical is None:
        held[QR] = status["state"]
    else:
        if physical.dtype != np.int64 or not np.array_equal(np.sort(physical), np.sort(candidates)):
            raise ValueError("physical QR changed eligible population")
        orders[QR] = physical.tolist()
    return orders, status, held, values, basis
