Implemented all six Round 15 findings and the G3 action-vector comparison across exactly eight whitelisted files. Updated the preregistration, specification, regression tests and digest pins.

**All mandatory offline verification commands succeeded.**

| Verification | Result |
|---|---|
| Specification and registry bindings | Passed |
| Archived LamaH clearance | Exact match, zero byte changes |
| Synthetic rehearsal | Passed, five panels, 3,780 actions, 90,720 queries |
| Hydrology tests | **126 passed, 1 skipped** |
| Python 3.10 AST compatibility | All six Python files passed |
| Protected historical baselines | Zero tracked differences |

The synthetic identical-flow counterexample now fails predictive advantage. The wave and shuffled-wave examples retain their predictive results while explicitly reporting `causal_propagation = "not_identified"`.

**Verification limits:** The skipped test requires non-root POSIX execution. Local verification used Python 3.13.12. Independent Linux qualification on the revised commit remains pending.

The two pre-existing workflow modifications and untracked workflow materials were untouched. Access remains **sealed**. No real data, network URLs, production freeze or evaluation were accessed.