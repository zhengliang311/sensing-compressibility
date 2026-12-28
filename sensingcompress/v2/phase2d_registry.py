"""Positive Phase 2D calendar and release checks. No data access or dispatch.

A request identifies one quantity and file, including the *unfiltered* source
min_ts/max_ts and its intended inclusive date interval. Station IDs are local
to station_alias_namespace or qualified as namespace::id. An aligned
physical_station_ids list may identify aliases in another namespace. An entry
without a roster applies to its entire namespace. Unknown identities cannot
gain eligibility through an alias.
"""

import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo


UTC = timezone.utc
RELEASE_ID = "phase2d_e1_australia_v1"
_PURPOSE = {
    "DEV_ONLY": "dev_only_prohibited",
    "DEV_EXPOSED": "dev_only_prohibited",
    "UNREGISTERED": None,
    "V2_SEALED_WITH_LEGACY_V1_OVERLAP": "robustness_only",
    "CONDITIONAL_SEALED": "conditional_confirmation",
    "SEALED_AFTER_OVERLAP_AUDIT": "strict_confirmation",
    "SEALED_ELIGIBLE": "strict_confirmation",
    "STRICT_BLIND_SEALED": "strict_confirmation",
}
PRECEDENCE = tuple(_PURPOSE)
_PRODUCT = ("provider", "product_version", "panel_id")
_CLOCKS = {"UTC", "UK_Europe_London_to_UTC", "local_standard",
           "provider_calendar_date", "simulation_calendar"}


def registry_sha256(registry):
    payload = json.dumps(registry, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def _required(row, *keys):
    if not isinstance(row, dict):
        raise ValueError("Expected a mapping")
    for key in keys:
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError(f"Missing or invalid {key}")


def _interval(row, start="inclusive_date_start", end="inclusive_date_end"):
    _required(row, start, end)
    a, b = date.fromisoformat(row[start]), date.fromisoformat(row[end])
    if a > b:
        raise ValueError(f"Inverted interval {a} to {b}")
    return a, b


def _quantities(entry):
    q, u = entry.get("quantity"), entry.get("unit")
    if isinstance(q, str) and q.strip():
        _required(entry, "unit")
        return {q: u}
    if not isinstance(q, list) or not q or not isinstance(u, dict) or len(u) != len(q):
        raise ValueError("Each quantity requires its own unit")
    for name in q:
        if not isinstance(name, str) or not name:
            raise ValueError("Invalid quantity")
        _required(u, name)
    if len(set(q)) != len(q):
        raise ValueError("Duplicate quantity")
    return u


def _station(namespace, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Empty or invalid station ID")
    value = value.strip()
    if ":" in value:
        namespace, value = value.split(":", 1)
        namespace, value = namespace.lower(), value.removeprefix(":")
    if namespace == "usgs" and value.lower().startswith("usgs-"):
        value = value[5:]
    if not namespace or not value.strip():
        raise ValueError("Missing station namespace or local ID")
    return namespace, value.strip()


def _station_pairs(row, namespace):
    ids = row.get("station_ids")
    physical = row.get("physical_station_ids", ids)
    if not isinstance(ids, list) or not ids or not isinstance(physical, list) or len(ids) != len(physical):
        raise ValueError("Expected aligned nonempty station IDs")
    seen, pairs = set(), []
    for sid, alias in zip(ids, physical, strict=True):
        key = _station(namespace, sid)
        if key[0] != namespace:
            raise ValueError("Unexpected station ID namespace")
        pair = {key, _station(namespace, alias)}
        if not seen.isdisjoint(pair):
            raise ValueError("Duplicate station ID or physical alias")
        seen.update(pair)
        pairs.append(pair)
    return pairs


def _resolve_stations(entries, request, namespace):
    """Resolve physical links before checking dates, including links via a third panel."""
    links, rosters = defaultdict(set), {}
    for row in entries:
        if "station_ids" in row:
            pairs = _station_pairs(row, row["station_alias_namespace"])
            rosters[row["entry_id"]] = set().union(*pairs)
            for pair in pairs:
                for sid in pair:
                    links[sid].update(pair)
    resolved = set()
    for pair in _station_pairs(request, namespace):
        pending = pair.copy()
        while pending:
            unseen = links.get(pending.pop(), set()) - pair
            pair.update(unseen)
            pending.update(unseen)
        if not resolved.isdisjoint(pair):
            raise ValueError("Duplicate registered physical alias")
        resolved.update(pair)
    return resolved, rosters


def _entries(registry):
    if not isinstance(registry, dict) or registry.get("preregistered_release_id") != RELEASE_ID:
        raise ValueError("Unknown preregistered release")
    entries = registry.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Empty exposure registry")
    seen = set()
    for row in entries:
        _required(row, "entry_id", *_PRODUCT, "parent_group", "station_alias_namespace",
                  "time_convention", "exposure_role", "approved_purpose", "outcome_authorization")
        key = row["entry_id"]
        if key in seen:
            raise ValueError(f"Duplicate registry entry {key}")
        seen.add(key)
        purpose = _PURPOSE.get(row["exposure_role"])
        if purpose != row["approved_purpose"] or purpose != row["outcome_authorization"]:
            raise ValueError(f"Inconsistent exposure role and purpose for {key}")
        constraints = row.get("constraints")
        refs = row.get("evidence_refs")
        if (not isinstance(constraints, dict) or not isinstance(refs, list) or not refs
                or not all(isinstance(ref, str) and ref.strip() for ref in refs)):
            raise ValueError(f"Missing constraints or evidence for {key}")
        if row["time_convention"] not in _CLOCKS:
            raise ValueError(f"Unknown clock for {key}")
        if row["time_convention"] == "local_standard" and constraints.get("utc_offset_hours") != -8:
            raise ValueError("PeMS requires Pacific standard time")
        if row["provider"] == "usgs" and (row["parent_group"] != "usgs"
                                           or constraints.get("single_nested_parent_group") != "usgs"):
            raise ValueError("USGS is one nested parent")
        if row["provider"] == "lamah" and constraints.get("degimpact_prohibited") is not True:
            raise ValueError("LamaH requires degimpact exclusion")
        _quantities(row)
        if "station_ids" in row or "physical_station_ids" in row:
            _station_pairs(row, row["station_alias_namespace"])
        first, _ = _interval(row)
        _, last_train = _interval(row.get("dev_model_provenance"), "train_start", "train_end")
        if last_train >= first:
            raise ValueError(f"Development provenance overlaps outcomes for {key}")
    return entries


def load_registry(path):
    registry = json.loads(Path(path).read_text(encoding="utf-8"))
    _entries(registry)
    return registry


def _parse_iso(text):
    if isinstance(text, str) and text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text)


def _source_extent(request, row):
    """Use the union of source, provider-local and UTC dates, before filtering."""
    _required(request, "min_ts", "max_ts")
    clock = row["time_convention"]
    zone = UTC
    if clock == "UK_Europe_London_to_UTC":
        zone = ZoneInfo("Europe/London")
    if clock == "local_standard":
        zone = timezone(timedelta(hours=row["constraints"]["utc_offset_hours"]))
    days, instants = [], []
    for key in ("min_ts", "max_ts"):
        raw = _parse_iso(request[key])
        days.append(raw.date())
        if raw.tzinfo is None:
            raw = raw.replace(tzinfo=zone)
            if raw.utcoffset() != raw.replace(fold=1).utcoffset():
                raise ValueError("Ambiguous or nonexistent UK local time")
        utc = raw.astimezone(UTC)
        days.extend([utc.date(), utc.astimezone(zone).date()])
        instants.append(utc)
    if instants[0] > instants[1]:
        raise ValueError("Inverted source timestamps")
    return min(days), max(days)


def _sha(row, name):
    _required(row, name)
    if not re.fullmatch("[a-fA-F0-9]{64}", row[name]):
        raise ValueError(f"Invalid {name}")


def authorize_phase2d_request(registry, request, *, allow_conditional=frozenset(),
                              require_source_sha256=True):
    """Return an outcome authorization record, or raise ValueError.

    This interface never authorizes training. The exact product must cover
    the complete request. All intersecting restrictions apply, even when a
    different product or panel supplies a physical alias.
    """
    entries = _entries(registry)
    _required(request, *_PRODUCT, "quantity", "unit", "time_convention", "purpose")
    if require_source_sha256:
        _sha(request, "source_sha256")
    if request.get("role", "eval") != "eval" or request.get("process_role", "eval") != "eval":
        raise ValueError("Training requires separate provenance")
    purpose = request["purpose"]
    if purpose not in {"strict_confirmation", "conditional_confirmation", "robustness_only"}:
        raise ValueError("Invalid outcome purpose")
    start, end = _interval(request)
    exact = []
    for row in entries:
        if any(row[k] != request[k] for k in (*_PRODUCT, "time_convention")):
            continue
        name = request["quantity"]
        quantity = row["constraints"].get("quantity_aliases", {}).get(name, name)
        if _quantities(row).get(quantity) != request["unit"]:
            continue
        lo, hi = _interval(row)
        if lo <= start <= end <= hi:
            exact.append((row, quantity))
    if not exact:
        raise ValueError("UNREGISTERED product, quantity, unit, time convention or interval")
    target, quantity = exact[0]
    namespace = target["station_alias_namespace"]
    ids, rosters = _resolve_stations(entries, request, namespace)
    local = {_station(namespace, sid) for sid in request["station_ids"]}
    exact = [row for row, _ in exact if row["station_alias_namespace"] == namespace and
             ("station_ids" not in row or local <= rosters[row["entry_id"]])]
    if not exact:
        raise ValueError("UNREGISTERED station roster")
    target = exact[0]
    for key in ("station_alias_namespace", "parent_group", "dev_model_provenance"):
        if key in request and request[key] != target[key]:
            raise ValueError(f"Contradictory {key}")
    for key in ("train_start", "train_end"):
        if key in request and request[key] != target["dev_model_provenance"][key]:
            raise ValueError("Contradictory training interval")
    src_start, src_end = _source_extent(request, target)
    if src_start < start or src_end > end:
        raise ValueError("Source spans dates outside request on local or UTC calendar")

    train = _interval(target["dev_model_provenance"], "train_start", "train_end")
    matched = []
    for row in entries:
        if quantity not in _quantities(row):
            continue
        ns = row["station_alias_namespace"]
        if "station_ids" in row:
            if rosters[row["entry_id"]].isdisjoint(ids):
                continue
        elif not any(provider == ns for provider, _ in ids):
            continue
        lo, hi = _interval(row)
        a, b = _interval(row["dev_model_provenance"], "train_start", "train_end")
        if (lo <= train[1] and train[0] <= hi) or (a <= end and start <= b):
            raise ValueError("Physical alias reuses outcome dates in training provenance")
        if lo <= end and start <= hi:
            matched.append(row)
    strictest = min(matched, key=lambda r: PRECEDENCE.index(r["exposure_role"]))
    role = strictest["exposure_role"]
    if role in {"DEV_EXPOSED", "DEV_ONLY"} or (
        role == "V2_SEALED_WITH_LEGACY_V1_OVERLAP" and purpose != "robustness_only"
    ):
        raise ValueError(f"{role} prevents {purpose}")
    if purpose != "strict_confirmation" and _PURPOSE[role] != purpose:
        raise ValueError("Unapproved purpose for window")
    for row in matched:
        if row["exposure_role"] == "SEALED_AFTER_OVERLAP_AUDIT":
            _sha(request, "overlap_audit_sha256")
        if row["exposure_role"] == "CONDITIONAL_SEALED":
            if row["entry_id"] not in allow_conditional or request.get("degimpact_excluded") is not True:
                raise ValueError("Conditional window requires explicit opt-in and degimpact exclusion")
            for field in row["constraints"].get("excluded_from", ()):
                if "degimpact" in str(request.get(field, "")).lower():
                    raise ValueError(f"degimpact prohibited in {field}")
    return dict(entry_id=target["entry_id"], exposure_role=role,
                parent_group=target["parent_group"], approved_purpose=_PURPOSE[role],
                matched_entry_ids=[row["entry_id"] for row in matched])


def check_registry(path):
    """Exercise the reviewed unconditional allowlist and every quarantine offline."""
    registry = load_registry(path)
    allowed = {
        "noaa_ghcnh_australia_e1_2022_2024", "usgs_conus_L2_q_2023_2024",
        "usgs_huc05_L0_q_2023_2024", "usgs_mississippi_L1_q_2023_2024",
        "hubeau_L1_q_2023_2024",
    }
    quarantine = {
        "webtris_uk_2024_03_04_to_2024_03_24", "pems_d4_2026_05_04_to_2026_05_10",
        "epa_us_2023_2024", "eea_europe_2023_2024", "tamu_and_simbench_q4_2016",
        "epa_us_2022", "feederbw_2024_11_to_2025_03",
    }
    restricted = {
        "lamah_ce_L0_q_2016_2017", "webtris_uk_2024_04_01_to_2024_06_30",
        "pems_d4_2026_05_11_to_2026_05_31",
    }
    if {row["entry_id"] for row in registry["entries"]} != allowed | quarantine | restricted:
        raise ValueError("Incomplete or unreviewed Phase 2D registry")
    rejected = []
    for row in registry["entries"]:
        key = row["entry_id"]
        quantity, unit = next(iter(_quantities(row).items()))
        req = {k: row[k] for k in (*_PRODUCT, "time_convention", "inclusive_date_start",
                                   "inclusive_date_end")}
        req.update(quantity=quantity, unit=unit, station_ids=["synthetic"], source_sha256="a" * 64,
                   min_ts=row["inclusive_date_start"] + "T12:00",
                   max_ts=row["inclusive_date_end"] + "T12:00", purpose="strict_confirmation")
        if key in allowed:
            authorize_phase2d_request(registry, req)
            continue
        if key in quarantine:
            req.update(overlap_audit_sha256="b" * 64, degimpact_excluded=True)
        try:
            authorize_phase2d_request(registry, req, allow_conditional={key} if key in quarantine else set())
        except ValueError:
            rejected.append(key)
        else:
            raise ValueError(f"Unexpected strict admission of {key}")
        if key in restricted:
            req.update(overlap_audit_sha256="b" * 64, degimpact_excluded=True)
            authorize_phase2d_request(registry, req, allow_conditional={key})
    return dict(status="ok", entry_count=len(registry["entries"]),
                registry_sha256=registry_sha256(registry), rejected_strict_requests=rejected)


def validate_release_namespace(release_manifest):
    """Check a single scheduleurm release against the previous archived ledger.

    Supply prior_attempts from the last retained snapshot (empty at inception).
    Only its final ready attempt may be finalized in place.
    Each process records its execution environment and filesystem access to
    outcomes. An eval attempt must reference an already frozen train result.
    A technical recovery retains its predecessor, inputs, code and execution
    settings. The validator does not create or mutate the archive.
    """
    manifest = release_manifest
    _required(manifest, "release_id", "preregistered_release_id")
    if manifest["release_id"] != RELEASE_ID or manifest["preregistered_release_id"] != RELEASE_ID:
        raise ValueError("Unknown release namespace")
    hosts = manifest.get("scheduleurm_hosts")
    if not isinstance(hosts, list) or not hosts:
        raise ValueError("Missing scheduleurm hosts")
    names = set()
    for host in hosts:
        _required(host, "host", "release_id")
        if host["release_id"] != RELEASE_ID or host["host"] in names:
            raise ValueError("Conflicting scheduleurm host registration")
        names.add(host["host"])

    prior, attempts = manifest.get("prior_attempts"), manifest.get("attempts")
    if (not isinstance(prior, list) or not isinstance(attempts, list)
            or not attempts or len(attempts) < len(prior)):
        raise ValueError("Attempt history must retain the entire prior ledger")
    seen, processes, last = set(), set(), {}
    for index, attempt in enumerate(attempts):
        _required(attempt, "attempt_id", "host", "process_id", "role", "release_id",
                  "status", "environment", "code_ref", "inputs_ref")
        role, aid = attempt["role"], attempt["attempt_id"]
        process = attempt["host"], attempt["process_id"]
        if attempt["release_id"] != RELEASE_ID or attempt["host"] not in names:
            raise ValueError("Attempt outside release namespace")
        if aid in seen or process in processes:
            raise ValueError("Duplicate attempt or shared process")
        if role not in {"train", "eval"} or attempt.get("can_read_outcomes") is not (role == "eval"):
            raise ValueError("Process role and filesystem permissions must be separate")
        if attempt["status"] not in {"failed", "completed", "ready"}:
            raise ValueError("Unknown attempt status")
        if attempt["status"] == "failed":
            _required(attempt, "failure_reason")
            if not isinstance(attempt.get("affected_outcomes"), list) or not attempt["affected_outcomes"]:
                raise ValueError("Retain affected outcomes for every failed attempt")
        elif "failure_reason" in attempt or "affected_outcomes" in attempt:
            raise ValueError("Only failed attempts may record failure details")
        if index < len(prior):
            archived = prior[index]
            _required(archived, "status")
            snapshot = attempt
            if archived["status"] == "ready":
                if index != len(prior) - 1:
                    raise ValueError("Only the final prior attempt may be ready")
                snapshot = dict(attempt, status="ready")
                if attempt["status"] == "failed":
                    del snapshot["failure_reason"], snapshot["affected_outcomes"]
            # Compare the complete JSON record, including distinctions such as true vs 1.
            if json.dumps(snapshot, sort_keys=True) != json.dumps(archived, sort_keys=True):
                raise ValueError("Attempt history must retain the entire prior ledger")
        previous = last.get(role)
        if previous is not None:
            if (previous["status"] != "failed" or previous["failure_reason"] != "technical"
                    or attempt.get("recovery_of") != previous["attempt_id"]
                    or any(previous[k] != attempt[k] for k in ("environment", "code_ref", "inputs_ref"))
                    or attempt.get("byte_identical_recovery") is not True):
                raise ValueError("Only logged byte-identical technical recovery is permitted")
        elif "recovery_of" in attempt:
            raise ValueError("Missing failed predecessor")
        if role == "eval":
            train = last.get("train")
            if train is None or train["status"] != "completed":
                raise ValueError("Evaluation requires a completed training process")
            att = attempt.get("pre_score_attestation")
            _required(att, "release_id", "train_attempt_id", "eval_attempt_id", "attested_at")
            _required(attempt, "score_start")
            if (att["release_id"] != RELEASE_ID or att["train_attempt_id"] != train["attempt_id"]
                    or att["eval_attempt_id"] != aid or att.get("forecasts_frozen") is not True
                    or att.get("outcomes_sealed_at_freeze") is not True):
                raise ValueError("Invalid pre-score attestation")
            before = _parse_iso(att["attested_at"])
            start = _parse_iso(attempt["score_start"])
            if before.tzinfo is None or start.tzinfo is None or before >= start:
                raise ValueError("Attestation must precede scoring")
            if previous is not None:
                previous_start = _parse_iso(previous["score_start"])
                if start <= previous_start or before < previous_start:
                    raise ValueError("Recovery must follow its predecessor's score start")
        seen.add(aid)
        processes.add(process)
        last[role] = attempt
    if "eval" not in last:
        raise ValueError("Missing evaluation record")
    return True
