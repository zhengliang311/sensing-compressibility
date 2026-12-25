"""Reconcile historical cohort metadata with the fixed Stage 3B sentinel draws.

Use the target panel as a source label (or target_panel in the source) to
explicitly associate recovered IDs with that panel. Dates are inclusive.
"""

import argparse
from collections import defaultdict
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import re
import sys

import numpy as np

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.run_stage3c_single_shot import (
    EXPECTED_ROSTER_SHA256, no_validation_reads, read_pinned_json, write_once,
)
from sensingcompress.v2 import exposure_ledger as ledger


TARGETS = "webtris_all_active_L2,eea_europe_L2,usgs_conus_L2_q"
PROVIDERS = {"webtris": ("f2", "traffic"), "eea": ("f4", "air"), "usgs": ("f7", "hydrology")}
ID_FIELDS = {"site_ids": "whole_field", "supported_site_ids": "whole_field",
             "held_site_ids": "target", "sentinel_ids": "target",
             "candidate_site_ids": "validation_input", "site_id": "whole_field",
             "station_id": "whole_field"}
ROLE_NAMES = {"historical_target": "target", "calibration_use": "calibration",
              "whole_field_diagnostic": "whole_field"}
CONTEXT = {"panel", "panel_id", "target_panel", "target_panel_id", "domain", "variable",
           "provider", "dataset", "source", "family", "ladder_id", "role", "roles",
           "window_start", "window_end", "train_end", "val_start", "val_end", "val_date_range",
           "validation_start", "validation_end", "validation_date_range", "date_range"}


def _panel_metadata(path):
    manifest = path / "manifest.json"
    row = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    if isinstance(row.get("panels"), dict):
        row = row["panels"][path.name]
    with np.load(path / "meta.npz", allow_pickle=False) as meta:
        if "metadata_json" in meta:
            row.update(json.loads(meta["metadata_json"].item()))
        for key in (CONTEXT | ID_FIELDS.keys() | {"alias_components", "provider_ids"}) & set(meta.files):
            row[key] = meta[key].tolist()
    row.setdefault("panel_id", row.get("panel", path.name))
    return row


def _read_source(kind, path):
    if kind == "panel_dir":
        return _panel_metadata(path)
    if kind == "json" or path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list) and all(isinstance(i, (str, int)) for i in data):
            return {"site_ids": data}
        return data
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8", newline="") as stream:
            header, *rows = csv.reader(stream)
        if ID_FIELDS.keys() & set(header):
            return [dict(zip(header, row, strict=True)) for row in rows if row]
        return {"site_ids": [item for row in [header, *rows] for item in row]}
    return {"site_ids": path.read_text(encoding="utf-8").replace(",", " ").split()}


def _cohorts(node, inherited, named_panel=False):
    """Keep dates and roles local to each nested panel or table row."""
    if isinstance(node, list):
        for item in node:
            if isinstance(item, (list, dict)):
                yield from _cohorts(item, inherited)
    if not isinstance(node, dict):
        return
    info = dict(inherited)
    for part in (node.get("metadata"), node.get("parameters"), node):
        if isinstance(part, dict):
            info.update((k, part[k]) for k in CONTEXT & part.keys() if part[k] is not None)
    found = bool(ID_FIELDS.keys() & node.keys())
    if found:
        yield info, node
    for key, value in node.items():
        if key in CONTEXT or key in ID_FIELDS or not isinstance(value, (dict, list)):
            continue
        # Old compact summaries and multi-panel manifests are keyed by panel name.
        named = any(ledger._providers({"panel": key}))
        for child in _cohorts(value, dict(info, panel_id=key) if named else info, named):
            found = True
            yield child
    if not found and (named_panel or ("panel" in node or "panel_id" in node) and
                      ("n_supported" in node or "n_sites" in node)):
        yield info, {}


def _applies(info, target, label):
    panel = target["panel_id"]
    tag = info.get("target_panel", info.get("target_panel_id"))
    if tag or label == panel or label in TARGETS.split(","):
        return (tag or label) == panel
    if info.get("variable") and info["variable"].strip().casefold() != target["variable"].casefold():
        return False
    provider = next(ledger._providers(target), None)
    family, domain = PROVIDERS.get(provider, ("", ""))
    source_family = str(info.get("family") or info.get("ladder_id", "")).split("_")[0].lower()
    if re.fullmatch(r"f\d+", source_family) and family and source_family != family:
        return False
    known = set(ledger._providers(info))
    if known and provider:
        return provider in known
    if info.get("domain") and (domain or target.get("domain")):
        return info["domain"].lower() in (provider, target.get("domain", domain).lower())
    inferred = set(ledger._providers({"panel": label}))
    return not inferred or provider in inferred


def _window(info, label=None):
    start = info.get("window_start") or info.get("val_start") or info.get("validation_start")
    end = info.get("window_end") or info.get("val_end") or info.get("validation_end")
    for name in ("val_date_range", "validation_date_range", "date_range"):
        if info.get(name):
            start, end = info[name]
            break
    # Recover the two legacy calendar conventions from the original materializers.
    panel = info.get("panel_id", info.get("panel", label))
    if panel == "usgs_huc05_L0_q" and not start and info.get("train_end"):
        start = date.fromisoformat(info["train_end"][:10]) + timedelta(days=1)
    if not (start or end) and panel in ("webtris_m25_L0", "webtris_m25_L0_cutoff_w6"):
        return "2024-02-12", "2024-03-03"
    if not (start and end):
        return None
    start, end = (date.fromisoformat(str(v)[:10]).isoformat() for v in (start, end))
    if start > end:
        raise ValueError(f"Invalid historical window {start} to {end}")
    return start, end


def _key(target, site):
    """Use the ledger registry, folding case and legacy zero padding within it."""
    key = ledger._physical_station_key(target, site).casefold()
    provider, sep, local = key.rpartition("::")
    local = local.strip()
    if local.isdigit() and provider in ("webtris", "usgs", "eea"):
        local = local.lstrip("0") or "0"
    return provider + sep + local


def _stations(target, info, row):
    for field in ID_FIELDS.keys() & row.keys():
        ids = row[field]
        for i, sid in enumerate(ids if isinstance(ids, list) else [ids]):
            if sid is None or not str(sid).strip():
                continue
            record = dict(station_id=_key(target, sid))
            if field in ("site_ids", "station_id", "site_id"):
                for name, plural in (("alias_component", "alias_components"), ("alias", "provider_ids"),
                                     ("physical_alias_component", None)):
                    value = row.get(name)
                    if plural and row.get(plural) is not None:
                        values = row[plural]
                        value = values.get(str(sid)) if isinstance(values, dict) else values[i]
                    if value is not None and str(value) not in ("", "nan"):
                        record[name] = _key(target, value)
            roles = info.get("roles") or info.get("role")
            if isinstance(roles, dict):
                roles = roles.get(str(sid))
            if not roles:
                roles = [ID_FIELDS[field]]
            elif isinstance(roles, str):
                roles = re.split(r"[,|; ]+", roles)
            record["roles"] = [ROLE_NAMES.get(role, role) for role in roles]
            yield record


def _audit_panel(roster, panel, sources, unavailable):
    target = dict(roster["prior_use_crosswalk"][panel], panel_id=panel)
    start, end = _window(target)
    draws = roster["novel_sentinel_rotations"][panel]
    held = {f"r{d['rotation']}": set(map(str, d["held_site_ids"])) for d in draws}
    if len(draws) != 3 or set(held) != {"r0", "r1", "r2"} or not all(held.values()):
        raise ValueError(f"{panel}: expected three fixed, nonempty rotations")
    held["union"] = set.union(*held.values())

    records = list(_stations(target, target, target))
    for site in target.get("sites", []):
        records.extend(_stations(target, target, site))
    records.extend({"station_id": _key(target, sid)} for sid in held["union"])
    history = {}
    for label, cohorts in sources.items():
        for info, row in cohorts:
            if not _applies(info, target, label):
                continue
            window = _window(info, label)
            stations = list(_stations(target, info, row))
            if not stations:
                unavailable.append(dict(label=label, reason="no site IDs recovered",
                                        panel=info.get("panel_id", info.get("panel"))))
            history.setdefault(label, []).append((window, stations))
            records.extend(stations)
    # Include one-way and transitive aliases. Nearby stations are not aliases.
    aliases = ledger.AliasCrosswalk(records, max_km=None).physical_components
    held_keys = {sid: aliases[_key(target, sid)] for sid in held["union"]}
    components = [{held_keys[sid] for sid in held[f"r{i}"]} for i in range(3)]
    disjoint = sum(map(len, components)) == len(set.union(*components))

    reports, all_hits, all_any = {}, set(), set()
    for label, cohorts in history.items():
        by_role = defaultdict(set)
        known, same, undated, windows = set(), set(), set(), set()
        for window, stations in cohorts:
            ids = {aliases[s["station_id"]] for s in stations}
            known.update(ids)
            for station in stations:
                for role in station["roles"]:
                    by_role[role].add(aliases[station["station_id"]])
            if window is None:
                undated.update(ids)
            else:
                windows.add(window)
                if max(start, window[0]) <= min(end, window[1]):
                    same.update(ids)
        any_hits = {sid for sid, key in held_keys.items() if key in known}
        hits = {sid for sid in any_hits if held_keys[sid] in same}
        unresolved = {sid for sid in any_hits if held_keys[sid] in undated}
        all_hits.update(hits)
        all_any.update(any_hits)
        if unresolved:
            unavailable.append(dict(label=label, reason="missing window for matching historical IDs",
                                    site_ids_sample=sorted(unresolved)[:50]))
        report = dict(recovered_site_count=len(known), roles=sorted(by_role), windows=sorted(windows),
                      unknown_window_held_overlap_count=len(unresolved))
        for name, selected in held.items():
            matches = {held_keys[sid] for sid in selected & any_hits}
            report[name] = dict(total_held_sentinels=len(selected),
                                roles=sorted(role for role, keys in by_role.items() if keys & matches),
                                overlapping_window_held_overlap_count=len(selected & hits),
                                any_window_held_overlap_count=len(selected & any_hits),
                                overlapping_site_ids_sample=sorted(selected & hits)[:50])
        reports[label] = report
    reasons = []
    if not disjoint:
        reasons.append("held sites shared across rotations")
    if all_hits:
        reasons.append("held sites overlap historical evaluation windows")
    if unavailable:
        reasons.append("unrecoverable historical sources")
    return dict(variable=target["variable"], window_start=start, window_end=end,
                disjoint_across_rotations=disjoint, sources=reports, unrecoverable_sources=unavailable,
                total_overlapping_window_held_overlap=len(all_hits), total_any_window_held_overlap=len(all_any),
                reasons=reasons, stratum="descriptive_historical_overlap" if reasons else "operational_novel")


def main(argv=None):
    with no_validation_reads():
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--roster-json", type=Path, required=True)
        parser.add_argument("--expected-roster-sha256", default=EXPECTED_ROSTER_SHA256)
        parser.add_argument("--target-panels", default=TARGETS)
        for kind in ("panel-dir", "json", "id-file"):
            parser.add_argument("--historical-" + kind, action="append", default=[], metavar="LABEL=PATH")
        parser.add_argument("--unrecoverable-source", action="append", default=[], metavar="PANEL:LABEL:REASON")
        parser.add_argument("--out-json", type=Path, required=True)
        args = parser.parse_args(argv)
        roster = read_pinned_json(args.roster_json, "roster_sha256", args.expected_roster_sha256)
        panels = [p.strip() for p in args.target_panels.split(",")]
        unavailable = {p: [] for p in panels}
        for entry in args.unrecoverable_source:
            panel, label, reason = entry.split(":", 2)
            if panel not in unavailable or not label or not reason:
                parser.error(f"Invalid unrecoverable source: {entry}")
            unavailable[panel].append(dict(label=label, reason=reason))
        sources = {}
        for kind in ("panel_dir", "json", "id_file"):
            for entry in getattr(args, "historical_" + kind):
                label, path = entry.split("=", 1)
                if not label or label in sources:
                    parser.error(f"Expected a unique historical label: {label}")
                data = _read_source(kind, Path(path))
                fallback = {k: data[k] for k in CONTEXT & data.keys()} if isinstance(data, dict) else {}
                sources[label] = list(_cohorts(data, {})) or [(fallback, {})]
        result = dict(roster_sha256=roster["roster_sha256"], val_files_opened=0,
                      panels={p: _audit_panel(roster, p, sources, unavailable[p]) for p in panels})
        write_once(args.out_json, result)
        return result


if __name__ == "__main__":
    main()
