# Stage 2 graph-regularized reconstruction analysis

Source files pulled from GPU2 on 2026-06-10 and analysed locally.

- Main result rows: 45
- Lambda validation rows: 360
- Scales: 5
- Selection methods: stage1_guided_gsp_qr, gsp_qr, mi_greedy

## Per-scale headline

- TAMU load N1125: graph wins 0/9; best graph R2=0.002 (stage1_guided_gsp_qr, k=56); best BLUE R2=1.000 (mi_greedy, k=225); max graph-BLUE delta=-0.909 (gsp_qr, k=56).
- TAMU voltage V10k: graph wins 6/9; best graph R2=0.164 (gsp_qr, k=2000); best BLUE R2=0.164 (stage1_guided_gsp_qr, k=500); max graph-BLUE delta=+0.328 (mi_greedy, k=2000).
- PeMS L1 D4 all mainline: graph wins 2/9; best graph R2=0.717 (stage1_guided_gsp_qr, k=458); best BLUE R2=0.886 (gsp_qr, k=115); max graph-BLUE delta=+0.239 (stage1_guided_gsp_qr, k=458).
- PeMS L2 D4-D7 mainline: graph wins 2/9; best graph R2=0.775 (stage1_guided_gsp_qr, k=1059); best BLUE R2=0.895 (gsp_qr, k=530); max graph-BLUE delta=+0.319 (stage1_guided_gsp_qr, k=530).
- EPA US 2024 N807: graph wins 9/9; best graph R2=0.413 (gsp_qr, k=161); best BLUE R2=0.098 (mi_greedy, k=40); max graph-BLUE delta=+16.380 (gsp_qr, k=161).

## Interpretation

- Soft graph-Tikhonov is not a universal replacement for BLUE. TAMU load is the clean counterexample: BLUE is near-perfect, whereas graph-only smoothing collapses the reconstruction.
- The graph prior is valuable in failure modes where covariance BLUE extrapolates poorly: TAMU V10k improves over BLUE at larger k for stage1-guided/gsp selections, and EPA US 2024 is rescued from strongly negative BLUE R2 to positive graph R2.
- PeMS is mixed: BLUE remains strongest for many L1/L2 cases, but graph reconstruction is stable and can outperform BLUE in selected L2 configurations. This supports using graph structure as an auxiliary inductive bias, not as a standalone headline estimator.
- The validation-selected lambda is almost always the smallest grid value (1e-4), except TAMU load, where the selected large lambda still performs poorly. This is a warning that the current soft formulation is scale-sensitive and should be upgraded before any main-text claim.

## Recommended next step

Implement and test a BLUE+graph hybrid reconstruction that keeps the successful covariance estimator as an anchor while adding the Stage-1 graph smoothness prior. The appropriate objective is:

```text
min_x ||P_S x - y_S||^2 + alpha ||x - x_BLUE||^2 + lambda x^T L_stage1 x
```

Select alpha and lambda on validation only, then evaluate once on test. This should preserve TAMU-load performance while testing whether graph priors rescue V10k/EPA/PeMS failure modes.
