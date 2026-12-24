"""Acquire USGS daily discharge and NLDI downstream-mainstem links for a training cohort.

Run on the acquisition host. Re-run with the same arguments to resume, or use
--audit-only to reconstruct the summaries exclusively from matching local caches.
"""
import argparse
import ast
import csv
import gzip
import hashlib
import io
import json
import math
import os
import ssl
import time
import urllib.request
import zlib
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import Request
from urllib.response import addinfourl

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

OGC = "https://api.waterdata.usgs.gov/ogcapi/v0/collections"
NLDI = "https://api.water.usgs.gov/nldi/linked-data/nwissite"
DISCHARGE = {"parameter_code": "00060", "statistic_id": "00003"}
DEV_END = "2022-12-31"
CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"
urlopen = None  # Optional single-response transport used by the offline acquisition tests.


def _ssl_context():
    ca = os.environ.get("SSL_CERT_FILE")
    if not ca and Path(CA_BUNDLE).is_file():
        ca = CA_BUNDLE
    return ssl.create_default_context(cafile=ca)


class _ObservationRedirect(ValueError):
    """An observation request must never be retried via a different URL."""


class _GuardedRedirectHandler(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        url = urlsplit(req.full_url)
        if "/collections/daily/" in url.path or "time" in parse_qs(url.query, keep_blank_values=True):
            fp.close()
            raise _ObservationRedirect("Refusing OGC redirect that alters host or requested observation filters")
        return super().http_error_302(req, fp, code, msg, headers)

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def _get_bytes(url, context, *, fallback_on_500=False):
    headers = {"User-Agent": "sensing-compressibility/2.0", "Accept-Encoding": "gzip"}
    api_key = os.environ.get("API_USGS_PAT")
    if api_key:
        headers["X-Api-Key"] = api_key
    request = Request(url, headers=headers)
    https = urllib.request.HTTPSHandler(context=context)
    if urlopen is not None:
        # Keep injected streams below urllib's status and redirect processing.
        def open_once(req):
            stream = urlopen(req, timeout=req.timeout, context=context)
            if hasattr(stream, "code"):
                return stream
            response = addinfourl(stream, getattr(stream, "headers", {}), req.full_url,
                                  getattr(stream, "status", 200))
            response.msg = ""
            return response

        https.https_open = open_once
    opener = urllib.request.build_opener(https, _GuardedRedirectHandler())
    for attempt in range(7):
        delay = 2 ** attempt
        try:
            with opener.open(request, timeout=60) as response:
                raw = response.read()
                enc = (getattr(response, "headers", None) or {}).get("Content-Encoding", "")
                if enc == "gzip" or raw[:2] == b"\x1f\x8b":
                    return gzip.decompress(raw)
                return raw
        except HTTPError as exc:
            transient = exc.code == 429 or 500 <= exc.code < 600
            if not transient or (exc.code == 500 and fallback_on_500) or attempt == 6:
                raise
            if exc.code == 429 and exc.headers:
                raw_after = exc.headers.get("Retry-After")
                if raw_after is not None:
                    try:
                        parsed = float(raw_after)
                        if math.isfinite(parsed) and parsed > 0:
                            delay = min(max(parsed, 1.0), 120.0)
                    except ValueError:
                        pass
        except (URLError, TimeoutError, ConnectionError, IncompleteRead, gzip.BadGzipFile, OSError):
            if attempt == 6:
                raise
        time.sleep(delay)


def _get_json(url, context, *, fallback_on_500=False):
    for attempt in range(7):
        try:
            return json.loads(_get_bytes(url, context, fallback_on_500=fallback_on_500).decode("utf-8"))
        except json.JSONDecodeError:
            if attempt == 6:
                raise
            time.sleep(2 ** attempt)


def _features(collection, query, context, *, audit=None):
    url = f"{OGC}/{collection}/items?" + urlencode(query, safe="/")
    seen = set()
    while url:
        if url in seen:
            raise ValueError(f"Repeated {collection} pagination link")
        seen.add(url)
        page = _get_json(url, context)
        if audit is not None:
            audit["pages"] += 1
        yield from page["features"]
        link = next((item["href"] for item in page.get("links", [])
                     if item["rel"] == "next"), None)
        if not link:
            break
        # A relative cursor can omit the site, basin or interval. Preserve every
        # original filter and reject a changed time range before another request.
        url = urljoin(url, link)
        params = parse_qs(urlsplit(url).query, keep_blank_values=True)
        if collection == "daily" and "time" in params and params["time"] != [query["time"]]:
            raise ValueError("Daily pagination changed the requested time window")
        missing = {k: v for k, v in query.items() if k not in params}
        if missing:
            url += ("&" if "?" in url else "?") + urlencode(missing, safe="/")


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}.part")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(part, "wt", encoding="utf-8") as stream:
        json.dump(data, stream, allow_nan=False, separators=(",", ":"), sort_keys=True)
    part.replace(path)


def _cached(path, query, fetch):
    """Bind resumable responses to the HUC, calendar or navigation distance requested."""
    if path.is_file():
        try:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                record = json.load(stream)
            if isinstance(record, dict) and record.get("request") == query:
                return record["data"]
        except (gzip.BadGzipFile, EOFError, zlib.error, ValueError, KeyError):
            pass
    if fetch is None:
        return None
    data = fetch()
    _write_json(path, {"request": query, "data": data})
    return data


def _location(feature):
    props = feature["properties"]
    keys = ("monitoring_location_number", "monitoring_location_name", "site_type_code",
            "hydrologic_unit_code", "drainage_area", "contributing_drainage_area",
            "state_name", "time_zone_abbreviation")
    coords = (feature.get("geometry") or {}).get("coordinates") or [None, None]
    return dict({k: props.get(k) for k in keys}, id=feature["id"], lon=coords[0], lat=coords[1])


def select_cutoff_cohort(locations, ts_meta, train_start, train_end):
    """Intersect streams with training overlap. No subsequent observation is required."""
    streams = {loc["id"] for loc in locations
               if loc.get("properties", loc).get("site_type_code") == "ST"}
    eligible = set()
    for feature in ts_meta:
        row = feature.get("properties", feature)
        site = row["monitoring_location_id"]
        if (site in streams and all(row.get(k) == v for k, v in DISCHARGE.items())
                and row.get("begin") and row.get("end")
                and row["begin"][:10] <= train_end and row["end"][:10] >= train_start):
            eligible.add(site)
    return sorted(eligible)


def _metadata(root, huc2, context):
    def collect(collection, filename, filters, project):
        query = dict(f="json", limit=1000, hydrologic_unit_code=huc2, **filters)

        def fetch():
            return [project(f) for f in _features(collection, query, context)]

        rows = _cached(root / filename, query, fetch if context is not None else None)
        if rows is None:
            raise ValueError(f"No usable {filename} cache for HUC {huc2}")
        return rows

    locations = collect("monitoring-locations", "monitoring_locations.json.gz",
                        {"site_type_code": "ST"}, _location)
    series = collect("time-series-metadata", "time_series_metadata.json.gz",
                     DISCHARGE, lambda f: f["properties"])
    return locations, series


def _parse_qualifiers(raw):
    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if str(x)]
        except (SyntaxError, ValueError):
            pass
    return [text]


def _daily_batch_csv(sites, start, end, context, limit=10000):
    query = dict(f="csv", limit=limit, monitoring_location_id=",".join(sites),
                 time=f"{start}/{end}", **DISCHARGE)
    url = f"{OGC}/daily/items?" + urlencode(query, safe="/,")
    text = _get_bytes(url, context).decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    if len(rows) >= limit:
        return None
    grouped = {site: [] for site in sites}
    for row in rows:
        site = row.get("monitoring_location_id")
        day = (row.get("time") or "")[:10]
        if (site not in grouped or not start <= day <= end
                or any(row.get(k, v) != v for k, v in DISCHARGE.items())):
            raise ValueError("Daily CSV batch outside requested sites, series or time window")
        val = (row.get("value") or "").strip()
        grouped[site].append([
            day, None if val == "" else val, row.get("unit_of_measure") or None,
            row.get("approval_status") or None, _parse_qualifiers(row.get("qualifier") or row.get("qualifiers")),
        ])
    return grouped


def _daily(query, context, *, audit=None):
    start, end = query["time"].split("/")
    site = query["monitoring_location_id"]
    records = []
    for feature in _features("daily", query, context, audit=audit):
        p = feature["properties"]
        day = p["time"][:10]
        if (not start <= day <= end or p.get("monitoring_location_id", site) != site
                or any(p.get(k, v) != v for k, v in DISCHARGE.items())):
            raise ValueError("Daily response outside requested site, series or time window")
        value = p["value"]
        qualifiers = p.get("qualifiers") or p.get("qualifier") or []
        records.append([day, None if value is None else str(value), p.get("unit_of_measure"),
                        p.get("approval_status"),
                        qualifiers if isinstance(qualifiers, list) else [qualifiers]])
    return records


def _navigation(site, distance, context, *, fast=False):
    url = f"{NLDI}/{site}"
    result = {"status": "not_found", "downstream": [], "distance_km": distance}
    try:
        if not fast:
            features = _get_json(url + "?f=json", context)["features"]
            if not features:
                return result
            props = features[0]["properties"]
            result.update({k: props.get(k) for k in ("comid", "reachcode", "measure", "mainstem")})
        dm = url + "/navigation/DM/nwissite?f=json&distance="
        try:
            page = _get_json(dm + str(distance), context, fallback_on_500=distance != 500)
        except HTTPError as exc:
            if exc.code not in (400, 500) or distance == 500:
                raise
            result["distance_km"] = 500
            page = _get_json(dm + "500", context)
        downstream = [f["properties"]["identifier"] for f in page["features"]]
        result.update(status="ok", downstream=downstream)
    except HTTPError as exc:
        if exc.code != 404:
            raise
    return result


def _number(value):
    try:
        x = float(value)
    except (ValueError, TypeError):
        return None
    return x if math.isfinite(x) else None


def extract_immediate_downstream_edges(cohort_ids, nldi_records):
    """Reduce DM reachability without treating GeoJSON feature order as distance.

    Records are keyed by site, with downstream IDs and optional drainage_area.
    Within a strongly connected group, discard links going against increasing
    (area, site ID). Missing areas sort last. Count each discarded back link once.
    """
    sites = sorted(set(cohort_ids))
    n = len(sites)
    index = {site: i for i, site in enumerate(sites)}
    children = []
    rank = []
    indexed = 0
    for site in sites:
        record = nldi_records.get(site, {})
        area = _number(record.get("drainage_area"))
        rank.append((area if area is not None and area > 0 else math.inf, site))
        children.append({index[v] for v in record.get("downstream", []) if v in index and v != site})
        indexed += int(record.get("comid") is not None or record.get("status") == "ok")

    def components(connection):
        rows = [i for i, targets in enumerate(children) for _ in targets]
        cols = [j for targets in children for j in targets]
        graph = csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n))
        return connected_components(graph, directed=True, connection=connection)

    _, strong = components("strong")
    broken = 0
    indegree = [0] * n
    for u, targets in enumerate(children):
        back = {v for v in targets if strong[u] == strong[v] and rank[u] > rank[v]}
        targets.difference_update(back)
        broken += len(back)
        for v in targets:
            indegree[v] += 1

    # Kahn's topological order lets us consider closer descendants before farther ones.
    queue = deque(i for i, degree in enumerate(indegree) if not degree)
    order = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in children[u]:
            indegree[v] -= 1
            if not indegree[v]:
                queue.append(v)
    if len(order) != n:
        raise ValueError("Cyclic NLDI graph after resolving co-located gauges")
    position = {u: i for i, u in enumerate(order)}
    # Bit sets include descendants reachable across multiple distance-limited queries.
    descendants = [0] * n
    edges = []
    for u in reversed(order):
        for v in sorted(children[u], key=position.get):
            if not descendants[u] & (1 << v):
                edges.append((sites[u], sites[v]))
                descendants[u] |= (1 << v) | descendants[v]
    # Removing redundant links preserves weak components, including isolated gauges.
    count, weak = components("weak")
    return dict(edges=sorted(edges), n_edges=len(edges), n_nldi_indexed=indexed,
                n_components=int(count), largest_weak_component=max(Counter(weak).values(), default=0),
                is_dag=len(order) == n, n_cycles_broken=broken)


def _site_counts(records, train_end):
    counts = [Counter(), Counter()]
    seen = [set(), set()]
    valid = [set(), set()]
    for day, value, unit, approval, qualifiers in records:
        i = int(day > train_end)
        c = counts[i]
        seen[i].add(day)
        c["rows"] += 1
        c["ft^3/s"] += unit == "ft^3/s"
        c["Approved"] += approval == "Approved"
        c["Provisional"] += approval == "Provisional"
        flags = {str(q).upper() for q in qualifiers}
        c["ICE"] += "ICE" in flags
        c["ESTIMATED"] += bool({"E", "ESTIMATED"} & flags)
        x = _number(value)
        if x is None:
            c["missing"] += 1
        else:
            valid[i].add(day)
            c["negative"] += x < 0
            c["zero"] += x == 0
    for i, c in enumerate(counts):
        c["valid_days"] = len(valid[i])
        c["reported_days"] = len(seen[i])
    return counts


def _fraction(count, total):
    return count / total if total else None


def _window(sites, index, start, end):
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    totals = Counter()
    coverage = []
    for counts in sites.values():
        totals.update(counts[index])
        if days:
            coverage.append(counts[index]["valid_days"] / days)
    fields = ("ft^3/s", "Approved", "Provisional", "ICE", "ESTIMATED", "negative", "zero", "missing")
    # Fractions describe returned rows. Calendar coverage also accounts for absent days.
    return {
        "start": start, "end": end, "n_days": days, "n_sites": len(sites),
        "n_rows": totals["rows"], "n_valid_site_days": totals["valid_days"],
        "n_absent_site_days": days * len(sites) - totals["reported_days"],
        "n_duplicate_rows": totals["rows"] - totals["reported_days"],
        "counts": {key: totals[key] for key in fields},
        "fractions": {key: _fraction(totals[key], totals["rows"]) for key in fields},
        "coverage": {**{f">={t:.2f}": sum(x >= t for x in coverage) for t in (.95, .8, .7, .5)},
                     "<0.05": sum(x < .05 for x in coverage)},
    }


def _per_site(name, cohort, worker, workers):
    results, errors = {}, {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(worker, site): site for site in cohort}
        for i, future in enumerate(as_completed(pending), 1):
            site = pending[future]
            try:
                data = future.result()
                if data is not None:
                    results[site] = data
            except (OSError, IncompleteRead, ValueError, KeyError) as exc:
                errors[site] = str(exc)
                print(f"{name} {site} failed: {exc}", flush=True)
            if i % 50 == 0 or i == len(cohort):
                print(f"{name} {i}/{len(cohort)}, cached={len(results)}, failed={len(errors)}",
                      flush=True)
    return results, errors


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--huc2", default="05")
    parser.add_argument("--train-start", default="2018-01-01")
    parser.add_argument("--train-end", default="2021-12-31")
    parser.add_argument("--val-end", "--end-date", default=DEV_END)
    parser.add_argument("--allow-unseal-locked", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--nldi-distance-km", type=int, default=1000)
    parser.add_argument("--fast-nldi", action="store_true")
    parser.add_argument("--skip-daily", action="store_true")
    parser.add_argument("--skip-nldi", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args(argv)
    for field in ("train_start", "train_end", "val_end"):
        setattr(args, field, date.fromisoformat(getattr(args, field)).isoformat())
    if args.val_end > DEV_END and not args.allow_unseal_locked:
        raise ValueError(f"Dates after {DEV_END} require --allow-unseal-locked")
    if not args.train_start <= args.train_end <= args.val_end:
        raise ValueError("Require train_start <= train_end <= val_end")
    if args.workers < 1 or args.batch_size < 1 or args.nldi_distance_km < 1:
        raise ValueError("Workers, batch size and navigation distance must be positive")
    return args


def main(argv=None):
    args = parse_args(argv)
    root = args.out_dir
    context = None if args.audit_only else _ssl_context()
    locations, series = _metadata(root, args.huc2, context)
    cohort = select_cutoff_cohort(locations, series, args.train_start, args.train_end)
    streams = {s["id"]: s for s in locations if s["site_type_code"] == "ST"}
    _write_json(root / "cutoff_cohort.json", cohort)
    print(f"HUC {args.huc2}: {len(cohort)} training gauges from {len(streams)} streams", flush=True)

    def _daily_query(site):
        return dict(f="json", limit=2500, monitoring_location_id=site,
                    time=f"{args.train_start}/{args.val_end}", **DISCHARGE)

    def daily(site):
        query = _daily_query(site)
        download = not (args.audit_only or args.skip_daily)
        data = _cached(root / "daily_by_site" / f"{site}.json.gz", query,
                       (lambda: _daily(query, context)) if download else None)
        return _site_counts(data, args.train_end) if data is not None else None

    if args.batch_size > 1 and not (args.audit_only or args.skip_daily):
        missing = [s for s in cohort if _cached(root / "daily_by_site" / f"{s}.json.gz", _daily_query(s), None) is None]
        batches = [missing[i:i + args.batch_size] for i in range(0, len(missing), args.batch_size)]
        if batches:
            print(f"daily batch CSV prefetch: {len(missing)} uncached sites in {len(batches)} batches (size={args.batch_size})",
                  flush=True)

            def _fetch_batch(chunk):
                try:
                    grouped = _daily_batch_csv(chunk, args.train_start, args.val_end, context)
                except _ObservationRedirect:
                    raise
                except (OSError, IncompleteRead, ValueError, KeyError) as exc:
                    print(f"daily batch {chunk[0]}..{chunk[-1]} fallback: {exc}", flush=True)
                    return 0
                if grouped is None:
                    return 0
                for site, rows in grouped.items():
                    _write_json(root / "daily_by_site" / f"{site}.json.gz",
                                {"request": _daily_query(site), "data": rows})
                return len(grouped)

            done_sites = 0
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                pending = [pool.submit(_fetch_batch, chunk) for chunk in batches]
                for idx, fut in enumerate(as_completed(pending), 1):
                    done_sites += fut.result()
                    if idx % 10 == 0 or idx == len(batches):
                        print(f"daily CSV batches {idx}/{len(batches)}, prefetched_sites={done_sites}/{len(missing)}",
                              flush=True)

    def nldi(site):
        query = dict(site=site, distance=args.nldi_distance_km, endpoint=NLDI)
        download = not (args.audit_only or args.skip_nldi)
        return _cached(root / "nldi_by_site" / f"{site}.json.gz", query,
                       (lambda: _navigation(site, args.nldi_distance_km, context, fast=args.fast_nldi))
                       if download else None)

    daily_stats, daily_errors = _per_site("daily", cohort, daily, args.workers)
    navigation, nav_errors = _per_site("NLDI", cohort, nldi, args.workers)
    for site, record in navigation.items():
        record["drainage_area"] = streams[site]["drainage_area"]
    topology = extract_immediate_downstream_edges(cohort, navigation)
    _write_json(root / "nldi_topology.json", topology)

    areas = [_number(streams[s]["drainage_area"]) for s in cohort]
    positive = [a for a in areas if a is not None and a > 0]
    quantiles = (0, .05, .25, .5, .75, .95, 1)
    val_start = (date.fromisoformat(args.train_end) + timedelta(days=1)).isoformat()
    audit = {
        "huc2": args.huc2, "n_st_locations": len(streams), "n_cutoff_cohort": len(cohort),
        "n_daily_downloaded": len(daily_stats), "n_daily_failed": len(daily_errors),
        "n_daily_uncached": len(cohort) - len(daily_stats) - len(daily_errors),
        "daily_errors": daily_errors,
        "train": _window(daily_stats, 0, args.train_start, args.train_end),
        "dev_val": _window(daily_stats, 1, val_start, args.val_end),
        "ft3_s_to_m3_s": 0.028316846592,
        "drainage_area": {
            "n_positive": len(positive), "available_fraction": _fraction(len(positive), len(cohort)),
            "quantiles": dict(zip(map(str, quantiles), np.quantile(positive, quantiles).tolist()))
            if positive else {},
        },
        "nldi_distance_km": args.nldi_distance_km,
        "n_nldi_cached": len(navigation), "n_nldi_failed": len(nav_errors),
        "n_nldi_uncached": len(cohort) - len(navigation) - len(nav_errors),
        "n_nldi_not_found": sum(r["status"] == "not_found" for r in navigation.values()),
        "n_distance_fallbacks": sum(r["distance_km"] != args.nldi_distance_km
                                    for r in navigation.values()),
        "nldi_errors": nav_errors, "n_nldi_indexed": topology["n_nldi_indexed"],
        "n_immediate_edges": topology["n_edges"], "is_dag": topology["is_dag"],
        "n_cycles_broken": topology["n_cycles_broken"],
        "n_weak_components": topology["n_components"],
        "largest_weak_component": topology["largest_weak_component"],
        "sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                   for name in ("cutoff_cohort.json", "nldi_topology.json")},
    }
    _write_json(root / "raw_provenance_audit.json", audit)
    if daily_errors or nav_errors:
        raise RuntimeError("Incomplete acquisition. See raw_provenance_audit.json and rerun to resume.")
    if len(cohort) >= 10 and not (args.audit_only or args.skip_nldi) and topology["n_nldi_indexed"] == 0:
        raise RuntimeError("Zero NLDI sites indexed across >=10 cohort gauges; check NLDI endpoint URL.")
    return audit


if __name__ == "__main__":
    main()
