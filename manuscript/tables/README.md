# Table source status

Only tables explicitly cited by `manuscript/main.md` or
`manuscript/supplementary.md` belong to the current submission draft.

The following files are retained for provenance but use the superseded
truncated-eigenspace energy normalization and must not be used in a submission:

- `table_stage1_us_eu_15scale.csv`
- `table_stage1_us_eu_18scale.csv`

Current Stage 1 source tables must declare
`spectral_contract=parseval_full_lifted_projector_v2`, resolve the requested
energy threshold at a complete eigenspace-block boundary, and certify the
reported optimum against every unresolved configuration. Current Stage 2
tables must declare `stage2_train_only_multilayer_v1` and include the graph and
selection fingerprints used by each decoder.
