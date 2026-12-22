"""EPA common geographic shocks: proposed training-geometry calculations only.

The caller must first bind physical IDs and coordinates to the training graph,
and orders to the deterministic expansion. No labels, prediction or dispatch.
"""
import numpy as np


PERCENT = (5, 10, 20, 30)


def discs(coordinates):
    """Closed spherical caps, lower median radius, ties included; units are radians."""
    n = len(coordinates)
    if (coordinates.shape != (n, 2) or not np.isfinite(coordinates).all()
            or np.any(np.abs(coordinates) > (90, 180)) or not n):
        raise ValueError("invalid station latitude or longitude")
    lat, lon = np.radians(coordinates).T
    h = (np.sin((lat[:,None]-lat[None,:])/2)**2 + np.cos(lat[:,None])*np.cos(lat[None,:])
         * np.sin((lon[:,None]-lon[None,:])/2)**2)
    dist = 2*np.arcsin(np.sqrt(np.clip(h, 0., 1.)))
    neighbours = np.sort(dist, axis=1)
    for percent in PERCENT:
        rank = (n*percent+99)//100
        radius = np.sort(neighbours[:,rank-1])[(n-1)//2]
        yield percent, float(radius), dist <= radius


def exposure(case, node_ids, coordinates, orders, plan, mapping, *, degree):
    """Yield one budget and one radius at a time; keep all N nominal centers.

    Use the reviewed degree-outage inventory's direct-source lookup. A repeated
    partial loss only reuses the same selected order AND failed set. Full-set
    controls explicitly share the original primary solution as in the map.
    """
    grid = degree.GRID[case]
    n = 76 if case=="L1__full_training" else 312
    primary = degree.PRIMARY
    controls = [degree.DEGREE,"spatial_coverage"] + ([degree.QR] if n==76 else [])
    ids = plan["physical_ids"]
    rank = plan["complete_training_ranking"]
    candidates = rank[:grid[-1]]
    if (case != plan["case"] or case != mapping["case"] or plan["future_read"] is not False
            or mapping["future_read"] is not False or mapping["method"] != degree.METHOD
            or tuple(mapping["views"]) != degree.VIEWS or node_ids.tolist() != ids or len(set(ids)) != n
            or len(ids) != n or len(coordinates) != n or sorted(rank) != list(range(n))
            or rank[grid[-1]:] != plan["fixed_sentinel_rows"] or orders[primary] != candidates
            or (degree.QR in orders) != (n==76)
            or any(sorted(orders[a]) != sorted(candidates) for a in controls)):
        raise ValueError("wrong station axis, retained order or training case")
    prior = degree._previous(mapping,orders,plan,controls)
    # Hold the first occurrence across radii. Per-budget groups are intentionally
    # separate because their selected orders have different lengths.
    seen = {k:{} for k in grid}
    for percent,radius,impact in discs(coordinates):
        covered = impact.sum(axis=1)
        for k in grid:
            rows = {}
            for arm in (primary,*controls):
                selected = tuple(orders[arm][:k])
                normal = f"{case}/{arm}/k{k}"
                if k == grid[-1] and arm != primary:
                    if mapping["normal"][normal] != mapping["normal"][f"{case}/{primary}/k{k}"]:
                        raise ValueError("different full-set normal source")
                    rows[arm] = rows[primary]
                    continue
                counts = impact[:,selected].sum(axis=1)
                # Each station is also a center. Count the same incidences by
                # columns to verify the all-center denominator, including sentinels.
                if int(counts.sum()) != int(covered[list(selected)].sum()):
                    raise ValueError("center and station exposures disagree")
                hits = []
                for center in range(n):
                    failed = tuple(i for i in selected if impact[center,i])
                    ident = (selected,frozenset(failed))
                    if not failed:
                        source,key = "normal",normal
                    elif ident in prior:
                        key = prior[ident]
                        source = mapping["owners"][key]["source"]
                        if source == "new":
                            source = "expansion_pending"
                    else:
                        key = seen[k].setdefault(ident,f"{case}/{arm}/k{k}/geo{percent}/{center}")
                        source = "no_observation" if len(failed)==k else "geographic"
                    hits.append(dict(center_id=ids[center],failed_ids=[ids[i] for i in failed],
                                     source=source,owner=key))
                rows[arm] = dict(failed_count=counts, by_center=hits)
            yield dict(case=case, budget=k, percent=percent, radius_rad=radius, weight_denominator=n,
                       covered_sites=covered, arms=rows, full_set=(k==grid[-1]))
