## Phase 2A implementation complete

Implemented rank-safe QR, decoupled chronological covariance selection, supported-only energy metrics, extended receipts, five D4 variants, and the three-stage canary runner.

**Zero real-data executions, SSH connections, or Scheduleurm invocations were performed.**

### Verification

| Check | Result |
|---|---|
| New synthetic tests | **10/10 passed** |
| Existing synthetic tests | **66/66 passed** |
| Combined pytest | **76 passed, 17 deselected** |
| Independent Stage B+C restart | **0 changed scientific fields** |
| Python compilation | **11/11 passed** |
| Python 3.10 grammar | **Passed** |

Two verification limitations remain.

- Seventeen existing tests access real datasets and were excluded to honor your execution mandate. The full 83-test regression suite remains unverified.
- Pytest took **59.65 seconds**, exceeding the requested limit. I did not repeat it. The final CLI configuration verification adjustment passed compilation afterward.

Actual Python 3.10, NumPy 1.26 and CUDA execution remains pending remote verification. The NumPy fallback uses lazy resolution because installed NumPy 2.4.3 has removed `np.trapz`.

### Modified and added files

**Modified**

- `sensingcompress/v2/data_loading.py`
- `sensingcompress/v2/placement.py`
- `sensingcompress/v2/prior_forecast.py`
- `sensingcompress/v2/representation.py`
- `sensingcompress/v2/transformer_d4.py`

**Added or completed**

- `sensingcompress/v2/phase2a.py`
- `sensingcompress/v2/receipts.py`
- `scripts/v2/materialize_phase2a_canaries.py`
- `scripts/v2/run_phase2a_canaries.py`
- `tests/test_v2_phase2a_canaries.py`

All edits stayed within the whitelist.

### Remote Scheduleurm payloads

Use the following Bash definitions from the shared remote repository root. Include them in each job payload. A separate split directory preserves Round 2’s existing inventory.

```bash
PY=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
S=data/v2_splits_phase2a
R=output/phase2a

M25=webtris_m25_L0_cutoff_w6
PUB=pems_d4_L1_cutoff_aspub
OBS=pems_d4_L1_cutoff_obs100

run_canary() {
    "$PY" -B scripts/v2/run_phase2a_canaries.py \
        --splits-root "$S" \
        --manifest-path "$S/manifest_phase2a.json" \
        --checkpoint-root "$R/$1/checkpoints" \
        --out-dir "$R/$1" \
        --panels "$1" \
        --stage "$2" \
        --threads 4 \
        "${@:3}"
}
```

**Node001 — materialization prerequisite**

```bash
"$PY" -B scripts/v2/materialize_phase2a_canaries.py \
    --data-root data \
    --splits-root "$S" \
    --manifest-path "$S/manifest_phase2a.json" \
    --panels "$M25,$PUB,$OBS"
```

**After successful materialization**, use these independent job payloads with their indicated dependencies.

| Node | Command | Prerequisite |
|---|---|---|
| node002 | `run_canary "$PUB" fit --skip-d4` | node001 |
| node003 | `run_canary "$OBS" fit --skip-d4` | node001 |
| node004 | `run_canary "$PUB" score --skip-d4` | node002 |
| node005 | `run_canary "$OBS" score --skip-d4` | node003 |
| node006 | `run_canary "$PUB" aggregate && run_canary "$OBS" aggregate` | node004 and node005 |
| node007 | `run_canary "$M25" all --device cuda` | node001 |

**Independent restart verification** after each corresponding aggregation succeeds.

```bash
run_canary "$PUB" restart-check --skip-d4
run_canary "$OBS" restart-check --skip-d4
run_canary "$M25" restart-check --device cuda
```

The proposed allocation reserves node007 for the M25 five-way D4 smoke test. All remote commands remain undispatched.

