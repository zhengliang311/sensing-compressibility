"""Interpret one complete deterministic EPA position family on the compute node.

The input is the unrounded output of placement_fault_family.infer. No change
to its tests or intervals. Each record refers back to both source coordinates.
"""
from collections import defaultdict
import math


GROUP = ("case", "budget", "arm", "view")
ENDPOINTS = ("position_gain", "degradation_difference")


def _sign(lo, hi):
    return 1 if lo > 0 else -1 if hi < 0 else 0


def _order(normal, fault):
    if not normal or not fault:
        return "unresolved"
    if normal == fault:
        return "stayed_ahead" if fault > 0 else "stayed_behind"
    return "lost_advantage" if normal > 0 else "gained_advantage"


def _interval(row):
    lo, hi = row["lower"], row["upper"]
    if lo is None and hi is None and row["undefined_reason"] is not None:
        return None
    if not (math.isfinite(lo) and math.isfinite(hi) and lo <= row["point"] <= hi):
        raise ValueError("invalid original simultaneous interval")
    return lo, hi


def _group(key, pairs):
    """One primary/control comparison. Both fault families share the same P0."""
    bounds, conditions = [], []
    baseline = None
    for (family, failed), entry in pairs.items():
        p, r = (entry[name] for name in ENDPOINTS)
        for row in (p, r):
            mse = row["mse"]
            values = (row["count"], mse["primary_normal"], mse["control_normal"], row["normal_position_gain"])
            if baseline is None:
                baseline = values
            if values != baseline or row["mse"] != p["mse"]:
                raise ValueError("different normal observations or unpaired MSE")
        position, change = _interval(p), _interval(r)
        if position and change:
            bounds.append((position[0] - change[1], position[1] - change[0]))
        conditions.append(dict(
            family=family, failed_count=failed, percents=sorted(entry["percents"]),
            position_coordinate=p["coordinate"], degradation_coordinate=r["coordinate"],
            point_order=_order(_sign(baseline[-1], baseline[-1]), _sign(p["point"], p["point"])),
            position_sign=_sign(*position) if position else None,
            degradation_sign=_sign(*change) if change else None,
        ))
    normal = None
    if bounds:
        normal = (max(x[0] for x in bounds), min(x[1] for x in bounds))
        if normal[0] > normal[1]:
            raise ValueError("empty normal intersection: inspect paired endpoints and precision")
    normal_sign = _sign(*normal) if normal else None
    for c in conditions:
        # P0 may be known from other stress levels even when this R_f has no interval.
        c["supported_order"] = _order(normal_sign, c["position_sign"])
    return dict(zip(GROUP, key), count=baseline[0], normal_point=baseline[-1],
                normal_interval=normal, paired_bounds=len(bounds), conditions=conditions)


def summarize(result):
    """Signs refer to multilayer placement vs control. Zero means undecided.

    The full-set identity is separate. Preserve each nominal percentage but do
    not count aliases as new comparisons. Missing intervals stay distinguishable
    from intervals that contain zero.
    """
    if (result["two_sided_confidence"], result["critical_order"], result["nominal_contrasts"],
            result["structural_zeros"], result["condition_aliases"]) != (0.95, 9500, 1600, 160, 176):
        raise ValueError("need the single two-sided deterministic position family")
    groups = defaultdict(dict)
    aliases = []
    full = 0
    for row in result["rows"]:
        if row["structural"]:
            full += 1
            continue
        key = tuple(row[k] for k in GROUP)
        condition = row["family"], row["failed_count"]
        entry = groups[key].setdefault(condition, {"percents": defaultdict(set)})
        endpoint = row["endpoint"]
        seen = entry["percents"][row["percent"]]
        if endpoint in seen or endpoint not in ENDPOINTS:
            raise ValueError("duplicate or unknown nominal endpoint")
        seen.add(endpoint)
        if row["alias_of"] is not None:
            aliases.append((entry, row))
        elif endpoint in entry:
            raise ValueError("duplicate direct condition")
        else:
            entry[endpoint] = row
    for entry, alias in aliases:
        owner = entry[alias["endpoint"]]
        if owner["coordinate"] != alias["alias_of"] or owner["percent"] >= alias["percent"]:
            raise ValueError("alias refers to a different condition")
    if (full != 160 or len(aliases) != 176 or len(groups) != 100
            or sum(map(len, groups.values())) != 712):
        raise ValueError("incomplete deterministic comparison grid")
    out = []
    for key, pairs in groups.items():
        labels = [(family, pct) for (family, _), entry in pairs.items() for pct in entry["percents"]]
        if (sorted(labels) != [(f, p) for f in ("leverage", "random") for p in (5, 10, 20, 30)]
                or any(len(e) != 2 for entry in pairs.values() for e in entry["percents"].values())
                or any(entry[ENDPOINTS[0]]["percent"] != entry[ENDPOINTS[1]]["percent"] for entry in pairs.values())):
            raise ValueError("paired stress conditions differ")
        out.append(_group(key, pairs))
    return out
