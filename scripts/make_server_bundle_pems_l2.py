"""Assemble server bundle for PeMS L2 (D4+D5+D6+D7 mainline corridor).

Mirrors make_server_bundle_pems_l1.py exactly — same 6-step pipeline,
same scripts (only swap step 1 to the L2 cache builder), same priority
class, same wrapper.bat detachment trick.

The 6 experiment scripts:

  Step 1   pems_l2_d4d5d6d7_cache.py   → 5-layer cache (NEW for L2)
  Step 2   path_b_layer_subset.py      → 15 subsets × 3 ω = 45 configs
  Step 3   path_b_omega_scan.py        → 4-layer-A ω scan over 7 values
  Step 4   path_b_hetero_omega.py      → heterogeneous ω per layer-pair
  Step 5   stage2_greedy_evaluate.py   → Plan C Krause MI/entropy + random
  Step 6   stage2_gsp_evaluate.py      → Plan B Chen 2015 GSP QR-pivot

Same 7-day window 2026-04-13..19, same hyperparameters as L0/L1.

Bundle launches at BELOW_NORMAL_PRIORITY_CLASS so it never steals CPU
from any other concurrent NORMAL job.
"""

from __future__ import annotations

import shutil
import tarfile
import time
from pathlib import Path

REPO_ROOT  = Path(__file__).resolve().parents[1]
BUNDLE_DIR = REPO_ROOT / "data" / "server_bundles" / "pems_l2"
SRC_PEMS   = REPO_ROOT / "data" / "pems"
SRC_PKG    = REPO_ROOT / "sensingcompress"
SRC_SCRIPTS= REPO_ROOT / "scripts"

DISTRICTS  = ("d04", "d05", "d06", "d07")
META_FILES = {
    "d04": "d04_text_meta_2026_04_08.txt",
    "d05": "d05_text_meta_2026_03_27.txt",
    "d06": "d06_text_meta_2024_10_30.txt",
    "d07": "d07_text_meta_2023_12_22.txt",
}


def copy_tree(src: Path, dst: Path, ignore_patterns=("__pycache__",)) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*ignore_patterns))


def main() -> None:
    t0 = time.time()
    print(f"=== assembling PeMS L2 (D4+D5+D6+D7 mainline) server bundle ===")
    print(f"  target: {BUNDLE_DIR}")
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    BUNDLE_DIR.mkdir(parents=True)

    # 1) sensingcompress package
    print("  copying sensingcompress/ ...")
    copy_tree(SRC_PKG, BUNDLE_DIR / "sensingcompress")

    # 2) scripts (6 experiment scripts mirroring L1 + 1 new cache builder)
    print("  copying scripts ...")
    scripts_dst = BUNDLE_DIR / "scripts"
    scripts_dst.mkdir()
    needed_scripts = [
        # Step 1: NEW — D4+D5+D6+D7 mainline cache
        "pems_l2_d4d5d6d7_cache.py",
        # Steps 2-4: ω/subset experiments (Stage-1)
        "path_b_layer_subset.py",
        "path_b_omega_scan.py",
        "path_b_hetero_omega.py",
        # Steps 5-6: Stage-2 selection algorithms
        "stage2_greedy_evaluate.py",
        "stage2_gsp_evaluate.py",
    ]
    for s in needed_scripts:
        shutil.copy2(SRC_SCRIPTS / s, scripts_dst / s)

    # 3) PeMS data: 4 districts of metadata + 28 daily 5-min files
    print("  copying PeMS D4/D5/D6/D7 metadata + 7 days of 5-min data ...")
    pems_dst = BUNDLE_DIR / "data" / "pems"
    pems_dst.mkdir(parents=True)
    for d in DISTRICTS:
        meta_name = META_FILES[d]
        shutil.copy2(SRC_PEMS / meta_name, pems_dst / meta_name)
        print(f"    {meta_name}")
        for daily in sorted(SRC_PEMS.glob(f"{d}_text_station_5min_2026_04_*.txt.gz")):
            print(f"    {daily.name}  ({daily.stat().st_size/1024/1024:.0f} MB)")
            shutil.copy2(daily, pems_dst / daily.name)

    # 4) pyproject.toml + .python-version
    shutil.copy2(REPO_ROOT / "pyproject.toml", BUNDLE_DIR / "pyproject.toml")
    if (REPO_ROOT / ".python-version").exists():
        shutil.copy2(REPO_ROOT / ".python-version", BUNDLE_DIR / ".python-version")

    # 5) run_all.py (priority-aware orchestrator) + wrapper.bat + README
    (BUNDLE_DIR / "run_all.py").write_text(RUN_ALL_PY,   encoding="utf-8")
    (BUNDLE_DIR / "wrapper.bat").write_text(WRAPPER_BAT, encoding="utf-8")
    (BUNDLE_DIR / "README.md").write_text(README_TEXT,   encoding="utf-8")

    sz = sum(p.stat().st_size for p in BUNDLE_DIR.rglob("*") if p.is_file())
    print(f"\n  bundle assembled: {sz/1024/1024:.0f} MB")

    print(f"  building tarball ...")
    tar_path = BUNDLE_DIR.parent / "pems_l2.tar.gz"
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(BUNDLE_DIR, arcname="pems_l2")
    print(f"  tarball: {tar_path}  ({tar_path.stat().st_size/1024/1024:.0f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")
    print()
    print(f"=== upload + run ===")
    print(f"  scp {tar_path}  server3112080:tamu_n10000_run/pems_l2.tar.gz")
    print(f"  ssh server3112080 ...  (extract + setup + wrapper.bat)")


WRAPPER_BAT = """\
@echo off
cd /d C:\\Users\\erzhu419\\tamu_n10000_run\\pems_l2
C:\\Users\\erzhu419\\miniconda3\\python.exe -u run_all.py 1>runlog.txt 2>runlog.err
"""


RUN_ALL_PY = '''\
"""run_all.py — PeMS L2 6-step pipeline orchestrator (BELOW_NORMAL priority).

Sets process priority to BELOW_NORMAL_PRIORITY_CLASS on Windows so we
never steal CPU from any other concurrent NORMAL job. Each subprocess.run
child inherits the parent's priority class on Windows by default.
"""

from __future__ import annotations

import ctypes
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
PY   = sys.executable
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)
(ROOT / "figures" / "path_b_layer_subset").mkdir(parents=True, exist_ok=True)
(ROOT / "figures" / "stage2").mkdir(parents=True, exist_ok=True)
(ROOT / "data" / "path_b_cache").mkdir(parents=True, exist_ok=True)


def set_below_normal_priority() -> None:
    if platform.system() != "Windows":
        return
    BELOW_NORMAL = 0x00004000
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    ok = ctypes.windll.kernel32.SetPriorityClass(handle, BELOW_NORMAL)
    print(f"  set BELOW_NORMAL_PRIORITY_CLASS: ok={ok}", flush=True)


# Use the cache pickle that this run produces in step 1
CACHE = "data/path_b_cache/pems_l2_d4567_N*.pkl"


def resolve_cache() -> str:
    import glob
    matches = sorted(glob.glob(str(ROOT / CACHE)))
    if not matches:
        raise SystemExit(f"step 1 must complete first; no cache at {CACHE}")
    return matches[-1]


STEPS_PRE = [
    ("01_cache_l2",          ["scripts/pems_l2_d4d5d6d7_cache.py"]),
]
STEPS_POST_TEMPLATES = [
    ("02_subset_l2",         ["scripts/path_b_layer_subset.py", "--cache", "$CACHE"]),
    ("03_omega_scan_l2",     ["scripts/path_b_omega_scan.py", "--cache", "$CACHE"]),
    ("04_hetero_omega_l2",   ["scripts/path_b_hetero_omega.py", "--cache", "$CACHE"]),
    ("05_stage2_greedy_l2",  ["scripts/stage2_greedy_evaluate.py", "--cache", "$CACHE"]),
    ("06_stage2_gsp_l2",     ["scripts/stage2_gsp_evaluate.py", "--cache", "$CACHE"]),
]


def run_step(name: str, args: list[str]) -> int:
    log = LOGS / f"{name}.log"
    start = time.time()
    print(f"\\n=== {name} ===  start {time.strftime('%Y-%m-%d %H:%M:%S')}",
          flush=True)
    with open(log, "wb") as f:
        proc = subprocess.run(
            [PY, "-u", *args],
            stdout=f, stderr=subprocess.STDOUT,
            cwd=str(ROOT),
        )
    elapsed = time.time() - start
    print(f"=== {name} done (rc={proc.returncode}, "
          f"elapsed {elapsed/60:.1f} min, log={log.name}) ===", flush=True)
    return proc.returncode


def main() -> None:
    print(f"=== PeMS L2 (D4+D5+D6+D7 mainline) — 6-step pipeline ===", flush=True)
    print(f"  ROOT   : {ROOT}", flush=True)
    print(f"  PY     : {PY}", flush=True)
    print(f"  start  : {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    set_below_normal_priority()
    t0 = time.time()

    # Step 1: build cache (creates pems_l2_d4567_N{N}.pkl)
    for name, args in STEPS_PRE:
        rc = run_step(name, args)
        if rc != 0:
            print(f"\\nFAILED at {name}; rc={rc}", flush=True); sys.exit(rc)

    # Steps 2-6: experiment scripts that take --cache
    cache_path = resolve_cache()
    print(f"  resolved cache: {cache_path}", flush=True)
    for name, args_template in STEPS_POST_TEMPLATES:
        args = [cache_path if a == "$CACHE" else a for a in args_template]
        rc = run_step(name, args)
        if rc != 0:
            print(f"\\nFAILED at {name}; rc={rc}", flush=True); sys.exit(rc)

    print(f"\\n=== ALL 6 STEPS DONE in {(time.time()-t0)/60:.1f} min ===",
          flush=True)
    print("Deliverables to copy back:")
    for d in [
        cache_path,
        "figures/path_b_layer_subset/subset_results.csv",
        "figures/stage2/stage2_summary.csv",
    ]:
        p = Path(d) if Path(d).is_absolute() else ROOT / d
        if p.exists():
            print(f"  OK  {d}  ({p.stat().st_size/1024/1024:.1f} MB)")
        else:
            print(f"  -- {d}  (missing)")


if __name__ == "__main__":
    main()
'''


README_TEXT = """\
# PeMS L2 — D4 + D5 + D6 + D7 mainline corridor (N≈5,297)

Mirrors the L1 (D4 mainline N=2,291) experiment set at the broader L2
corridor: 4 California districts spanning Bay Area (D4), Central Coast
(D5), Central Valley (D6), Los Angeles (D7). Same 7-day window
2026-04-13..19, same hyperparameters, same 6 experiment scripts.

## 6-step pipeline

| # | Script                          | What it does                                     |
|---|---------------------------------|--------------------------------------------------|
| 1 | pems_l2_d4d5d6d7_cache.py       | 5-layer cache (L1 road, L2 Pearson, L3 MI, L4 Granger, L5 daily) |
| 2 | path_b_layer_subset.py          | 15 subsets x 3 omega = 45 multilayer configs     |
| 3 | path_b_omega_scan.py            | 4-layer-A omega scan over 7 values               |
| 4 | path_b_hetero_omega.py          | heterogeneous omega per layer-pair               |
| 5 | stage2_greedy_evaluate.py       | Plan C - Krause greedy MI/entropy/random         |
| 6 | stage2_gsp_evaluate.py          | Plan B - Chen 2015 GSP QR-pivot                  |

## Compute (BELOW_NORMAL priority on a busy server, ~16 cores)

| Step | Estimated time at N approx 5300 |
|------|---------------------------------|
| 1. 5-layer cache (MI is the long step at N approx 5k)   | 25-50 hr |
| 2. 45 subset configs (eigsh sparse fallback)            | 2-4 hr   |
| 3. omega scan (7 values)                                | 1-2 hr   |
| 4. heterogeneous omega                                  | 1-2 hr   |
| 5. Plan C greedy + entropy + random                     | 2-4 hr   |
| 6. Plan B GSP QR-pivot                                  | 1-2 hr   |
| **end-to-end**                                          | **35-65 hr** |

## How to run on server `3112080`

```bash
# Upload
scp pems_l2.tar.gz server3112080:tamu_n10000_run/

# Setup + launch (after ssh into server, in tamu_n10000_run/)
tar xzf pems_l2.tar.gz
cd pems_l2
"C:\\Users\\erzhu419\\miniconda3\\python.exe" -m pip install -e . --quiet
# Use the SAME wrapper.bat-via-SSH detachment trick as TAMU/L1
./wrapper.bat   # or invoke from cmd
```

## Pulling results back

```bash
scp server3112080:tamu_n10000_run/pems_l2/data/path_b_cache/pems_l2_d4567_N*.pkl \\
    ./data/path_b_cache/
scp server3112080:tamu_n10000_run/pems_l2/figures/path_b_layer_subset/subset_results.csv \\
    ./figures/path_b_layer_subset/run_logs/subset_results_pems_l2_d4567.csv
scp -r server3112080:tamu_n10000_run/pems_l2/figures/stage2/ \\
    ./figures/stage2_pems_l2/
scp -r server3112080:tamu_n10000_run/pems_l2/logs/ \\
    ./figures/path_b_layer_subset/run_logs/pems_l2_logs/
```
"""


if __name__ == "__main__":
    main()
