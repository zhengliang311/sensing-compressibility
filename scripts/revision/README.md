# Revision scripts for Nature Communications P0 pass

These scripts are prepared for the P0 revision but are not meant to be run
implicitly. The intended workflow is:

1. Put expanded PeMS D4-D7 daily 5-minute files under `data/pems/`.
2. Build full-window caches with `pems_d4d7_multweek_cache.py`.
3. Build TAMU full-year caches with the updated existing cache scripts:
   - `scripts/path_b_tamu_cache.py`
   - `scripts/path_b_tamu_voltage_cache.py`
   - `scripts/path_b_tamu_voltage_cache_10k.py` using the recovered `data/tamu/voltage_2016_N10000.npy`.
4. Run `stage2_temporal_split.py` on the new caches to produce true
   train/test reconstruction results.
5. Only after new result tables exist should manuscript numbers and figures be
   updated.

Important: 2016 is a leap year, so TAMU full-year hourly data has T=8784, not
8760.
Leakage control:
- New caches store both `X` (full-window centred, for legacy Stage 1 compatibility) and `X_raw` (uncentred/log-transformed signal).
- `stage2_temporal_split.py` uses `X_raw` when present, fits the mean and covariance on the training block only, rebuilds the Pearson graph for GSP-QR from the training block only, and evaluates BLUE reconstruction on the test block.

Protocol documents:
- manuscript/stress_test_protocol.md defines the revised experimental matrix.
- manuscript/revision_runbook.md gives the compute-window command order.
