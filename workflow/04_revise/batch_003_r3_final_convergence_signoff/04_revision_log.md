# Round 3 Triage & Final Stage 6 Sign-Off Log (`batch_003_r3_final_convergence_signoff`)

## 1. Multi-Channel Round 3 Convergence Summary

| Verification Channel | Model / Mode | Verdict | P0 | P1 | P2 | Outcome |
| :--- | :--- | :--- |---:|---:|---:| :--- |
| Mode B3 Kill-Argument | ChatGPT Web `6.3 Astra Pro` (max) | `minor_revision` (`aligned`) | 0 | 3 | 4 | All 3 P1 + 4 P2 closed in final polish |
| Mode A1+A2+A3 3-Referee Panel + 46-page PDF Scan | ChatGPT Web `6.3 Astra Pro` (max) | `minor_revision` (`aligned`, `goal_achieved: yes`) | 0 | 4 | 7 | All 4 P1 + 7 P2 closed in final polish |
| Isolated Visual Proof Audit (46 pages) | Research Subagent (`baa422a4`) | `PASS` | 0 | 0 | 2 | Note 3 heading 1-line fix + Table 1 commas verified visually |
| Track B Zero-Context Full Audit (`02_codex_verify.md`) | Codex Local (`gpt-6.3-astra`, `read-only`) | `9/9 R2 CLOSED`, `49/49 CITATIONS PASS`, `677/677 & 750/750 CUSTODY PASS`, `0 DIFF IMMUTABLE CODE` | 0 | 6 | 3 | All 6 P1 + 3 P2 closed |
| Track B Final Stage 6 Audit + Delta Confirmation (`02_codex_verify_final.md` + `02_codex_verify_final_pass.md`) | Codex Local (`gpt-6.3-astra`, `read-only`) | **`NUMERIC: PASS`, `CITATION: PASS`, `REPRO_AND_ANONYMITY: PASS`** | **0** | **0** | **0** | **Final convergence sign-off granted** |

## 2. Final Polish Closures Applied Before Release

1. **Methods-to-Code Exact Alignment (`paper/sections/04_methods.tex`)**:
   - Exact supported-site variance threshold $\sigma_i > \max(10^{-12}, 10^{-12}|\mu_i|)$, $\mathcal{V}_{\mathrm{sup}}$ (`N_sup`) denominators in Eq. (1)–(2) and missingness, zero variance for unsupported targets, and $H_r^+(W) = \{i \in H_r \cap \mathcal{V}_{\mathrm{sup}} : n_i > 0\}$;
   - Scoped 64-neighbour absolute-correlation + physical-edge screening strictly to MI and lag layers; documented direct 8 positive Pearson neighbours, $+10^{-4} H(w)$ weight selection, and boundary eigenvalue tie-block expansion;
   - Documented non-stratified novel-target sampling (EEA 73/357, WebTRIS 608/2,975, USGS CONUS 778/5,272) and separated `{10%, 20%, 50%}` GPU decoder grid from the 6-fraction placement/L2 calibration grid;
   - Aligned `D3` causal lag carry-forward vs. instantaneous zero-fill; specified `D4` physical graph bias $B_{ij} = 2 A_{ij} / \max(10^{-6}, \max_{k \in S} A_{ik})$ (explicitly assigning zero bias to zero adjacency rows) and chronological trailing early-stopping split;
   - Defined penalized parameter vector $\theta$, row-averaged log-budget centre, common-size bounds ($\text{slope} \in [0, 1]$, $\psi \in [-16, 6]$), R1 slot-weight preservation, joint block resampling with multiplicities, retained-target deletion denominators, empty-input unconditional proxy variance fallback, and distinct Australian vs. River comparative G3 rules.
2. **Prose, Abstract, Bibliography & Supplement Polish (`main.tex`, `01_introduction.tex`, `02_results.tex`, `supplement.tex`, `references.bib`)**:
   - Tightened Abstract (139 words) with plain-language ending while retaining all three negative hydrology verdicts and Option B US/France rates;
   - Replaced raw standardization formula in Results with `standardized completed training series (Methods 4.1)`, refined GPU reproducibility wording (`had identical RMSEs and stopping epochs to the earlier GPU runs`), qualified Proposition 2 prose, and clarified retrospective EPA (`abstained on all 36 queries, missing all nine achievable queries`);
   - Added visible dataset DOI (`doi:10.25921/jp3d-3v19`) and access date (`28 December 2026 UTC`) to `menne2024`;
   - Shortened Supplementary Note 3 heading to `River Data and Protocol Deviations` (single line, zero hyphenation) and clarified 25-row training mask sampling in Supplementary Note 1.
3. **Deterministic Figure & Table Scripts (`density.py`, `score_tables.py`, `portfolio_tables.py`)**:
   - Replaced Fig. 3b pressure/comparison captions with exact strict-tolerance ($\varepsilon=0.25$) prediction–curve join (`18/18 strict pressure hits below 90% CIs.`, `Lower JLL on temperature and wind.`);
   - Added thousands commas to Table 1 Subtable 3 (`1,296`, `143/1,296`, `0/1,276`, `47/1,003`), clarified Table S7B zero-denominator note (undefined rates), and documented M25 weeks 1–6 eligibility cutoffs ($\ge 90\%$, 728 sites vs. $\ge 70\%$, 743 sites) in Table S1.

## 3. Stage 6 Pre-Submission Release Gate (5/5 PASS)

- [x] **Anonymity & Cleanliness**: 0 local paths, 0 usernames, 0 raw scheduler/node IDs, 0 temporary `.aux/.log/.blg/.out/.toc` or preview directories inside `paper/`.
- [x] **Reproducibility & Single-File Export**: All 11 generators use relative paths only and run cleanly; `paper/main_singlefile.tex` (0 `\input{`) compiles standalone to 34 pages (`0` errors, `0` undefined refs/cites, `0` Overfull boxes).
- [x] **Immutable Scientific Code Pin**: `git diff 5d82fe94de7c81acf116ad42f5f8cefedb46af5f -- sensingcompress scripts configs docs tests manuscript submission_sn` = **0 bytes**.
- [x] **Mandatory Custody Disclosures & Citations**: 677/677 bytes (Methods) and 750/750 bytes (Supplement) exact UTF-8 match; 49/49 cited bibliography entries verified PASS.
- [x] **Final Deliverables & Snapshots**: `paper/main.pdf` == `paper/main_final.pdf` (34 pp.), `paper/main_singlefile.tex`, `paper/supplement.pdf` (12 pp.), `paper/main_round1..3.pdf`, 5 vector figures (`fig1..5*.pdf`), and 8 auto-generated tables (`table1`, `si_table_s1..s7`).
