"""Offline Tier 2 hydrology contracts and DEV metadata projection."""

from collections import Counter
from datetime import date, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
import re
from zipfile import ZipFile, ZipInfo

import numpy as np

from . import phase2d_registry as registry
from .phase2d_adapter import STAGE3B_FREEZE_SHA256
from .receipts import digest
from .scaling_protocol import _canonical_json, canonical_sha256


TIER2_RELEASE_ID = "phase2d_tier2_hydrology_v1"
REGISTRY_SHA256 = "cd94ff8c949961b12f79d5ce96d2390ce9200990d3810be117edb2c63f2ab977"
STAGE3B_ARCHIVE_SHA256 = "26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2"
ROOT = Path(__file__).resolve().parents[2]
SPEC_PATH = ROOT / "configs/phase2d_tier2_hydrology_spec.json"
SPEC = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
PANELS = {p["panel_id"]: p for p in SPEC["panels"]}
PRIMARY = ("usgs_conus_L2_q", "hubeau_L1_q")
LAMAH = "lamah_ce_L0_q"
_LAMAH_REDACTIONS = {"degimpact", "degimpact_policy"}
USGS = (PRIMARY[0], "usgs_huc05_L0_q", "usgs_mississippi_L1_q")
_INPUT = SPEC["input_contract"]
_DEV5 = Path("workflow/03_diagnosis/batch_005_phase2c_controls_and_scaleout_qualification/results")
_DEV8 = Path("workflow/03_diagnosis/batch_008_phase2c_stage3b_fixes_and_blind_freeze/results")


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def calendar(panel_id, role="eval"):
    interval = {"freeze": "dev_train", "eval": "eval"}[role]
    start, end = map(date.fromisoformat, PANELS[panel_id][interval])
    return [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]


def dev_commitments(repo_root):
    """Original DEV file identities. The LamaH metadata must be redacted before staging."""
    root = Path(repo_root)
    commitments = {}
    for panel in PANELS:
        source = panel
        if panel == LAMAH:
            manifest = _read(root / _DEV5 / "lamah_qc/manifest_phase2c_lamah_qc.json")
            source = SPEC["lamah_clearance"]["primary_variant"]
            if manifest["panels"] != [source, SPEC["lamah_clearance"]["paired_variant"]]:
                raise ValueError("Incorrect LamaH DEV QC variants")
        elif panel == USGS[1]:
            manifest = _read(root / _DEV5 / "usgs_det/manifest_phase2c_usgs_det.json")
            if manifest["panels"] != [panel]:
                raise ValueError("Incorrect HUC05 DEV panel")
        else:
            manifest = _read(root / _DEV8 / f"{panel}_manifest.json")
            item = PANELS[panel]
            contract = _INPUT[item["provider"]]
            expected = dict(panel=panel, source=item["provider"], unit=_INPUT["unit"],
                            source_unit=contract["units"][0], conversion_factor=contract["factor"],
                            train_date_range=item["dev_train"], val_date_range=item["dev_val"],
                            variable=_INPUT["quantity"], exposure_status="DEV_ONLY",
                            sealed_payload_untouched=True, has_routing=item["routed"],
                            directed_controls_eligible=item["routed"])
            if any(manifest[k] != v for k, v in expected.items()):
                raise ValueError(f"DEV receipt disagrees with registered panel {panel}")
        commitments[panel] = {name: manifest["sha256"][f"{source}/{name}"]
                              for name in ("meta.npz", "train.npz")}
    return commitments


def check_registry_bindings(repo_root=ROOT, spec=None):
    spec = SPEC if spec is None else spec
    source = registry.load_registry(Path(repo_root) / "configs/phase2d_exposure_registry.json")
    entries = {r["panel_id"]: r for r in source["entries"] if r["provider"] in {"usgs", "hubeau", "lamah"}}
    if (registry.registry_sha256(source) != REGISTRY_SHA256 or spec["registry_sha256"] != REGISTRY_SHA256
            or spec["release_id"] != TIER2_RELEASE_ID or spec["access"] != "sealed"
            or spec["stage3b_freeze_sha256"] != STAGE3B_FREEZE_SHA256
            or spec["stage3b_archive_sha256"] != STAGE3B_ARCHIVE_SHA256
            or spec["level1"]["freeze_sha256"] != STAGE3B_FREEZE_SHA256
            or tuple(spec["level1"]["primary_panels"]) != PRIMARY
            or len(spec["panels"]) != 5 or {p["panel_id"] for p in spec["panels"]} != set(entries)):
        raise ValueError("Hydrology release, exposure registry or Stage 3B binding mismatch")
    for p in spec["panels"]:
        panel = p["panel_id"]
        row = entries[panel]
        provenance = row["dev_model_provenance"]
        val_year = date.fromisoformat(provenance["train_end"]).year + 1
        start, end = map(date.fromisoformat, p["eval"])
        role = "primary" if panel in PRIMARY else (
            "conditional_secondary" if panel == LAMAH else "nested_sensitivity")
        contract = spec["input_contract"]
        if (any(p[k] != row[k] for k in ("entry_id", "provider", "product_version", "parent_group", "exposure_role"))
                or row["unit"] != contract["registry_unit"]
                or any(row[k] != contract[k] for k in ("quantity", "time_convention"))
                or p["eval"] != [row["inclusive_date_start"], row["inclusive_date_end"]]
                or p["dev_train"] != [provenance["train_start"], provenance["train_end"]]
                or p["dev_val"] != [f"{val_year}-01-01", f"{val_year}-12-31"]
                or p["analysis_role"] != role or row["constraints"].get("analysis_role", role) != role
                or p["routed"] is not row["constraints"].get("routed", panel == LAMAH)
                or (end - start).days + 1 != 731 or p["eval_days"] != 731
                or p["lead_gap_years_from_train_end"] != start.year - date.fromisoformat(p["dev_train"][1]).year - 1):
            raise ValueError(f"Registry binding mismatch for {panel}")
    return dict(status="passed", release_id=TIER2_RELEASE_ID, access=spec["access"],
                registry_sha256=REGISTRY_SHA256, stage3b_freeze_sha256=STAGE3B_FREEZE_SHA256,
                stage3b_archive_sha256=STAGE3B_ARCHIVE_SHA256,
                panels=list(entries), primary_panels=list(PRIMARY), dev_receipts_checked=len(dev_commitments(repo_root)))


def authorize_panel(panel_id, role, station_ids, source_sha256, *, allow_conditional=False):
    """Bind an exact frozen roster and source to the registry's own purpose and calendar checks."""
    p = PANELS[panel_id]
    source = registry.load_registry(ROOT / "configs/phase2d_exposure_registry.json")
    first, last = p[{"freeze": "dev_train", "eval": "eval"}[role]]
    request = dict(provider=p["provider"], panel_id=panel_id, product_version=p["product_version"],
                   parent_group=p["parent_group"], quantity=_INPUT["quantity"], unit=_INPUT["registry_unit"],
                   time_convention=_INPUT["time_convention"], station_ids=list(station_ids),
                   inclusive_date_start=first, inclusive_date_end=last, min_ts=first, max_ts=last,
                   source_sha256=source_sha256)
    if role == "freeze":
        request.update(role="train", purpose="training")
        return registry.authorize_phase2d_training_request(source, request, expected_registry_sha256=REGISTRY_SHA256)
    request.update(role="eval", purpose="strict_confirmation", exposure_role=p["exposure_role"])
    allowed = set()
    if panel_id == LAMAH:
        if allow_conditional is not True:
            raise ValueError("excluded_unresolved_exposure")
        # Only the registry requires this declaration. It is never an analytical input.
        request.update(purpose="conditional_confirmation", degimpact_excluded=True)
        allowed.add(p["entry_id"])
    return registry.authorize_phase2d_request(source, request, allow_conditional=allowed,
                                               expected_registry_sha256=REGISTRY_SHA256)


def assert_no_degimpact_anywhere(payload):
    """Reject the retrospective attribute even when embedded in text or serialized metadata."""
    if isinstance(payload, (str, bytes)):
        if "degimpact" in str(payload).lower():
            raise ValueError("degimpact prohibited")
    elif isinstance(payload, dict):
        for key, value in payload.items():
            assert_no_degimpact_anywhere(key)
            assert_no_degimpact_anywhere(value)
    elif isinstance(payload, (list, tuple, set)):
        for value in payload:
            assert_no_degimpact_anywhere(value)
    elif isinstance(payload, np.ndarray) and payload.dtype.kind in "SUO":
        for value in payload.flat:
            assert_no_degimpact_anywhere(value)


def _lamah_members(path):
    """Keep the exact .npy bytes, including each array's shape and dtype."""
    with ZipFile(path) as archive:
        members = {name.removesuffix(".npy"): archive.read(name) for name in archive.namelist()}
    metadata = json.loads(np.load(BytesIO(members.pop("metadata_json")), allow_pickle=False).item())
    for name, raw in members.items():
        assert_no_degimpact_anywhere((name, np.load(BytesIO(raw), allow_pickle=False)))
    return members, metadata


def _projection_receipt(original_sha, staged, removed, members, metadata):
    return dict(original_meta_sha256=original_sha, redacted_meta_sha256=digest(staged),
                removed_keys=sorted(removed),
                preserved_member_sha256={k: sha256(v).hexdigest() for k, v in members.items()},
                preserved_metadata_sha256=canonical_sha256(metadata))


def sanitize_lamah_meta_npz(src_meta_npz, dst_meta_npz, *, receipt_path=None):
    """Custodian operation on the original aspub DEV metadata before staging."""
    dst = Path(dst_meta_npz)
    receipt_path = Path(receipt_path) if receipt_path else dst.with_name("lamah_redaction_receipt.json")
    members, metadata = _lamah_members(src_meta_npz)
    if metadata.get("qc_policy", "aspub") != "aspub":
        raise ValueError("Expected LamaH aspub DEV metadata")
    removed = metadata.keys() & _LAMAH_REDACTIONS
    for key in removed:
        del metadata[key]
    assert_no_degimpact_anywhere(metadata)
    encoded = BytesIO()
    np.save(encoded, _canonical_json(metadata).decode("utf-8"), allow_pickle=False)
    with ZipFile(dst, "x") as archive:
        for name, raw in members.items():
            archive.writestr(ZipInfo(name + ".npy"), raw)
        archive.writestr(ZipInfo("metadata_json.npy"), encoded.getvalue())
    dst.chmod(0o444)
    receipt = _projection_receipt(digest(src_meta_npz), dst, removed, members, metadata)
    with receipt_path.open("xb") as stream:
        stream.write(_canonical_json(receipt))
    receipt_path.chmod(0o444)
    return receipt


def verify_lamah_meta_projection(staged_meta_path, redaction_receipt, original_meta_sha256):
    """Recompute the staged projection against the custodian's DEV receipt."""
    removed = redaction_receipt.get("removed_keys") if isinstance(redaction_receipt, dict) else None
    if not isinstance(removed, list) or not set(removed) <= _LAMAH_REDACTIONS:
        raise ValueError("Invalid LamaH redaction keys")
    members, metadata = _lamah_members(staged_meta_path)
    assert_no_degimpact_anywhere(metadata)
    expected = _projection_receipt(original_meta_sha256, staged_meta_path, removed, members, metadata)
    if redaction_receipt != expected:
        raise ValueError("LamaH projection differs from DEV redaction receipt")


def audit_lamah_ce_clearance(repo_root):
    """Static inspection of the reviewed readers and dated DEV receipts, without opening an archive."""
    root = Path(repo_root)

    def inspect_script(filename, reviewed_digest):
        path = f"scripts/v2/{filename}.py"
        data = (root / path).read_bytes()
        actual = sha256(data).hexdigest()
        if actual != reviewed_digest:
            raise ValueError(f"LamaH reader changed since static review: {path}")
        return dict(path=path, sha256=actual), data.decode("utf-8").splitlines()

    audit, reader = inspect_script("audit_phase2b_lamah_ce",
                                   "d53ef5d391416094009f3d9704df9d49daf2b66478a5232d448023fc86bdf503")
    materializer, dev = inspect_script("materialize_phase2b_canaries",
                                       "4ba6d1e607a9d5a7443caefcb2492661a71cdb9333c83c7b39e073ae4f00b3f3")
    audit.update(function="_read_daily", calendar_prefix_lines=[92, 94], stream_start_line=99,
                 post_cutoff_lines=[105, 112], post_cutoff_code=reader[104:112],
                 dev_only_qc_and_flow_lines=[117, 126],
                 finding="The first day beyond cutoff and final nonblank line supply YYYY, MM, DD. "
                         "The stream consumes intervening raw bytes without decoding discharge, QC or missingness.")
    materializer.update(function="_lamah_days", calendar_line=37, cutoff="2015-12-31",
                        call_line=308, prefix_stop_lines=[276, 280], end_stop_lines=[290, 291],
                        end_stop_code=dev[289:291], passive_degimpact_lines=[349, 351],
                        meta_npz_write_lines=[68, 69],
                        finding="The reader stops on the final development day or before decoding a later row. "
                                "Passive degimpact in historical metadata is prohibited in staging.")
    receipt = _DEV5 / "lamah_qc/lamah_qc_audit.json"
    qc = _read(root / receipt)
    dated = [g for g in qc["gap_members"] if g["status"] == "dated_records"]
    inventory = sum(g["status"] == "inventory_only" for g in qc["gap_members"])
    verified = sum(g.get("post_cutoff_payload_parsed") is False for g in dated)
    expected = dict(train_start="2011-01-01", val_start="2015-01-01", val_end="2015-12-31",
                    raw_gauges=882, kept_gauges=874)
    if (any(qc[k] != v for k, v in expected.items()) or len(dated) != 230 or verified != 230
            or len({g["path"] for g in dated}) != 230 or inventory + len(dated) != len(qc["gap_members"])
            or any((g["last"] or "") > expected["val_end"] for g in dated)):
        raise ValueError("Unresolved LamaH DEV cutoff or gap-member evidence")
    return dict(status="passed", review_status="pending_Tier-W", access="sealed",
                release_id=TIER2_RELEASE_ID, entry_id=PANELS[LAMAH]["entry_id"],
                archive_access=False, audit=audit, materializer=materializer,
                qc_audit=dict(path=receipt.as_posix(), dated_gap_members=len(dated),
                              post_cutoff_payload_parsed_false=verified, inventory_only=inventory, **expected),
                conclusion="The reviewed paths read calendar end-date metadata and decoded zero 2016–2017 "
                           "discharge values, missingness counts or QC flags. Tier-W retains final clearance.",
                if_unresolved=dict(status="excluded_unresolved_exposure", unaffected_primary=list(PRIMARY)))


def _physical_id(provider, alias_pairs=()):
    """Use the registry's namespace rules and a deterministic transitive alias representative."""
    parent = {}

    def find(site):
        namespace, name = registry._station(provider, site)
        if namespace != provider:
            raise ValueError("Station from a different provider")
        while name in parent:
            parent[name] = parent.get(parent[name], parent[name])
            name = parent[name]
        return name

    if alias_pairs and provider != "usgs":
        raise ValueError("Only USGS has registered alias pairs")
    for x, y in alias_pairs:
        a, b = sorted((find(x), find(y)))
        if a != b:
            parent[b] = a
    return find


def _roster(station_ids, find):
    index = {find(site): i for i, site in enumerate(station_ids)}
    if not index or len(index) != len(station_ids):
        raise ValueError("Empty roster or duplicate physical station")
    return index


def huc2_crosswalk(entry, alias_pairs=()):
    """Validate the DEV crosswalk and return codes keyed by physical gauge."""
    mapping = entry.get("huc2_by_station")
    if ("huc2" in entry or not isinstance(mapping, dict)
            or entry.get("huc2_crosswalk_sha256") != canonical_sha256(mapping)):
        raise ValueError("Missing or changed station-keyed HUC-2 crosswalk")
    find = _physical_id("usgs", alias_pairs)
    index = _roster(entry["station_ids"], find)
    by_station = {find(site): code for site, code in mapping.items()}
    if (len(by_station) != len(mapping) or by_station.keys() != index.keys()
            or any(not isinstance(code, str) or not re.fullmatch(r"0[1-9]|1[0-8]", code)
                   for code in by_station.values())):
        raise ValueError("HUC-2 assignment must cover each frozen gauge once with codes 01 to 18")
    return by_station


def reconcile_usgs_nested_gauge_dates(panel_masks, alias_pairs=()):
    """Count exact overlaps using one 731-bit calendar per gauge.

    Supply {panel_id: (ordered_station_ids, daily_valid_mask)}. At freeze, None denotes
    the full scheduled calendar. The combined diagnostic assigns each date once in
    CONUS, HUC05, Mississippi order. Only CONUS enters the primary US estimand.
    """
    if not panel_masks or not set(panel_masks) <= set(USGS):
        raise ValueError("Expected registered USGS panels")
    assert_no_degimpact_anywhere(alias_pairs)
    find = _physical_id("usgs", alias_pairs)
    combined, panels, counts = {}, {}, {}
    for panel in USGS:
        if panel not in panel_masks:
            continue
        ids, mask = panel_masks[panel]
        assert_no_degimpact_anywhere(ids)
        index = _roster(ids, find)
        if mask is None:
            dates = dict.fromkeys(index, (1 << 731) - 1)
        else:
            mask = np.asarray(mask)
            if mask.dtype != bool or mask.shape != (731, len(ids)):
                raise ValueError("Expected one full USGS boolean calendar per station")
            packed = np.packbits(mask.T, axis=1, bitorder="little")
            dates = {g: int.from_bytes(packed[i], "little") for g, i in index.items()}
        panels[panel] = dates
        total = sum(x.bit_count() for x in dates.values())
        duplicates = 0
        for gauge, days in dates.items():
            seen = combined.get(gauge, 0)
            duplicates += (seen & days).bit_count()
            combined[gauge] = seen | days
        counts[panel] = dict(gauges=len(index), gauge_dates=total, duplicate_gauge_dates=duplicates,
                             unique_contribution=total - duplicates)
    pairs = []
    for a, b in combinations(panels, 2):
        gauges = panels[a].keys() & panels[b].keys()
        pairs.append(dict(panels=[a, b], shared_gauges=len(gauges), shared_gauge_dates=sum(
            (panels[a][g] & panels[b][g]).bit_count() for g in gauges)))
    nominal = sum(r["gauge_dates"] for r in counts.values())
    unique = sum(bits.bit_count() for bits in combined.values())
    return dict(panels=counts, pairwise=pairs, unique_gauges=len(combined),
                nominal_gauge_dates=nominal, unique_gauge_dates=unique,
                duplicate_gauge_dates=nominal - unique,
                primary_gauge_dates=counts.get(PRIMARY[0], {}).get("gauge_dates", 0))


def _site_outcomes(states, index):
    if states.keys() != index.keys():
        raise ValueError("Site status must cover the exact frozen roster")
    failures = {*_INPUT["transfer_failure"], "transfer_failure"}
    absence = {*_INPUT["genuine_site_absence"], "genuine_site_absence"}
    counts = Counter(states.values())
    if counts.keys() - failures - absence - {"ok"}:
        raise ValueError("Unknown site status")
    failed = sum(counts[s] for s in failures)
    if failed > _INPUT["max_transfer_failure_count"]:
        raise ValueError(f"transfer_failure_count={failed}")
    absent = [g for g in index if states[g] in absence]
    fraction = len(absent) / len(index)
    if fraction > _INPUT["max_genuine_absence_fraction"]:
        raise ValueError(f"genuine_absence_fraction={fraction} exceeds 0.20")
    return dict(site_status_counts=dict(counts), transfer_failure_count=failed,
                genuine_site_absence=absent, genuine_absence_fraction=fraction)


def _snapshot_moment(value):
    instant = registry._parse_iso(value) if isinstance(value, str) else None
    if instant is None or instant.utcoffset() != timedelta(0):
        raise ValueError("Provider snapshot_utc requires an explicit UTC timestamp")
    return instant


def verify_provider_snapshots(snapshot_utc_by_provider, panel_ids):
    providers = {PANELS[pid]["provider"] for pid in panel_ids}
    if not isinstance(snapshot_utc_by_provider, dict) or snapshot_utc_by_provider.keys() != providers:
        raise ValueError("Expected one snapshot_utc per provider")
    return {provider: _snapshot_moment(value) for provider, value in snapshot_utc_by_provider.items()}


def _revision_key(label):
    match = re.fullmatch(r"(?:rev|v|r)?(\d+(?:\.\d+)*)", label, re.IGNORECASE)
    if match:
        return "version", tuple(map(int, match[1].split(".")))
    instant = registry._parse_iso(label)
    return "iso", instant if instant.tzinfo else instant.replace(tzinfo=timezone.utc)


def _latest_revision(rows):
    """Resolve only the final winning quality tier, independent of row order."""
    labels = {label for label, _, _ in rows}
    if len(labels) == 1:
        return rows
    if None in labels:
        raise ValueError("Mixed revisioned and unrevisioned duplicates")
    keys = {label: _revision_key(label) for label in labels}
    if len({kind for kind, _ in keys.values()}) != 1:
        raise ValueError("Incomparable revision labels")
    latest = max(keys.values())
    return [row for row in rows if keys[row[0]] == latest]


def normalize_hydrology_observations(panel_id, records, station_ids, *, site_status=None, alias_pairs=(),
                                     snapshot_utc=None):
    """Stream the custodian's provider-calendar records onto the immutable DEV roster.

    Production supplies an explicit status for each site. Synthetic callers may omit
    the status map to exercise empty-series accounting. Only valid tied rows need
    extra storage for exact medians.
    """
    assert_no_degimpact_anywhere((station_ids, site_status, alias_pairs))
    panel = PANELS[panel_id]
    provider = panel["provider"]
    snapshot = _snapshot_moment(snapshot_utc) if snapshot_utc is not None else None
    contract = _INPUT[provider]
    find = _physical_id(provider, alias_pairs)
    index = _roster(station_ids, find)
    if site_status is not None:
        states = {find(k): v for k, v in site_status.items()}
        if len(states) != len(site_status):
            raise ValueError("Duplicate physical site status")
        diagnostics = _site_outcomes(states, index)
    dates = calendar(panel_id)
    offsets = {day: i for i, day in enumerate(dates)}
    y = np.full((len(dates), len(index)), np.nan)
    clean = np.zeros(y.shape, dtype=bool)
    returned = np.zeros_like(clean)
    tier = np.full(y.shape, -1, dtype=np.int8)
    # Intern labels per panel, avoiding a distinct Python string for every gauge-day.
    labels, revision_at = {}, None
    ties, duplicates = {}, 0
    revisions, flags, quality = Counter(), Counter(), Counter()
    for row in records:
        assert_no_degimpact_anywhere(row)
        if row.get("product_version", panel["product_version"]) != panel["product_version"]:
            raise ValueError("Mismatched product version")
        if "snapshot_utc" in row:
            if snapshot_utc is None:
                snapshot_utc = row["snapshot_utc"]
                snapshot = _snapshot_moment(snapshot_utc)
            elif row["snapshot_utc"] != snapshot_utc:
                raise ValueError("Mismatched provider snapshot_utc")
        day = row.get("date")
        if not isinstance(day, str) or day not in offsets:
            raise ValueError("Malformed or out-of-window provider date")
        site = find(row["station_id"])
        if site not in index:
            raise ValueError("Station outside frozen roster")
        if row.get("unit") not in contract["units"]:
            raise ValueError(f"Invalid {provider} source unit")
        key = offsets[day], index[site]
        if returned[key]:
            if provider == "lamah":
                raise ValueError("Duplicate LamaH daily observation")
            duplicates += 1
        returned[key] = True
        revision = row.get("revision")
        if revision is not None:
            revision = str(revision).strip() or None
        if revision is not None:
            revisions[revision] += 1
            revision = labels.setdefault(revision, revision)
            if revision_at is None:
                revision_at = np.empty(y.shape, dtype=object)
        rank = 0
        if provider == "usgs":
            if (row.get("parameter") != contract["parameter"]
                    or row.get("statistic") != contract["statistic"]):
                raise ValueError("USGS requires 00060/00003")
            status = row.get("status")
            if status not in ("Approved", "Provisional") or not isinstance(row.get("qualifiers"), list):
                raise ValueError("Missing or invalid USGS status or qualifiers")
            qualifiers = {str(q).upper() for q in row["qualifiers"]}
            quality[status] += 1
            flags.update(qualifiers)
            approved = status == "Approved"
            good = approved and qualifiers.isdisjoint(contract["clean_exclusions"])
            rank = 2 if good and "BACKWATER" not in qualifiers else int(approved)
        elif provider == "hubeau":
            if row.get("grandeur_hydro_elab") != contract["grandeur_hydro_elab"]:
                raise ValueError("Hub'Eau requires QmnJ")
            qualification = row["qualification_obs_elab"]
            quality[str(qualification)] += 1
            good = qualification == contract["qualification_obs_elab"]
        else:
            if row.get("variable", "qobs") != "qobs":
                raise ValueError("LamaH requires qobs")
            if any(row.get(q) not in (0, 1) for q in contract["exclude_flags"]):
                raise ValueError("LamaH requires qceq and qcol flags")
            flagged = [q for q in contract["exclude_flags"] if row[q]]
            flags.update(flagged)
            good = not flagged
        value = float(row["value"]) if row["value"] is not None else np.nan
        if not isfinite(value) or value < 0:
            continue
        if rank > tier[key]:
            tier[key], y[key], clean[key] = rank, value, good
            if revision_at is not None:
                revision_at[key] = revision
            ties.pop(key, None)
        elif rank == tier[key]:
            previous = None if revision_at is None else revision_at[key]
            ties.setdefault(key, [(previous, y[key], clean[key])]).append((revision, value, good))
    # Each distinct label from every row, including singletons and discarded quality tiers.
    if snapshot is not None:
        for label in revisions:
            if re.match(r"\d{4}-\d{2}-\d{2}", label) and _revision_key(label)[1] > snapshot:
                raise ValueError("Revision newer than registered provider snapshot")
    for key, rows in ties.items():
        selected = _latest_revision(rows)
        y[key] = np.median([value for _, value, _ in selected])
        clean[key] = all(good for _, _, good in selected)
    if provider == "hubeau":
        y /= 1000.0
    else:
        y *= contract["factor"]
    present = returned.any(axis=0)
    if site_status is None:
        diagnostics = _site_outcomes({g: "ok" if present[i] else "empty_series" for g, i in index.items()}, index)
    elif any((states[g] == "ok") != present[j] for g, j in index.items()):
        raise ValueError("Site status disagrees with returned rows")
    diagnostics.update(duplicate_rows=duplicates, returned_site_days=int(returned.sum()),
                       valid_site_days=int(np.isfinite(y).sum()), quality_counts=dict(quality),
                       flag_counts=dict(flags), revision_counts=dict(revisions))
    if provider == "hubeau":
        diagnostics["qualification_obs_elab"] = dict(quality)
    result = dict(y=y, mask=np.isfinite(y), clean_mask=clean, dates=dates, diagnostics=diagnostics)
    result[contract["clean_mask"]] = clean
    if provider == "lamah":
        result["aspub"] = result["mask"]
    return result


def availability_report(panel_id, mask, rotations):
    """Keep every candidate and held site in its scheduled denominator."""
    days = calendar(panel_id)
    mask = np.asarray(mask)
    if mask.ndim != 2 or mask.dtype != bool or len(mask) != len(days) or len(rotations) != 3:
        raise ValueError("Expected daily validity mask and three frozen rotations")
    rule = SPEC["level1"]

    def summarize(indices):
        daily = mask[:, indices].sum(axis=1)

        def period(i, j):
            observed = int(daily[i:j].sum())
            scheduled = (j - i) * len(indices)
            return dict(start=days[i], end=days[j-1], observed=observed, scheduled=scheduled,
                        fraction=observed / scheduled)

        split = next(i for i, d in enumerate(days) if d[:4] != days[0][:4])
        return dict(sites=len(indices), overall=period(0, len(days)),
                    by_year={days[0][:4]: period(0, split), days[-1][:4]: period(split, len(days))},
                    by_block=[period(i, min(i+30, len(days))) for i in range(0, len(days), 30)])

    valid_days = mask.sum(axis=0)
    supported = valid_days >= rule["min_valid_days"]
    rows = []
    for r, (candidates, held) in enumerate(rotations):
        pool, targets = np.asarray(candidates), np.asarray(held)
        if not len(pool) or not len(targets) or np.intersect1d(pool, targets).size:
            raise ValueError("Require disjoint nonempty input and target rosters")
        resolved = int(supported[targets].sum())
        rows.append(dict(rotation=r, adequate=resolved >= rule["min_resolved"] * len(targets),
                         held_resolved=resolved, held_fraction_resolved=resolved / len(targets),
                         input_pool=summarize(pool), held_target=summarize(targets)))
    count = sum(r["adequate"] for r in rows)
    adequate = count >= rule["min_scored_rotations"]
    return dict(status="ok" if adequate else "insufficient_support", adequate=adequate,
                adequate_rotations=count, valid_days=valid_days.tolist(),
                insufficient_support=np.flatnonzero(~supported).tolist(), rotations=rows)
