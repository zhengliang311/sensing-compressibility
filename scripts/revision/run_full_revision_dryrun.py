from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

COMMANDS = [
    # TAMU full-year caches. Run these first once compute time is available.
    r".\.venv\Scripts\python.exe scripts\path_b_tamu_cache.py",
    r".\.venv\Scripts\python.exe scripts\path_b_tamu_voltage_cache.py",
    # Uses recovered data/tamu/voltage_2016_N10000.npy:
    r".\.venv\Scripts\python.exe scripts\path_b_tamu_voltage_cache_10k.py",
    # PeMS D4-D7 four-week cache from downloaded files:
    r".\.venv\Scripts\python.exe scripts\revision\pems_d4d7_multweek_cache.py --start 2026-04-13 --end 2026-05-10 --strict-files",
    # Stage 1 full-coverage structural sweep; update cache names after cache creation:
    r".\.venv\Scripts\python.exe scripts\path_b_layer_subset.py --cache tamu_full2016_N1125.pkl --out-dir figures\revision\stage1_full --out-prefix stage1_full_tamu1125",
    r".\.venv\Scripts\python.exe scripts\path_b_layer_subset.py --cache tamu_voltage_full2016_N2000.pkl --out-dir figures\revision\stage1_full --out-prefix stage1_full_tamu_v2k",
    r".\.venv\Scripts\python.exe scripts\path_b_layer_subset.py --cache tamu_voltage_full2016_N10000.pkl --out-dir figures\revision\stage1_full --out-prefix stage1_full_tamu_v10k",
    r".\.venv\Scripts\python.exe scripts\path_b_layer_subset.py --cache <pems_multweek_cache.pkl> --out-dir figures\revision\stage1_full --out-prefix stage1_full_pems",
    # Example split evaluation; update cache names after cache creation:
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache tamu_full2016_N1125.pkl --train-frac 0.6",
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <pems_multweek_cache.pkl> --split-mode week --train-weeks 1,2 --test-weeks 3,4",
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <pems_multweek_cache.pkl> --split-mode peak --train-hours 0-5,10-15,20-23 --test-hours 6-9,16-19",
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <epa_2024_cache.pkl> --split-mode season --train-seasons winter,spring,fall --test-seasons summer",
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache <epa_multiyear_cache.pkl> --split-mode year --train-years 2018-2022 --test-years 2023-2024",
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache tamu_voltage_full2016_N2000.pkl --train-load-quantile 0.25:0.75 --test-load-quantile 0.75:1.0",
    r".\.venv\Scripts\python.exe scripts\revision\stage2_temporal_split.py --cache tamu_voltage_full2016_N10000.pkl --train-load-quantile 0.25:0.75 --test-load-quantile 0.75:1.0",
]


def main() -> None:
    print("Dry-run command list. Copy/paste these when ready to run; this script does not execute them.\n")
    for i, cmd in enumerate(COMMANDS, start=1):
        print(f"{i}. {cmd}")


if __name__ == "__main__":
    main()


