"""Assemble server bundle for PeMS L1 (D4 all mainline).

Same pattern as make_server_bundle_10k.py, but for PeMS L1 instead of TAMU.
Bundle includes the same 6 experiment types we ran at L0 (PeMS US-101 N=673):

  Step 1   pems_d4_l1_cache.py        → 5-layer cache (NEW script for L1)
  Step 2   path_b_layer_subset.py     → 15 subsets × 3 ω = 45 configs
  Step 3   path_b_omega_scan.py        → 7 ω values × 4-layer-A
  Step 4   path_b_hetero_omega.py      → heterogeneous ω per layer-pair
  Step 5   stage2_greedy_evaluate.py   → Plan C Krause MI/entropy + random
  Step 6   stage2_gsp_evaluate.py      → Plan B Chen 2015 GSP QR-pivot

Only difference vs L0: drop the Fwy=101 filter to keep all 30 D4 freeways.
Same 7-day window 2026-04-13..19, same hyperparameters.

Bundle launches at IDLE_PRIORITY_CLASS so it does not steal CPU from any
other job already running on the server (specifically: not from the TAMU
N=10000 pipeline currently running there).
"""

from __future__ import annotations

import shutil
import tarfile
import time
from pathlib import Path

REPO_ROOT  = Path(__file__).resolve().parents[1]
BUNDLE_DIR = REPO_ROOT / "data" / "server_bundles" / "pems_d4_l1"
SRC_PEMS   = REPO_ROOT / "data" / "pems"
SRC_PKG    = REPO_ROOT / "sensingcompress"
SRC_SCRIPTS= REPO_ROOT / "scripts"


def copy_tree(src: Path, dst: Path, ignore_patterns=("__pycache__",)) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*ignore_patterns))


def main() -> None:
    t0 = time.time()
    print(f"=== assembling PeMS L1 (D4 all mainline) server bundle ===")
    print(f"  target: {BUNDLE_DIR}")
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    BUNDLE_DIR.mkdir(parents=True)

    # 1) sensingcompress package
    print("  copying sensingcompress/ ...")
    copy_tree(SRC_PKG, BUNDLE_DIR / "sensingcompress")

    # 2) scripts (6 experiment scripts mirroring L0 + 1 new cache builder)
    print("  copying scripts ...")
    scripts_dst = BUNDLE_DIR / "scripts"
    scripts_dst.mkdir()
    needed_scripts = [
        # Step 1: NEW — D4 all-mainline cache (no Fwy filter)
        "pems_d4_l1_cache.py",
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

    # 3) PeMS data: D4 metadata + 7 daily 5-min files (same week as L0)
    print("  copying PeMS D4 metadata + 7 days of 5-min data ...")
    pems_dst = BUNDLE_DIR / "data" / "pems"
    pems_dst.mkdir(parents=True)
    shutil.copy2(SRC_PEMS / "d04_text_meta_2026_04_08.txt",
                 pems_dst / "d04_text_meta_2026_04_08.txt")
    for daily in sorted(SRC_PEMS.glob("d04_text_station_5min_2026_04_*.txt.gz")):
        print(f"    {daily.name}  ({daily.stat().st_size/1024/1024:.0f} MB)")
        shutil.copy2(daily, pems_dst / daily.name)

    # 4) pyproject.toml + .python-version
    shutil.copy2(REPO_ROOT / "pyproject.toml", BUNDLE_DIR / "pyproject.toml")
    if (REPO_ROOT / ".python-version").exists():
        shutil.copy2(REPO_ROOT / ".python-version", BUNDLE_DIR / ".python-version")

    # 5) run_all.py (idle-priority orchestrator) + wrapper.bat + README
    (BUNDLE_DIR / "run_all.py").write_text(RUN_ALL_PY,   encoding="utf-8")
    (BUNDLE_DIR / "wrapper.bat").write_text(WRAPPER_BAT, encoding="utf-8")
    (BUNDLE_DIR / "README.md").write_text(README_TEXT,   encoding="utf-8")

    sz = sum(p.stat().st_size for p in BUNDLE_DIR.rglob("*") if p.is_file())
    print(f"\n  bundle assembled: {sz/1024/1024:.0f} MB")

    print(f"  building tarball ...")
    tar_path = BUNDLE_DIR.parent / "pems_d4_l1.tar.gz"
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(BUNDLE_DIR, arcname="pems_d4_l1")
    print(f"  tarball: {tar_path}  ({tar_path.stat().st_size/1024/1024:.0f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")
    print()
    print(f"=== upload + run ===")
    print(f"  scp {tar_path}  server3112080:tamu_n10000_run/pems_d4_l1.tar.gz")
    print(f"  ssh server3112080 ...  (then extract + setup + run via wrapper.bat)")


WRAPPER_BAT = """\
@echo off
cd /d C:\\Users\\erzhu419\\tamu_n10000_run\\pems_d4_l1
C:\\Users\\erzhu419\\miniconda3\\python.exe -u run_all.py 1>runlog.txt 2>runlog.err
"""


RUN_ALL_PY = '''\
"""run_all.py — PeMS L1 6-step pipeline orchestrator (idle-priority).

Sets process priority to IDLE_PRIORITY_CLASS on Windows so we never steal
CPU from another running job (specifically the TAMU N=10000 pipeline that
may already be running on this server). Each subprocess.run child inherits
the parent's priority class on Windows by default.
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


def set_idle_priority() -> None:
    """Lower this process (and inherited children) to IDLE_PRIORITY_CLASS.

    Critical: this avoids stealing CPU from any concurrent server job.
    Constants: IDLE=0x40 BELOW_NORMAL=0x4000 NORMAL=0x20 ABOVE_NORMAL=0x8000.
    """
    if platform.system() != "Windows":
        return
    IDLE = 0x00000040
    BELOW_NORMAL = 0x00004000
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    # IDLE is too low — kernel may starve us. BELOW_NORMAL is the practical
    # courteous-citizen setting; the running TAMU job is at NORMAL so it
    # always wins CPU contention but we can still progress on free cores.
    ok = ctypes.windll.kernel32.SetPriorityClass(handle, BELOW_NORMAL)
    print(f"  set BELOW_NORMAL_PRIORITY_CLASS: ok={ok}", flush=True)


# Use the cache pickle that this run produces in step 1
CACHE = "data/path_b_cache/pems_d4_L1_*.pkl"   # glob — resolved at step 2+


def resolve_cache() -> str:
    import glob
    matches = sorted(glob.glob(str(ROOT / CACHE)))
    if not matches:
        raise SystemExit(f"step 1 must complete first; no cache at {CACHE}")
    return matches[-1]


STEPS_PRE = [
    ("01_cache_l1",          ["scripts/pems_d4_l1_cache.py"]),
]
STEPS_POST_TEMPLATES = [
    # (name, args-template — '$CACHE' resolved at runtime)
    ("02_subset_l1",         ["scripts/path_b_layer_subset.py", "--cache", "$CACHE"]),
    ("03_omega_scan_l1",     ["scripts/path_b_omega_scan.py", "--cache", "$CACHE"]),
    ("04_hetero_omega_l1",   ["scripts/path_b_hetero_omega.py", "--cache", "$CACHE"]),
    ("05_stage2_greedy_l1",  ["scripts/stage2_greedy_evaluate.py", "--cache", "$CACHE"]),
    ("06_stage2_gsp_l1",     ["scripts/stage2_gsp_evaluate.py", "--cache", "$CACHE"]),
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
    print(f"=== PeMS L1 (D4 all mainline) — 6-step pipeline ===", flush=True)
    print(f"  ROOT   : {ROOT}", flush=True)
    print(f"  PY     : {PY}", flush=True)
    print(f"  start  : {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    set_idle_priority()
    t0 = time.time()

    # Step 1: build cache (creates pems_d4_L1_N{N}.pkl)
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
            print(f"  ✓ {d}  ({p.stat().st_size/1024/1024:.1f} MB)")
        else:
            print(f"  ✗ {d}  (missing)")


if __name__ == "__main__":
    main()
'''


README_TEXT = """\
# PeMS L1 — D4 all mainline detectors (N≈2,291)

Mirrors the L0 (US-101 N=673) experiment set at the broader L1 scope:
all 30 D4 freeways' mainline detectors, same 7-day window 2026-04-13..19,
same hyperparameters, same 6 experiment scripts.

## 6-step pipeline

| # | Script                          | What it does                                     |
|---|---------------------------------|--------------------------------------------------|
| 1 | pems_d4_l1_cache.py             | 5-layer cache (L1 road, L2 Pearson, L3 MI, L4 Granger, L5 daily) |
| 2 | path_b_layer_subset.py          | 15 subsets × 3 ω = 45 multilayer configs         |
| 3 | path_b_omega_scan.py            | 4-layer-A ω scan over 7 values                   |
| 4 | path_b_hetero_omega.py          | heterogeneous ω per layer-pair                   |
| 5 | stage2_greedy_evaluate.py       | Plan C — Krause greedy + entropy + random         |
| 6 | stage2_gsp_evaluate.py          | Plan B — Chen 2015 GSP QR-pivot                  |

## Compute (BELOW_NORMAL priority on a busy server, ~16 cores)

| Step | Estimated time |
|------|----------------|
| 1. 5-layer cache (MI is the long step at N≈2k)    | 4-12 hr     |
| 2. 45 subset configs                              | 1-2 hr      |
| 3. ω scan (7 values)                              | 30 min      |
| 4. heterogeneous ω                                | 30 min      |
| 5. Plan C greedy + random                         | 30-60 min   |
| 6. Plan B GSP QR-pivot                            | 30-60 min   |
| **end-to-end**                                    | **8-18 hr** |

This pipeline runs at BELOW_NORMAL_PRIORITY_CLASS so it never steals
CPU from any concurrent NORMAL-priority job (specifically: the TAMU
N=10000 pipeline that may already be running on the same server).

## How to run on server `3112080`

```bash
# Upload
scp pems_d4_l1.tar.gz server3112080:tamu_n10000_run/

# Setup + launch (after ssh into server, in tamu_n10000_run/)
tar xzf pems_d4_l1.tar.gz
cd pems_d4_l1
"C:\\Users\\erzhu419\\miniconda3\\python.exe" -m pip install -e . --quiet
# Use the SAME wrapper.bat-via-SSH detachment trick as TAMU
./wrapper.bat   # or invoke from cmd
```

## Pulling results back

```bash
scp server3112080:tamu_n10000_run/pems_d4_l1/data/path_b_cache/pems_d4_L1_*.pkl \\
    ./data/path_b_cache/
scp server3112080:tamu_n10000_run/pems_d4_l1/figures/path_b_layer_subset/subset_results.csv \\
    ./figures/path_b_layer_subset/run_logs/subset_results_pems_d4_L1.csv
scp -r server3112080:tamu_n10000_run/pems_d4_l1/figures/stage2/ \\
    ./figures/stage2_pems_l1/
scp -r server3112080:tamu_n10000_run/pems_d4_l1/logs/ \\
    ./figures/path_b_layer_subset/run_logs/pems_l1_logs/
```
"""


if __name__ == "__main__":
    main()
