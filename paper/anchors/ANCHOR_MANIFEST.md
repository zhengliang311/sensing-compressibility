# Multi-Anchor Distribution Calibration Set (`paper/anchors/`)

- **Target Venue**: *Nature Communications* (`venue_tier = tier_s`, `manuscript_format = latex`, Springer Nature `sn-jnl.cls` with `sn-nature.bst`)
- **Discovery Protocol**: Mandatory Dual-Source (Project History & Prior Literature Mining + Fresh 2024–2026 Web Search decomposed across 4 specific sub-categories: [1] *Nature Communications* / *Nature Portfolio* sparse sensing & monitoring network studies; [2] Directed/multilayer graph signal processing & Bayesian A-optimal sensor placement; [3] Continental river-network hydrology & real-world LV distribution power grid benchmarks; [4] Distribution-shift risk control & selective abstention).
- **Anchor Balance**: **2 Expert + 7 Offline Data = 9 High-Signal Verified Papers** (all verified via OpenAlex/CrossRef; zero fabricated DOIs).

## 1. Expert Anchors (`--expert-anchor`, n = 2)

1. **Kobayashi et al. (2026) — *Nature Communications* 17, 10976 (`10.1038/s41467-026-77463-7`)**
   - *Title*: Virtual sensing to enable real-time monitoring of inaccessible locations & unmeasurable parameters
   - *Role*: Exact target-venue (*Nature Communications*, 2026) exemplar for cross-domain sparse sensing and physical field reconstruction. Calibrates *Nature Communications* article structure (compact <=150-word unstructured Abstract, subheading-free Introduction, thematic Results subheadings, Discussion integrating limitations, standalone Methods after Discussion, crisp multi-panel figures).
2. **Krabbenhoft et al. (2022) — *Nature Sustainability* 5, 586–592 (`10.1038/s41893-022-00873-0`)**
   - *Title*: Assessing placement bias of the global river gauge network
   - *Role*: *Nature*-portfolio empirical monitoring-network exemplar demonstrating how rigorous, honest diagnosis of real-world gauge network structure, bias, and operational limitations forms a high-impact *Nature*-family contribution without inflated engineering claims.

## 2. Offline Data Anchors (`--offline-anchor`, n = 7)

1. **Liu, Slotine & Barabási (2013) — *PNAS* 110(7), 2460–2465 (`10.1073/pnas.1215508110`)**
   - *Title*: Observability of complex systems
   - *Sub-category*: Complex-network structural observability paradigm (motivates distinguishing algebraic structural observability from empirical statistical reconstructability and operational risk).
2. **Krause, Singh & Guestrin (2008) — *JMLR* 9, 235–284**
   - *Title*: Near-Optimal Sensor Placements in Gaussian Processes: Theory, Efficient Algorithms and Empirical Studies
   - *Sub-category*: Submodular mutual-information sensor placement baseline (`MI` comparator directly evaluated throughout our study).
3. **Alexanderian, Petra, Stadler & Ghattas (2014) — *SIAM J. Sci. Comput.* 36(5), A2122–A2148 (`10.1137/130933381`)**
   - *Title*: A-Optimal Design of Experiments for Infinite-Dimensional Bayesian Linear Inverse Problems with Regularized $\ell_0$-Sparsification
   - *Sub-category*: Bayesian A-optimal experimental design minimizing posterior covariance trace (basis for our service-aligned `P2_phys` and `P2_std` placements).
4. **Zhang, He & Wai (2024) — *IEEE Trans. Signal Process.* 72, 3347–3362 (`10.1109/tsp.2024.3419182`)** (paired with foundational **Chen et al. 2015**, *IEEE TSP* `10.1109/tsp.2015.2469645`, and **Anis et al. 2016**, *IEEE TSP* `10.1109/tsp.2016.2546233`)
   - *Title*: Detecting Low Pass Graph Signals via Spectral Pattern: Sampling Complexity and Applications
   - *Sub-category*: 2024–2025 Graph Signal Processing sampling complexity and spectral smoothness bounds.
5. **Marisca, Cini & Alippi (2022) — *NeurIPS* 35, 32069–32082 (`10.52202/068431-2324`)**
   - *Title*: Learning to Reconstruct Missing Data from Spatiotemporal Graphs with Sparse Observations
   - *Sub-category*: Spatio-temporal graph neural reconstruction from sparse sensors (direct benchmark context for our causal graph-temporal attention ablation `D4` vs causal graph ridge `D3`).
6. **Angelopoulos, Bates, Fisch, Lei & Schuster (2024) — *ICLR 2024*** & **Gibbs & Candès (2024) — *JMLR* 25, 1–36**
   - *Titles*: Conformal Risk Control; Conformal Inference for Online Prediction with Arbitrary Distribution Shifts
   - *Sub-category*: 2024–2025 distribution-shift risk control and selective abstention (positions our prospective service-reliability calibration and false-feasibility collapse under non-stationarity and attrition).
7. **Treutlein et al. (2026) — *Scientific Data* 13, 1283 (`10.1038/s41597-026-08152-9`)** & **do Nascimento et al. (2024) — *Scientific Data* 11, 879 (`10.1038/s41597-024-03706-1`)** (paired with **Klingler et al. 2021**, *ESSD* `10.5194/essd-13-4529-2021`)
   - *Titles*: Real-world energy data of 200 feeders from low-voltage grids with metadata in Germany over two years; EStreams: An integrated dataset and catalogue of streamflow, hydro-climatic and landscape variables for Europe
   - *Sub-category*: 2024–2026 *Nature Portfolio* real operational power distribution (`FeederBW`) and continental hydrological monitoring benchmarks.

## 3. Strict Usage Boundary
- Anchors calibrate **structure, figure density, section cadence, scholarly tone, and community OOD exclusions** ONLY.
- Zero sentences, equations, or claims are copied from any anchor; anchors are NEVER passed to zero-context Codex read-only truth auditors.
