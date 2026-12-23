"""Historical exposure, physical-gauge overlap and cutoff checks for Phase 2C."""

from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
from pickle import dumps

import numpy as np
from scipy.spatial import cKDTree


DEFAULT_EXPOSURE_LEDGER = {
    "feederbw_2024_11_to_2025_03": {"status": "DEV_ONLY"},
    "epa_f3_l2_2022_val": {
        "status": "DEV_EXPOSED",
        "prior_exposure": "Round 2 batch_002 epa_us_cutoff2021_prospective",
        "n_nominal": 1160,
        "overlap": "2022 validation",
    },
    "epa_f3_2023_2024_locked": {"status": "SEALED_ELIGIBLE"},
    "usgs_huc05_2023_2024_locked": {"status": "SEALED_ELIGIBLE"},
    "lamah_ce_2016_2017_locked": {
        "status": "CONDITIONAL_SEALED",
        "degimpact_prospective_allowed": False,
    },
    "noaa_ghcnh_e1": {"status": "STRICT_BLIND_SEALED"},
}

# DEV_ONLY wins ties between the two development designations.
_EMBARGO_ORDER = (
    "DEV_ONLY", "DEV_EXPOSED", "CONDITIONAL_SEALED", "SEALED_AFTER_OVERLAP_AUDIT",
    "SEALED_ELIGIBLE", "STRICT_BLIND_SEALED",
)


def validate_panel_harmonization(panel_specs):
    """Check quantities within ladders and generation regime within parents and families."""
    ladders = defaultdict(list)
    families = defaultdict(set)
    for row in panel_specs:
        name = str(row.get("dataset", row.get("dataset_id", row.get("provider")))).lower()
        if "tamu" in name:
            ladders[row.get("ladder_id")].append(row)
        for source in ("simbench", "feederbw"):
            if source in name:
                parent = row.get("parent_group")
                family = row.get("parent_family", row.get("family", parent))
                families["family", family].add(source)
                if parent is not None:
                    families["parent", parent].add(source)

    for rows in ladders.values():
        units = {r["unit"].lower().replace(".", "") for r in rows}
        if {"mw", "pu"} <= units and not all(r.get("harmonized_quantity_split") for r in rows):
            raise ValueError("TAMU load (MW) and voltage (pu) require separate quantity ladders")
    if any(len(sources) > 1 for sources in families.values()):
        raise ValueError("SimBench and FeederBW require separate parent families")


def _physical_components(records, max_km, max_area_rel_diff):
    """Union exact identifiers and qualifying neighbours, using the smallest ID as label."""
    ids = [str(r["station_id"]) for r in records]
    parent = {sid: sid for sid in ids}

    def root(sid):
        while sid != parent[sid]:
            parent[sid] = parent[parent[sid]]
            sid = parent[sid]
        return sid

    def join(a, b):
        a, b = root(a), root(b)
        parent[max(a, b)] = min(a, b)

    # A fold may contain only the endpoints of a previously established alias chain.
    for field in ("reach_id", "alias_component"):
        seen = {}
        for sid, row in zip(ids, records, strict=True):
            key = row.get(field)
            if key is not None and str(key) not in ("", "nan"):
                join(sid, seen.setdefault(str(key), sid))

    # On a unit sphere, chord <= 2 sin(max_km / (2R)) is exactly the haversine test.
    coords = np.asarray([(r.get("lat"), r.get("lon")) for r in records], float)
    valid = np.flatnonzero(np.isfinite(coords).all(axis=1))
    lat, lon = np.radians(coords[valid]).T
    xyz = np.column_stack((np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)))
    pairs = cKDTree(xyz).query_pairs(2 * np.sin(max_km / (2 * 6371.0088)), output_type="ndarray")
    area = np.asarray([r.get("drainage_area_km2") for r in records], float)
    for i, j in valid[pairs]:
        a, b = area[i], area[j]
        if a > 0 and b > 0 and abs(a - b) > max_area_rel_diff * max(a, b):
            continue
        join(ids[i], ids[j])
    return {sid: root(sid) for sid in ids}


def _labels_overlap(left, right):
    """Explicit labels identify observations. Otherwise use inclusive gauge windows."""
    if "evaluation_labels" in left and "evaluation_labels" in right:
        return not set(left["evaluation_labels"]).isdisjoint(right["evaluation_labels"])
    if left.get("variable") and right.get("variable") and left["variable"] != right["variable"]:
        return False
    if any(r.get(k) is None for r in (left, right) for k in ("window_start", "window_end")):
        raise ValueError("Cannot establish disjoint evaluation labels for nested gauges")
    return max(left["window_start"], right["window_start"]) <= min(
        left["window_end"], right["window_end"]
    )


class AliasCrosswalk:
    """Match physical gauges across providers, independent of units and observation date.

    The returned records are copies. A component inherits its strictest member's
    embargo, including restrictions carried through intermediate gauges.
    """

    def __init__(self, records, max_km=1.0, max_area_rel_diff=0.05):
        rows = list(records)
        self.components = _physical_components(rows, max_km, max_area_rel_diff) if rows else {}
        groups = defaultdict(set)
        for row in rows:
            if row.get("embargo_status") is not None:
                groups[self.components[str(row["station_id"])]].add(row["embargo_status"])
        strictest = {key: min(values, key=_EMBARGO_ORDER.index) for key, values in groups.items()}
        self.records = []
        for row in rows:
            component = self.components[str(row["station_id"])]
            self.records.append(dict(row, alias_component=component,
                                     original_embargo_status=row.get("embargo_status"),
                                     embargo_status=strictest.get(component)))

    def check_transfer_split_leakage(self, train_records, test_records,
                                     allow_nested_within_parent=False):
        """Use the full crosswalk, including aliases bridged outside this fold."""
        train = defaultdict(list)
        labels = set()
        for row in train_records:
            if row.get("station_id") is not None:
                train[self.components[str(row["station_id"])]].append(row)
            labels.update(row.get("evaluation_labels", ()))
        for row in test_records:
            if not labels.isdisjoint(row.get("evaluation_labels", ())):
                raise ValueError("Overlapping evaluation labels")
            if row.get("station_id") is None:
                continue
            for other in train[self.components[str(row["station_id"])]]:
                group = row.get("parent_group")
                same_parent = group is not None and group == other.get("parent_group")
                if not (allow_nested_within_parent and same_parent):
                    raise ValueError("Shared physical-gauge alias component")
                if _labels_overlap(other, row):
                    raise ValueError("Overlapping evaluation labels")


def _station_ids(rows):
    """Network-level station lists and individual gauges share an ID space."""
    for row in rows:
        if row.get("station_id") is not None:
            yield str(row["station_id"])
        yield from map(str, row.get("physical_station_ids", ()))


def check_transfer_split_leakage(train_records, test_records, allow_nested_within_parent=False,
                                 *, strict_confirmation=False):
    """Check a complete fold of network summaries and/or physical gauge records.

    window_id identifies a registered exposure. An explicit embargo_status can
    restrict eligibility further, including after a crosswalk has propagated it.
    """
    train, test = list(train_records), list(test_records)
    rows = train + test
    if strict_confirmation:
        for row in rows:
            status = DEFAULT_EXPOSURE_LEDGER.get(row.get("window_id"), {}).get("status")
            for embargo in (status, row.get("embargo_status"), row.get("status")):
                if embargo in ("DEV_ONLY", "DEV_EXPOSED"):
                    raise ValueError(f"{embargo} window in strict confirmation")
    crosswalk = AliasCrosswalk(r for r in rows if r.get("station_id") is not None)
    crosswalk.check_transfer_split_leakage(train, test, allow_nested_within_parent)
    if not allow_nested_within_parent:
        for key in ("alias_component", "parent_group"):
            values = {r[key] for r in train if r.get(key) is not None}
            if any(r.get(key) in values for r in test):
                raise ValueError(f"Shared {key} across transfer partitions")
        if not set(_station_ids(train)).isdisjoint(_station_ids(test)):
            raise ValueError("Overlapping physical station IDs")


def _later(values):
    """Shift future times forward without crossing into the training window."""
    if values.dtype.kind == "M":
        return values + np.timedelta64(1, "D")
    if isinstance(values[0], date):
        return values + timedelta(days=1)
    if isinstance(values[0], str):
        return [(date.fromisoformat(t[:10]) + timedelta(days=1)).isoformat() + t[10:]
                for t in values]
    return values + 1


def _perturb(column, future, name):
    """Change measurements and introduce a new ID even if a shuffle preserves the set."""
    values = column[future]
    kind = values.dtype.kind
    if kind == "b":
        return ~values
    if kind in "USO" or str(name).lower().endswith("id"):
        result = np.roll(values, 1)
        replace = result == values
        replace[0] = True
        result[replace] = "~" if kind in "USO" else np.nanmax(column).item() + 1
        return result
    result = -values
    if kind == "f":
        result[::3] = min(1e9, np.finfo(values.dtype).max)
        result[1::3] = np.nan
        result[~np.isfinite(values)] = 0
    else:
        result[::3] = np.iinfo(values.dtype).max
    same = result == values
    result[same] = np.where(values[same] == 0, 1, 0)
    return result


def _artifact_hashes(artifacts):
    # Pickle preserves dtype, shape and nested arrays alongside the binary payload.
    return {k: sha256(v if isinstance(v, bytes) else dumps(v, protocol=5)).hexdigest()
            for k, v in artifacts.items()}


def verify_future_row_invariance(build_fn, raw_df, cutoff_ts, *, time_col="timestamp"):
    """Compare training artifacts after changing every row strictly after the cutoff.

    Accept a dataframe, structured array, or numeric matrix (time in column 0 by
    default). Move future timestamps forward and add one more future row so
    that coverage denominators based on the full record length also change.
    Return the original artifact digests and identify all changed artifacts on failure.
    """
    expected = _artifact_hashes(build_fn(raw_df.copy(), cutoff_ts))
    frame = hasattr(raw_df, "columns")
    if frame:
        columns = raw_df.columns
        times = raw_df[time_col] if time_col in columns else raw_df.index
    elif raw_df.dtype.names:
        columns = raw_df.dtype.names
        times = raw_df[time_col]
    else:
        columns = range(raw_df.shape[1])
        if time_col == "timestamp":
            time_col = 0
        times = raw_df[:, time_col]
    future = np.asarray(times > cutoff_ts)
    if not future.any() or future.all():
        raise ValueError("Cutoff check needs both training and post-cutoff rows")
    indices = np.r_[np.arange(len(raw_df)), np.argmax(np.asarray(times))]
    data = raw_df.iloc[indices].copy() if frame else raw_df[indices]
    future = future[indices]
    new_times = _later(np.asarray(times)[indices][future])
    new_times[-1] = _later(np.asarray(new_times[-1:]))[0]
    if frame and time_col not in columns:
        index = np.asarray(times)[indices]
        index[future] = new_times
        data.index = index
        data.index.name = times.name
    for key in columns:
        column = np.asarray(data[key]) if frame or data.dtype.names else data[:, key]
        changed = new_times if key == time_col else _perturb(column, future, key)
        if frame:
            data.loc[future, key] = changed
        else:
            column[future] = changed
    observed = _artifact_hashes(build_fn(data, cutoff_ts))
    keys = expected.keys() | observed.keys()
    changed = sorted(k for k in keys if expected.get(k) != observed.get(k))
    if changed:
        raise AssertionError(f"Post-cutoff rows changed training artifacts: {changed}")
    return expected
