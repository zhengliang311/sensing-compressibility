"""Create the local development inputs once, before running the pilot.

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

from sensingcompress.v2.data_loading import DATA, SPLITS, M25, TAMU, EPA, PEMS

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


def _daily_pm(year):
    raw = pd.read_pickle(DATA / f"epa/us_pm25_{year}_daily_v2.pkl")
    valid = (raw.validity_indicator == "Y") & raw.sample_duration.isin(
        ["24-HR BLK AVG", "24 HOUR", "1 HOUR"])
    keys = ["state_code", "county_code", "site_number", "date_local", "parameter_code"]
    # Mean per parameter, then prefer 88101 when both parameters are present.
    daily = (raw.loc[valid, keys + ["arithmetic_mean"]].groupby(keys).arithmetic_mean.mean()
             .reset_index().drop_duplicates(keys[:-1]))
    daily["site"] = daily.state_code + "-" + daily.county_code + "-" + daily.site_number
    return daily.pivot(index="date_local", columns="site", values="arithmetic_mean")


def materialize(scale_id, manifest):
    _, domain, unit, t, n, cut, stop, _ = SPECS[scale_id]
    x, sites, dates, W = _read_cache(scale_id, 0, stop)
    start, validation, locked, freq = CALENDARS[scale_id]
    expected = pd.date_range(start, locked, inclusive="left", freq=freq)
    if not dates.equals(expected) or dates[cut] != pd.Timestamp(validation):
        raise ValueError(f"{scale_id}: development calendar mismatch")
    if W.shape != (n, n) or len(sites) != n:
        raise ValueError(f"{scale_id}: physical panel mismatch")
    W = W.maximum(W.T).tocsr()
    W.setdiag(0)
    W.eliminate_zeros()
    spatial = {"has_coords": False}
    if scale_id != TAMU:
        spatial = {"coords": sites.rename(columns=str.lower)[
            ["latitude", "longitude"]].to_numpy(dtype=float)}

    if scale_id == M25:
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
        daily = pd.concat([_daily_pm(year) for year in range(2018, 2023)])
        if not sites.index.isin(daily.columns).all():
            raise ValueError("EPA daily files do not cover the prescribed panel")
        y = daily.reindex(index=dates, columns=sites.index).to_numpy(dtype=float)
        metadata = dict(source="observed daily PM2.5, 88101 preferred over 88502")
    else:
        y = np.expm1(x)
        metadata = dict(source="PeMS reported total flow including provider estimates")

    out = SPLITS / scale_id
    out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "meta.npz", W_phys_data=W.data, W_phys_indices=W.indices,
             W_phys_indptr=W.indptr, W_phys_shape=W.shape, **spatial, domain=domain,
             unit=unit, nonnegative=True, n_test_locked=t-stop, metadata_json=json.dumps(metadata))
    ns = dates.to_numpy(dtype="datetime64[ns]").view(np.int64)
    np.savez(out / "train.npz", Y_train_raw=y[:cut], mask_train=np.isfinite(y[:cut]),
             dates_train_ns=ns[:cut])
    np.savez(out / "val.npz", Y_val_raw=y[cut:], mask_val=np.isfinite(y[cut:]),
             dates_val_ns=ns[cut:])
    for name in ("meta.npz", "train.npz", "val.npz"):
        with (out / name).open("rb") as f:
            manifest["sha256"][f"{scale_id}/{name}"] = hashlib.file_digest(f, "sha256").hexdigest()
    print(f"{scale_id}: {n} nodes, {cut} training and {stop-cut} validation rows", flush=True)


if __name__ == "__main__":
    manifest = {"sha256": {}}
    for panel in SPECS:
        materialize(panel, manifest)
    (SPLITS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
