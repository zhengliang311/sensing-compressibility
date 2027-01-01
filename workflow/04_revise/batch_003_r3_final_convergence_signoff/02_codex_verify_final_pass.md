## Stage 6 — Final Read-Only Delta Audit

**Overall verdict: PASS. Both outstanding findings are closed.**

| Delta check | Verdict | Verification |
|---|---|---|
| P1 — D4 normalization | PASS | Methods and single-file manuscript exactly match the implementation, including the \(10^{-6}\) denominator floor and zero-row zero-bias behavior. |
| P2 — Figure 3b | PASS | Independently joined all 18 strict-pressure predictions to 18 unique evaluation curves. Zero zero-sensor hits. All 18 first hits fall below their frozen lower endpoints. |
| Parity and cleanliness | PASS | Recursive expansion matches exactly. Zero remaining `\input{` directives. Both 34-page PDFs are byte-identical. Zero prohibited temporary artifacts. Protected scientific Git diff is 0 bytes. |
| Custody quotes | PASS | Methods 677/677 bytes and Supplement 750/750 bytes match the original ruling verbatim. |

**Figure 3b confirmation.** First hits span 10–15 stations against lower endpoints of 62–219 stations. The regenerated figure PDF renders cleanly, and both manuscript PDFs contain the correct 18/18 annotation.

The previously established citation and anonymity verdicts remain applicable. No repository files were modified and no generators were executed.

**Release decision: Final convergence sign-off granted.**

```text
NUMERIC_AUDIT_VERDICT: PASS
CITATION_AUDIT_VERDICT: PASS
REPRO_AND_ANONYMITY_VERDICT: PASS
P0_COUNT: 0
P1_COUNT: 0
P2_COUNT: 0
```