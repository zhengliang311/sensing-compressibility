"""Positive Phase 2D calendar and release checks. No data access or dispatch.

A request identifies one quantity and file, including the *unfiltered* source
min_ts/max_ts and its intended inclusive date interval. Station IDs are local
to station_alias_namespace or qualified as namespace::id. An aligned
physical_station_ids list may identify aliases in another namespace. An entry
without a roster applies to its entire namespace. Unknown identities cannot
gain eligibility through an alias.
"""

import json
import os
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
        value = value.strip().removeprefix(":").strip()
    namespace = namespace.strip().lower()
    if re.search(r"\s", namespace + value) or ":" in value:
        raise ValueError("Malformed station namespace or local ID")
    if namespace == "usgs" and value.lower().startswith("usgs-"):
        value = value[5:]
    if not namespace or not value:
        raise ValueError("Missing station namespace or local ID")
    return namespace, value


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


def _source_extent(request, row, *, outcome=False):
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
    window = row["constraints"].get("utc_half_open_window")
    if outcome and window:
        start, stop = map(_parse_iso, window)
        if not start <= instants[0] <= instants[1] < stop:
            raise ValueError("Source exceeds permitted local or UTC window")
        if request.get("interval_semantics", "interval_start") != "interval_start":
            raise ValueError("Traffic timestamps must denote interval starts")
    return min(days), max(days)


def _sha(row, name):
    _required(row, name)
    if not re.fullmatch("[a-fA-F0-9]{64}", row[name]):
        raise ValueError(f"Invalid {name}")


def _check_digest(registry, expected):
    if expected is not None and registry_sha256(registry) != expected:
        raise ValueError("Registry digest mismatch")


def _intersects_stations(row, ids, rosters):
    if "station_ids" in row:
        return not rosters[row["entry_id"]].isdisjoint(ids)
    return any(provider == row["station_alias_namespace"] for provider, _ in ids)


def _check_provenance(request, target):
    for key in ("station_alias_namespace", "parent_group", "dev_model_provenance"):
        if key in request and request[key] != target[key]:
            raise ValueError(f"Contradictory {key}")
    for key in ("train_start", "train_end"):
        if key in request and request[key] != target["dev_model_provenance"][key]:
            raise ValueError("Contradictory training interval")


def authorize_phase2d_training_request(registry, request, *, expected_registry_sha256=None):
    """Admit only a complete source inside registered training dates on both calendars."""
    _check_digest(registry, expected_registry_sha256)
    entries = _entries(registry)
    _required(request, *_PRODUCT, "quantity", "unit", "time_convention", "purpose", "role")
    if (request["role"] != "train" or request["purpose"] != "training"
            or request.get("process_role", "train") != "train"):
        raise ValueError("Training role and purpose required")
    _sha(request, "source_sha256")
    for row in entries:
        if (any(row[k] != request[k] for k in (*_PRODUCT, "time_convention"))
                or _quantities(row).get(request["quantity"]) != request["unit"]):
            continue
        namespace = row["station_alias_namespace"]
        ids, rosters = _resolve_stations(entries, request, namespace)
        local = {_station(namespace, sid) for sid in request["station_ids"]}
        if "station_ids" in row and not local <= rosters[row["entry_id"]]:
            continue
        lo, hi = _interval(row["dev_model_provenance"], "train_start", "train_end")
        start, end = _source_extent(request, row)
        if "inclusive_date_start" in request or "inclusive_date_end" in request:
            first, last = _interval(request)
            if not first <= start <= end <= last:
                raise ValueError("Source outside requested training dates on local or UTC calendar")
            start, end = first, last
        if not lo <= start <= end <= hi:
            continue
        _check_provenance(request, row)
        for other in entries:
            if _intersects_stations(other, ids, rosters):
                a, b = _interval(other)
                if a <= end and start <= b:
                    raise ValueError("Training source overlaps registered outcome dates")
        return dict(entry_id=row["entry_id"], parent_group=row["parent_group"],
                    approved_purpose="training", train_start=lo.isoformat(), train_end=hi.isoformat())
    raise ValueError("Unregistered training product, roster or local or UTC interval")


def authorize_phase2d_request(registry, request, *, allow_conditional=frozenset(),
                              require_source_sha256=True, expected_registry_sha256=None):
    """Return an outcome authorization record, or raise ValueError.

    This interface never authorizes training. The exact product must cover
    the complete request. All intersecting restrictions apply, even when a
    different product or panel supplies a physical alias.
    """
    _check_digest(registry, expected_registry_sha256)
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
    _check_provenance(request, target)
    src_start, src_end = _source_extent(request, target, outcome=True)
    if src_start < start or src_end > end:
        raise ValueError("Source spans dates outside request on local or UTC calendar")

    train = _interval(target["dev_model_provenance"], "train_start", "train_end")
    matched = []
    for row in entries:
        if quantity not in _quantities(row) or not _intersects_stations(row, ids, rosters):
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
    if (_PURPOSE[role] != purpose or request.get("approved_purpose", purpose) != purpose
            or request.get("exposure_role", role) != role):
        raise ValueError("Unapproved purpose for window")
    if ("analysis_role" in request and
            request["analysis_role"] != target["constraints"].get("analysis_role", purpose)):
        raise ValueError("Contradictory analysis role")
    for row in matched:
        if row["exposure_role"] == "SEALED_AFTER_OVERLAP_AUDIT":
            _sha(request, "overlap_audit_sha256")
            if "overlap_audit_receipt" in request:
                receipt = request["overlap_audit_receipt"]
                if (not isinstance(receipt, dict) or receipt.get("status") != "passed"
                        or type(receipt.get("overlap_count")) is not int or receipt["overlap_count"] != 0
                        or registry_sha256(receipt) != request["overlap_audit_sha256"]):
                    raise ValueError("Invalid overlap audit receipt")
        if row["exposure_role"] == "CONDITIONAL_SEALED":
            if row["entry_id"] not in allow_conditional or request.get("degimpact_excluded") is not True:
                raise ValueError("Conditional window requires explicit opt-in and degimpact exclusion")
            for field in row["constraints"].get("excluded_from", ()):
                if "degimpact" in str(request.get(field, "")).lower():
                    raise ValueError(f"degimpact prohibited in {field}")
    return dict(entry_id=target["entry_id"], exposure_role=role,
                parent_group=target["parent_group"], approved_purpose=_PURPOSE[role],
                matched_entry_ids=[row["entry_id"] for row in matched])


def check_registry(path, *, expected_registry_sha256=None):
    """Exercise the reviewed unconditional allowlist and every quarantine offline."""
    registry = load_registry(path)
    _check_digest(registry, expected_registry_sha256)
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
            req.update(purpose=row["approved_purpose"], overlap_audit_sha256="b" * 64,
                       degimpact_excluded=True)
            authorize_phase2d_request(registry, req, allow_conditional={key})
    return dict(status="ok", entry_count=len(registry["entries"]),
                registry_sha256=registry_sha256(registry), rejected_strict_requests=rejected)


_INFEASIBLE = "infeasible_insufficient_common_sites"
_TRAIN_COMMIT = ("forecast_sha256", "freeze_receipt_sha256", "freeze_committed_at")


def _moment(row, key):
    _required(row, key)
    value = _parse_iso(row[key])
    if value.tzinfo is None:
        raise ValueError(f"Explicit timezone required for {key}")
    return value.astimezone(UTC)


def _check_history(archived, attempt, tail):
    _required(archived, "status", "unit_id", "role")
    snapshot = attempt
    if archived["status"] == "ready":
        if any(later["unit_id"] == archived["unit_id"] and
               (later["role"] == archived["role"] or archived["role"] == "train")
               for later in tail):
            raise ValueError("Only the final prior attempt per unit and role may be ready")
        additions = set() if attempt["status"] == "ready" else {"ended_at"}
        if attempt["status"] == "failed":
            additions.update(("failure_reason", "affected_outcomes"))
        elif attempt["role"] == "eval":
            additions.add("score_start")
            if attempt["status"] == "completed":
                additions.add("evaluation_sha256")
        elif attempt["status"] == "completed":
            additions.update(_TRAIN_COMMIT)
        snapshot = dict(attempt, status="ready")
        for key in additions - archived.keys():
            snapshot.pop(key, None)
    # Preserve the complete record, including distinctions such as true versus 1.
    if json.dumps(snapshot, sort_keys=True) != json.dumps(archived, sort_keys=True):
        raise ValueError("Attempt history must retain the entire prior ledger")


def _check_evaluation(attempt, train, previous):
    if train is None or train["status"] != "completed":
        raise ValueError("Evaluation requires a completed training process for the same unit")
    if any(attempt[k] != train[k] for k in ("code_ref", "environment")):
        raise ValueError("Evaluation requires the same code ref and environment as training")
    att = attempt.get("pre_score_attestation")
    _required(att, "release_id", "unit_id", "train_attempt_id", "eval_attempt_id")
    if (att["train_attempt_id"] != train["attempt_id"]
            or att["eval_attempt_id"] != attempt["attempt_id"]
            or att.get("forecasts_frozen") is not True
            or att.get("outcomes_sealed_at_freeze") is not True):
        raise ValueError("Invalid pre-score attestation")
    for key in ("release_id", "unit_id", "forecast_sha256", "freeze_receipt_sha256"):
        if att.get(key) != train[key] or attempt.get(key) != train[key]:
            raise ValueError(f"Training and evaluation differ on {key}")
    before = _moment(att, "attested_at")
    access = _moment(attempt, "first_outcome_access_at")
    start = None
    if "score_start" in attempt or attempt["status"] == "completed":
        start = _moment(attempt, "score_start")
    if attempt["status"] == "completed" and "evaluation_sha256" in attempt:
        _sha(attempt, "evaluation_sha256")
    if previous is not None:
        anchor_key = "score_start" if "score_start" in previous else "first_outcome_access_at"
        anchor = _moment(previous, anchor_key)
        if before < anchor or access <= anchor or (start is not None and start <= anchor):
            raise ValueError("Recovery must follow its predecessor's score start or initial access")
    if (not _moment(train, "freeze_committed_at") <= before < access
            or (start is not None and start < access)):
        raise ValueError("Attestation must follow freeze and precede outcome access and scoring")
    if start is not None and "ended_at" in attempt and _moment(attempt, "ended_at") < start:
        raise ValueError("Evaluation cannot end before scoring starts")


def validate_release_namespace(release_manifest):
    """Check a single scheduleurm release against the previous archived ledger.

    Supply prior_attempts from the last retained snapshot (empty at inception).
    Only a trailing ready attempt may record scoring start or be finalized in place.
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
        _required(attempt, "unit_id", "attempt_id", "host", "process_id", "role", "release_id",
                  "status", "environment", "code_ref", "inputs_ref")
        role, aid = attempt["role"], attempt["attempt_id"]
        key = attempt["unit_id"], role
        process = attempt["host"], attempt["process_id"]
        if attempt["release_id"] != RELEASE_ID or attempt["host"] not in names:
            raise ValueError("Attempt outside release namespace")
        if aid in seen or process in processes:
            raise ValueError("Duplicate attempt or shared process")
        if role not in {"train", "eval"} or attempt.get("can_read_outcomes") is not (role == "eval"):
            raise ValueError("Process role and filesystem permissions must be separate")
        if attempt["status"] not in {"failed", "completed", "ready", _INFEASIBLE}:
            raise ValueError("Unknown attempt status")
        if attempt["status"] == _INFEASIBLE and role != "train":
            raise ValueError("Only training can be terminally infeasible")
        if attempt["status"] == "failed":
            _required(attempt, "failure_reason")
            if not isinstance(attempt.get("affected_outcomes"), list) or not attempt["affected_outcomes"]:
                raise ValueError("Retain affected outcomes for every failed attempt")
        elif "failure_reason" in attempt or "affected_outcomes" in attempt:
            raise ValueError("Only failed attempts may record failure details")
        if index < len(prior):
            _check_history(prior[index], attempt, prior[index + 1:])
        previous = last.get(key)
        if previous is not None:
            if (previous["status"] != "failed" or previous["failure_reason"] != "technical"
                    or attempt.get("recovery_of") != previous["attempt_id"]
                    or any(previous[k] != attempt[k] for k in ("environment", "code_ref", "inputs_ref"))
                    or attempt.get("byte_identical_recovery") is not True):
                raise ValueError("Only logged byte-identical technical recovery is permitted")
        elif "recovery_of" in attempt:
            raise ValueError("Missing failed predecessor")
        if role == "eval":
            _check_evaluation(attempt, last.get((attempt["unit_id"], "train")), previous)
        elif attempt["status"] == "completed":
            _sha(attempt, "forecast_sha256")
            _sha(attempt, "freeze_receipt_sha256")
            if _moment(attempt, "ended_at") > _moment(attempt, "freeze_committed_at"):
                raise ValueError("Training must finish before freeze commitment")
        seen.add(aid)
        processes.add(process)
        last[key] = attempt
    return True


class CrossHostReleaseJournal:
    """One shared file per release. Each transition commits the preceding head and new record.

    Supply snapshot()["journal_sha256"] for each transition (None at inception).
    A competing writer must reload the shared journal before making a new decision.
    """

    def __init__(self, journal_path, release_id=RELEASE_ID):
        if release_id != RELEASE_ID:
            raise ValueError("Unknown release namespace")
        self.path = Path(journal_path)
        self.release_id = release_id

    def _load(self):
        if not self.path.exists():
            return []
        document = json.loads(self.path.read_text(encoding="utf-8"))
        events = document.get("transitions")
        if (document.get("release_id") != self.release_id or not events
                or document.get("journal_sha256") != events[-1]["journal_sha256"]):
            raise ValueError("Invalid release journal head")
        return events

    def _snapshot(self, events):
        attempts, head, prior = {}, None, []
        for event in events:
            payload = {k: v for k, v in event.items() if k != "journal_sha256"}
            if (payload["prior_journal_sha256"] != head
                    or registry_sha256(payload) != event["journal_sha256"]):
                raise ValueError("Broken release journal chain")
            record = event["attempt"]
            prior = list(attempts.values())
            attempts[record["attempt_id"]] = record
            head = event["journal_sha256"]
        hosts = sorted({a["host"] for a in attempts.values()})
        result = dict(release_id=self.release_id, preregistered_release_id=self.release_id,
                      scheduleurm_hosts=[dict(host=h, release_id=self.release_id) for h in hosts],
                      prior_attempts=prior, attempts=list(attempts.values()), journal_sha256=head,
                      prior_journal_sha256=events[-1]["prior_journal_sha256"] if events else None)
        if attempts:
            validate_release_namespace(result)
        return result

    def snapshot(self):
        return self._snapshot(self._load())

    def completed_train_sha256(self, attempt_id):
        """Look up the training completion in the validated journal, even after later attempts."""
        for event in self._load():
            attempt = event["attempt"]
            if (attempt["attempt_id"] == attempt_id and attempt["role"] == "train"
                    and attempt["status"] == "completed"):
                return event["journal_sha256"]
        raise ValueError("Missing completed training attempt in journal")

    def reserve_attempt(self, attempt, *, prior_journal_sha256):
        _required(attempt, "attempt_id", "job_id", "host")
        if attempt.get("status", "ready") != "ready":
            raise ValueError("Only ready attempts may be reserved")
        return self._commit(attempt["attempt_id"], dict(attempt, status="ready"),
                            prior_journal_sha256)

    def record_scoring_start(self, attempt_id, *, score_start, prior_journal_sha256):
        """Persist the start of scoring while the evaluation is still ready."""
        return self._commit(attempt_id, dict(score_start=score_start), prior_journal_sha256)

    def finalize_attempt(self, attempt_id, *, status, prior_journal_sha256, **fields):
        if status == "ready":
            raise ValueError("Finalization requires a terminal status")
        return self._commit(attempt_id, dict(fields, status=status), prior_journal_sha256)

    def _commit(self, attempt_id, fields, expected):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = self.path.with_name(self.path.name + ".lock")
        pending = self.path.with_name(self.path.name + ".tmp")
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise ValueError("Concurrent release journal reservation") from exc
        try:
            os.close(fd)
            events = self._load()
            head = events[-1]["journal_sha256"] if events else None
            if head != expected:
                raise ValueError("Stale prior_journal_sha256")
            prior = next((e["attempt"] for e in reversed(events)
                          if e["attempt"]["attempt_id"] == attempt_id), None)
            if "status" not in fields:
                if (prior is None or prior["status"] != "ready" or prior["role"] != "eval"
                        or "score_start" in prior):
                    raise ValueError("Scoring requires a ready eval attempt without a score_start")
                record = dict(prior, score_start=fields["score_start"])
            elif fields["status"] == "ready":
                if prior is not None:
                    raise ValueError("Duplicate attempt")
                record = fields
            else:
                if prior is None or prior["status"] != "ready":
                    raise ValueError("Finalization requires a reserved ready attempt")
                record = {**prior, **fields}
            event = dict(prior_journal_sha256=head, attempt=record,
                         committed_at=datetime.now(UTC).isoformat())
            event["journal_sha256"] = registry_sha256(event)
            events.append(event)
            result = self._snapshot(events)
            document = dict(release_id=self.release_id, journal_sha256=event["journal_sha256"],
                            transitions=events)
            with pending.open("w", encoding="utf-8") as stream:
                json.dump(document, stream, sort_keys=True, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(pending, self.path)
            return result
        finally:
            pending.unlink(missing_ok=True)
            lock.unlink()
