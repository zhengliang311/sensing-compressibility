"""One bounded, read-only source-presence observation for three Stage1B families.

Execute the source once with the established pinned key Session on the HPC
login host.  It opens only fixed small metadata CSV headers, never time-series
payloads, old fitted caches, predictions, checkpoints, or future observations.
No dependency imports, environment installation, dispatch, or filesystem write.
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
import signal
import socket
import sys
from typing import Any


ROOT = Path("/home/zhengliang01/scheduleurm_work")
WEBTRIS_ROOT = ROOT / "sensing-compressibility-webtris"
EPA_ROOT = ROOT / "sensing-compressibility-node007"
SCHEMA = "stage1b_real_network_source_inventory_20261017_r1"
HEADER_BYTES = 32768
DIRECTORY_ENTRY_LIMIT = 20000
SAMPLE_NAMES = 4


def file_record(path: Path, *, header: bool = False) -> dict[str, Any]:
    record: dict[str, Any] = {"path": str(path), "present": path.is_file()}
    if not record["present"]:
        return record
    record["bytes"] = path.stat().st_size
    if header:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            line = stream.readline(HEADER_BYTES + 1)
        if len(line.encode("utf-8")) > HEADER_BYTES:
            raise RuntimeError("metadata header exceeds the fixed small bound")
        record["columns"] = next(csv.reader([line]), [])
    return record


def directory_record(path: Path, suffix: str) -> dict[str, Any]:
    record: dict[str, Any] = {"path": str(path), "present": path.is_dir(), "suffix": suffix}
    if not record["present"]:
        return record
    count = total_bytes = entries = 0
    examples: list[str] = []
    with os.scandir(path) as listing:
        for entry in listing:
            entries += 1
            if entries > DIRECTORY_ENTRY_LIMIT:
                raise RuntimeError("fixed source directory exceeds the inventory bound")
            if entry.name.endswith(suffix) and entry.is_file():
                count += 1
                total_bytes += entry.stat().st_size
                examples = sorted(examples + [entry.name])[:SAMPLE_NAMES]
    record.update(matching_files=count, total_file_bytes=total_bytes, example_names=examples)
    return record


def inventory() -> dict[str, Any]:
    host = socket.gethostname().split(".", 1)[0]
    if (host, os.getuid(), os.getgid()) != ("zndx", 1004, 1008):
        raise RuntimeError("source inventory host/account differs")
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "host": host,
        "uid": os.getuid(),
        "gid": os.getgid(),
        "scientific_execution": False,
        "payloads_opened": False,
        "filesystem_writes": False,
        "families": {},
        "capture_complete": False,
    }
    families = report["families"]
    families["webtris_m25_L0"] = {
        "source_root": str(WEBTRIS_ROOT),
        "metadata": file_record(WEBTRIS_ROOT / "data/webtris/webtris_sites.csv", header=True),
        "unimputed_series": directory_record(
            WEBTRIS_ROOT / "data/webtris/raw/m25_L0/20240101_20240324", ".csv.gz"
        ),
        "download_failure_metadata": file_record(
            WEBTRIS_ROOT / "data/webtris/raw/m25_L0/20240101_20240324/_failed_sites.csv", header=True
        ),
    }
    epa_series = EPA_ROOT / "data/epa/hourly_pm25_2018_2024/series"
    families["epa_hourly_pm25_california_L0"] = {
        "source_root": str(EPA_ROOT),
        "metadata": file_record(epa_series / "california_L0_2018_2024_gmt_site_metadata.csv", header=True),
        "unimputed_series": file_record(epa_series / "california_L0_2018_2024_gmt_site_hourly_arrays.pkl"),
        "original_archive_presence": directory_record(
            EPA_ROOT / "data/epa/hourly_pm25_2018_2024/raw", ".zip"
        ),
    }
    eea_meta = WEBTRIS_ROOT / "data/eea/metadata"
    eea_prefix = "eea_hourly_pm25_germany_L0_2018_2024"
    families["eea_hourly_pm25_germany_L0"] = {
        "source_root": str(WEBTRIS_ROOT),
        "metadata": file_record(eea_meta / (eea_prefix + "_rawdata_links.csv"), header=True),
        "series_manifest": file_record(eea_meta / (eea_prefix + "_series_manifest.csv"), header=True),
        "download_manifest": file_record(eea_meta / (eea_prefix + "_download_manifest.csv"), header=True),
        "unimputed_series": directory_record(
            WEBTRIS_ROOT / "data/eea/series/pm25_hourly_2018_2024/germany_L0/2018_2024", ".npz"
        ),
    }
    report["capture_complete"] = True
    return report


def main() -> int:
    # The directory walk is fixed and nonrecursive; this deadline prevents an
    # unresponsive shared filesystem from turning metadata preparation into work.
    def deadline(_signum: int, _frame: Any) -> None:
        raise TimeoutError("fixed metadata inventory exceeded 25 seconds")

    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(25)
    try:
        report = inventory()
    except Exception as exc:
        print(json.dumps({"schema": SCHEMA, "capture_complete": False,
                          "scientific_execution": False, "error": str(exc)}, sort_keys=True))
        return 2
    finally:
        signal.alarm(0)
    print(json.dumps(report, sort_keys=True, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
