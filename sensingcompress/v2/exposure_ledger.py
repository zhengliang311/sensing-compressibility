"""Historical exposure, physical-gauge overlap and cutoff checks for Phase 2C."""

import re
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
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
        stations = row.get("physical_station_ids", row.get("site_ids", row.get("held_site_ids", ())))
        for sid in stations:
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


_DEV_ROLES = {"incremental_novel_target", "descriptive_nested", "retrospective_dev_exposed"}
_PRIOR_ROLES = ("historical_target", "validation_input", "calibration_use", "whole_field_diagnostic")


def stage3c_record(panel, target, *metadata):
    """Keep all reported restrictions, even when the same field differs across sources."""
    if not target or target.get("panel_id") != panel:
        raise ValueError(f"{panel}: missing or mismatched Stage 3B roster entry")
    for source in metadata:
        for field, key in (("panel", "panel_id"), ("panel_id", "panel_id"), ("role", "role"),
                           ("window_start", "window_start"), ("window_end", "window_end"),
                           ("val_start", "window_start"), ("val_end", "window_end")):
            if field in source and source[field] != target.get(key):
                raise ValueError(f"{panel}: roster disagrees with {field}")
        if "val_date_range" in source and list(source["val_date_range"]) != [
                target.get("window_start"), target.get("window_end")]:
            raise ValueError(f"{panel}: roster disagrees with validation window")
    return dict(target, exposure_sources=metadata)


def check_stage3c_dev_eligibility(records, allowlist):
    """Require an exact development panel, window and role match, independent of confirmation."""
    if isinstance(allowlist, dict):
        if "panel_id" in allowlist:
            allowlist = [allowlist]
        else:
            if any(not isinstance(spec, dict) or spec.get("panel_id", panel) != panel
                   for panel, spec in allowlist.items()):
                raise ValueError("Invalid Stage 3C allowlist panel")
            allowlist = [dict(spec, panel_id=panel) for panel, spec in allowlist.items()]
    permitted = set()
    for spec in allowlist:
        if not isinstance(spec, dict) or not all(spec.get(k) for k in ("panel_id", "window_start", "window_end")):
            raise ValueError("Invalid Stage 3C allowlist entry")
        roles = spec.get("roles", [spec.get("role")])
        for role in roles:
            if role not in _DEV_ROLES:
                raise ValueError(f"Unknown Stage 3C role {role!r}")
            permitted.add((spec["panel_id"], spec["window_start"], spec["window_end"], role))
    for row in records:
        key = tuple(row.get(k) for k in ("panel_id", "window_start", "window_end", "role"))
        panel, start, end, role = key
        statuses = {DEFAULT_EXPOSURE_LEDGER.get(panel, {}).get("status")}
        for source in (row, *row.get("exposure_sources", ())):
            statuses.update(_reported_statuses(source))
            statuses.add(source.get("original_embargo_status"))
            statuses.add(DEFAULT_EXPOSURE_LEDGER.get(source.get("window_id"), {}).get("status"))
        denied = statuses - {None, "DEV_ONLY", "DEV_EXPOSED"}
        if denied:
            raise ValueError(f"Excluded Stage 3C status {denied} on {panel}")
        if not all(key) or start > end or key not in permitted:
            raise ValueError(f"Unregistered Stage 3C panel, window or role: {key}")
        if "DEV_EXPOSED" in statuses and role != "retrospective_dev_exposed":
            raise ValueError(f"DEV_EXPOSED panel {panel} requires retrospective use")
    return True


def _roster_rows(rosters):
    """Expand panel metadata and parallel station arrays, or accept station records directly."""
    if isinstance(rosters, dict):
        rosters = (dict(row, panel_id=panel) for panel, spec in rosters.items()
                   for row in ([spec] if isinstance(spec, dict) else spec))
    for spec in rosters:
        panel = spec["panel_id"]
        start, end = spec.get("val_date_range", (spec.get("window_start"), spec.get("window_end")))
        if not start or not end or start > end or not spec.get("variable"):
            raise ValueError(f"Missing variable or invalid evaluation window on {panel}")
        ids = spec.get("site_ids", spec.get("physical_station_ids"))
        single = ids is None
        if single:
            ids = [spec["station_id"]]
        elif len(ids) != len(set(map(str, ids))):
            raise ValueError(f"Duplicate site IDs in {panel}")
        raw = spec.get("raw_roster_count", spec.get("n_candidates"))
        supported = set(map(str, spec["supported_site_ids"])) if "supported_site_ids" in spec else None
        for i, station in enumerate(ids):
            sid = str(station)
            row = {k: spec[k] for k in (*_PROVIDER_FIELDS, "alias", "alias_component",
                   "physical_alias_component", "reach_id", "lat", "lon") if k in spec}
            for field, name in (("provider_ids", "alias"), ("alias_components", "alias_component"),
                                ("reach_ids", "reach_id"), ("group_ids", "group_id")):
                if spec.get(field) is not None:
                    row[name] = spec[field][i]
            if spec.get("coords") is not None:
                row["lat"], row["lon"] = spec["coords"][i]
            area = spec.get("drainage_area_km2")
            row["drainage_area_km2"] = area if single or area is None else area[i]
            roles = spec.get("roles", spec.get("role", "whole_field_diagnostic"))
            if isinstance(roles, dict):
                roles = roles[sid]
            roles = [roles] if isinstance(roles, str) else list(roles)
            yield dict(row, station_id=sid, variable=spec["variable"], window_start=start,
                       window_end=end, roles=roles, raw_roster_count=raw,
                       supported=supported is None or sid in supported)


def build_prior_use_crosswalk(lower_panel_rosters, target_panel_rosters, *,
                              max_km=1.0, max_area_rel_diff=0.05):
    """Resolve prior use on the same physical site, quantity and overlapping inclusive dates.

    Inputs are panel_id -> {site_ids, variable, window_start, window_end, ...} or
    station records. Lower roles can be supplied per station. In the absence of
    finer provenance a lower roster counts as a whole-field exposure.
    """
    lower = list(_roster_rows(lower_panel_rosters))
    targets = list(_roster_rows(target_panel_rosters))
    walk = AliasCrosswalk(lower + targets, max_km=max_km, max_area_rel_diff=max_area_rel_diff)
    history, panels = defaultdict(list), defaultdict(list)
    for row in walk.records[:len(lower)]:
        if not row["roles"] or set(row["roles"]).difference(_PRIOR_ROLES):
            raise ValueError(f"Invalid prior-use roles {row['roles']}")
        history[row["physical_alias_component"], row["variable"]].append(row)
    for row in walk.records[len(lower):]:
        panels[row["panel_id"]].append(row)

    result = {}
    for panel, rows in panels.items():
        first = rows[0]
        fields = ("panel_id", "variable", "window_start", "window_end")
        identity = {k: first[k] for k in fields}
        raw = first["raw_roster_count"] if first["raw_roster_count"] is not None else len(rows)
        if raw < len(rows) or len({r["station_id"] for r in rows}) != len(rows):
            raise ValueError(f"Inconsistent target roster for {panel}")
        members = defaultdict(list)
        for row in rows:
            members[row["physical_alias_component"]].append(row["station_id"])
        prior, novel, conflicts, sites = [], [], [], []
        by_role = {role: [] for role in _PRIOR_ROLES}
        for row in rows:
            if any(row[k] != identity[k] for k in fields):
                raise ValueError(f"Mixed target windows or quantities on {panel}")
            sid, physical = row["station_id"], row["physical_alias_component"]
            site = dict(station_id=sid, physical_alias_component=physical,
                        spatial_block_component=row["spatial_block_component"],
                        supported=row["supported"], group_id=row.get("group_id"))
            sites.append(site)
            uses = [r for r in history[physical, row["variable"]] if _labels_overlap(r, row)]
            if uses:
                prior.append(sid)
                for role in {role for use in uses for role in use["roles"]}:
                    by_role[role].append(sid)
                for use in uses:
                    conflicts.append(dict(station_id=sid, reason="prior_use",
                                          physical_alias_component=physical, prior_panel_id=use["panel_id"],
                                          prior_station_id=use["station_id"], roles=use["roles"],
                                          window_start=use["window_start"], window_end=use["window_end"]))
            if len(members[physical]) > 1:
                conflicts.append(dict(station_id=sid, reason="duplicate_physical_target",
                                      physical_alias_component=physical))
            elif not row["supported"]:
                conflicts.append(dict(station_id=sid, reason="unsupported_training_site"))
            elif not uses:
                novel.append(sid)
        result[panel] = dict(**identity, raw_roster_count=int(raw), eligible_site_count=len(rows),
                             sites=sites, prior_used_site_ids=prior, prior_use_by_role=by_role,
                             novel_target_site_ids=novel, novel_target_count=len(novel),
                             conflicts=conflicts)
    return result


def _rotation_counts(groups, n_rotations, requested):
    """Maximize a common held count. Equal-size groups are interchangeable for packing."""
    sizes = sorted(groups)
    available = [len(groups[size]) for size in sizes]
    if not sizes:
        return 0, np.zeros((n_rotations, 0), int)
    if len(sizes) == 1:
        count = min(requested // sizes[0], available[0] // n_rotations)
        return count * sizes[0], np.full((n_rotations, 1), count)
    from scipy.optimize import Bounds, LinearConstraint, milp

    # One integer count per (rotation, size), then a common number of held sites.
    n = len(sizes) * n_rotations
    supply = np.tile(np.eye(len(sizes)), n_rotations)
    totals = np.kron(np.eye(n_rotations), sizes)
    solution = milp(np.r_[np.zeros(n), -1.], integrality=1, options={"mip_rel_gap": 0.},
                    bounds=Bounds(0, np.r_[np.tile(available, n_rotations), requested]),
                    constraints=[LinearConstraint(np.c_[supply, np.zeros(len(sizes))], 0, available),
                                 LinearConstraint(np.c_[totals, -np.ones(n_rotations)], 0, 0)])
    if not solution.success:
        raise ValueError(f"Could not determine disjoint sentinel capacity: {solution.message}")
    counts = np.rint(solution.x).astype(int)
    return int(counts[-1]), counts[:-1].reshape(n_rotations, -1)


def select_novel_sentinel_rotations(full_site_ids, novel_target_site_ids, *, n_rotations=3,
                                    held_frac=0.10, group_ids=None, seed=20261222,
                                    allow_capped=False):
    """Draw disjoint whole groups of fresh sentinels, retaining the full complement each time."""
    ids = list(map(str, full_site_ids))
    novel = set(map(str, novel_target_site_ids))
    if len(ids) != len(set(ids)) or not novel.issubset(ids):
        raise ValueError("Expected unique full site IDs and a novel subset")
    if n_rotations < 1 or not 0 < held_frac < 1:
        raise ValueError("Expected positive rotations and a held fraction in (0, 1)")
    # The stipulated 725-site design uses 73, not banker's rounding of 72.5.
    requested = int((Decimal(str(held_frac)) * len(ids)).to_integral_value(rounding=ROUND_HALF_UP))
    if requested == 0:
        raise ValueError("Requested rotation rounds to zero held sites")
    if group_ids is not None and len(group_ids) != len(ids):
        raise ValueError("Expected one group per site")
    members, groups = defaultdict(list), defaultdict(list)
    for i, group in enumerate(range(len(ids)) if group_ids is None else group_ids):
        members[group].append(i)
    for group in members.values():
        if len(group) <= requested and all(ids[i] in novel for i in group):
            groups[len(group)].append(group)
    count, allocations = _rotation_counts(groups, n_rotations, requested)
    if count < requested and not allow_capped:
        raise ValueError(f"Need {n_rotations} disjoint rotations of {requested}, "
                         f"maximum feasible held count is {count}")
    rotations, used = [], set()
    for rotation, allocation in enumerate(allocations):
        rng = np.random.default_rng(seed + rotation)
        held = []
        for size, take in zip(sorted(groups), allocation, strict=True):
            remaining = groups[size]
            rng.shuffle(remaining)
            for _ in range(take):
                held.extend(remaining.pop())
        held.sort()
        if len(held) != count or not used.isdisjoint(held):
            raise ValueError("Inconsistent disjoint sentinel allocation")
        used.update(held)
        pool = sorted(set(range(len(ids))).difference(held))
        rotations.append(dict(rotation=rotation, rotation_seed=seed + rotation,
                              requested_held_count=requested, held_count=count,
                              max_feasible_held_count=count, disjoint_verification_ok=True,
                              held_indices=held, pool_indices=pool,
                              held_site_ids=[ids[i] for i in held],
                              candidate_site_ids=[ids[i] for i in pool]))
    return rotations


def _power_tags(ids, metadata):
    # Stage 3A namespaces buses by panel. A common local number is an ancestry
    # clue, not sufficient evidence for merging two physical networks.
    tags = {}
    for kind, fields in {
        "raw_bus": ("raw_bus_ids", "bus_ids", "raw_bus_id", "bus_id"),
        "scenario": ("scenario", "scenario_id", "scenario_ids"),
        "network": ("network", "network_id", "network_ids", "system", "system_id"),
        "version": ("version", "network_version"),
        "profile": ("profile", "profile_id", "profile_ids", "input_source"),
    }.items():
        values = {str(v) for key in fields if key in metadata
                  for v in np.atleast_1d(metadata[key]) if v is not None and str(v)}
        if kind == "raw_bus" and not values:
            values = {sid.split("::")[-1].removeprefix("bus_") for sid in ids}
        tags[kind] = values
    return tags


def _unit_profiles(y):
    """Zero-center observed values and mean-impute gaps before cosine comparisons."""
    valid = np.isfinite(y)
    count = valid.sum(0)
    mu = np.where(valid, y, 0.).sum(0) / np.maximum(count, 1)
    z = np.where(valid, y - mu, 0.)
    norms = np.linalg.norm(z, axis=0)
    active = (count >= 2) & (norms > 1e-12 * np.sqrt(count))
    return z[:, active] / norms[active], active


def audit_power_profile_ancestry(panel_train_matrices):
    """Audit training profiles on at most 512 sampled buses per panel and tags on all buses.

    Each panel supplies (site_ids, time-by-site training matrix, static metadata).
    Supply dates_train_ns for cross-cadence comparisons on common training instants.
    """
    samples, tags, panels, comparisons = {}, {}, {}, []
    items = (panel_train_matrices.items() if isinstance(panel_train_matrices, dict)
             else panel_train_matrices)
    for panel, (ids, y, meta) in items:
        ids, y = np.asarray(ids, str), np.asarray(y)
        if y.ndim != 2 or len(ids) != y.shape[1]:
            raise ValueError(f"{panel}: expected a training matrix with one column per bus")
        tags[panel] = _power_tags(ids, meta)
        index = np.arange(len(ids))
        if len(ids) > 512:
            index = np.sort(np.random.default_rng(20261222).choice(len(ids), 512, replace=False))
        sample = np.asarray(y[:, index], float)
        if "mask_train" in meta:
            sample[~meta["mask_train"][:, index]] = np.nan
        z, active = _unit_profiles(sample)
        gram = z.T @ z
        eigen = np.maximum(np.linalg.eigvalsh(gram)[::-1], 0)
        p = eigen[eigen > 0] / eigen.sum() if len(eigen) else eigen
        panels[panel] = dict(
            site_count=len(ids), sampled_site_ids=ids[index].tolist(), sampled=len(index) < len(ids),
            active_profiles=int(active.sum()), d_eff=float(np.exp(-p @ np.log(p))) if len(p) else None,
            d95=int(np.searchsorted(np.cumsum(p), .95) + 1) if len(p) else None,
            top3_var_frac=float(p[:3].sum()) if len(p) else None,
            available_tags=sorted(k for k, v in tags[panel].items() if v))
        dates = meta.get("dates_train_ns")
        samples[panel] = ids[index], sample, dates
        for other, (other_ids, other_y, other_dates) in samples.items():
            report = dict(left_panel=other, right_panel=panel)
            comparisons.append(report)
            if panel == other:
                sim = np.triu(gram, 1)
                left = right = ids[index][active]
                report["common_steps"] = len(sample)
            else:
                report["shared_tags"] = {k: sorted(v & tags[other][k]) for k, v in tags[panel].items()}
                a, b = other_y, sample
                if dates is not None and other_dates is not None:
                    _, i, j = np.intersect1d(other_dates, dates, return_indices=True)
                    a, b = a[i], b[j]
                if len(a) != len(b) or len(a) < 2:
                    report["status"] = "unaligned_training_calendars"
                    continue
                za, ia = _unit_profiles(a)
                zb, ib = _unit_profiles(b)
                left, right = other_ids[ia], ids[index][ib]
                report["common_steps"] = len(a)
                sim = za.T @ zb
            i, j = np.nonzero(sim >= .9999)
            exact = int(np.count_nonzero(sim[i, j] >= 1 - 1e-12))
            report.update(duplicate_count=len(i), exact_duplicate_count=exact,
                          near_duplicate_count=len(i) - exact,
                          examples=[dict(left_site_id=str(left[u]), right_site_id=str(right[v]),
                                         cosine=min(1., float(sim[u, v])))
                                    for u, v in zip(i[:50], j[:50], strict=True)])
    return dict(cosine_threshold=.9999, sample_limit=512, sample_seed=20261222,
                panels=panels, comparisons=comparisons)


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
