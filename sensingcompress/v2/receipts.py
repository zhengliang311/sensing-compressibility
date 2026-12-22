"""Bind forecasts, fitting inputs and the separately produced validation scores."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


FORECAST = "sealed_forecast_receipt.json"
VALIDATION = "stage_b_scores_receipt.json"
VALIDATION_DIGEST = "stage_b_scores_receipt.sha256"
CONFIG = "phase2a_config.json"
SCORES = "stage_b_scores.json"
FIT_FILES = ("chosen_parameters.json", "placement_orders.json", "forecast_arrays.json",
             "representation_metrics.json", "fit_resources.json")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def load(path):
    return json.loads(read(path))


def write(path, obj):
    def convert(value):
        if isinstance(value, (np.generic, np.ndarray)):
            return value.tolist()
        raise TypeError(type(value))

    Path(path).write_text(json.dumps(obj, default=convert, allow_nan=False, indent=1)
                          + "\n", encoding="utf-8")


def digest(path):
    sha = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def verify(path, expected):
    if not path.is_file() or digest(path) != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}")


def verify_splits(root, panels, names, manifest_path=None):
    hashes = load(manifest_path or root / "manifest.json")["sha256"]
    for panel in panels:
        for name in names:
            file = f"{panel}/{name}.npz"
            verify(root / file, hashes.get(file))


def seal(out, splits, cache, panels, states, manifest_path=None):
    write(out / FORECAST, dict(
        panels=panels, manifest_sha256=digest(manifest_path or splits / "manifest.json"),
        config_sha256=digest(out / CONFIG),
        sha256={key: digest(out / key) for key in FIT_FILES},
        states_sha256={key: digest(cache / key) for key in states}))


def verify_forecast(out, splits, cache, manifest_path=None):
    receipt = load(out / FORECAST)
    verify(manifest_path or splits / "manifest.json", receipt.get("manifest_sha256"))
    verify(out / CONFIG, receipt.get("config_sha256"))
    if set(receipt.get("sha256", {})) != set(FIT_FILES):
        raise ValueError("Incomplete Stage A metadata")
    for key in FIT_FILES:
        verify(out / key, receipt["sha256"][key])
    panels = load(out / CONFIG)["panels"]
    params = load(out / "chosen_parameters.json")
    required = {key for panel in panels for key in params[panel]["states"]}
    if receipt.get("panels") != panels or required != set(receipt.get("states_sha256", {})):
        raise ValueError("Incomplete Stage A receipt")
    for key, expected in receipt["states_sha256"].items():
        verify(cache / key, expected)
    return panels


def seal_validation(out, target):
    write(target / VALIDATION, dict(forecast_sha256=digest(out / FORECAST),
                                    sha256={SCORES: digest(target / SCORES)}))
    (target / VALIDATION_DIGEST).write_text(digest(target / VALIDATION) + "\n", encoding="ascii")


def verify_validation(out, target):
    anchor = target / VALIDATION_DIGEST
    if not anchor.is_file():
        raise ValueError("Missing Stage B receipt digest")
    verify(target / VALIDATION, read(anchor).strip())
    receipt = load(target / VALIDATION)
    verify(out / FORECAST, receipt.get("forecast_sha256"))
    verify(target / SCORES, receipt["sha256"].get(SCORES))


def peak_rss_mb():
    """Process high-water resident memory in MiB."""
    if sys.platform != "win32":
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss / (2**20 if sys.platform == "darwin" else 1024)

    import ctypes as ct
    from ctypes import wintypes as wt

    class ProcessMemoryCounters(ct.Structure):
        _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                    ("PeakWorkingSetSize", ct.c_size_t), ("rest", ct.c_size_t * 7)]

    current = ct.windll.kernel32.GetCurrentProcess
    current.restype = wt.HANDLE
    get_info = ct.windll.psapi.GetProcessMemoryInfo
    get_info.argtypes = (wt.HANDLE, ct.POINTER(ProcessMemoryCounters), wt.DWORD)
    counters = ProcessMemoryCounters()
    counters.cb = ct.sizeof(counters)
    if not get_info(current(), ct.byref(counters), counters.cb):
        raise ct.WinError()
    return counters.PeakWorkingSetSize / 2**20
