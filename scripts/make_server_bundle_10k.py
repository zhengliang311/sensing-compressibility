"""Assemble a self-contained server-deployment bundle for TAMU N=10000.

Produces a ready-to-upload directory tree under data/server_bundles/
tamu_n10000/, containing source code + the three TAMU input files +
run scripts + README. The bundle reproduces TAMU N=2000 pipeline exactly
(AC PF -> 5-layer cache -> subset search) but at 10,000 buses.

After this script runs, ship the directory to the compute server (e.g.
via scp -r data/server_bundles/tamu_n10000/ user@3112080:/tmp/) and
run:  bash run_all.sh  inside it.
"""

from __future__ import annotations

import shutil
from pathlib import Path
import tarfile
import time

REPO_ROOT  = Path(__file__).resolve().parents[1]
BUNDLE_DIR = REPO_ROOT / "data" / "server_bundles" / "tamu_n10000"
SRC_TAMU   = REPO_ROOT / "data" / "tamu"
SRC_PKG    = REPO_ROOT / "sensingcompress"
SRC_SCRIPTS= REPO_ROOT / "scripts"


def copy_tree(src: Path, dst: Path, ignore_patterns=("__pycache__",)) -> None:
    """Recursive copy with simple ignore filter."""
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst,
                    ignore=shutil.ignore_patterns(*ignore_patterns))


def main() -> None:
    t0 = time.time()
    print(f"=== assembling TAMU N=10000 server bundle ===")
    print(f"  target: {BUNDLE_DIR}")
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    BUNDLE_DIR.mkdir(parents=True)

    # ---- 1) sensingcompress package (source code) ----
    print("  copying sensingcompress/ ...")
    copy_tree(SRC_PKG, BUNDLE_DIR / "sensingcompress")

    # ---- 2) needed scripts ----
    print("  copying scripts ...")
    scripts_dst = BUNDLE_DIR / "scripts"
    scripts_dst.mkdir()
    needed_scripts = [
        # Step 1: AC PF voltage matrix
        "tamu_acpf_10k.py",
        # Step 2: 5-layer cache (mirror of TAMU N=2000 path_b_tamu_voltage_cache.py)
        "path_b_tamu_voltage_cache_10k.py",
        # Step 3: full Stage-1 subset search (15 subsets × 3 ω)
        "path_b_layer_subset.py",
        # Step 4: broader ω scan on 4-layer-A (7 ω values)
        "path_b_omega_scan.py",
        # Step 5: heterogeneous ω per layer-pair
        "path_b_hetero_omega.py",
        # Step 6: Stage-2 Plan C — Krause submodular MI greedy + entropy + random
        "stage2_greedy_evaluate.py",
        # Step 7: Stage-2 Plan B — Chen 2015 GSP QR-pivot
        "stage2_gsp_evaluate.py",
    ]
    for s in needed_scripts:
        shutil.copy2(SRC_SCRIPTS / s, scripts_dst / s)

    # ---- 3) TAMU 10k data files ----
    print("  copying TAMU 10k topology + time series ...")
    tamu_dst = BUNDLE_DIR / "data" / "tamu"
    (tamu_dst / "Time Series").mkdir(parents=True)
    (tamu_dst / "activsg10k").mkdir(parents=True)
    # GitHub CSV mirror
    for f in ("bus.csv", "branch.csv", "gen.csv", "gencost.csv"):
        shutil.copy2(SRC_TAMU / "activsg10k" / f, tamu_dst / "activsg10k" / f)
    # PowerWorld / MATPOWER topology
    shutil.copy2(SRC_TAMU / "case_ACTIVSg10k.m", tamu_dst / "case_ACTIVSg10k.m")
    # Time series MW + MVAR (the big ~640 MB blocks)
    for ts_name in ("ACTIVSg10k_load_time_series_MW.csv",
                    "ACTIVSg10k_load_time_series_MVAR.csv"):
        src = SRC_TAMU / "Time Series" / ts_name
        dst = tamu_dst / "Time Series" / ts_name
        print(f"    {ts_name}  ({src.stat().st_size/1024/1024:.0f} MB)")
        shutil.copy2(src, dst)

    # ---- 4) pyproject.toml + .python-version (for environment) ----
    shutil.copy2(REPO_ROOT / "pyproject.toml",   BUNDLE_DIR / "pyproject.toml")
    if (REPO_ROOT / ".python-version").exists():
        shutil.copy2(REPO_ROOT / ".python-version", BUNDLE_DIR / ".python-version")

    # ---- 5) README + run script ----
    (BUNDLE_DIR / "README.md").write_text(README_TEXT, encoding="utf-8")
    (BUNDLE_DIR / "run_all.sh").write_text(RUN_ALL_TEXT, encoding="utf-8")
    (BUNDLE_DIR / "run_all.sh").chmod(0o755)

    # ---- 6) report + tarball ----
    sz = sum(p.stat().st_size for p in BUNDLE_DIR.rglob("*") if p.is_file())
    print(f"\n  bundle assembled: {sz/1024/1024:.0f} MB")
    print(f"  building tarball ...")
    tar_path = BUNDLE_DIR.parent / "tamu_n10000.tar.gz"
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(BUNDLE_DIR, arcname="tamu_n10000")
    print(f"  tarball: {tar_path}  ({tar_path.stat().st_size/1024/1024:.0f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")
    print()
    print(f"=== upload + run on server ===")
    print(f"  scp {tar_path}  user@3112080:/tmp/")
    print(f"  ssh user@3112080")
    print(f"  cd /tmp && tar xzf tamu_n10000.tar.gz && cd tamu_n10000")
    print(f"  bash run_all.sh")


README_TEXT = """\
# TAMU N=10000 (ACTIVSg10k) sensing-compressibility pipeline

This bundle reproduces ALL N=2000 experiments (M5-M9 milestones) at the
WECC-scale ACTIVSg10k system (10,000 buses, ~9,000 real-world Western
Interconnection analog), using identical scripts and hyperparameters.

## 7-step pipeline (same as TAMU N=2000)

| # | Script                              | What it does                                      |
|---|-------------------------------------|---------------------------------------------------|
| 1 | tamu_acpf_10k.py                    | AC power flow → voltage matrix                    |
| 2 | path_b_tamu_voltage_cache_10k.py    | 5-layer Laplacian cache (L1 elec-dist, L2 Pearson, L3 MI, L4 Granger, L5 monthly) |
| 3 | path_b_layer_subset.py              | 15 subsets × 3 ω = 45 multilayer configs (M5/M7) |
| 4 | path_b_omega_scan.py                | 4-layer-A ω scan over 7 values (M4)               |
| 5 | path_b_hetero_omega.py              | heterogeneous ω per layer-pair (M4)               |
| 6 | stage2_greedy_evaluate.py           | Stage-2 Plan C — Krause MI/entropy greedy + random (M8) |
| 7 | stage2_gsp_evaluate.py              | Stage-2 Plan B — Chen 2015 GSP QR-pivot (M9)      |

## Outputs (deliverables to copy back)

| File                                                | Meaning                              |
|-----------------------------------------------------|--------------------------------------|
| `data/tamu/voltage_2016_N10000.npy`                 | (8784, 10000) bus voltages, +0.5% noise |
| `data/path_b_cache/tamu_voltage_2016_N10000.pkl`    | 5-layer Laplacian cache + signals    |
| `figures/path_b_layer_subset/subset_results.csv`    | Stage-1 layer-subset search (Step 3)  |
| `figures/stage2/stage2_summary.csv`                 | Stage-2 Plans B+C R² vs k curves      |
| `figures/stage2/tamu_voltage_2016_N10000_*.{pkl,pdf,png}` | per-cache curve outputs       |
| `logs/01-07_*.log`                                  | full stdout/stderr per step          |

## Compute estimates (16-32 core x86_64 server)

| Step | Estimated time |
|------|----------------|
| 1. AC PF on 10k buses × 8784 hours       | 1-2 hours      |
| 2. 5-layer cache build (MI dominates)     | **10-30 hours** ← bottleneck |
|     · Layer 1 (Dijkstra K-NN)             |   5-10 min     |
|     · Layer 2 (Pearson)                   |   1 min        |
|     · Layer 3 (sklearn KSG MI)            |   **10-30 hr** |
|     · Layer 4 (Granger fast OLS)          |   30-60 min    |
|     · Layer 5 (12 monthly slices)         |   10 min       |
| 3. 45-config layer-subset search          | 6-10 hours     |
| 4. ω scan (7 values × 4-layer-A)          | 30-60 min      |
| 5. heterogeneous ω                        | 30-60 min      |
| 6. Stage-2 Plan C (greedy)                | 1-3 hours      |
| 7. Stage-2 Plan B (GSP)                   | 1-3 hours      |
| **end-to-end**                            | **~25-55 hours** |

## How to run on server `3112080`

### 1) Set up Python environment

```bash
# Option A: use uv (recommended; fastest)
curl -LsSf https://astral.sh/uv/install.sh | sh
cd /tmp/tamu_n10000
uv sync                                      # creates .venv/ from pyproject.toml

# Option B: vanilla pip
python3.11 -m venv .venv
.venv/bin/pip install -e .
```

### 2) Run the full pipeline

```bash
cd /tmp/tamu_n10000
bash run_all.sh         # writes everything under . and tee's stdout/stderr to logs/
```

This sequentially runs:
1. `tamu_acpf_10k.py` — AC PF, 8784 hourly snapshots → `data/tamu/voltage_2016_N10000.npy`
2. `path_b_tamu_voltage_cache_10k.py` — 5 layers, BLUE-aware → cache pickle
3. `path_b_layer_subset.py` --cache <pkl> — 45 subset-config evaluations

### 3) Send results back

```bash
# from dev box
scp -r user@3112080:/tmp/tamu_n10000/data/path_b_cache/tamu_voltage_2016_N10000.pkl  ./data/path_b_cache/
scp -r user@3112080:/tmp/tamu_n10000/figures/path_b_layer_subset/subset_results.csv  ./figures/path_b_layer_subset/run_logs/subset_results_tamu_N10000.csv
scp -r user@3112080:/tmp/tamu_n10000/logs/                                            ./figures/path_b_layer_subset/run_logs/tamu_N10000_logs/
```

## Pipeline files

```
tamu_n10000/
├── README.md                                  this file
├── pyproject.toml                             dependency manifest
├── run_all.sh                                 orchestrator
├── sensingcompress/                           package source
├── scripts/
│   ├── tamu_acpf_10k.py
│   ├── path_b_tamu_voltage_cache_10k.py
│   └── path_b_layer_subset.py
└── data/
    └── tamu/
        ├── case_ACTIVSg10k.m                  MATPOWER topology
        ├── activsg10k/                        GitHub CSV mirror
        │   ├── bus.csv (10000 buses)
        │   ├── branch.csv (12706 lines)
        │   ├── gen.csv (2485 generators)
        │   └── gencost.csv
        └── Time Series/
            ├── ACTIVSg10k_load_time_series_MW.csv      (304 MB)
            └── ACTIVSg10k_load_time_series_MVAR.csv    (335 MB)
```

## Notes

- All scripts assume the bundle's repo root as CWD; they resolve
  `REPO_ROOT = Path(__file__).resolve().parents[1]` so running from the
  scripts/ directory is fine.
- MI is the slowest step. If you have NPEET available, swap
  `mutual_information` in `sensingcompress/graphs/multilayer.py` for the
  KSG-NPEET implementation to reduce L3 from ~24 hr to ~3-4 hr.
- The .pkl cache is ~600 MB at N=10000; subset_results.csv is < 50 KB.
"""

RUN_ALL_TEXT = """\
#!/usr/bin/env bash
# TAMU N=10000 — orchestrator. Runs the SAME 7-step pipeline that we did
# at TAMU N=2000 (M5-M9 milestones), now at WECC scale.
#
# Steps 1-3  : Stage-1 multilayer GSP (AC PF -> cache -> subset search).
# Step 4-5   : ω parameter sweeps (uniform + heterogeneous).
# Step 6-7   : Stage-2 Plan C (Krause) + Plan B (Chen 2015) selection.

set -euo pipefail

cd "$(dirname "$0")"
mkdir -p logs figures/path_b_layer_subset figures/stage2

# Detect the venv python
if [ -f .venv/bin/python ]; then
    PY=".venv/bin/python"
elif [ -f .venv/Scripts/python.exe ]; then
    PY=".venv/Scripts/python.exe"
else
    echo "ERROR: no venv found. Run 'uv sync' or 'python3.11 -m venv .venv && .venv/bin/pip install -e .'"
    exit 1
fi

CACHE="data/path_b_cache/tamu_voltage_2016_N10000.pkl"

echo "=== Step 1/7: AC power-flow (~1-2 hr at N=10000) ==="
"$PY" -u scripts/tamu_acpf_10k.py 2>&1 | tee logs/01_acpf_10k.log

echo "=== Step 2/7: 5-layer cache build (~12-30 hr; MI is the long step) ==="
"$PY" -u scripts/path_b_tamu_voltage_cache_10k.py 2>&1 | tee logs/02_cache_10k.log

echo "=== Step 3/7: 15-subset × 3-ω layer-subset search (~6-10 hr) ==="
"$PY" -u scripts/path_b_layer_subset.py --cache "$CACHE" \\
    2>&1 | tee logs/03_subset_10k.log

echo "=== Step 4/7: broader ω scan on 4-layer-A (7 ω values) ==="
"$PY" -u scripts/path_b_omega_scan.py --cache "$CACHE" \\
    2>&1 | tee logs/04_omega_scan_10k.log

echo "=== Step 5/7: heterogeneous ω per layer-pair ==="
"$PY" -u scripts/path_b_hetero_omega.py --cache "$CACHE" \\
    2>&1 | tee logs/05_hetero_omega_10k.log

echo "=== Step 6/7: Stage-2 Plan C — Krause submodular greedy + random ==="
"$PY" -u scripts/stage2_greedy_evaluate.py --cache "$CACHE" \\
    2>&1 | tee logs/06_stage2_greedy_10k.log

echo "=== Step 7/7: Stage-2 Plan B — Chen 2015 GSP QR-pivot ==="
"$PY" -u scripts/stage2_gsp_evaluate.py --cache "$CACHE" \\
    2>&1 | tee logs/07_stage2_gsp_10k.log

echo "=== ALL DONE ==="
echo "Deliverables to copy back:"
ls -lh data/path_b_cache/tamu_voltage_2016_N10000.pkl
ls -lh figures/path_b_layer_subset/subset_results.csv         || true
ls -lh figures/stage2/stage2_summary.csv                       || true
ls -lh figures/stage2/tamu_voltage_2016_N10000_*               || true
"""


if __name__ == "__main__":
    main()
