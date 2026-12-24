"""Historical exposure, physical-gauge overlap and cutoff checks for Phase 2C."""

import re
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
    "DEV_ONLY", "DEV_EXPOSED", "UNREGISTERED", "CONDITIONAL_SEALED", "SEALED_AFTER_OVERLAP_AUDIT",
    "SEALED_ELIGIBLE", "STRICT_BLIND_SEALED",
)


def _reported_statuses(row):
    for field in ("embargo_status", "exposure_status", "status"):
        status = row.get(field)
        # The canonical budget grid also uses status for availability.
        if status is not None and not (field == "status" and status == "ok"):
            yield status


_PROVIDER_FIELDS = ("source", "provider", "dataset", "dataset_id", "panel", "panel_id", "family")
_PROVIDER = re.compile(
    r"(?<![a-z0-9])(?:webtris|pems|usgs|lamah|hub['’ ]?eau|uk[ _-]?ea|estreams|epa|eea|"
    r"simbench|tamu|feederbw)(?![a-z])"
)


def _providers(row):
    """Recognize both descriptive L0 sources and panel names such as F5_tamu_L1."""
    for field in _PROVIDER_FIELDS:
        if field in row:
            for name in _PROVIDER.findall(str(row[field]).lower()):
                yield re.sub("[^a-z]", "", name)


def validate_panel_harmonization(panel_specs):
    """Check quantities within ladders and generation regime within parents and families."""
    ladders = defaultdict(set)
    families = defaultdict(set)
    for row in panel_specs:
        providers = set(_providers(row))
        if "tamu" in providers:
            ladders[row.get("ladder_id")].add(row["unit"].strip().lower().replace(".", ""))
        for source in providers & {"simbench", "feederbw"}:
            parent = row.get("parent_group")
            family = row.get("parent_family", row.get("family", parent))
            families["family", family].add(source)
            if parent is not None:
                families["parent", parent].add(source)

    if {"mw", "pu"} <= set().union(*ladders.values()) and any(
        not ladder or {"mw", "pu"} <= units for ladder, units in ladders.items()
    ):
        raise ValueError("TAMU load (MW) and voltage (pu) require distinct ladder_id values")
    if any(len(sources) > 1 for sources in families.values()):
        raise ValueError("SimBench and FeederBW require separate parent families")


def _physical_station_key(row, station_id):
    """Qualify local IDs from known registries, preserving electrical network namespaces."""
    sid = str(station_id).strip()
    registry, separator, local = sid.partition(":")
    if separator:
        if _PROVIDER.fullmatch(registry.lower()):
            registry = re.sub("[^a-z]", "", registry.lower())
        return f"{registry}::{local.removeprefix(':')}"
    if sid[:5].lower() == "usgs-":
        return f"usgs::{sid[5:]}"
    provider = next(_providers(row), None)
    return sid if provider is None else f"{provider}::{sid}"


def _station_key(row, station_id):
    """Individual gauges may also belong to an unlisted local registry."""
    key = _physical_station_key(row, station_id)
    if "::" in key:
        return key
    source = row.get("source", row.get("provider", row.get("dataset", row.get("dataset_id"))))
    return key if source is None else f"{source}::{key}"


def _member_ids(row, field):
    """Hydrology metadata has one nullable alias and reach slot per gauge."""
    for value in row.get(field, ()):
        if value is not None and str(value) not in ("", "nan"):
            yield str(value) if field == "reach_ids" else _station_key({}, value)


def _explicit_aliases(row):
    for field in ("reach_id", "alias", "alias_component", "physical_alias_component"):
        value = row.get(field)
        if value is not None and str(value) not in ("", "nan"):
            if field == "reach_id":
                yield field, str(value)
            else:
                yield "alias_component", _station_key({}, value)


def _components(records, ids, max_km, max_area_rel_diff):
    """Freeze exact identity before adding optional neighbours to form spatial blocks."""
    parent = {sid: sid for sid in ids}

    def root(sid):
        while sid != parent[sid]:
            parent[sid] = parent[parent[sid]]
            sid = parent[sid]
        return sid

    def join(a, b):
        a, b = root(a), root(b)
        parent[max(a, b)] = min(a, b)

    # A one-way alias can name another station directly, in either input order.
    seen = {("alias_component", sid): sid for sid in ids}
    for sid, row in zip(ids, records, strict=True):
        for key in _explicit_aliases(row):
            join(sid, seen.setdefault(key, sid))
    physical = {sid: root(sid) for sid in ids}
    if not records or max_km is None:
        return physical, physical.copy()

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
    return physical, {sid: root(sid) for sid in ids}


def _labels_overlap(left, right):
    """Shared explicit labels have already been ruled out across the whole fold."""
    if left.get("variable") and right.get("variable") and left["variable"] != right["variable"]:
        return False
    if any(r.get(k) is None for r in (left, right) for k in ("window_start", "window_end")):
        if left.get("evaluation_labels") and right.get("evaluation_labels"):
            return False
        raise ValueError("Cannot establish disjoint evaluation labels within parent_group")
    return max(left["window_start"], right["window_start"]) <= min(
        left["window_end"], right["window_end"]
    )


class AliasCrosswalk:
    """Source-qualified station IDs and explicit aliases define physical identity.

    Only physical components propagate embargoes and constrain transfer. Spatial
    blocks additionally join nearby sites for dependence analyses. Pass max_km=None
    to omit geographic joins. The legacy components attribute denotes identity.
    """

    def __init__(self, records, max_km=1.0, max_area_rel_diff=0.05):
        rows = list(records)
        ids = [_station_key(r, r["station_id"]) for r in rows]
        self.physical_components, self.spatial_block_components = _components(
            rows, ids, max_km, max_area_rel_diff
        )
        self.components = self.physical_components
        groups = defaultdict(set)
        for row, sid in zip(rows, ids, strict=True):
            for status in _reported_statuses(row):
                groups[self.physical_components[sid]].add(status)
        strictest = {key: min(values, key=_EMBARGO_ORDER.index) for key, values in groups.items()}
        self.records = []
        for row, sid in zip(rows, ids, strict=True):
            component = self.physical_components[sid]
            self.records.append(dict(row, alias_component=component,
                                     physical_alias_component=component,
                                     spatial_block_component=self.spatial_block_components[sid],
                                     original_embargo_status=row.get("embargo_status"),
                                     embargo_status=strictest.get(component)))

    def _memberships(self, row):
        for kind, value in _explicit_aliases(row):
            yield kind, value
            if kind == "alias_component":
                yield "alias component", self.physical_components.get(value, value)
        for field in ("alias_components", "provider_ids"):
            for key in _member_ids(row, field):
                yield "alias component", self.physical_components.get(key, key)
        for reach in _member_ids(row, "reach_ids"):
            yield "reach_id", reach
        # Compare summary IDs directly and resolve their individual gauge aliases.
        for sid in row.get("physical_station_ids", ()):
            sid = _physical_station_key(row, sid)
            yield "station IDs", sid
            key = sid if sid in self.physical_components else _station_key(row, sid)
            yield "alias component", self.physical_components.get(key, key)
        if row.get("station_id") is not None:
            key = _station_key(row, row["station_id"])
            yield "alias component", self.physical_components.get(key, key)

    def check_transfer_split_leakage(self, train_records, test_records,
                                     allow_nested_within_parent=False, *, mode=None, split=None):
        """Use the full crosswalk, including aliases bridged outside this fold."""
        if mode is None:
            nested = split == "l0l1_to_l2" or (split is None and allow_nested_within_parent)
        elif mode in ("independent_transfer", "within_parent_extrapolation"):
            nested = mode == "within_parent_extrapolation"
        else:
            raise ValueError(f"Unknown transfer mode {mode}")
        held_key = {"lopo": "parent_group", "loprovider": "provider",
                    "lodomain": "domain", "lodo": "domain"}.get(split)
        if held_key and nested:
            raise ValueError(f"{split} requires independent_transfer")

        train = defaultdict(list)
        parents = defaultdict(list)
        missing_ids = defaultdict(list)
        held_values = set()
        labels = set()
        for row in train_records:
            keys = list(self._memberships(row))
            for key in keys:
                train[key].append(row)
            if row.get("parent_group") is not None:
                parents[row["parent_group"]].append(row)
                if not keys:
                    missing_ids[row["parent_group"]].append(row)
            if held_key:
                held_values.add(row[held_key])
            labels.update(row.get("evaluation_labels", ()))
        for row in test_records:
            if not labels.isdisjoint(row.get("evaluation_labels", ())):
                raise ValueError("Overlapping evaluation labels")
            group = row.get("parent_group")
            keys = list(self._memberships(row))
            for key in keys:
                for other in train.get(key, ()):
                    if not nested or group is None or group != other.get("parent_group"):
                        raise ValueError(f"Shared physical {key[0]} across transfer partitions")
                    if _labels_overlap(other, row):
                        raise ValueError("Overlapping evaluation labels on shared physical gauge")
            if not nested and group in parents:
                raise ValueError("Shared parent_group across transfer partitions")
            if held_key and row[held_key] in held_values:
                raise ValueError(f"Shared {held_key} across transfer partitions")
            if nested:
                # Missing station lists cannot establish physical separation.
                for other in (missing_ids if keys else parents).get(group, ()):
                    if _labels_overlap(other, row):
                        raise ValueError("Unresolved physical overlap within parent_group")


def check_transfer_split_leakage(train_records, test_records, allow_nested_within_parent=False,
                                 *, mode=None, split=None, strict_confirmation=False,
                                 allow_conditional_windows=frozenset()):
    """Check a complete fold of network summaries and/or physical gauge records.

    Leave-group-out splits use independent_transfer. L0/L1 to L2 uses
    within_parent_extrapolation, requiring disjoint evaluation keys for shared
    infrastructure. The legacy nested flag selects that mode for unspecified splits.
    In strict confirmation both partitions require registered eligible windows.
    """
    train, test = list(train_records), list(test_records)
    rows = train + test
    if strict_confirmation:
        for row in rows:
            window = row.get("window_id")
            status = DEFAULT_EXPOSURE_LEDGER.get(window, {}).get("status", "UNREGISTERED")
            allowed = {"SEALED_ELIGIBLE", "STRICT_BLIND_SEALED"}
            if status == "CONDITIONAL_SEALED" and window in allow_conditional_windows:
                allowed.add(status)
            for embargo in (status, *_reported_statuses(row)):
                if embargo not in allowed:
                    raise ValueError(f"{embargo} window {window!r} in strict confirmation")
    crosswalk = AliasCrosswalk((r for r in rows if r.get("station_id") is not None), max_km=None)
    crosswalk.check_transfer_split_leakage(train, test, allow_nested_within_parent,
                                           mode=mode, split=split)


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
