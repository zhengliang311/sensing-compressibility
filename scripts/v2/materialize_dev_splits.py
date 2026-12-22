"""Create local development inputs and an independent provenance audit.

Only this preparation step scans the mixed-period WebTRIS reports. Reports may
arrive out of order, so discard dates outside weeks 1–9 before parsing volumes.
"""
import gzip
import hashlib
import json
from pathlib import Path
import pickle
import sys

import numpy as np
import pandas as pd

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sensingcompress.graphs import physical_distance_knn
from sensingcompress.v2.data_loading import (
    DATA, SPLITS, M25, TAMU, EPA, EPA_PROSPECTIVE, PEMS, PEMS_OBS100, fit_window,
)

# file, domain, unit, rows, nodes, training stop, validation stop, memory order
SPECS = {
    M25: ("path_b_cache_external/webtris_m25_L0_20240101_20240324.pkl",
          "traffic", "veh/15min", 8064, 735, 4032, 6048, "F"),
    TAMU: ("path_b_cache_fullscale/tamu_full2016_N1125.pkl",
           "power", "MW", 8784, 1125, 4368, 6576, "F"),
    EPA: ("path_b_cache/epa_us_multiyear_N689.pkl",
          "air", "ug/m3", 2557, 689, 1461, 1826, "F"),
    PEMS: ("path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl",
           "traffic", "veh/5min", 8064, 673, 4032, 6048, "C"),
}

# Start of training, validation and locked test, then sampling interval.
CALENDARS = {
    M25: ("2024-01-01", "2024-02-12", "2024-03-04", "15min"),
    TAMU: ("2016-01-01", "2016-07-01", "2016-10-01", "h"),
    EPA: ("2018-01-01", "2022-01-01", "2023-01-01", "D"),
    PEMS: ("2026-04-13", "2026-04-27", "2026-05-04", "5min"),
}

# Physical bounds apply to estimates. The PM2.5 monitor readings themselves
# can be negative and are retained exactly. TAMU measures load, not net flow.
VARIABLES = {
    M25: ("vehicle_count", True),
    TAMU: ("electric_load", True),
    EPA: ("pm25_concentration", True),
    EPA_PROSPECTIVE: ("pm25_concentration", True),
    PEMS: ("total_flow", True),
    PEMS_OBS100: ("total_flow", True),
}


def write_meta(path, W, site_ids, *, domain, unit, nonnegative, n_test_locked, metadata, coords=None):
    ids = np.asarray(site_ids, dtype=str)
    if ids.shape != (W.shape[0],) or len(np.unique(ids)) != len(ids):
        raise ValueError("Expected one persistent identifier per site")
    directed = W.tocsr()
    sym = directed.maximum(directed.T).tocsr()
    sym.setdiag(0)
    sym.eliminate_zeros()
    fields = {"has_coords": False} if coords is None else {"coords": coords}
    # Keep the pilot's W_phys keys as the symmetric graph.
    for name, graph in (("W_phys", sym), ("W_phys_sym", sym), ("W_phys_directed", directed)):
        for field in ("data", "indices", "indptr", "shape"):
            fields[f"{name}_{field}"] = getattr(graph, field)
    np.savez(path, **fields, site_ids=ids, domain=domain, unit=unit,
             nonnegative=bool(nonnegative), n_test_locked=n_test_locked, metadata_json=json.dumps(metadata))


def eligible_sites(site_ids, training_mask, threshold=.8):
    return np.asarray(site_ids)[training_mask.mean(axis=0) >= threshold]


def _coverage(ids, mask):
    return dict(legacy_sites=len(ids), train_ever=int(mask.any(axis=0).sum()),
                train_ge80=len(eligible_sites(ids, mask)), train_ge90=len(eligible_sites(ids, mask, .9)))


def _pems_support(dates, train, val):
    new = val[:, ~train.any(axis=0)]
    daily = train.reshape(-1, 288, train.shape[1]).any(axis=(1, 2))
    return dict(no_live_days=dates[:len(train):288][~daily].strftime("%Y-%m-%d").tolist(),
                maximum_train_uptime=float(train.mean(axis=0).max()),
                new_val_sites=int(new.any(axis=0).sum()), new_val_cells=int(new.sum()))


def _pems_observed(dates, site_ids, published, cut):
    """Align by station and timestamp, never by file row number."""
    stations = pd.Index(np.asarray(site_ids, dtype=np.int64))
    flow = np.full_like(published, np.nan)
    pct = np.full_like(flow, np.nan)
    samples = np.zeros_like(flow)
    for i in range(0, len(dates), 288):
        day = dates[i]
        if not pd.Timestamp("2026-04-13") <= day < pd.Timestamp("2026-05-04"):
            raise ValueError("PeMS day outside the development calendar")
        raw = pd.read_csv(DATA / f"pems/d04_text_station_5min_{day:%Y_%m_%d}.txt.gz",
                          header=None, usecols=[0, 1, 7, 8, 9],
                          names=["timestamp", "station", "samples", "pct", "flow"])
        j = stations.get_indexer(raw.station)
        raw = raw[j >= 0]
        j = j[j >= 0]
        t = dates[i:i + 288].strftime("%m/%d/%Y %H:%M:%S").get_indexer(raw.timestamp)
        if (t < 0).any() or np.bincount(t * len(stations) + j).max() > 1:
            raise ValueError(f"PeMS ambiguous station-time pairs on {day}")
        flow[i + t, j], pct[i + t, j], samples[i + t, j] = raw.flow, raw.pct, raw.samples
    finite = np.isfinite(flow)
    quality = finite & (samples > 0)
    keep = (pct == 100) & quality
    tiers = dict(as_published=np.isfinite(published), pct_zero=(pct == 0), pct_positive=(pct > 0),
                 positive_with_samples=(pct > 0) & quality, obs100=keep)
    audit = {}
    for name, rows in (("train", slice(None, cut)), ("val", slice(cut, None))):
        audit[name] = {tier: dict(cells=mask[rows].size, valid=int(mask[rows].sum()),
                                  fraction=float(mask[rows].mean())) for tier, mask in tiers.items()}
        same = np.isclose(flow[rows], published[rows], rtol=1e-7, atol=1e-7)
        audit[name]["flow_discrepancies"] = int((finite[rows] & ~same).sum())
        audit[name]["observed_discrepancies"] = int((keep[rows] & ~same).sum())
    audit["obs100_support"] = _pems_support(dates, keep[:cut], keep[cut:])
    return np.where(keep, flow, np.nan), audit


class _DevCache(pickle._Unpickler):
    """Skip unframed signal buffers in situ, including the auxiliary TAMU total.

    Protocol 4 carries shape before BINBYTES, protocol 5 after BYTEARRAY8.
    The physical matrices precede W_corr in all four flat dictionaries.
    """
    dispatch = pickle._Unpickler.dispatch.copy()
    # Skip each frame's size header, then stream opcodes directly. Eager
    # unframing would read the correlation payload before reaching its key.
    dispatch[pickle.FRAME[0]] = lambda self: self.read(8)
    field = None

    def __init__(self, stream, shape, stop, order, key, start=0):
        super().__init__(stream)
        self.start = start
        self.stream, self.shape, self.stop = stream, shape, stop
        self.order, self.key = order, key

    def _key(self):
        self.load_short_binunicode()
        name = self.stack[-1]
        if name == "W_corr":
            entries = self.stack[:-1]
            raise pickle._Stop(dict(zip(entries[::2], entries[1::2], strict=True)))
        if name in ("X", "X_raw", "total_load_mw", "coords"):
            self.field = name

    dispatch[pickle.SHORT_BINUNICODE[0]] = _key

    def _buffer(self, width):
        size = int.from_bytes(self.read(width), "little")
        if self.field not in ("X", "X_raw", "total_load_mw"):
            self.append(self.read(size))
            return
        t, n = self.shape
        expected = t * 8 * (1 if self.field == "total_load_mw" else n)
        if size != expected:
            raise ValueError(f"Unexpected buffer for {self.field}: {size}")
        if self.field != self.key:
            self.stream.seek(size, 1)
            buf, shape = b"", (0,)
        else:
            # Fortran order stores each sensor's entire time series together.
            columns = n if self.order == "F" else 1
            stride = n * 8 // columns
            take = (self.stop - self.start) * stride
            parts = []
            for _ in range(columns):
                self.stream.seek(self.start * stride, 1)
                parts.append(self.stream.read(take))
                self.stream.seek((t - self.stop) * stride, 1)
            buf, shape = b"".join(parts), (self.stop - self.start, n)
        if width == 4:
            if self.stack[1] == self.shape and self.stack[3] != (self.order == "F"):
                raise ValueError("Unexpected signal memory order")
            self.stack[1] = shape
        self.append(buf)

    dispatch[pickle.BINBYTES[0]] = lambda self: self._buffer(4)
    dispatch[pickle.BYTEARRAY8[0]] = lambda self: self._buffer(8)

    def find_class(self, module, name):
        if name == "_frombuffer":
            def array(buf, dtype, shape, order):
                if shape == self.shape:
                    if order != self.order:
                        raise ValueError("Unexpected signal memory order")
                    shape = (self.stop - self.start, shape[1])
                if not buf:
                    shape = (0,)
                return np.frombuffer(buf, dtype).reshape(shape, order=order)
            return array
        return super().find_class(module, name)


def _volumes(lines, site, offsets, length):
    # Reports can be paginated out of order. Inspect the date first and never
    # parse a volume outside the development calendar.
    sums = np.zeros(length)
    seen = np.zeros(length, dtype=bool)
    for line in lines:
        _, day, _, interval, rest = line.split(b",", 4)
        start = offsets.get(day[:10])
        if start is None:
            continue
        _, value, ident = rest.rsplit(b",", 2)
        if ident.strip() != site:
            raise ValueError("M25 site mismatch")
        if value:
            i = int(interval)
            if not 0 <= i < 96:
                raise ValueError("M25 interval outside 15-minute grid")
            v = float(value)
            if np.isfinite(v):
                sums[start+i] += v
                seen[start+i] = True
    sums[~seen] = np.nan
    return sums


def _webtris(sites, dates):
    raw = DATA / "webtris/raw/m25_L0/20240101_20240324"
    offsets = {d.date().isoformat().encode(): i * 96 for i, d in enumerate(dates[::96])}
    y = np.empty((len(dates), len(sites)))
    for j, site in enumerate(sites):
        with gzip.open(raw / f"site_{site}_20240101_20240324.csv.gz") as fh:
            header = next(fh).strip().split(b",")
            if header[1:4:2] != [b"Report Date", b"Time Interval"] or header[-2:] != [b"Total Volume", b"site_id"]:
                raise ValueError("Unexpected WebTRIS columns")
            y[:, j] = _volumes(fh, str(site).encode(), offsets, len(dates))
    return y


def _read_cache(scale_id, start, stop):
    path, _, _, t, n, _, end, order = SPECS[scale_id]
    if not 0 <= start < stop <= end:
        raise ValueError("Requested rows outside the development window")
    key = None if scale_id == EPA else "X_raw"
    with (DATA / path).open("rb", buffering=0) as f:
        cache = _DevCache(f, (t, n), stop, order, key, start).load()
    W = cache["W_dist" if scale_id == EPA else "W_road"]
    return cache.get(key), cache["coords"], cache["dates"][start:stop], W


def _negative_stats(values, label):
    y = np.asarray(values)
    valid = int(np.isfinite(y).sum())
    negative = int((y < 0).sum())
    return {f"{label}_valid": valid, f"{label}_negative": negative,
            f"{label}_negative_fraction": negative / valid}


def _daily_pm(year, audit, coords=None):
    if year not in range(2018, 2023):
        raise ValueError("EPA year outside the development calendar")
    raw = pd.read_pickle(DATA / f"epa/us_pm25_{year}_daily_v2.pkl")
    valid = (raw.validity_indicator == "Y") & raw.sample_duration.isin(
        ["24-HR BLK AVG", "24 HOUR", "1 HOUR"])
    keys = ["state_code", "county_code", "site_number", "date_local", "parameter_code"]
    stats = audit[str(year)] = _negative_stats(raw.arithmetic_mean, "raw")
    location = ["latitude", "longitude"] if coords is not None else []
    observations = keys + ["poc", "sample_duration", "arithmetic_mean"]
    records = raw.loc[valid, observations + location]
    del raw
    stats.update(_negative_stats(records.arithmetic_mean, "accepted"))
    # Repeated monitor values under multiple standards or event summaries
    # differ from co-located measurements with distinct POCs or readings.
    stats["repeat_monitor_value_excess"] = int(records.duplicated(subset=observations).sum())
    grouped = records.groupby(keys)
    summary = grouped.arithmetic_mean.agg(["mean", "size", "min", "max"])
    stats.update(site_day_parameter_groups=len(summary),
                 repeated_groups=int((summary["size"] > 1).sum()),
                 repeated_row_excess=len(records) - len(summary),
                 conflicting_value_groups=int((summary["min"] != summary["max"]).sum()),
                 multiple_poc_groups=int((grouped.poc.nunique() > 1).sum()))
    # Reproduce the historical average over all accepted rows, including
    # repeats. Sorted parameter codes prefer 88101 to 88502 on shared days.
    if coords is not None:
        summary[location] = grouped[location].first()
    daily = summary[["mean"] + location].rename(columns={"mean": "arithmetic_mean"})
    daily = daily.reset_index().drop_duplicates(keys[:-1])
    stats.update(site_days=len(daily), secondary_parameter_rows_removed=len(summary)-len(daily))
    stats.update(_negative_stats(daily.arithmetic_mean, "daily"))
    daily["site"] = daily.state_code + "-" + daily.county_code + "-" + daily.site_number
    if coords is not None:
        coords.append(daily.drop_duplicates("site").set_index("site")[location])
    return daily.pivot(index="date_local", columns="site", values="arithmetic_mean")


EPA_CUTOFF = 2021
EPA_THRESHOLD = .20
EPA_GRAPH = dict(k=8, sigma_km=50.)


def build_epa_cutoff(years_audit):
    """Return the training pool, frozen site coordinates and directed physical graph.

    The coordinate index fixes the cohort and column order. Keep the full training
    pool available for the historical comparison, including sites below 20%.
    """
    locations = []
    days = pd.date_range("2018-01-01", f"{EPA_CUTOFF}-12-31", freq="D")
    train = pd.concat([_daily_pm(year, years_audit, coords=locations)
                       for year in range(2018, EPA_CUTOFF + 1)]).reindex(days)
    ids = eligible_sites(train.columns, np.isfinite(train.to_numpy(dtype=float)), EPA_THRESHOLD)
    # Use the first accepted location per monitor, as in the historical graph.
    coords = pd.concat(locations)
    coords = coords.loc[~coords.index.duplicated()].loc[np.sort(ids)]
    W = physical_distance_knn(coords.latitude.to_numpy(dtype=float), coords.longitude.to_numpy(dtype=float),
                              **EPA_GRAPH, symmetrize=False)
    return train, coords, W


def _round1_clipping(train, val, W):
    """Rebuild the archived EPA layout from its frozen training settings."""
    from threadpoolctl import threadpool_limits
    from sensingcompress.v2 import placement, representation
    path = DATA.parent / "workflow/03_diagnosis/batch_001_vertical_pilot_probes/results/pilot_results.json"
    pilot = json.loads(path.read_text(encoding="utf-8"))
    settings = pilot["panels"][EPA]
    candidates = np.setdiff1d(np.arange(train.shape[1]), settings["sentinel"])
    with threadpool_limits(limits=2):
        fill, mu, scale = fit_window(train, np.isfinite(train))
        z = (fill - mu) / scale
        lap = representation.combine(representation.layers(z, W.maximum(W.T)), settings["weights"])
        cov = placement.fit_covariance(z, lap, settings["fusion"]).std
        selected = placement.a_optimal(cov * scale[:, None] * scale, candidates, max_budget=483)
    measurements = val[:, selected]
    neg = measurements[measurements < 0]
    sse = float(neg @ neg)
    archived = {r["view"]: r["mean_cells"] * r["mse"]
                for r in pilot["q4_placement_comparison"]
                if r["scale_id"] == EPA and r["placement"] == "graph_bayes_a_optimal" and r["b"] == 483}
    full = archived["full_network"]
    return dict(retained_valid=int(np.isfinite(measurements).sum()), retained_negative=len(neg),
                retained_clipping_sse=sse, full_sse=full, full_minus_unretained_sse=full-archived["unretained"],
                share_full_sse=sse/full)


def _audit_epa(audit, daily, dates, y, cut, W):
    for name, rows in (("train", slice(None, cut)), ("val", slice(cut, None))):
        summary = audit[name] = _negative_stats(y[rows], "panel")
        annual = [audit["years"][str(year)] for year in dates[rows].year.unique()]
        for field in annual[0]:
            if not field.endswith("_fraction"):
                summary[field] = sum(r[field] for r in annual)
        for label in ("raw", "accepted", "daily"):
            summary[label + "_negative_fraction"] = summary[label + "_negative"] / summary[label + "_valid"]
    train = daily.reindex(index=dates[:cut]).dropna(axis=1, how="all")
    audit["train_pool"] = dict(sites=len(train.columns), train_ge80=int((train.notna().mean() >= .8).sum()))
    audit["round1_clipping"] = _round1_clipping(y[:cut], y[cut:], W)


def materialize(scale_id, manifest, audits):
    if scale_id == EPA:
        # Freeze membership and graph before accessing either the historical
        # panel or the validation year. Only the historical comparison needs
        # the remaining columns of the daily pool.
        epa = audits["epa"] = {"years": {}}
        train, frozen, W_cutoff = build_epa_cutoff(epa["years"])
        validation_daily = _daily_pm(2022, epa["years"])
        daily = pd.concat([train, validation_daily])

    _, domain, unit, t, n, cut, stop, _ = SPECS[scale_id]
    x, sites, dates, W = _read_cache(scale_id, 0, stop)
    start, validation, locked, freq = CALENDARS[scale_id]
    expected = pd.date_range(start, locked, inclusive="left", freq=freq)
    if not dates.equals(expected) or dates[cut] != pd.Timestamp(validation):
        raise ValueError(f"{scale_id}: development calendar mismatch")
    if W.shape != (n, n) or len(sites) != n:
        raise ValueError(f"{scale_id}: physical panel mismatch")
    ids = np.asarray(sites.site_id if scale_id == M25 else sites.index, dtype=str)
    coords = None
    if scale_id != TAMU:
        coords = sites.rename(columns=str.lower)[["latitude", "longitude"]].to_numpy(dtype=float)

    if scale_id == M25:
        # Prefer the original development-only extraction to re-opening
        # mixed-period reports. Only fresh installations need that extraction.
        panel = SPLITS / M25
        if (panel / "train.npz").is_file() and (panel / "val.npz").is_file():
            with np.load(panel / "train.npz") as tr, np.load(panel / "val.npz") as va:
                y = np.vstack((tr["Y_train_raw"], va["Y_val_raw"]))
        else:
            y = _webtris(sites.site_id, dates)
        observed = np.isfinite(y)
        matches = np.isclose(y[observed], np.expm1(x[observed]), rtol=1e-8, atol=1e-7)
        if not matches.all():
            raise ValueError(f"M25 source alignment: {matches.mean():.4%} agreement")
        manifest["m25_alignment"] = dict(n_compared=len(matches), match_rate=float(matches.mean()))
        metadata = dict(source="raw site reports, duplicate finite volumes summed",
                        n_compared=int(observed[:cut].sum()), match_rate=1.0)
    elif scale_id == TAMU:
        y = x
        metadata = dict(source="synthetic grid load in MW, fixed electrical topology")
    elif scale_id == EPA:
        if not sites.index.isin(daily.columns).all():
            raise ValueError("EPA daily files do not cover the prescribed panel")
        y = daily.reindex(index=dates, columns=sites.index).to_numpy(dtype=float)
        metadata = dict(source="observed daily PM2.5, 88101 preferred over 88502")
        _audit_epa(epa, daily, dates, y, cut, W)
        shared = len(frozen.index.intersection(sites.index))
        selection = dict(cutoff_year=EPA_CUTOFF, threshold=EPA_THRESHOLD, **EPA_GRAPH)
        epa["prospective"] = dict(sites=len(frozen), shared_sites=shared,
                                  prospective_only=len(frozen)-shared, legacy_only=n-shared, **selection)
    else:
        y = np.expm1(x)
        metadata = dict(source="PeMS reported total flow including provider estimates")

    ns = dates.to_numpy(dtype="datetime64[ns]").view(np.int64)
    def write(panel_id, values, info, *, site_ids=ids, graph=W, points=coords,
              membership="historical development panel"):
        out = SPLITS / panel_id
        out.mkdir(parents=True, exist_ok=True)
        variable, nonnegative = VARIABLES[panel_id]
        write_meta(out / "meta.npz", graph, site_ids, domain=domain, unit=unit,
                   nonnegative=nonnegative, n_test_locked=t-stop, coords=points,
                   metadata=dict(info, variable=variable, membership=membership))
        train = np.isfinite(values[:cut])
        if panel_id != EPA_PROSPECTIVE:
            audits["eligibility"][panel_id] = _coverage(site_ids, train)
        np.savez(out / "train.npz", Y_train_raw=values[:cut], mask_train=train, dates_train_ns=ns[:cut])
        np.savez(out / "val.npz", Y_val_raw=values[cut:], mask_val=np.isfinite(values[cut:]),
                 dates_val_ns=ns[cut:])
        for name in ("meta.npz", "train.npz", "val.npz"):
            with (out / name).open("rb") as f:
                manifest["sha256"][f"{panel_id}/{name}"] = hashlib.file_digest(f, "sha256").hexdigest()
        print(f"{panel_id}: {len(site_ids)} nodes, {cut} training and {stop-cut} validation rows", flush=True)

    write(scale_id, y, metadata)
    if scale_id == PEMS:
        observed, audits["pems"] = _pems_observed(dates, ids, y, cut)
        write(PEMS_OBS100, observed, dict(source="PeMS finite flow, pct_observed == 100 and samples > 0"))
    elif scale_id == EPA:
        values = np.vstack((train.loc[:, frozen.index].to_numpy(dtype=float),
                            validation_daily.reindex(index=dates[cut:], columns=frozen.index).to_numpy(dtype=float)))
        write(EPA_PROSPECTIVE, values, dict(metadata, **selection), site_ids=frozen.index,
              graph=W_cutoff, points=frozen.to_numpy(dtype=float),
              membership="prospective, at least 20% observed days in 2018-2021")


if __name__ == "__main__":
    manifest = {"sha256": {}}
    audits = {"eligibility": {}}
    for panel in (M25, TAMU, PEMS, EPA):
        materialize(panel, manifest, audits)
    audit_path = SPLITS / "round2_audits.json"
    audit_path.write_text(json.dumps(audits, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with audit_path.open("rb") as f:
        manifest["round2_audits_sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
    (SPLITS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
