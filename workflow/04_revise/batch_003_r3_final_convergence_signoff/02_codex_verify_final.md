# Stage 6 — Final Read-Only Audit

**Overall verdict: FAIL.** One P1 methodological omission and one P2 figure-generation discrepancy remain. Neither changes the reported empirical results or the three negative hydrology conclusions.

No repository files were modified, generators executed, or server data downloaded.

## 1. Round 3 finding closure

The following uses the numbering in the current audit request.

| Item | Verification | Verdict |
|---|---|---|
| P1-01 | Exact support threshold, supported-site effective rank, variance concentration, missingness denominator, zero unsupported target scale and standardized scoring subset | PASS |
| P1-02 | Direct eight-positive-neighbour Pearson graph, screened MI and lag layers, entropy-regularized weight selection and boundary tie expansion | PASS |
| P1-03 | Non-stratified novel-target sampling, correct three panel counts, separate three-fraction GPU and six-fraction development grids | PASS |
| P1-04 | D3 causal carry-forward, instantaneous completion, physical D4 adjacency and chronological early stopping verified. D4 normalization remains incomplete | **FAIL** |
| P1-05 | Penalized parameters, log-budget centre, parameter bounds, R1 slot weights, joint resampling, deletion denominators, empty-input risk and distinct G3 comparator rules | PASS |
| P1-06 | Folder-wide identity, compilation debris and relative-path checks | PASS |
| P2-01 | Complete boundary eigenvalue tie-block expansion | PASS |
| P2-02 | Supplementary Note 1 correctly specifies sampling training rows without replacement | PASS |
| P2-03 | Australian and hydrological comparative eligibility distinguished correctly | PASS |

### Outstanding P1 — D4 adjacency normalization

[Methods, line 57](paper/sections/04_methods.tex#L57) specifies twice the reciprocal row maximum without the implemented denominator floor.

[transformer_d4.py, lines 74–75](sensingcompress/v2/transformer_d4.py#L74) implements, for retained-site adjacency \(A\),

\[
B_{ij}=\frac{2A_{ij}}{\max(10^{-6},\max_{k\in S}A_{ik})}.
\]

This matters in the actual experiment. The archived LamaH-CE GPU records contain 20/88 held targets without even a two-hop retained neighbour at budget 175, and 6/88 at budget 437. Their direct adjacency rows are zero.

**Required correction:** Specify the denominator floor or explicitly define zero adjacency rows as receiving zero bias.

## 2. Final script and caption polish

### Outstanding P2 — Figure 3b derives the correct count from the wrong subset

[density.py, lines 138–142](paper/scripts/density.py#L138) calculates the strict denominator as `scored - open_intervals` and the numerator from aggregate noncoverage.

Direct matching of batch-013 frozen predictions against batch-014 evaluation curves establishes:

| Pressure tolerance | Open intervals | Hits below lower endpoint |
|---|---:|---:|
| 0.25 | 18/18 | 18/18 |
| 0.50 | 0/18 | 0/18 |

The script therefore counts the 18 **closed, relaxed-tolerance intervals** as its strict denominator. Aggregate noncoverage also cannot independently establish the direction of a miss.

The rendered annotation is nevertheless **numerically correct**. Strict crossings occurred at 10–15 stations against lower endpoints of 62–219 stations.

**Required correction:** Derive both counts from the strict-tolerance prediction–outcome pairs, comparing each first hit with its frozen lower endpoint.

### Remaining polish — PASS

- Figure 3b temperature and wind JLLs are 2.5487 and 0.7374, respectively, both below both comparators. Rendered annotations are legible.
- Table 1 thousands separators are correct. All nine operational rows independently match the archived counts and rates.
- Table S7B correctly defines zero-denominator rates as undefined. Retrospective EPA issued zero declarations across 36 queries and missed all nine achievable queries.
- M25 weeks 1–6 eligibility is correctly distinguished as ≥90% coverage for 728 sites and ≥70% for 743 sites.
- Results correctly describe completed standardized series, Proposition 2 and the retrospective EPA outcome.
- All 84 GPU repeats match earlier RMSEs and stopping epochs exactly. All 84 CPU stopping epochs match, with maximum absolute RMSE difference \(0.0002572816644\).
- Abstract length is **139 words** counting the nonbreaking space in Option B. All three negative hydrology verdicts agree with the batch-017 evaluation ledger.
- Supplementary Note 3 is correctly titled “River Data and Protocol Deviations.”

## 3. Mandatory custody disclosures — PASS

Direct UTF-8 payload comparison against `Round17_TierW_Ruling.md`, excluding only the Markdown quotation prefix and line terminator.

| Destination | Required bytes | Matching bytes |
|---|---:|---:|
| Methods, line 115 | 677 | 677 |
| Supplement, line 111 | 750 | 750 |

**Total differing bytes: 0.**

## 4. Citation and BibTeX hygiene — PASS

- 78 citation occurrences, 49 unique cited keys, 49 unique bibliography entries and 49 rendered bibliography entries.
- Zero unresolved, duplicate or uncited keys. Zero `[VERIFY]` markers.
- `menne2024` contains `28 December 2026 UTC` and `doi:10.25921/jp3d-3v19` in both source and rendered bibliography.
- `paredesahumada2025` reports 2026. `daviskahan1970` correctly identifies Kahan, W. M.

## 5. Anonymity and cleanliness — PASS

All 39 text files and 11 PDFs were inspected for identifying material.

- Zero prohibited compilation artifacts, historical text exports or preview directories.
- Zero identifying usernames, absolute local paths, raw scheduler task IDs or node identifiers.
- All 11 Python generators use repository-relative paths.
- Historical round PDFs and planning documents remain present but passed the requested anonymity checks.

## 6. Single-file and PDF parity — PASS

- `main_singlefile.tex` contains zero remaining `\input{` directives and exactly matches recursive source expansion with its existing inclusion comments.
- `main.pdf` and `main_final.pdf` are byte-identical, each 977,960 bytes and 34 pages.
- `supplement.pdf` is 369,896 bytes and 12 pages.
- All five figure PDFs exist, are nonempty and readable.

## 7. Scientific immutability — PASS

The requested Git comparison against `5d82fe94de7c81acf116ad42f5f8cefedb46af5f` returned exit code **0**, exactly **0 diff bytes**, and zero untracked protected files.

The 14 scientific ledgers and custody records used for direct verification are tracked and unchanged from HEAD. The `paper/` directory remains untracked.

**Release decision:** Correct the D4 normalization description and Figure 3b count derivation before final sign-off. The existing numerical results remain supported. Reproducibility sign-off is withheld because the figure generator does not faithfully compute its stated statistic.

```text
NUMERIC_AUDIT_VERDICT: FAIL
CITATION_AUDIT_VERDICT: PASS
REPRO_AND_ANONYMITY_VERDICT: FAIL
P0_COUNT: 0
P1_COUNT: 1
P2_COUNT: 1
```