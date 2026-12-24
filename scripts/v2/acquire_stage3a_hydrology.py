"""Keyless daily discharge acquisition for the Stage 3A development windows.

For EStreams, use Zenodo 15756335 or stage its hierarchy and provider discharge
CSVs under <data-root>/estreams/. The latter start with date, followed by basin
columns or basin_id,discharge (m^3/s). Each ZIP discharge member must declare
development years in its own name or relative path before decompression.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import csv
from datetime import date
from functools import partial
import io
import json
from pathlib import Path, PureWindowsPath
import re
import sys
from threading import Lock
import time
from urllib.parse import parse_qs, urljoin, urlsplit
import zipfile

import numpy as np
import pandas as pd
import requests

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2 import acquire_phase2b_usgs_l0 as nwis
from scripts.v2 import materialize_phase2b_canaries as base
from scripts.v2.materialize_dev_splits import write_meta
from sensingcompress.v2 import exposure_ledger, receipts

PANELS = dict(zip(("usgs-l1", "usgs-l2", "hubeau", "ukea", "estreams"),
                  ("usgs_mississippi_L1_q", "usgs_conus_L2_q", "hubeau_L1_q",
                   "ukea_L1_q", "estreams_L2_q")))
US = ("2018-01-01", "2022-01-01", "2022-12-31")
EU = ("2012-01-01", "2015-01-01", "2015-12-31")
HUC = {"usgs-l1": ("05", "06", "07", "08", "10", "11"),
       "usgs-l2": tuple(f"{i:02d}" for i in range(1, 19))}
NWIS = "https://waterservices.usgs.gov/nwis"
HUB = "https://hubeau.eaufrance.fr/api/v2/hydrometrie"
EA = "https://environment.data.gov.uk/hydrology"
ZENODO = "https://zenodo.org/api/records/15756335"
US_DATES = dict(startDT=US[0], endDT=US[2])
FR_DATES = dict(date_debut_obs_elab=EU[0], date_fin_obs_elab=EU[2])
UK_DATES = {"mineq-date": EU[0], "maxeq-date": EU[2]}
METRIC = "m^3/s"


@contextmanager
def _zenodo_get(url, **kwargs):
    """Follow HTTPS redirects only for static Zenodo resources, preserving ranges."""
    for _ in range(requests.sessions.DEFAULT_REDIRECT_LIMIT):
        if urlsplit(url).scheme != "https":
            raise ValueError("Zenodo downloads require HTTPS")
        with requests.get(url, allow_redirects=False, timeout=120, **kwargs) as response:
            if response.status_code in (301, 302, 303, 307, 308):
                url = urljoin(url, response.headers["Location"])
                continue
            yield response
            return
    raise ValueError("Too many Zenodo redirects")


def _read(url, params):
    if url == ZENODO:
        with _zenodo_get(url) as response:
            response.raise_for_status()
            return response.json()
    for attempt in range(5):
        try:
            response = requests.get(url, params=params, timeout=120, allow_redirects=False)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            if attempt == 4:
                raise
            time.sleep(min(30, 2 ** (attempt + 1)))
            continue
        if response.status_code in (429, 500, 502, 503, 504) and attempt < 4:
            retry_after = response.headers.get("Retry-After") if hasattr(response, "headers") else None
            delay = min(60, int(retry_after)) if retry_after and str(retry_after).isdigit() else min(32, 2 ** (attempt + 1))
            time.sleep(delay)
            continue
        break
    if response.status_code == 404 and url.startswith(nwis.NLDI):
        return {"features": [], "status": "not_found"}
    response.raise_for_status()
    if response.is_redirect:
        raise ValueError("Refusing a redirect without verified development filters")
    return response.text if params.get("format") == "rdb" else response.json()


def pages(url, params):
    """Reuse the endpoint and original filters, taking only the cursor from links."""
    query = dict(params)
    seen = set()
    while True:
        key = tuple(sorted((k, str(v)) for k, v in query.items()))
        if key in seen:
            raise ValueError("Repeated pagination cursor")
        seen.add(key)
        page = _read(url, query)
        yield page
        if not isinstance(page, dict):
            return
        link = page.get("next") or page.get("meta", {}).get("next")
        if not link:
            links = page.get("links", [])
            link = (links.get("next") if isinstance(links, dict) else
                    next((x["href"] for x in links if x["rel"] == "next"), None))
        if link:
            if isinstance(link, dict):
                link = link.get("href") or link["@id"]
            cursor = parse_qs(urlsplit(link).query, keep_blank_values=True)
            query = dict(params)
            filters = {k.lower(): k for k in params}
            for name, values in cursor.items():
                original = filters.get(name.lower())
                if original and values != [str(params[original])]:
                    raise ValueError(f"Pagination changed {original} outside requested filter")
                if not original and name in {"cursor", "page", "_offset", "offset", "pageToken"}:
                    query[name] = values[0]
        elif "_limit" in query and len(page["items"]) == int(
                page.get("meta", {}).get("limit", query["_limit"])):
            query = dict(query, _offset=int(query.get("_offset", 0)) + len(page["items"]))
        else:
            return


def _day(value, calendar):
    day = str(value)[:10]
    if not calendar[0] <= day <= calendar[2] or date.fromisoformat(day).isoformat() != day:
        raise ValueError(f"{value}: observation outside {calendar[0]} through {calendar[2]}")
    return day


class Downloads:
    """Checkpoint a complete batch only after validating every page."""

    def __init__(self, args):
        self.root = args.data_root / args.source
        self.resume = args.resume
        self.audit = dict(batches=0, pages=0, resumed_batches=0)

    def fetch(self, name, url, params, parse, limit=None):
        path = self.root / (name + ".json.gz")
        request = dict(url=url, params=params, limit=limit)
        batch = nwis._cached(path, request, None) if self.resume else None
        if batch is None:
            batch = dict(rows=[], pages=0)
            for page in pages(url, params):
                batch["rows"].extend(parse(page))
                batch["pages"] += 1
                if limit and len({r["id"] for r in batch["rows"]}) >= limit:
                    break
            nwis._write_json(path, dict(request=request, data=batch))
        else:
            self.audit["resumed_batches"] += 1
        self.audit["batches"] += 1
        self.audit["pages"] += batch["pages"]
        return batch["rows"]


def _rdb(text):
    rows = csv.DictReader((s for s in text.splitlines() if not s.startswith("#")), delimiter="\t")
    next(rows, None)  # NWIS field widths
    for r in rows:
        yield dict(id=r["site_no"], lat=r.get("dec_lat_va"), lon=r.get("dec_long_va"),
                   area=nwis._number(r.get("drain_area_va")), huc=r.get("huc_cd"))


def _unit(value, expected):
    unit = str(value).lower().replace("³", "3").replace("^", "").replace(" ", "")
    allowed = {"ft^3/s": {"ft3/s", "cfs"}, "L/s": {"l/s", "ls-1"},
               METRIC: {"m3/s", "m3s-1", "m3/sec", "cumecs"}}
    if unit not in allowed[expected]:
        raise ValueError(f"Expected {expected}, received {value!r}")


def _usgs_rows(page, sites):
    for series in page["value"]["timeSeries"]:
        site = series["sourceInfo"]["siteCode"][0]["value"]
        var = series["variable"]
        if site not in sites or var["variableCode"][0]["value"] != "00060":
            raise ValueError("Unexpected USGS site or parameter")
        for opt in var.get("options", {}).get("option", []):
            if opt["name"].lower() == "statistic" and opt["optionCode"] != "00003":
                raise ValueError("USGS daily mean (00003) required")
        _unit(var["unit"]["unitCode"], "ft^3/s")
        for block in series["values"]:
            for r in block["value"]:
                day = _day(r["dateTime"], US)
                value = r["value"]
                if str(value) == str(var.get("noDataValue", -999999)):
                    value = None
                yield [site, day, value, r.get("qualifiers") or []]


def _hub_rows(page, site):
    for r in page["data"]:
        day = _day(r["date_obs_elab"], EU)
        if r["grandeur_hydro_elab"] != "QmnJ" or r.get("code_station", r.get("code_entite")) != site:
            raise ValueError("Unexpected Hub'Eau station or daily variable")
        _unit(r.get("unite_obs_elab", "L/s"), "L/s")
        yield [site, day, r["resultat_obs_elab"], [r.get("qualification_obs_elab")]]


def _ea_measures(page):
    for r in page["items"]:
        if (str(r["parameter"]).lower() != "flow" or int(r["period"]) != 86400
                or str(r["valueType"]).lower() != "mean"):
            raise ValueError("Expected UK EA daily mean flow")
        _unit(r["unitName"], METRIC)
        station = r.get("station") or {}
        if isinstance(station, str):
            station = {"@id": station}
        code = r.get("stationReference") or station.get("stationReference") or station["@id"].split("/")[-1]
        yield dict(id=str(code), measure=r["@id"], lat=r.get("lat", station.get("lat")),
                   lon=r.get("long", station.get("long")))


def _ea_rows(page, station):
    for r in page["items"]:
        day = _day(r.get("date", r.get("dateTime")), EU)
        measure = r.get("measure", station["measure"])
        if isinstance(measure, dict):
            measure = measure["@id"]
        if measure.split("/")[-1] != station["measure"].split("/")[-1]:
            raise ValueError("Unexpected UK EA measure")
        _unit(r.get("unitName", METRIC), METRIC)
        yield [station["id"], day, r["value"], [r.get("quality")]]


def _inventory(downloads, source, limit):
    sites = {}
    if source in HUC:
        for huc in HUC[source]:
            params = dict(US_DATES, format="rdb", huc=huc, siteType="ST", siteOutput="expanded",
                          hasDataTypeCd="dv", agencyCd="USGS", parameterCd="00060")
            for r in downloads.fetch("sites_" + huc, NWIS + "/site/", params, _rdb):
                if r["huc"] and r["huc"][:2] != huc:
                    raise ValueError("USGS station outside requested HUC")
                if r["area"] is not None:
                    r["area"] *= 2.589988110336  # mi^2 to km^2
                sites[r["id"]] = r
            if limit and len(sites) >= limit:
                break
    elif source == "hubeau":
        def stations(page):
            for r in page["data"]:
                yield dict(id=r["code_station"], lat=r.get("latitude_station"),
                           lon=r.get("longitude_station"))
        for r in downloads.fetch("sites", HUB + "/referentiel/stations",
                                 dict(size=2000), stations, limit):
            sites[r["id"]] = r
    else:
        params = dict(parameter="flow", period=86400, valueType="mean", _limit=1000)
        for r in downloads.fetch("sites", EA + "/id/measures", params, _ea_measures, limit):
            sites.setdefault(r["id"], r)
    return {k: sites[k] for k in sorted(sites)[:limit]}


def _daily(downloads, source, sites):
    ids = list(sites)
    size = 10 if source in HUC else 1
    for i in range(0, len(ids), size):
        group = ids[i:i + size]
        site = group[0]
        if source in HUC:
            params = dict(US_DATES, format="json", sites=",".join(group),
                          parameterCd="00060", statCd="00003")
            url = NWIS + "/dv/"
            parse = partial(_usgs_rows, sites=group)
        elif source == "hubeau":
            params = dict(FR_DATES, grandeur_hydro_elab="QmnJ", code_entite=site, size=2000)
            url = HUB + "/obs_elab"
            parse = partial(_hub_rows, site=site)
        else:
            measure_id = sites[site]["measure"].split("/")[-1]
            params = dict(UK_DATES, _limit=2000)
            url = f"{EA}/id/measures/{measure_id}/readings"
            parse = partial(_ea_rows, station=sites[site])
        yield from downloads.fetch(f"daily_{i:06}", url, params, parse)


def _downstream(downloads, sites, ids):
    records = {}
    for site in ids:
        url = f"{nwis.NLDI}/USGS-{site}/navigation/DM/nwissite"
        def parse(page):
            yield dict(status=page.get("status", "ok"),
                       downstream=[f["properties"]["identifier"].removeprefix("USGS-")
                                   for f in page["features"]])
        results = downloads.fetch("routes_" + site, url, dict(f="json", distance=1000), parse)
        records[site] = dict(status=results[0]["status"], drainage_area=sites[site]["area"],
                             downstream=[s for r in results for s in r["downstream"]])
    stats = nwis.extract_immediate_downstream_edges(ids, records)
    if not stats["n_nldi_indexed"]:
        raise ValueError("USGS NLDI returned no indexed gauges")
    return stats.pop("edges"), stats


class _ZenodoZip:
    """Seek through the ZIP directory and selected members using HTTP ranges."""

    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def read(self, size=-1):
        stop = self.size if size < 0 else min(self.size, self.pos + size)
        if stop <= self.pos:
            return b""
        headers = {"Range": f"bytes={self.pos}-{stop - 1}", "Accept-Encoding": "identity"}
        with _zenodo_get(self.url, headers=headers, stream=True) as response:
            if response.status_code != 206:
                raise ValueError("Zenodo does not support selective retrieval of this archive")
            self.pos = stop
            return response.content


def _member_kind(name, remote):
    stem = Path(name).stem.lower()
    if not name.lower().endswith(".csv"):
        return None
    if stem == "estreams_catchments_hierarchy":
        return "hierarchy"
    if stem in ("estreams_gauging_stations", "estreams_catchments", "estreams_gauge_attributes"):
        return "stations"
    years = [int(y) for y in re.findall(r"(?<![A-Za-z0-9])((?:19|20)\d{2})(?:\d{4})?(?!\d)", name)]
    if years and (min(years) > 2015 or max(years) < 2012):
        return None
    if remote and (not years or max(years) > 2015):
        return None
    if re.search(r"discharge|streamflow|qobs", name, re.I):
        return "discharge"


def _relative_member(name):
    # Accept ZIP or Windows separators on either host. Keep year directories intact.
    path = PureWindowsPath(name)
    if path.anchor or ".." in path.parts:
        raise ValueError(f"Unsafe Zenodo member path: {name}")
    return path.as_posix()


def _discharge_header(name, header):
    header = header.decode("utf-8-sig")
    sep = ";" if ";" in header else ","
    columns = next(csv.reader([header], delimiter=sep))
    if columns[0].lower() not in ("date", "time", "datetime", "timestamp"):
        raise ValueError(f"{name}: expected date as the first column")
    return sep, columns


def _discharge_part(stream, sep=None):
    """Read through the separator or end of this line, without looking ahead."""
    data = bytearray()
    while char := stream.read(1):
        data += char
        if char == sep or char == b"\n":
            break
    return data


def _discharge_lines(stream, sep, long):
    """Inspect the date before consuming the observation, including during staging."""
    delimiter = sep.encode()
    while prefix := _discharge_part(stream, delimiter):
        if not prefix.strip():
            continue
        day = prefix.strip(b' "\r\n')[:10].decode()
        if day > EU[2]:
            if long:
                raise ValueError("Refusing mixed-year long-format EStreams file containing post-2015 observations")
            if isinstance(stream, zipfile.ZipExtFile):
                raise ValueError("EStreams ZIP member contains post-2015 observations")
            break  # chronologically ordered wide series
        if not prefix.endswith(delimiter):
            raise ValueError("Missing EStreams discharge fields after date")
        if day < EU[0]:
            _discharge_part(stream)
            continue
        yield _day(day, EU), prefix + _discharge_part(stream)


def _stage_zenodo(downloads):
    """Pull only static catalogues and independently addressable development files."""
    root = downloads.root
    checkpoint = root / "zenodo_members.json"
    if downloads.resume and checkpoint.is_file():
        members = receipts.load(checkpoint)
        if (members and len(set(members)) == len(members)
                and all((root / _relative_member(name)).is_file() for name in members)):
            downloads.audit["resumed_batches"] += 1
            downloads.audit["batches"] += 1
            return
    files = downloads.fetch("zenodo", ZENODO, {}, lambda page: page["files"])
    members = []

    def stage(name, kind, stream):
        relative = _relative_member(name)
        path = root / relative
        if relative in members:
            raise ValueError(f"Duplicate Zenodo member path: {relative}")
        members.append(relative)
        if downloads.resume and path.is_file():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with part.open("wb") as target:
            if kind == "discharge":
                header = _discharge_part(stream)
                sep, columns = _discharge_header(name, header)
                target.write(header)
                for _, line in _discharge_lines(stream, sep, "basin_id" in columns):
                    target.write(line)
            else:
                target.writelines(stream)
        part.replace(path)

    for file in files:
        name = file["key"]
        url = file["links"].get("content") or file["links"]["self"]
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(_ZenodoZip(url, int(file["size"]))) as archive:
                for member in archive.namelist():
                    kind = _member_kind(member, remote=True)
                    if kind:
                        with archive.open(member) as stream:
                            stage(member, kind, stream)
        elif kind := _member_kind(name, remote=True):
            with _zenodo_get(url, stream=True) as response:
                response.raise_for_status()
                response.raw.decode_content = True
                stage(name, kind, response.raw)
    receipts.write(checkpoint, members)


def _members(root, kinds):
    for path in sorted(root.rglob("*.csv")):
        if _member_kind(path.relative_to(root).as_posix(), remote=False) in kinds:
            with path.open("rb", buffering=0) as stream:
                yield path.relative_to(root).as_posix(), stream
    for path in sorted(root.glob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            for name in sorted(archive.namelist()):
                if _member_kind(name, remote=True) in kinds:
                    with archive.open(name) as stream:
                        yield name, stream


def _field(row, *names):
    return next((row[n] for n in names if row.get(n)), None)


def _station_id(provider, site):
    """Use one provider namespace even for a previously qualified gauge ID."""
    return f"{provider}::{str(site).rsplit(':', 1)[-1]}"


def _hierarchy(root, limit):
    sites, edges, hierarchy = {}, set(), False
    for name, stream in _members(root, {"hierarchy", "stations"}):
        header = stream.readline().decode("utf-8-sig")
        sep = ";" if ";" in header else ","
        columns = [key.lower().strip() for key in next(csv.reader([header], delimiter=sep))]
        for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8"), columns, delimiter=sep):
            site = row["basin_id"]
            fields = sites.setdefault(site, {"id": site})
            provider = _field(row, "country_code", "country", "provider") or site[:2]
            prefix = {"FR": "hubeau", "GB": "ukea", "UK": "ukea"}.get(provider.upper())
            values = dict(lat=nwis._number(_field(row, "lat", "latitude")),
                          lon=nwis._number(_field(row, "lon", "longitude")),
                          area=nwis._number(_field(row, "area", "area_official", "area_estreams",
                                                 "drainage_area_km2")),
                          reach_id=_field(row, "reach_id", "hydroriv_id", "hyriv_id"),
                          alias=_station_id(prefix, row["gauge_id"]) if prefix and row.get("gauge_id") else None)
            fields.update({k: v for k, v in values.items() if v is not None})
            if "hierarchy" not in name.lower():
                continue
            hierarchy = True
            downstream = ("downstream_id", "downstream_basin_id", "basin_id_down", "downstream",
                          "downstream_basins", "nextdownid")
            upstream = ("upstream_id", "upstream_basin_id", "basin_id_up", "upstream",
                        "upstream_basins", "upstream_basin_ids")
            if not set(row).intersection((*upstream, *downstream)):
                raise ValueError("EStreams hierarchy has no recognized basin relations")
            for keys in (upstream, downstream):
                for other in re.findall(r"[\w-]+", _field(row, *keys) or ""):
                    if other not in {site, "0", "-1", "NA", "nan", "None"}:
                        edges.add((other, site) if keys == upstream else (site, other))
    if not hierarchy:
        raise ValueError("Missing EStreams catchment hierarchy")
    return {k: sites[k] for k in sorted(sites)[:limit]}, edges


def _estreams_rows(root, sites):
    found = False
    for name, stream in _members(root, {"discharge"}):
        found = True
        sep, columns = _discharge_header(name, _discharge_part(stream))
        long = "basin_id" in columns
        if long:
            gauge = columns.index("basin_id")
            flow = next(columns.index(k) for k in ("discharge", "streamflow", "qobs") if k in columns)
        else:
            selected = [(i, s) for i, s in enumerate(columns) if s in sites]
        for day, line in _discharge_lines(stream, sep, long):
            row = next(csv.reader([line.decode()], delimiter=sep))
            if long:
                if row[gauge] in sites:
                    if "unit" in columns:
                        _unit(row[columns.index("unit")], METRIC)
                    yield row[gauge], day, row[flow], []
            else:
                for i, site in selected:
                    yield site, day, row[i], []
    if not found:
        raise ValueError("EStreams excluded: no cutoff-qualified discharge members in the catalogue. "
                         "Stage provider discharge CSVs under <data-root>/estreams/")


def _estreams(downloads, limit):
    root = downloads.root
    if (root / "zenodo.json.gz").is_file() or (
            not any(root.rglob("estreams_catchments_hierarchy.csv")) and not any(root.glob("*.zip"))):
        _stage_zenodo(downloads)
    sites, edges = _hierarchy(root, limit)
    return sites, edges, _estreams_rows(root, sites)


def _calendar(rows, sites, calendar, factor):
    """Resolve duplicate USGS site-days by the Phase 2B/2C quality tier and median."""
    dates = pd.date_range(calendar[0], calendar[2])
    offset = {s: i for i, s in enumerate(dates.strftime("%Y-%m-%d"))}
    index = {s: i for i, s in enumerate(sites)}
    y = np.full((len(dates), len(sites)), np.nan)
    returned = np.zeros_like(y, dtype=bool)
    tier = np.full(y.shape, -1, dtype=np.int8)
    quality = np.zeros(y.shape, dtype="S1") if calendar == US else None
    clean = np.zeros_like(returned)
    ties, duplicates = {}, 0
    for site, stamp, value, qualifiers in rows:
        key = offset[_day(stamp, calendar)], index[site]
        if returned[key]:
            duplicates += 1
        returned[key] = True
        value = nwis._number(value)
        if value is None or value < 0:
            continue
        flags = {str(q).upper() for q in qualifiers}
        approved = "A" in flags
        good = approved and not flags.intersection({"ICE", "E", "ESTIMATED"})
        rank = 2 if good and "BACKWATER" not in flags else int(approved)
        if quality is not None and rank >= tier[key] and (approved or "P" in flags):
            quality[key] = b"A" if approved else b"P"
        if rank > tier[key]:
            tier[key], y[key], clean[key] = rank, value, good
            ties.pop(key, None)
        elif rank == tier[key]:
            ties.setdefault(key, [y[key]]).append(value)
            clean[key] &= good
    for key, values in ties.items():
        y[key] = np.median(values)
    y *= factor
    cut = dates.get_loc(calendar[1])
    keep = base.eligible(y[:cut], .70)
    audit = dict(candidate_sites=len(sites), expected_site_days=y.size,
                 returned_site_days=int(returned.sum()), missing_site_days=int((~returned).sum()),
                 complete_calendars=int(returned.all(axis=0).sum()), duplicate_rows=duplicates,
                 eligible_sites=int(keep.sum()))
    return dates, cut, y, quality, clean, returned, keep, audit


def _known_gauges(root, current):
    """Load prior static registries only. No discharge series or evaluation labels."""
    for panel in ("lamah_ce_L0_q", "lamah_ce_L0_q_aspub", "lamah_ce_L0_q_qc_strict",
                  PANELS["hubeau"], PANELS["ukea"], PANELS["estreams"]):
        path = root / panel / "meta.npz"
        if panel == current or not path.is_file():
            continue
        with np.load(path, allow_pickle=False) as meta:
            ids = meta["site_ids"].tolist()
            coords = meta["coords"] if "coords" in meta else [(None, None)] * len(ids)
            fields = json.loads(meta["metadata_json"].item())
            areas = fields.get("drainage_area_km2", [None] * len(ids))
            reaches = fields.get("reach_ids", [None] * len(ids))
            providers = fields.get("provider_ids", [None] * len(ids))
            for s, (lat, lon), area, reach, alias in zip(ids, coords, areas, reaches, providers, strict=True):
                sid = _station_id(panel.split("_")[0], s)
                yield dict(station_id=sid, lat=lat, lon=lon, drainage_area_km2=area,
                           reach_id=reach, alias_component=alias, physical_alias_component=sid,
                           panel=panel)


def _deduplicate(args, sites, ids):
    source = args.source
    current = []
    for site in ids:
        row = sites[site]
        sid = _station_id(source, site)
        current.append(dict(station_id=sid, lat=row.get("lat"), lon=row.get("lon"),
                            reach_id=row.get("reach_id"), drainage_area_km2=row.get("area"),
                            alias_component=row.get("alias"), physical_alias_component=sid,
                            panel=PANELS[source]))
    prior = list(_known_gauges(args.splits_root, PANELS[source]))
    all_rows = prior + current
    walk = exposure_ledger.AliasCrosswalk(all_rows, max_km=1.0, max_area_rel_diff=.05)
    confirmed = walk.physical_components
    candidates = walk.spatial_block_components
    # Flag spatial blocks spanning multiple physical gauges without merging them.
    block_gauges = defaultdict(set)
    for sid, block in candidates.items():
        block_gauges[block].add(confirmed[sid])
    lama = {candidates[r["station_id"]] for r in prior if r["panel"].startswith("lamah")}
    aliases, overlaps, retained, proximity = {}, [], [], []
    seen = {confirmed[r["station_id"]]: r["station_id"] for r in prior}
    for site, row in zip(ids, current, strict=True):
        sid = row["station_id"]
        if candidates[sid] in lama:
            overlaps.append(sid)
        component = confirmed[sid]
        if component in seen:
            aliases[sid] = seen[component]
        else:
            seen[component] = sid
            retained.append(site)
            if len(block_gauges[candidates[sid]]) > 1:
                proximity.append(sid)
    if not retained:
        raise ValueError("All eligible gauges are already present under another provider")
    return retained, dict(aliases=aliases, lamah_overlap_ids=overlaps, proximity_candidates=proximity,
                          lamah_registry_available=bool(lama), candidate_components=candidates)


def _usgs_ogc_acquire(args, downloads):
    """Acquire multi-HUC USGS daily discharge via the audited Phase 2B OGC API client."""
    context = nwis._ssl_context()
    root = downloads.root
    sites = {}
    train_end = "2021-12-31"
    for huc in HUC[args.source]:
        huc_root = root / f"huc_{huc}"
        locations, ts_meta = nwis._metadata(huc_root, huc, context)
        by_id = {loc["id"]: loc for loc in locations}
        cohort = nwis.select_cutoff_cohort(locations, ts_meta, US[0], train_end)
        for ogc_id in cohort:
            loc = by_id[ogc_id]
            site_no = ogc_id.removeprefix("USGS-")
            area = nwis._number(loc.get("drainage_area"))
            if area is not None:
                area *= 2.589988110336  # mi^2 to km^2
            sites[site_no] = dict(id=site_no, ogc_id=ogc_id, lat=loc.get("lat"),
                                  lon=loc.get("lon"), area=area, huc=loc.get("hydrologic_unit_code"))
        if args.max_sites and len(sites) >= args.max_sites:
            break
    sites = {k: sites[k] for k in sorted(sites)[:args.max_sites]}
    if not sites:
        raise ValueError(f"{args.source}: no gauges in OGC cutoff cohort")

    def daily_query(ogc_id):
        return dict(f="json", limit=2000, monitoring_location_id=ogc_id,
                    time=f"{US[0]}/{US[2]}", **nwis.DISCHARGE)

    page_lock = Lock()
    downloads.audit["attempts"] = 0

    @contextmanager
    def observation_pages():
        # A failed connection counts as an attempt but has no response page.
        audit = {"pages": 0, "attempts": 0}
        try:
            yield audit
        finally:
            with page_lock:
                downloads.audit["pages"] += audit["pages"]
                downloads.audit["attempts"] += audit["attempts"]

    daily_root = root / "daily_by_site"
    missing = [site["ogc_id"] for site in sites.values()
               if not args.resume or not (daily_root / f"{site['ogc_id']}.json.gz").is_file()]
    batches = [missing[i:i + 5] for i in range(0, len(missing), 5)]
    freshly_prefetched = set()
    if batches:
        def fetch_batch(chunk):
            with observation_pages() as audit:
                try:
                    grouped = nwis._daily_batch_csv(chunk, US[0], US[2], context, audit=audit)
                except nwis.CSV_TRANSPORT_ERRORS as exc:
                    if isinstance(exc, nwis.HTTPError) and exc.code != 500:
                        raise
                    return ()
            if grouped is None:
                return ()  # A validated full page requires a per-site JSON fetch.
            for ogc_id, rows in grouped.items():
                nwis._write_json(daily_root / f"{ogc_id}.json.gz",
                                 {"request": daily_query(ogc_id), "data": rows})
            return tuple(grouped)

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(fetch_batch, chunk) for chunk in batches]
            for idx, fut in enumerate(as_completed(futs), 1):
                freshly_prefetched.update(fut.result())
                if idx % 25 == 0 or idx == len(batches):
                    print(f"[{args.source}] OGC CSV batches {idx}/{len(batches)} "
                          f"cached={len(freshly_prefetched)}/{len(missing)}", flush=True)

    def fetch_site(site_no):
        ogc_id = sites[site_no]["ogc_id"]
        q = daily_query(ogc_id)
        nwis._check_daily_query(q)
        path = daily_root / f"{ogc_id}.json.gz"
        fresh = ogc_id in freshly_prefetched
        resumed = args.resume and not fresh and path.is_file()
        if fresh or resumed:
            data = nwis._cached(path, q, None)
            if not isinstance(data, list):
                raise nwis._ObservationContractError("Invalid daily cache or mismatched observation request")
        else:
            with observation_pages() as audit:
                data = nwis._daily(q, context, audit=audit)
            nwis._write_json(path, {"request": q, "data": data})
        out = []
        for record in data:
            if not isinstance(record, list) or len(record) != 5:
                raise nwis._ObservationContractError("Invalid daily observation record")
            day, val, uom, approval, quals = record
            day = nwis._observation_day(day, uom, US[0], US[2])
            flags = list(quals or [])
            if str(approval or "").upper().startswith("A"):
                flags.append("A")
            elif str(approval or "").upper().startswith("P"):
                flags.append("P")
            out.append([site_no, day, val, flags])
        return out, resumed

    all_rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for site_rows, resumed in pool.map(fetch_site, list(sites)):
            downloads.audit["batches"] += 1
            downloads.audit["resumed_batches"] += resumed
            all_rows.extend(site_rows)
    return sites, all_rows


def _downstream_ogc(args, downloads, sites, ids):
    context = nwis._ssl_context()
    root = downloads.root
    records = {}

    def fetch_nav(site_no):
        ogc_id = sites[site_no]["ogc_id"]
        q = dict(site=ogc_id, distance=1000, endpoint=nwis.NLDI)
        path = root / "nldi_by_site" / f"{ogc_id}.json.gz"
        rec = nwis._cached(path, q, None) if args.resume else None
        if rec is None:
            rec = nwis._cached(path, q, lambda: nwis._navigation(ogc_id, 1000, context, fast=True))
        else:
            downloads.audit["resumed_batches"] += 1
        downloads.audit["batches"] += 1
        return site_no, dict(status=rec.get("status", "ok"), drainage_area=sites[site_no]["area"],
                             downstream=[s.removeprefix("USGS-") for s in rec.get("downstream", [])])

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for site_no, rec in pool.map(fetch_nav, ids):
            records[site_no] = rec
    stats = nwis.extract_immediate_downstream_edges(ids, records)
    if not stats["n_nldi_indexed"]:
        raise ValueError("USGS NLDI returned no indexed gauges")
    return stats.pop("edges"), stats


def acquire(args):
    downloads = Downloads(args)
    source = args.source
    us = source in HUC
    use_ogc = us and getattr(args, "usgs_backend", "nwis") == "ogc"
    calendar = US if us else EU
    unit, factor = (("ft^3/s", .028316846592) if us else
                    ("L/s", .001) if source == "hubeau" else (METRIC, 1.))
    if source == "estreams":
        sites, edges, rows = _estreams(downloads, args.max_sites)
    elif use_ogc:
        sites, rows = _usgs_ogc_acquire(args, downloads)
        edges = []
    else:
        sites = _inventory(downloads, source, args.max_sites)
        edges, rows = [], _daily(downloads, source, sites)
    if not sites:
        raise ValueError(f"{source}: no gauges in inventory")
    dates, cut, y, quality, clean, returned, keep, audit = _calendar(rows, sites, calendar, factor)
    ids = [s for i, s in enumerate(sites) if keep[i]]
    crosswalk, topology = {}, {}
    if us:
        edges, topology = (_downstream_ogc(args, downloads, sites, ids) if use_ogc
                           else _downstream(downloads, sites, ids))
    else:
        ids, crosswalk = _deduplicate(args, sites, ids)
        # Retain reaches attached only to an alternate ID for the same gauge.
        aliases = {k.split("::", 1)[1]: v.split("::", 1)[1]
                   for k, v in crosswalk["aliases"].items() if v.startswith(source + "::")}
        edges = {(aliases.get(u, u), aliases.get(v, v)) for u, v in edges}
        edges = [(u, v) for u, v in edges if u != v]
    selected = [sites[site] for site in ids]
    full = set(sites) | {node for edge in edges for node in edge}
    graph, stats, coords = base._routing(full, edges, ids, selected, weighted=us)
    has_routing = bool(graph.nnz)
    if not has_routing:
        stats["is_dag"] = None
    topology.update(stats)
    areas = [s.get("area") for s in selected]
    index = {s: i for i, s in enumerate(sites)}
    cols = [index[s] for s in ids]
    panel = PANELS[source]
    directory = args.splits_root / panel
    directory.mkdir(parents=True, exist_ok=True)
    provider = "usgs" if us else source
    manifest = dict(panel=panel, source=provider, n_sites=len(ids), source_unit=unit,
                    converted_unit=METRIC, unit=METRIC, conversion_factor=factor,
                    variable="daily_mean_discharge", day_convention="provider calendar date",
                    ladder_id="F7_usgs_discharge" if us else "F8_eu_discharge",
                    train_date_range=[calendar[0], dates[cut - 1].date().isoformat()],
                    val_date_range=[calendar[1], calendar[2]], date_ceiling=calendar[2],
                    exposure_status="DEV_ONLY", min_train_coverage=.70,
                    sealed_payload_untouched=True, calendar_audit=audit,
                    pagination_audit=downloads.audit, topology=topology, is_dag=stats["is_dag"],
                    has_routing=has_routing, directed_controls_eligible=has_routing and stats["is_dag"],
                    routing="absent" if not has_routing else
                            "NLDI downstream mainstem" if us else "EStreams hierarchy",
                    has_drainage_area=any(a is not None for a in areas),
                    lamah_overlap_count=len(crosswalk.get("lamah_overlap_ids", [])),
                    lamah_registry_available=crosswalk.get("lamah_registry_available"),
                    aliases=len(crosswalk.get("aliases", {})))
    metadata = dict(manifest, train_start=calendar[0], train_end=manifest["train_date_range"][1],
                    val_start=calendar[1], val_end=calendar[2],
                    reach_ids=[s.get("reach_id") for s in selected],
                    provider_ids=[s.get("alias") for s in selected], crosswalk=crosswalk)
    if manifest["has_drainage_area"]:
        metadata["drainage_area_km2"] = areas
    # Keep full-calendar availability and download counts in the receipt only.
    del metadata["calendar_audit"], metadata["pagination_audit"]
    write_meta(directory / "meta.npz", graph, [_station_id(provider, s) for s in ids],
               domain="hydrology", unit=METRIC, nonnegative=True, n_test_locked=731,
               metadata=metadata, coords=coords)
    for label, block in (("train", slice(None, cut)), ("val", slice(cut, None))):
        values = y[block, cols]
        fields = {f"Y_{label}_raw": values, f"mask_{label}": np.isfinite(values),
                  f"dates_{label}_ns": dates[block].to_numpy(dtype="datetime64[ns]").view(np.int64),
                  "returned_mask": returned[block, cols]}
        if us:
            fields.update(quality_flags=quality[block, cols].astype("U1"),
                          approved_clean_mask=clean[block, cols])
        np.savez(directory / f"{label}.npz", **fields)
    manifest["sha256"] = {f"{panel}/{key}.npz": receipts.digest(directory / f"{key}.npz")
                          for key in ("meta", "train", "val")}
    path = directory / "manifest.json"
    receipts.write(path, manifest)
    path.with_suffix(".sha256").write_text(receipts.digest(path) + "\n", encoding="ascii")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, choices=PANELS)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--splits-root", type=Path, required=True)
    parser.add_argument("--max-sites", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--usgs-backend", choices=("nwis", "ogc"), default="nwis")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    if args.max_sites is not None and args.max_sites < 1:
        parser.error("--max-sites must be positive")
    manifest = acquire(args)
    print(f"{manifest['panel']}: {manifest['n_sites']} gauges through {manifest['date_ceiling']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
