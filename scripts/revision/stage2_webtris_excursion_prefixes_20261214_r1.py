"""M25 internal forward comparisons: bind the two fitting axes before looking at scores."""
import numpy as np

# Fitting rows, number of stations, number of fitted basis columns.
FOLDS = {"train2w_hold2w": (1344, 749, 73), "train4w_hold2w": (2688, 746, 109)}
SEED = (20261111, 102, 0)


def budgets(view):
    """Original two grids, with both design coordinates retained at a shared prefix."""
    _, n, k = FOLDS[view]
    groups = {}
    for source, base, percentages in (
        ("retention_fraction_q", n, (2, 5, 10, 15, 20, 30, 50, 70)),
        ("sensor_count_over_K_op", k, (50, 75, 100, 125, 150, 200, 300, 400)),
    ):
        for pct in percentages:
            count = (base * pct + 50) // 100
            groups.setdefault(count, []).append((source, pct / 100))
    return dict(sorted(groups.items()))


def bind(view, train_us, held_us, boundary_ids, graph_ids, ranking, ranked_ids):
    """Accept only a complete order computed on this fold's own fitting graph.

    The producer of the ranking must bind its basis provenance independently.
    No assertion about the rank of the prefix after excluding evaluation sites.
    """
    length, n, k = FOLDS[view]
    times = (np.datetime64("2024-01-01", "us") +
             np.arange(length + 1344) * np.timedelta64(15, "m")).astype(np.int64)
    if (not np.array_equal(train_us, times[:length]) or
            not np.array_equal(held_us, times[length:])):
        raise ValueError("different reporting calendar or held interval")
    if (boundary_ids.shape != (n,) or np.unique(boundary_ids).size != n
            or not np.array_equal(graph_ids, boundary_ids)
            or ranking.dtype != np.int64 or ranking.shape != (n,)
            or not np.array_equal(np.sort(ranking), np.arange(n))
            or not np.array_equal(ranked_ids, boundary_ids[ranking])):
        raise ValueError("different fold, physical axis or training order")

    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED)))
    fixed = np.sort(rng.choice(n, size=(n + 9) // 10, replace=False)).astype(np.int64)
    excluded = np.zeros(n, dtype=bool)
    excluded[fixed] = True
    candidates = ranking[~excluded[ranking]]
    grid = budgets(view)
    if max(grid) > len(candidates):
        raise ValueError("requested prefix contains an evaluation site")
    return dict(view=view, N=n, K_op=k, fixed_rows=fixed, fixed_ids=boundary_ids[fixed],
                candidate_order=candidates, sources=grid)
