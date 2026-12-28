# Round 12 Neon Triage Decision (`batch_012_phase2d_tier1a_gate_closure`)

- **Audited Single Pre-Training Code SHA (Pinned for Tier 1A -> 1B -> 1C)**: `22cea1e60c60847fdbf8e40b478050bca3a67b71`
- **Published Handoff Commit**: `a830287099e35c6a4af1abe55514c5d4b92f748d`
- **Tier-L Independent Forensic Audit (`02_codex_audit.md`, Codex `gpt-6.3-astra @ ultra`)**: `AUDIT_VERDICT: PASS_NO_P0`, `OPEN_P0_COUNT: 0`, `OPEN_P1_COUNT: 0`, `OPEN_P2_COUNT: 0`, `R12_P1_A: CLOSED`, `R12_P1_B: CLOSED`, `R12_P2_A: CLOSED`, `R12_P2_B: CLOSED`, `FULL_FIX_CYCLE_CLOSURE: YES`
- **Tier-W Independent Adjudication (`03_web_diagnosis.md`, `Round12_TierW_Probes.py`, ChatGPT Web `6.3 Astra Pro` max)**:
  - **`VERDICT: milestone_passed`** (`P0_COUNT: 0`, `P1_COUNT: 0`, `P2_COUNT: 1`)
  - **`PHASE2D_TIER1A_AUSTRALIA_TRAIN_ACCESS: AUTHORIZED`**
  - **`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS: SEALED`**
  - Local reproduction of `Round12_TierW_Probes.py --repo . --zip round12_tier1a_gate_closure_receipts.zip`: **`exit 0`** (all 8 ZIP members and receipts verified).

---

## 1. Binding Operational Constraints Adopted for Round 13 (`batch_013_phase2d_tier1a_australia_train`)

We accept and enforce EVERY binding operational constraint issued by `6.3 Astra Pro` (including nonblocking `P2-01`) with zero code edits to pinned revision **`22cea1e60c60847fdbf8e40b478050bca3a67b71`**:

1. **Pinned Immutable Execution Codebase**: Keep `/home/erzhu419/scheduleurm_work/sensing-compressibility-v2/r11_git` on `gpu2` pinned at exact clean commit **`22cea1e60c60847fdbf8e40b478050bca3a67b71`** (`0` dirty files) across Tier 1A, Tier 1B, and Tier 1C; keep `SPEC["access"] == "sealed"` untouched. All custodian scripts, staged training files, external authority/grant JSONs, inert sentinel, and release journal reside completely outside the repository tree under `/home/erzhu419/scheduleurm_work/sensing-compressibility-v2/phase2d_tier1a_australia/`.
2. **Strict `2018–2021` Custodian Acquisition Census + `P2-01` Binary-Type Guard**:
   - Enumerate and download **exclusively** NOAA GHCNh v1.1.0 Australian `AS` station-year files from `by-year/2018/`, `by-year/2019/`, `by-year/2020/`, and `by-year/2021/` (zero `2022–2024` discovery, listing, metadata, downloads, or mounts; zero `by-station/` or period-of-record files).
   - Reconcile every expected `AS` station-year in `2018–2021`, explicitly distinguishing HTTP/transfer errors (technical stop -> retry until 0 transfer errors) from genuine absence.
   - Enforce **`P2-01`** in the external acquisition census BEFORE issuing any training grant: reject any Parquet file containing `binary_view`, `dictionary(..., binary)`, `binary`, `large_binary`, `fixed_size_binary`, or nested Arrow columns, blank/duplicate column names, or malformed PSV row widths!
3. **True Read-Only Physical Staging & Strict POSIX Isolation**:
   - Stage approved `2018–2021` regular files in a flat directory `train_2018_2021/` with **every individual file `chmod 0o444`** (verified `not os.access(f, os.W_OK)`) AND **directory `chmod 0o555`** (verified `not os.access(d, os.W_OK)`).
   - Run under non-root `uid=euid=gid=1000` (`erzhu419`) via `scheduleurm` on `gpu2`, with a guaranteed-absent evaluation path (`eval_2022_2024_sealed_absent`) and a `chmod 0o000` **inert** sentinel directory (`inert_sentinel/`).
4. **External Custody & Mandatory Tier 1B Stop Gate**:
   - Write read-only external `custodian/authority.json` (`authorized_grants: {"train": "<tier1a_grant_sha256>", "eval": null}`) and `custodian/tier1a_train_grant.json` (`stage: "tier1a_train_only"`, `code_ref: "22cea1e60c60847fdbf8e40b478050bca3a67b71"`, `stage3b_freeze_sha256: "80baa188..."`, exact `inputs_ref`, `expected_prior_journal_sha256: null`, `require_strict_posix_isolation: true`) outside `train_2018_2021/` and `train_out/`.
   - Execute `scripts/v2/run_phase2d_e1_runner.py --role train` (production mode, NO `--rehearsal-mode`) via `scheduleurm` on `gpu2`.
   - **Mandatory Stop Rules**: incomplete census -> technical stop; `< 300` eligible common sites -> archive `infeasibility_receipt.json` & terminate E1 cleanly; `>= 300` eligible common sites -> commit external freeze receipt, isolation receipt, acquisition census, authority/grant digests, and journal snapshot, then **STOP for independent Tier 1B freeze verification** (`PHASE2D_TIER1C_AUSTRALIA_EVAL_ACCESS` remains **`SEALED`**!).
