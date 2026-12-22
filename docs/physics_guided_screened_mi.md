# Physics-guided screened mutual-information layer

Revision decision: large-scale V10k and PeMS caches should not use full N-by-N KSG mutual information as the main path. Full MI is retained as a small-system reference, but large systems use a candidate-restricted MI layer that preserves the five-layer graph design while making the computation scalable and checkpointable.

## Rationale

The original Layer 3 computes sklearn KSG mutual information for every ordered node-target row against all other nodes. This is operationally O(N^2 T log T) with a large constant and proved impractical for PeMS N=5295 and V10k N=10000. The revised Layer 3 keeps the same MI estimator, symmetrisation, and final top-k sparsification, but evaluates MI only on physically and statistically plausible candidate edges.

## V10k power grid

Candidate set per bus:

- electrical-distance KNN graph 1-hop and 2-hop neighbours, where electrical distance is the Dijkstra shortest path over the transmission graph weighted by branch reactance BR_X;
- Pearson top-100 candidates per bus.

Then compute KSG MI only for the union of these candidates and keep final MI top-4 per row, followed by symmetric max.

## PeMS traffic

Candidate set per detector:

- freeway topology graph 1-hop and 2-hop neighbours, based on same freeway, same direction, and post-mile adjacency;
- spatial KNN graph 1-hop and 2-hop neighbours, based on detector latitude/longitude;
- Pearson top-100 candidates per detector.

Then compute KSG MI only for the union of these candidates and keep final MI top-8 per row, followed by symmetric max.

## Checkpointing

All large caches use layer-level checkpoints. Screened MI additionally saves row-level edge checkpoints:

- `layer3_screened_mi_K100/candidates.pkl`
- `layer3_screened_mi_K100/rows/row_XXXXX.npz`

Each row file stores `cols` and `mi`, so interrupted runs resume at the exact missing row. tqdm reports row-level progress and ETA.

## Validation plan for manuscript

Use smaller systems where full MI is feasible, such as TAMU N=1125 or V2k N=2000, to compare full MI against screened MI:

- top-k edge overlap;
- downstream stage-1/stage-2 performance agreement;
- runtime and memory reduction.

Report large-scale V10k and PeMS main results using physics-guided screened MI, and describe full MI as the small-scale reference implementation.
