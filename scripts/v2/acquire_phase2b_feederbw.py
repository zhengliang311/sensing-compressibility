"""Resume FeederBW downloads and audit raw Netze BW feeder data (CC BY 4.0).

Zenodo 17831177, Scientific Data, doi:10.1038/s41597-026-08152-9.
Use --audit-only to inspect existing inputs without contacting Zenodo.
"""
import argparse
import hashlib
import json
import os
import re
import ssl
import subprocess
import time
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

AGENT = "sensing-compressibility/2.0"
CA_BUNDLE = Path("/etc/ssl/certs/ca-certificates.crt")
METADATA = "feeder_metadata.csv"
SHARDS = "feeder_measurement_data_*.zip"
DEFAULT_DEV_CUTOFF_UTC = "2024-11-01T00:00:00"


def _ca_file():
    return os.getenv("SSL_CERT_FILE") or (str(CA_BUNDLE) if CA_BUNDLE.is_file() else None)


def _write_json(path, obj):
    part = path.with_name(path.name + ".part")
    part.write_text(json.dumps(obj, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    part.replace(path)


def _fetch_record(out_dir, record_id):
    request = Request(f"https://zenodo.org/api/records/{record_id}", headers={"User-Agent": AGENT})
    context = ssl.create_default_context(cafile=_ca_file())
    for attempt in range(6):
        try:
            with urlopen(request, timeout=60, context=context) as response:
                record = json.load(response)
            break
        except (URLError, TimeoutError, ConnectionError, IncompleteRead, json.JSONDecodeError) as exc:
            if attempt == 5 or (isinstance(exc, HTTPError) and exc.code < 500 and exc.code != 429):
                raise
            time.sleep(2 ** attempt)
    if not record.get("files"):
        raise ValueError(f"No files in Zenodo record {record_id}")
    _write_json(out_dir / "zenodo_record.json", record)
    return record


def _digest(path, algorithm):
    digest = hashlib.new(algorithm)
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_file_md5(path, expected_md5):
    """Compare a file to the bare hex digest or the Zenodo md5: checksum."""
    return _digest(path, "md5") == expected_md5.lower().removeprefix("md5:")


def _verify(path, entry):
    return (path.is_file() and path.stat().st_size == entry["size"]
            and verify_file_md5(path, entry["checksum"]))


TRANSIENT_CURL_CODES = frozenset({18, 28, 35, 52, 55, 56, 92})


def download_file(out_dir, entry, max_resume_attempts=120):
    """Return a verification receipt. Incomplete transfers keep their resumable prefix."""
    final = Path(out_dir) / entry["key"]
    part = final.with_name(final.name + ".part")
    if _verify(final, entry):
        status = "skipped"
    else:
        if not _verify(part, entry):
            # A full but invalid prefix cannot be repaired by appending bytes.
            if part.exists() and part.stat().st_size >= entry["size"]:
                part.unlink()
            ca = _ca_file()
            cmd = [
                "curl", "-C", "-", "-L", "--fail", "--retry", "8", "--retry-delay", "5",
                "--retry-all-errors", "--connect-timeout", "30",
                "--speed-limit", "1024", "--speed-time", "90", "-A", AGENT,
                "--silent", "--show-error", *(["--cacert", ca] if ca else []),
                "-o", str(part), entry["links"]["self"],
            ]
            for attempt in range(1, max(1, int(max_resume_attempts)) + 1):
                try:
                    subprocess.run(cmd, check=True)
                    break
                except subprocess.CalledProcessError as exc:
                    if exc.returncode not in TRANSIENT_CURL_CODES or attempt >= max_resume_attempts:
                        raise
                    have = part.stat().st_size if part.is_file() else 0
                    print(
                        f"{entry['key']} resume {attempt}/{max_resume_attempts} "
                        f"(rc={exc.returncode}, bytes={have}/{entry['size']})",
                        flush=True,
                    )
                    time.sleep(5)
            if not _verify(part, entry):
                raise ValueError(f"Zenodo size or MD5 mismatch for {part}")
        part.replace(final)
        status = "downloaded"
    return {"status": status, "size": entry["size"], "checksum": entry["checksum"],
            "verified": True}


def _ledger(out_dir, entries, receipts):
    ledger = dict(receipts)
    for name, entry in entries.items():
        if name in ledger:
            continue
        path = out_dir / name
        present = path.is_file()
        verified = _verify(path, entry) if present else None
        ledger[name] = {
            "status": ("verified" if verified else "mismatch") if present else "missing",
            "verified": verified, "size": path.stat().st_size if present else None,
            "expected_size": entry["size"], "checksum": entry["checksum"],
        }
    # An offline audit can also be run on files copied without the Zenodo record.
    for path in out_dir.iterdir():
        if path.is_file() and path.name not in ledger and path.name not in {
            "zenodo_record.json", "raw_provenance_audit.json"
        } and not path.name.endswith(".part"):
            ledger[path.name] = {
                "status": "no_record", "verified": None, "size": path.stat().st_size,
            }
    return ledger


def _metadata(path):
    frame = pd.read_csv(path, sep=None, engine="python", dtype=str)
    groups, technologies = {}, {}
    for name, series in frame.items():
        label = name.lower()
        if re.search(r"substation|station|transformer|grid|weather|region|location|postal|"
                     r"zip|district|coord|latitude|longitude|\b(lat|lon)\b|group|municipal", label):
            sizes = series.value_counts()
            groups[name] = {"n_unique": len(sizes), "n_shared_ids": int((sizes > 1).sum()),
                            "n_feeders_sharing_id": int(sizes[sizes > 1].sum())}
        if re.search(r"pv|photovoltaic|heat.?pump|battery|batteries|storage|charging|electric.?veh|"
                     r"(?<![a-z])(hp|ev|bess)s?(?![a-z])", label):
            values = pd.to_numeric(series.dropna(), errors="coerce").dropna()
            if len(values):
                technologies[name] = {
                    "n_numeric": len(values), "n_positive": int((values > 0).sum()),
                    "min": float(values.min()), "median": float(values.median()),
                    "mean": float(values.mean()), "max": float(values.max()),
                }
            else:
                technologies[name] = {"counts": series.value_counts().head(10).to_dict()}
    return {
        "sha256": _digest(path, "sha256"), "n_rows": len(frame), "columns": list(frame),
        "non_null_rates": frame.notna().mean().to_dict() if len(frame) else {},
        "grouping_columns": groups, "technology_stats": technologies,
    }


def _channel(names, *patterns):
    for pattern in patterns:
        for name in names:
            if re.fullmatch(pattern, re.sub("[^a-z0-9]", "", name.lower())):
                return name
    return None


def _naive_utc(value):
    """Treat offset-free timestamps as UTC and convert aware instants to UTC."""
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _sample(member, stream, dev_cutoff_utc=DEFAULT_DEV_CUTOFF_UTC):
    import pyarrow as pa
    import pyarrow.parquet as pq

    cutoff_dt = _naive_utc(dev_cutoff_utc)
    parquet = pq.ParquetFile(stream)
    schema = parquet.schema_arrow
    names = schema.names
    timestamp = next((n for n in names if pa.types.is_timestamp(schema.field(n).type)), None)
    if timestamp is None:
        timestamp = next((n for n in names if re.search(r"timestamp_?utc", n, re.I)), None)
    if timestamp is None:
        timestamp = next((n for n in names if re.search(r"timestamp|date|time", n, re.I)), None)
    # Prefer the signed aggregate P. Never substitute reactive power or a single phase.
    power = _channel(names, "p", "(p|activepower)(tot|total|sum)?([km]?w)?")
    n_dev = negative = zero = missing = 0
    first = last = previous = None
    zones, offsets, dst = set(), set(), set()
    steps = Counter()
    n_steps = 0
    columns = [name for name in (timestamp, power) if name]
    batches = parquet.iter_batches(batch_size=32768, columns=columns, use_threads=False)
    for batch in batches if timestamp else ():
        # A pandas timestamp index may be stored as a physical parquet column.
        frame = batch.to_pandas(ignore_metadata=True)
        dev_rows = []
        for index, raw in frame[timestamp].dropna().items():
            stamp = pd.Timestamp(raw)
            instant = _naive_utc(stamp)
            if not instant < cutoff_dt:
                continue
            dev_rows.append(index)
            if stamp.tzinfo is not None:
                zones.add(str(stamp.tzinfo))
                offsets.add(int(stamp.utcoffset().total_seconds()))
                delta = stamp.dst()
                if delta is not None:
                    dst.add(int(delta.total_seconds()))
            # Compare UTC instants while retaining the source offsets in the report.
            if first is None or instant < first[0]:
                first = instant, stamp
            if last is None or instant > last[0]:
                last = instant, stamp
            # Bound cadence inference independently of timestamp precision or jitter.
            if n_steps < 32768 and previous is not None and instant > previous:
                steps[(instant - previous).total_seconds()] += 1
                n_steps += 1
            previous = instant
        n_dev += len(dev_rows)
        if power:
            values = pd.to_numeric(frame.loc[dev_rows, power], errors="raise")
            negative += int((values < 0).sum())
            zero += int((values == 0).sum())
            missing += int(values.isna().sum())
    return {
        "member": member, "columns": names, "schema": {f.name: str(f.type) for f in schema},
        "dev_cutoff_exclusive_utc": cutoff_dt.isoformat(),
        "n_rows_file_footer": parquet.metadata.num_rows, "n_rows": n_dev,
        "timestamp_column": timestamp,
        "min_timestamp": first[1].isoformat() if first else None,
        "max_timestamp": last[1].isoformat() if last else None,
        "timezone": next(iter(zones)) if len(zones) == 1 else sorted(zones) or None,
        "utc_offsets_seconds": sorted(offsets), "dst_offsets_seconds": sorted(dst),
        "is_utc": offsets == {0} if offsets else None,
        "has_offset_change": len(offsets) > 1 if offsets else None,
        "step_seconds": steps.most_common(1)[0][0] if steps else None,
        "n_intervals_for_step": n_steps,
        "p_column": power, "p_negative_fraction": negative / n_dev if power and n_dev else None,
        "p_zero_fraction": zero / n_dev if power and n_dev else None,
        "p_nan_fraction": missing / n_dev if power and n_dev else None,
        "has_reactive_power": bool(_channel(names, "(q|reactivepower)(total|l?[123])?([km]?var)?")),
        "has_apparent_power": bool(_channel(names, "(s|apparentpower)(total|l?[123])?([km]?va)?")),
        "has_voltage": bool(_channel(names, "(u|v|voltage)(onephase|l?[123]|phase[123])?(k?v)?")),
    }


def _shard(path, dev_cutoff_utc=DEFAULT_DEV_CUTOFF_UTC):
    with zipfile.ZipFile(path) as archive:
        members = [p for p in archive.namelist() if p.lower().endswith((".parquet", ".csv"))]
        parquets = [p for p in members if p.lower().endswith(".parquet")]
        samples = []
        for member in parquets[:3]:
            # ZipExtFile is seekable. Arrow reads the footer and selected columns in batches.
            with archive.open(member) as stream:
                samples.append(_sample(member, stream, dev_cutoff_utc))
    return {
        "filename": path.name, "n_feeders": len({Path(p).stem for p in members}),
        "n_parquet": len(parquets), "n_csv": len(members) - len(parquets), "samples": samples,
    }


def audit_feederbw_dir(out_dir, receipts=None, dev_cutoff_utc=DEFAULT_DEV_CUTOFF_UTC):
    """Inspect local files and compute sample statistics strictly before the UTC cutoff."""
    cutoff_dt = _naive_utc(dev_cutoff_utc)
    root = Path(out_dir)
    cache = root / "zenodo_record.json"
    record = json.loads(cache.read_text(encoding="utf-8")) if cache.is_file() else {}
    entries = {entry["key"]: entry for entry in record.get("files", [])}
    ledger = _ledger(root, entries, receipts or {})

    def usable(path):
        # Preserve the ledger even when a mismatched input is a truncated archive.
        return path.is_file() and ledger[path.name]["verified"] is not False

    metadata = root / METADATA
    report = {
        "zenodo_record_id": record.get("id"), "md5_ledger": ledger,
        "metadata": _metadata(metadata) if usable(metadata) else None,
        "dev_cutoff_exclusive_utc": cutoff_dt.isoformat(),
        "p_fraction_denominator": "development rows (< dev_cutoff_exclusive_utc) including missing P",
        "shards": [_shard(path, cutoff_dt) for path in sorted(root.glob(SHARDS)) if usable(path)],
    }
    _write_json(root / "raw_provenance_audit.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--record-id", type=int, default=17831177)
    parser.add_argument("--files", default="all", help="all, metadata or comma-separated exact names")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--max-resume-attempts", type=int, default=120)
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--dev-cutoff-utc", type=_naive_utc, default=DEFAULT_DEV_CUTOFF_UTC,
                        help="Exclusive ISO-8601 UTC cutoff for sample statistics (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.workers < 1 or args.max_resume_attempts < 1:
        parser.error("--workers and --max-resume-attempts must be positive")
    root = args.out_dir
    root.mkdir(parents=True, exist_ok=True)
    receipts = {}
    if not args.audit_only:
        record = _fetch_record(root, args.record_id)
        entries = {entry["key"]: entry for entry in record["files"]}
        if args.files == "all":
            selected = set(entries)
        elif args.files == "metadata":
            selected = {METADATA, "weather_data.parquet"}
        else:
            selected = {name.strip() for name in args.files.split(",")}
        unknown = selected.difference(entries)
        if unknown:
            parser.error(f"Files absent from Zenodo record: {sorted(unknown)}")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            tasks = {
                pool.submit(download_file, root, entries[k], args.max_resume_attempts): k
                for k in sorted(selected)
            }
            for task in as_completed(tasks):
                name = tasks[task]
                try:
                    receipts[name] = task.result()
                except (OSError, subprocess.CalledProcessError, ValueError) as exc:
                    entry = entries[name]
                    part = root / (name + ".part")
                    receipts[name] = {
                        "status": "failed", "verified": False, "error": str(exc),
                        "part_size": part.stat().st_size if part.is_file() else None,
                        "expected_size": entry["size"], "checksum": entry["checksum"],
                    }
                print(name, receipts[name]["status"], flush=True)
    report = audit_feederbw_dir(root, receipts, args.dev_cutoff_utc)
    print(root / "raw_provenance_audit.json", flush=True)
    if any(item["verified"] is False for item in report["md5_ledger"].values()):
        raise SystemExit("Zenodo download or verification failed. See the audit ledger.")


if __name__ == "__main__":
    main()
