"""Assemble server bundle for Plan A (Gumbel-Softmax differentiable selection).

Mirrors make_server_bundle_pems_l2.py / make_server_bundle_10k.py, but ships
the *Plan A evaluator only* — no Stage-1 cache rebuild needed since we reuse
all 9 cached system pkls (tamu, pems, epa) already on the server.

Bundle contents
---------------
  scripts/stage2_gumbel_evaluate.py      Plan A driver (Gumbel-TopK + soft BLUE)
  sensingcompress/                       package (incl. selection/gumbel.py)
  pyproject.toml + .python-version
  run_all.py                             orchestrates 9 system runs
  install_torch_cuda.bat                 helper to install PyTorch + CUDA 11.8
                                         build (Driver 472.47 → CUDA 11.4 native,
                                         but PyTorch CUDA 11.8 wheels work via
                                         CUDA Toolkit minor-version compatibility)
  wrapper.bat                            SSH-detach launcher (file-handle redirect
                                         trick, identical to L1/L2 bundles)
  README.md

Compute strategy
----------------
We auto-detect GPU and run small systems on CPU (background) while large
systems use the GPU. Order:
  EPA CA      N=103          CPU (trivial; <30s on 1 thread)
  EPA US 2024 N=807          CPU (~3 min)
  EPA US 18-24 N=689 T=2557  CPU (~5 min)
  PeMS US-101 (L0) N=673     CPU (~3 min)
  TAMU load   N=1125         GPU (~2 min)
  PeMS D4 (L1) N=2291        GPU (~5 min)
  TAMU voltage 2k N=2000     GPU (~5 min)
  PeMS D4-D7 (L2) N=5295     GPU (~12 min)
  TAMU voltage 10k N=10000   GPU (~25 min)

End-to-end on a single RTX 2080 (8 GB, ~7.8 GB free): ~1.5–2.5 hr.
"""

from __future__ import annotations

import shutil
import tarfile
import time
from pathlib import Path

REPO_ROOT  = Path(__file__).resolve().parents[1]
BUNDLE_DIR = REPO_ROOT / "data" / "server_bundles" / "plan_a"
SRC_PKG    = REPO_ROOT / "sensingcompress"
SRC_SCRIPTS= REPO_ROOT / "scripts"


def copy_tree(src: Path, dst: Path, ignore_patterns=("__pycache__",)) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*ignore_patterns))


def main() -> None:
    t0 = time.time()
    print(f"=== assembling Plan A (Gumbel-Softmax) server bundle ===")
    print(f"  target: {BUNDLE_DIR}")
    if BUNDLE_DIR.exists():
        shutil.rmtree(BUNDLE_DIR)
    BUNDLE_DIR.mkdir(parents=True)

    # 1) sensingcompress package (incl. new selection/gumbel.py)
    print("  copying sensingcompress/ ...")
    copy_tree(SRC_PKG, BUNDLE_DIR / "sensingcompress")

    # 2) scripts: just the Plan A evaluator
    print("  copying scripts ...")
    scripts_dst = BUNDLE_DIR / "scripts"
    scripts_dst.mkdir()
    for s in ["stage2_gumbel_evaluate.py"]:
        shutil.copy2(SRC_SCRIPTS / s, scripts_dst / s)

    # 3) pyproject.toml + .python-version (do NOT ship caches; reuse server's)
    shutil.copy2(REPO_ROOT / "pyproject.toml", BUNDLE_DIR / "pyproject.toml")
    if (REPO_ROOT / ".python-version").exists():
        shutil.copy2(REPO_ROOT / ".python-version", BUNDLE_DIR / ".python-version")

    # 4) Helper scripts
    (BUNDLE_DIR / "install_torch_cuda.bat").write_text(INSTALL_TORCH_BAT, encoding="utf-8")
    (BUNDLE_DIR / "wrapper.bat").write_text(WRAPPER_BAT, encoding="utf-8")
    (BUNDLE_DIR / "run_all.py").write_text(RUN_ALL_PY, encoding="utf-8")
    (BUNDLE_DIR / "README.md").write_text(README_TEXT, encoding="utf-8")

    sz = sum(p.stat().st_size for p in BUNDLE_DIR.rglob("*") if p.is_file())
    print(f"\n  bundle assembled: {sz/1024/1024:.1f} MB")

    print(f"  building tarball ...")
    tar_path = BUNDLE_DIR.parent / "plan_a.tar.gz"
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(BUNDLE_DIR, arcname="plan_a")
    print(f"  tarball: {tar_path}  ({tar_path.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")
    print()
    print(f"=== upload + run ===")
    print(f"  scp {tar_path}  server3112080:tamu_n10000_run/plan_a.tar.gz")


# Install PyTorch with CUDA 11.8 wheels (back-compat with Driver 472.47 = CUDA 11.4)
INSTALL_TORCH_BAT = """\
@echo off
echo === installing PyTorch CUDA 11.8 wheels (compatible with RTX 2080 + Driver 472.47) ===
"C:\\Users\\erzhu419\\miniconda3\\python.exe" -m pip uninstall -y torch torchvision torchaudio
"C:\\Users\\erzhu419\\miniconda3\\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cu118 --upgrade
echo.
echo === verifying CUDA detection ===
"C:\\Users\\erzhu419\\miniconda3\\python.exe" -c "import torch; print('torch', torch.__version__); print('cuda available:', torch.cuda.is_available()); print('device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'none'); print('mem GB:', round(torch.cuda.get_device_properties(0).total_memory/1e9,1) if torch.cuda.is_available() else 0)"
"""


WRAPPER_BAT = """\
@echo off
cd /d C:\\Users\\erzhu419\\tamu_n10000_run\\plan_a
C:\\Users\\erzhu419\\miniconda3\\python.exe -u run_all.py 1>runlog.txt 2>runlog.err
"""


RUN_ALL_PY = '''\
"""run_all.py — Plan A (Gumbel-Softmax) on all 9 cached systems.

CPU-vs-GPU split is decided by N: small systems run on CPU, large on GPU.
At N <= 1500 the Gumbel-TopK iteration is dominated by Adam steps and stays
under 30s/k-value on CPU; at N >= 2000 the (r, r) inverse and (T, N)
matmuls become significant and benefit ~5-15x from GPU.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
PY   = sys.executable
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)
(ROOT / "figures" / "stage2").mkdir(parents=True, exist_ok=True)

# Reuse the existing caches on the server (path b cache built by L1/L2/M19/M20).
# We point at the server-side data dir, NOT a fresh path_b_cache inside this bundle.
SERVER_CACHE_PARENT = Path("C:/Users/erzhu419/tamu_n10000_run")

# (label, relative path under SERVER_CACHE_PARENT, device)
SYSTEMS = [
    ("EPA CA",            "tamu_n10000/data/path_b_cache/epa_ca_2024_N103.pkl",         "cpu"),
    ("EPA US 2024",       "tamu_n10000/data/path_b_cache/epa_us_2024_N807.pkl",         "cpu"),
    ("EPA US 18-24",      "tamu_n10000/data/path_b_cache/epa_us_multiyear_N689.pkl",    "cpu"),
    ("PeMS US-101 (L0)",  "tamu_n10000/data/path_b_cache/pems_fwy101_N673.pkl",         "cpu"),
    ("TAMU load",         "tamu_n10000/data/path_b_cache/tamu_2016_N1125.pkl",          "cuda"),
    ("PeMS D4 (L1)",      "pems_d4_l1/data/path_b_cache/pems_d4_L1_N2291.pkl",          "cuda"),
    ("TAMU voltage 2k",   "tamu_n10000/data/path_b_cache/tamu_voltage_2016_N2000.pkl",  "cuda"),
    ("PeMS D4-D7 (L2)",   "pems_l2/data/path_b_cache/pems_l2_d4567_N5295.pkl",          "cuda"),
    ("TAMU voltage 10k",  "tamu_n10000/data/path_b_cache/tamu_voltage_2016_N10000.pkl", "cuda"),
]


def find_cache(rel: str) -> Path | None:
    p = SERVER_CACHE_PARENT / rel
    if p.exists():
        return p
    # Fallback: search anywhere under SERVER_CACHE_PARENT for the basename
    name = Path(rel).name
    for candidate in SERVER_CACHE_PARENT.rglob(name):
        return candidate
    return None


def run_one(label: str, cache_path: Path, device: str) -> int:
    safe = label.replace(" ", "_").replace("/", "_").replace("(", "").replace(")", "").replace("-", "_")
    log = LOGS / f"plan_a_{safe}.log"
    print(f"\\n=== {label} ({cache_path.name}, device={device}) ===  "
          f"start {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    t0 = time.time()
    args = [PY, "-u", "scripts/stage2_gumbel_evaluate.py",
            "--cache", str(cache_path),
            "--device", device,
            "--seeds", "5",
            "--steps", "6000"]
    with open(log, "wb") as f:
        proc = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, cwd=str(ROOT))
    elapsed = time.time() - t0
    print(f"=== {label} done (rc={proc.returncode}, "
          f"elapsed {elapsed/60:.2f} min, log={log.name}) ===", flush=True)
    return proc.returncode


def main() -> None:
    print(f"=== Plan A (Gumbel-Softmax) — 9-system pipeline ===", flush=True)
    print(f"  ROOT   : {ROOT}", flush=True)
    print(f"  PY     : {PY}", flush=True)
    print(f"  start  : {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)

    # Verify torch + CUDA
    try:
        import torch
        print(f"  torch  : {torch.__version__}", flush=True)
        print(f"  cuda   : available={torch.cuda.is_available()}", flush=True)
        if torch.cuda.is_available():
            print(f"  GPU    : {torch.cuda.get_device_name(0)}  "
                  f"mem={torch.cuda.get_device_properties(0).total_memory/1e9:.1f} GB",
                  flush=True)
        else:
            print(f"  WARN   : CUDA not detected — GPU systems will fall back to CPU "
                  f"(very slow at N>=5k); install_torch_cuda.bat first.", flush=True)
    except Exception as e:
        print(f"  torch import error: {e}", flush=True)
        sys.exit(1)

    t0 = time.time()
    failures = []
    for label, rel, device in SYSTEMS:
        cache = find_cache(rel)
        if cache is None:
            print(f"  SKIP {label}: cache not found at {rel}", flush=True)
            failures.append(label)
            continue
        rc = run_one(label, cache, device)
        if rc != 0:
            failures.append(label)
            print(f"  FAILED {label}; rc={rc}", flush=True)

    print(f"\\n=== Plan A pipeline DONE in {(time.time()-t0)/60:.1f} min ===", flush=True)
    if failures:
        print(f"  FAILURES: {failures}", flush=True)
    print("  per-system CSVs in figures/stage2/stage2_summary_gumbel.csv  per-run pkl/png in same dir.", flush=True)
    print("  Pull back:")
    print("    scp -r server3112080:tamu_n10000_run/plan_a/figures/stage2 ./figures/stage2_plan_a/")


if __name__ == "__main__":
    main()
'''


README_TEXT = """\
# Plan A — Gumbel-Softmax differentiable sensor selection

Per 立项书 §5.4 the proposal's "main-line" selector. Implementation:
budget-constrained Gumbel-TopK relaxation with straight-through estimator,
trained against a soft-BLUE surrogate on top of the empirical-Sigma
spectral basis. Final selection = hard top-k of learned logits, evaluated
with the standard BLUE-from-Sigma reconstruction (identical to Plan B/C).

## How to run

```bash
# Upload
scp plan_a.tar.gz server3112080:tamu_n10000_run/

# Setup (after ssh into server, in tamu_n10000_run/)
tar xzf plan_a.tar.gz
cd plan_a

# 1) Install PyTorch with CUDA 11.8 wheels (RTX 2080 + Driver 472.47)
.\\install_torch_cuda.bat

# 2) Install the (in-place) sensingcompress package
"C:\\Users\\erzhu419\\miniconda3\\python.exe" -m pip install -e . --quiet

# 3) Launch via SSH-detach (same trick as L1/L2/N=10000 bundles)
.\\wrapper.bat
```

## Auto CPU/GPU split

| System | N | T | Device | Estimated time |
|--------|---|---|--------|----------------|
| EPA CA           | 103   | 365  | CPU  | ~30 s |
| EPA US 2024      | 807   | 366  | CPU  | ~3 min |
| EPA US 18-24     | 689   | 2557 | CPU  | ~5 min |
| PeMS US-101 (L0) | 673   | 2016 | CPU  | ~3 min |
| TAMU load        | 1125  | 2016 | GPU  | ~2 min |
| PeMS D4 (L1)     | 2291  | 2016 | GPU  | ~5 min |
| TAMU voltage 2k  | 2000  | 2016 | GPU  | ~5 min |
| PeMS D4-D7 (L2)  | 5295  | 2016 | GPU  | ~12 min |
| TAMU voltage 10k | 10000 | 2016 | GPU  | ~25 min |
| **end-to-end**   |       |      |      | **~1.5–2.5 hr** |

## Pulling results back

```bash
scp -r server3112080:tamu_n10000_run/plan_a/figures/stage2 ./figures/stage2_plan_a/
scp -r server3112080:tamu_n10000_run/plan_a/logs ./figures/path_b_layer_subset/run_logs/plan_a_logs/
```
"""


if __name__ == "__main__":
    main()
