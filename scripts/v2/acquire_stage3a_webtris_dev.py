"""Crawl and materialize complete WebTRIS development levels, 2024-01-01..2024-03-03."""
from __future__ import annotations

import argparse
import csv
import gzip
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pandas as pd
import requests

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision.webtris_12week_cache import API_BASE, SCALES, select_sites
from scripts.v2 import materialize_stage3a_hpc as hpc
from sensingcompress.v2 import receipts


REPORT = f"{API_BASE}/reports/daily"
QUERY = dict(start_date="01012024", end_date="03032024", page_size=10000)
WINDOW = dict(date_start=hpc.WEBTRIS_START, date_end=hpc.WEBTRIS_END)
COLUMNS = ("Site ID", "Report Date", "Time Period Ending", "Time Interval",
           "Avg Speed", "Total Volume", "site_id")
TRANSIENT = {429, 500, 502, 503, 504}


def _publish(path, data, *, manifest=False):
    tmp = path.with_suffix(".json.tmp")
    receipts.write(tmp, data)
    tmp.replace(path)
    if manifest:
        path.with_suffix(".sha256").write_text(receipts.digest(path) + "\n", encoding="ascii")


def _next_page(header, params):
    """Check advertised filters, then reconstruct the request locally."""
    page = params["page"]
    if int(header.get("page", page)) != page:
        raise ValueError("Unexpected WebTRIS page number")
    more = False
    for link in header.get("links") or []:
        rel = link["rel"].lower()
        query = parse_qs(urlsplit(link["href"]).query, keep_blank_values=True)
        expected = dict(params)
        if rel == "nextpage":
            more = True
            expected["page"] = page + 1
        elif rel == "previouspage":
            expected["page"] = page - 1
        elif rel == "firstpage":
            expected["page"] = 1
        elif rel == "lastpage":
            expected["page"] = header["totalPages"]
        for key, values in query.items():
            key = key.lower()
            if key in expected and values != [str(expected[key])]:
                raise ValueError(f"WebTRIS pagination changed {key}")
    return more


class _Stopped(Exception):
    """Another worker failed or the crawl exhausted its budget."""


class Crawl:
    def __init__(self, args):
        self.args = args
        self.start = time.monotonic()
        self.lock = Lock()
        self.requests_made = 0
        self.ceiling = None
        self.failures = {}
        self.root = args.cache_dir
        if self.root.name != hpc.WEBTRIS_DEV:
            self.root /= hpc.WEBTRIS_DEV
        self.root.mkdir(parents=True, exist_ok=True)
        self.entries = hpc._webtris_manifest(self.root)
        self.certified = {}
        self.fetched = 0

    def elapsed(self):
        return time.monotonic() - self.start

    def _remaining(self):
        # Called under the same lock as the request reservation.
        remaining = self.args.max_wall_seconds - self.elapsed()
        if self.failures or self.ceiling:
            raise _Stopped
        if remaining <= 0:
            self.ceiling = "max_wall_seconds"
        elif self.requests_made >= self.args.max_requests:
            self.ceiling = "max_requests"
        if self.ceiling:
            raise _Stopped
        return remaining

    def _request(self, params):
        for attempt in range(5):
            if attempt:
                with self.lock:
                    delay = min(2 ** (attempt - 1), self._remaining())
                time.sleep(delay)
            with self.lock:
                timeout = min(120, self._remaining())
                self.requests_made += 1
            try:
                response = requests.get(REPORT, params=params, timeout=timeout,
                                        allow_redirects=False)
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 4:
                    raise
                continue
            status = response.status_code
            if 300 <= status < 400 or response.is_redirect:
                raise ValueError(f"Refusing WebTRIS redirect (HTTP {status})")
            if status in TRANSIENT and attempt < 4:
                continue
            if status == 204 or (status == 200 and not response.content.strip()):
                return [], False
            if status != 200:
                raise requests.HTTPError(f"WebTRIS HTTP {status}")
            data = response.json()
            rows = data["Rows"]
            if not isinstance(rows, list):
                raise ValueError("Invalid WebTRIS Rows")
            more = _next_page(data.get("Header", {}), params)
            if more and not rows:
                raise ValueError("Empty WebTRIS page with a next page")
            return rows, more

    def _fetch(self, site, path):
        tmp = path.with_suffix(".gz.tmp")
        empty = True
        try:
            with gzip.open(tmp, "wt", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(COLUMNS)
                for page in count(1):
                    rows, more = self._request(dict(QUERY, sites=site, page=page))
                    for row in rows:
                        day = str(row["Report Date"])[:10]
                        if day not in hpc.WEBTRIS_DAYS:
                            raise ValueError(f"WebTRIS date {day} outside development window")
                        if str(row.get("Site ID", site)) != site:
                            raise ValueError("WebTRIS report site mismatch")
                        writer.writerow((site, day, row.get("Time Period Ending"),
                                         row["Time Interval"], row.get("Avg Speed"),
                                         row["Total Volume"], site))
                        empty = False
                    if not more:
                        break
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return dict(**WINDOW, sealed_windows_excluded=True, empty_site=empty,
                    sha256=receipts.digest(path))

    def _save(self):
        _publish(self.root / "partition_manifest.json", {"files": self.entries})

    def _worker(self, pending):
        while True:
            with self.lock:
                if self.ceiling or self.failures:
                    return
                item = next(pending, None)
            if item is None:
                return
            site, path = item
            try:
                entry = self._fetch(site, path)
            except _Stopped:
                return
            except (OSError, ValueError, KeyError, TypeError, requests.RequestException) as exc:
                with self.lock:
                    self.failures[site] = str(exc)
                print(f"WebTRIS site {site} failed: {exc}", file=sys.stderr, flush=True)
                return
            with self.lock:
                self.entries[path.name] = self.certified[site] = entry
                self.fetched += 1
                if self.fetched % 100 == 0:
                    self._save()

    def acquire(self, sites):
        files = {s: self.root / f"site_{s}_{hpc.WEBTRIS_DEV}.csv.gz" for s in sites.site_id}
        if not files or len(files) != len(sites):
            raise ValueError("Expected a nonempty WebTRIS inventory with distinct site IDs")
        missing = []
        for site, path in files.items():
            if site in self.certified:
                continue
            entry = self.entries.get(path.name)
            if (self.args.resume and isinstance(entry, dict) and entry.get("sha256")
                    and entry.get("sealed_windows_excluded") is True
                    and all(entry.get(k) == v for k, v in WINDOW.items()) and path.is_file()):
                # _webtris_window verifies the compressed digests before any inflation.
                self.certified[site] = entry
            else:
                missing.append((site, path))
        pending = iter(missing)
        try:
            with ThreadPoolExecutor(max_workers=self.args.workers) as pool:
                workers = [pool.submit(self._worker, pending)
                           for _ in range(min(len(missing), self.args.workers))]
                for worker in workers:
                    worker.result()
        finally:
            with self.lock:
                self._save()
        # A last permitted request can finish a level. A late response can only
        # populate the cache for a subsequent resume.
        if not self.ceiling and not self.failures and self.elapsed() >= self.args.max_wall_seconds:
            self.ceiling = "max_wall_seconds"
        if self.ceiling or self.failures or not files.keys() <= self.certified.keys():
            return None
        return files

    def counts(self, sites):
        return dict(certified_sites=len(sites),
                    empty_sites=sum(self.certified[s].get("empty_site", False) for s in sites),
                    failed_sites=len(self.failures))


def _materialize(args, level, sites, files, audit, manifest):
    panel = SCALES[level].scale_id
    out = args.out_root
    values = hpc._webtris_window(files, list(files), hpc._calendar("webtris")[0])
    if np.any(values < 0):
        raise ValueError("Negative raw WebTRIS volume")
    info = hpc._panel(
        out, panel, "webtris", values, sites.site_id,
        sites[["latitude", "longitude"]].to_numpy(float),
        lambda train, idx, inventory: hpc._webtris_graph(inventory.iloc[idx]), graph_args=(sites,),
        domain="traffic", unit="veh/15min", ladder_id="F2_webtris_volume",
        parent_group="webtris", variable="vehicle_count", verify=args.verify_invariance,
        input_source="bounded development-only API crawl 2024-01-01..2024-03-03",
        restored_from_log1p=False, level=level, is_l2_derived_thinning=False, crawl_audit=audit)
    hashes = {f"{panel}/{name}": receipts.digest(out / panel / name)
              for name in ("meta.npz", "train.npz", "val.npz")}
    _publish(out / panel / "manifest.json", dict(info, sha256=hashes), manifest=True)
    manifest["panels"][panel] = info
    manifest["sha256"].update(hashes)
    _publish(out / "manifest.json", {"sha256": manifest["sha256"]})
    _publish(out / "stage3a_hpc_manifest.json", manifest, manifest=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sites-csv", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--levels", default="L0,L1,L2", help="Comma-separated levels in crawl order")
    parser.add_argument("--max-requests", type=int, required=True)
    parser.add_argument("--max-wall-seconds", type=float, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--allow-ceiling-stop", action="store_true")
    parser.add_argument("--verify-invariance", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv)
    levels = [s.strip() for s in args.levels.split(",")]
    if not set(levels) <= SCALES.keys() or len(set(levels)) != len(levels):
        parser.error("--levels must list distinct levels from L0,L1,L2")
    if (args.workers < 1 or args.max_requests < 0 or not math.isfinite(args.max_wall_seconds)
            or args.max_wall_seconds < 0):
        parser.error("Expected positive workers and finite nonnegative crawl limits")
    if args.sites_csv.suffix.lower() != ".csv":
        parser.error("--sites-csv must be a plain CSV inventory")
    out = args.out_root
    out.mkdir(parents=True, exist_ok=True)
    path = out / "stage3a_hpc_manifest.json"
    if (out / "manifest.json").exists() and not path.exists():
        parser.error("Choose a dedicated Stage 3A directory to preserve existing splits")
    manifest = receipts.load(path) if path.exists() else dict(
        panels={}, sha256={}, sealed_windows_untouched=True)
    crawl = Crawl(args)
    completed = []
    try:
        inventory = pd.read_csv(args.sites_csv, dtype={"site_id": str})
        for level in levels:
            sites = select_sites(inventory, level)
            files = crawl.acquire(sites)
            if files is None:
                break
            audit = dict(**WINDOW, selected_sites=len(sites), **crawl.counts(files))
            _materialize(args, level, sites, files, audit, manifest)
            completed.append(level)
    finally:
        receipt = dict(**WINDOW, max_wall_seconds=args.max_wall_seconds,
                       max_requests=args.max_requests, workers=args.workers,
                       elapsed_wall_seconds=crawl.elapsed(), requests_made=crawl.requests_made,
                       **crawl.counts(crawl.certified), failures=crawl.failures,
                       completed_levels=completed, deferred_levels=levels[len(completed):],
                       ceiling_reached_reason=crawl.ceiling)
        _publish(out / "webtris_crawl_receipt.json", receipt)
    if completed == levels:
        return 0
    if crawl.ceiling and not crawl.failures and (completed or args.allow_ceiling_stop):
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
