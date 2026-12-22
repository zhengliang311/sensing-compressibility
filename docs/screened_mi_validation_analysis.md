# Screened MI validation: full-MI audit on PeMS L0 and L1

Date: 2026-06-05

This note records the completed validation experiment comparing the physics-guided screened mutual-information (MI) layer against full pairwise KSG MI on PeMS four-week traffic data. It is intended for later Methods, Supplementary Methods, and reviewer-response writing.

## Why this validation was needed

Full pairwise MI is computationally expensive because, for each target sensor, the KSG estimator is evaluated against all other sensors. The screened MI layer was introduced for the largest PeMS and TAMU V10k settings to reduce this cost. To make that choice defensible for a Nature-family review, we need to show that the screening rule preserves the key high-MI neighbors that would have been recovered by full all-pairs MI.

The validation question is therefore not whether screened MI is mathematically identical to full MI. It is whether the screened candidate set and the final screened top-k MI graph preserve the dominant full-MI neighborhood structure with much lower candidate coverage.

## Method

Script: `scripts/revision/validate_screened_mi_equivalence.py`

Data:

- PeMS L0: D4 US-101 mainline, four weeks, `N=673`, `T=8064`.
- PeMS L1: D4 all mainline, four weeks, `N=2291`, `T=8064`.

Screened candidate rule:

- road-topology 1-hop and 2-hop neighbors;
- spatial-distance KNN 1-hop and 2-hop neighbors;
- Pearson top-100 candidates;
- union of the above, excluding self.

MI estimator:

- Same sklearn KSG estimator as the full MI layer: `mutual_info_regression`, `n_neighbors=5`.
- Final MI layer uses top-8 row sparsification followed by symmetrization, matching the PeMS cache construction.

Validation protocol:

- For each audited target sensor, compute full pairwise MI between the target and all other sensors.
- Compute screened MI only on the screened candidate set.
- Compare the full-MI top-8 neighbors against the screened candidate set and screened-MI top-8 neighbors.
- L0 was audited for all 673 target rows, enabling graph-level comparison between the assembled full top-8 MI graph and the cached screened MI graph.
- L1 was audited on all 2,291 target rows after the checkpointed full-MI audit completed; this gives complete row-level and graph-level approximation evidence at district scale.

## Metrics

- `candidate_fraction`: number of screened candidates divided by `N-1`.
- `full_topk_candidate_recall`: fraction of full-MI top-8 neighbors that appear in the screened candidate set. This tests the screening stage itself.
- `screened_topk_overlap`: fraction of full-MI top-8 neighbors recovered by the screened-MI top-8 result. This tests the complete screened-MI layer.
- `screened_topk_jaccard`: Jaccard similarity between full-MI top-8 and screened-MI top-8 neighbor sets.
- `shared_topk_count`: number of overlapping neighbors between full-MI top-8 and screened-MI top-8.
- For L0 only, graph-level edge recall, precision, and Jaccard were also computed after assembling the full top-8 MI graph.

## Completed runs

Remote server: traffic GPU1, `ssh -p 22916 erzhu419@tf290q6n.zjz-service.cn`

Remote root: `/home/erzhu419/sensing-compressibility-pems`

Python: `/home/erzhu419/anaconda3/envs/LSTM-RL/bin/python`

Completed jobs:

- L0 full validation: `figures/revision/screened_mi_validation_pems_l0_full/`
- L1 full validation: `figures/revision/screened_mi_validation_pems_l1_full/`

Local pulled results:

- `figures/revision/screened_mi_validation_pems_l0_full/pems_l0/pems_l0_summary.json`
- `figures/revision/screened_mi_validation_pems_l0_full/pems_l0/pems_l0_row_metrics.csv`
- `figures/revision/screened_mi_validation_pems_l1_full/pems_l1/pems_l1_summary.json`
- `figures/revision/screened_mi_validation_pems_l1_full/pems_l1/pems_l1_row_metrics.csv`

## Main results

| Scale | N | audited targets | candidate fraction | full top-8 candidate recall | screened top-8 overlap | screened top-8 Jaccard | shared top-8 count | graph edge recall | graph edge precision | graph Jaccard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeMS L0 | 673 | 673 | mean 0.183, median 0.182 | mean 0.967, median 1.000 | mean 0.943, median 1.000 | mean 0.909, median 1.000 | mean 7.55/8, median 8/8 | 0.928 | 0.925 | 0.863 |
| PeMS L1 | 2291 | 2291 | mean 0.0567, median 0.0568 | mean 0.908, median 1.000 | mean 0.805, median 0.875 | mean 0.739, median 0.778 | mean 6.44/8, median 8/8 | 0.764 | 0.771 | 0.623 |

L0 graph-level comparison:

- Full top-8 MI graph edges: 3734.
- Screened cached MI graph edges: 3748.
- Edge intersection: 3466.
- Edge recall vs full: 0.928.
- Edge precision vs full: 0.925.
- Edge Jaccard: 0.863.

L1 graph-level comparison:

- Full top-8 MI graph edges: 13460.
- Screened cached MI graph edges: 13339.
- Edge intersection: 10288.
- Edge recall vs full: 0.764.
- Edge precision vs full: 0.771.
- Edge Jaccard: 0.623.

Runtime:

- L0 full audit: 12154.9 s, about 3.38 h.
- L1 full audit: 92458.2 s, about 25.68 h.

## Distributional details

PeMS L0, all 673 targets:

- Full top-8 candidate recall: median 1.0; 572/673 targets had perfect 8/8 candidate coverage; 655/673 had at least 6/8 coverage.
- Screened top-8 overlap: median 1.0; 474/673 targets exactly matched the full top-8 set; 648/673 retained at least 6/8 full-MI neighbors.
- Shared top-8 count distribution: 2:3, 3:2, 4:4, 5:16, 6:39, 7:135, 8:474.

PeMS L1, all 2,291 targets:

- Full top-8 candidate recall: median 1.0.
- Screened top-8 overlap: median 0.875; 1,074/2,291 targets exactly matched the full top-8 set.
- Shared top-8 count distribution: 0:42, 1:60, 2:69, 3:90, 4:113, 5:203, 6:249, 7:391, 8:1074.

## Interpretation

The validation supports screened MI as a computationally efficient approximation, not as a mathematically exact replacement for full MI.

For L0, the approximation is very strong. The candidate set covers only about 18% of possible neighbors on average, yet it captures 96.7% of full-MI top-8 neighbors and the final screened top-8 recovers 94.3% of full-MI top-8 neighbors on average. The graph-level edge Jaccard is 0.863, with recall and precision both around 0.93. This is strong evidence that the screened MI layer preserves the dominant full-MI graph structure on the scale where complete full-MI auditing is feasible.

For L1, the candidate set is much more aggressive: only about 5.7% of possible neighbors are evaluated. Even under this stronger compression of the MI search space, the screen captures 90.8% of full-MI top-8 neighbors on average, and the final screened top-8 preserves 80.5% on average, with median overlap 7/8. The complete graph-level edge Jaccard is 0.623. This is acceptable evidence for a scalable approximation, but it should not be described as exact equivalence. L1 also reveals the expected cost of scalability: a minority of targets lose several full-MI top neighbors under the screening rule.

This result is scientifically useful because it gives a measured tradeoff: screened MI reduces the candidate search space by about 5.5x on L0 and about 17.6x on L1 while preserving most dominant MI neighbors. The stronger loss at L1 should be framed honestly as a limitation and a reason to report screened-MI sensitivity rather than overclaiming exact all-pairs recovery.

## Recommended manuscript language

Methods:

"For moderate-size systems we estimated the mutual-information layer by evaluating the KSG MI estimator for all sensor pairs, followed by top-k row sparsification and symmetrization. For the largest PeMS and TAMU V10k settings, exhaustive all-pairs MI was computationally prohibitive. We therefore used a physics-guided screened MI layer: candidate pairs were first selected from domain-specific one- and two-hop physical neighborhoods and augmented with the top-100 Pearson-correlated sensors; the same KSG MI estimator was then evaluated only on this candidate set before applying the same top-k sparsification rule."

Supplementary validation:

"To audit the screened MI approximation on PeMS, we compared screened MI with full pairwise MI on the four-week L0 and L1 traffic datasets. On L0 (N=673), where all target rows could be fully audited, the screened candidate set covered 18.3% of possible neighbors on average but contained 96.7% of the full-MI top-8 neighbors; the final screened top-8 recovered 94.3% of full-MI top-8 neighbors, with graph-level edge recall 0.928 and precision 0.925. On L1 (N=2291), the complete 2,291-target audit used only 5.67% of possible neighbors on average and retained 90.8% of full-MI top-8 candidates at the screening stage and 80.5% after final screened-MI ranking, with graph-level edge recall 0.764, precision 0.771 and Jaccard 0.623. These results support screened MI as a validated scalable approximation rather than an exact substitute for exhaustive MI."

Reviewer-response wording:

"We added a row-wise full-MI audit to quantify the approximation introduced by physics-guided screening. The screen preserves the large majority of exhaustive-MI top neighbors while reducing the evaluated candidate set by an order of magnitude at district scale. We now explicitly describe screened MI as a validated approximation and report its empirical overlap with full MI."

## Statements to avoid

- Do not write that screened MI is exactly equivalent to full MI.
- Do not write that all full-MI top-k edges are preserved at L1.
- Do not use this validation alone to claim theoretical consistency of the screen.
- Do not hide that L1 has weaker overlap than L0; the honest statement is stronger for review.

## Suggested figure/table use

Best placement: Supplementary Figure or Extended Data robustness panel.

Recommended panel structure:

- Panel A: schematic of full MI versus screened MI candidate evaluation.
- Panel B: bar/box plot of candidate fraction for L0 and L1.
- Panel C: box plot of full top-8 candidate recall and screened top-8 overlap.
- Panel D: L0 graph-level edge recall/precision/Jaccard.

Recommended table columns:

`Scale`, `N`, `audited targets`, `candidate fraction`, `candidate recall`, `screened overlap`, `Jaccard`, `graph recall/precision`.
