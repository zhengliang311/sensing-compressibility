# Round 11B Surgical Refinement Prompt — E1 Meteorology Spatial-Coherence Null (Codex `gpt-6.3-astra @ ultra`, `workspace-write`)

Reply strictly in **English**.

## Scientific Context (Why This Surgical Refinement Is Mandatory Before Tier-W Sign-Off)
Our Round 11 offline 300-site rehearsal revealed a decisive mathematical theorem on pure geodesic `8-NN` graphs:
- On BOTH a 300-site 2D grid and 300-site 2D scatter, `build_8nn_geodesic_graph` already connects every site to its closest 8 neighbors, leaving **ZERO (`0`) unconnected node pairs in the shortest 40% of edge distance bins (`bins[0]` and `bins[1]`)** and a hard theoretical upper bound of `<= 23%` swappable edges overall (`17.1%` grid, `23.0%` scatter).
- Consequently, exact 5-bin `distance_constrained_rewire(..., min_changed_fraction=0.50)` produced `unresolved_insufficient_mixing` on **25/25 seeds** during rehearsal — which would guarantee `directions["passed"] == False` (`unresolved = 2`) on real Australia no matter what data Australia holds!
- Scientifically, meteorology has NO physical conduits (unlike routed river networks USGS/LamaH-CE or power lines): the `8-NN` geodesic graph IS geographic proximity. Therefore, the honest, mathematically well-posed null for E1 meteorology is a **component- and degree-preserving non-spatial rewire** (`min_changed_fraction = 0.80`, identical edge-weight multiset, 25 fixed seeds `20261223..20261247`, ~97% changed edges in ~0.25s/seed), explicitly framed as **geographic spatial-coherence excess** (`spatial_coherence_excess = physical_8nn_retention - nonspatial_rewired_retention`, testing synoptic SLP/temperature vs mesoscale/turbulent wind speed — NOT non-distance conduit topology!), while retaining `distance_constrained_rewire` as an audited, zero-fallback utility reserved strictly for conduit networks!

## Strict File Whitelist (ONLY These 7 Files May Be Edited)
1. `configs/phase2d_e1_australia_spec.json`
2. `docs/phase2d_e1_australia_preregistration_v1.md`
3. `sensingcompress/v2/phase2d_e1_harness.py`
4. `sensingcompress/v2/phase2d_runner.py`
5. `scripts/v2/verify_phase2d_preregistration.py`
6. `tests/test_v2_phase2d_protocol.py`
7. `tests/test_v2_phase2d_runner_rehearsal.py`

**HARD ANTI-DRIFT BAN**: Do NOT modify `phase2d_adapter.py`, `phase2d_registry.py`, `configs/phase2d_exposure_registry.json`, any of the 16 frozen Stage 3B files (`745e96da`), or any file in `batch_001`–`batch_010`. Maintain 100% Python 3.10+ compatibility.

---

## Required Changes
1. **`sensingcompress/v2/phase2d_e1_harness.py`**:
   - Keep `distance_constrained_rewire(...)` 100% intact (conduit-network utility, zero unconstrained fallback).
   - Add `component_degree_nonspatial_rewire(adj, distances, seed, *, min_changed_fraction=0.80, max_attempts_factor=40)`:
     - Validates symmetric loop-free nonnegative finite `weights` and `distances` (same guards as `distance_constrained_rewire`).
     - Uses component-preserving, degree-preserving double-edge switches (via `nx.from_numpy_array(weights)`, checking `component[u] == component[x]`, 4 distinct nodes, no self-loop/duplicate edge, `nx.has_path(graph, u, v)` after swap) for `m * max_attempts_factor` proposals with `np.random.default_rng(seed)`.
     - Preserves the **exact original edge-weight multiset** (assigning original weights deterministically by sorted edge rank `(d[edge], *edge)` or exact per-edge weight carry-over during swaps — verify `np.allclose(np.sort(orig_w), np.sort(new_w))` AND exact degree preservation AND exact component preservation!).
     - Returns `dict(status="ok" if changed >= min_changed_fraction else "unresolved_insufficient_mixing", adjacency=rewired_or_None, accepted_swaps=..., attempted_swaps=..., changed_edge_fraction=..., components_preserved=True, degree_preserved=True, weight_multiset_preserved=True, max_edge_distance_before=..., max_edge_distance_after=...)` with **ZERO fallback** if `changed < min_changed_fraction`.
   - In `evaluate_directions(rows)`: rename the 3rd metric from `"coupling_excess"` to **`"spatial_coherence_excess"`** (keys `spatial_coherence_excess_wind_vs_sea_level_pressure` and `spatial_coherence_excess_wind_vs_air_temperature`).
2. **`configs/phase2d_e1_australia_spec.json`**:
   - Update `directional`: replace `"lower_coupling_excess"` with `"lower_spatial_coherence_excess": "sustained_wind_speed"`.
   - Update `spatial_graph`: set `"null_type": "component_degree_nonspatial"`, `"min_changed_fraction": 0.80`, `"max_attempts_factor": 40`, `"conduit_distance_bins_utility": 5`, `"fallback": null`, `"null_average": "equal_across_seeds_require_all"`, keeping `"k": 8`, `"earth_radius_km": 6371.0088`, `"weight_rule": "gaussian_median_edge_distance"`, and the exact 25 `"seeds"` (`20261223..20261247`).
3. **`docs/phase2d_e1_australia_preregistration_v1.md`**:
   - Under **Predictions before inventory access** and **Four independent engineering decisions**:
     - Replace "physical graph retention minus distance-constrained rewired retention" with **"physical 8-NN graph retention minus component- and degree-matched non-spatial rewired retention (`spatial_coherence_excess`)"**.
     - State transparently in 2–3 crisp sentences why: meteorological stations lack physical conduits (pipes, roads, rivers), so the `8-NN` geodesic graph encodes geographic proximity directly; exact empirical distance-bin rewiring on a pure `8-NN` graph has zero feasible non-edge swaps in the shortest 40% of edge bins (`<= 23%` swappable edges overall) and cannot isolate non-distance conduit topology. Therefore E1 tests geographic spatial-coherence excess against a component-, degree-, and weight-multiset-preserving non-spatial null (requiring `>= 80%` changed edges across all 25 seeds `20261223..20261247`, zero fallback), while `distance_constrained_rewire` is retained strictly for conduit networks with non-geometric topology.
   - Update G1 sentence `"Report physical-only, constrained rewire and PCA comparisons regardless of sign."` -> `"Report physical-only, non-spatial rewired and PCA comparisons regardless of sign."`
4. **`sensingcompress/v2/phase2d_runner.py`**:
   - In `_geometry(sites, coords, k)`: dispatch `e1.component_degree_nonspatial_rewire(adj, distances, seed, min_changed_fraction=rule["min_changed_fraction"], max_attempts_factor=rule["max_attempts_factor"])` when `rule["null_type"] == "component_degree_nonspatial"` (and fail closed on any unrecognized `null_type`).
5. **`scripts/v2/verify_phase2d_preregistration.py`**:
   - Update `SPEC_SHA256` and `DOCUMENT_SHA256` to match the updated spec and doc (keep `REGISTRY_SHA256` and all 4 NOAA pins unchanged!).
6. **`tests/test_v2_phase2d_protocol.py` & `tests/test_v2_phase2d_runner_rehearsal.py`**:
   - Update `evaluate_directions` tests for `"spatial_coherence_excess"`.
   - Keep ALL existing `distance_constrained_rewire` tests intact (including proving exact distance-bin preservation AND `unresolved_insufficient_mixing` on pure 8-NN with zero fallback!), AND add explicit tests for `component_degree_nonspatial_rewire` verifying `status == "ok"`, `changed_edge_fraction >= 0.80`, exact degree/component/weight-multiset preservation, and `unresolved_insufficient_mixing` when `min_changed_fraction=1.0` on a small unmixable graph!
   - In `tests/test_v2_phase2d_runner_rehearsal.py`: assert that ALL 25/25 `graph_trials` have `status == "ok"` and `changed_edge_fraction >= 0.80` AND `results["directions"]["raw"]["unresolved"] == []` AND `results["directions"]["anomalies"]["unresolved"] == []` (proving all 6 directional predictions resolve cleanly on 300 sites!).

## Fast Local Verification (Run Before Finishing — Do NOT Run the 18-Min Full 300-Site Rehearsal Locally; Remote `gpu2` Will Run Full Rehearsal!)
Run locally with single-threaded BLAS + PyArrow PYTHONPATH:
1. `python scripts/v2/verify_phase2d_preregistration.py check-registry`
2. `python scripts/v2/verify_phase2d_preregistration.py check-e1-spec`
3. `python -m pytest -q -p no:cacheprovider tests/test_v2_phase2d_registry.py tests/test_v2_phase2d_protocol.py tests/test_v2_stage3c_single_shot.py`
4. A fast 1-second Python check proving `component_degree_nonspatial_rewire` passes `25/25` seeds (`changed >= 0.80`) on the 300-site rehearsal coordinates, plus Python 3.10 AST check and empty frozen-file diffs!

Write a concise English report with updated `SPEC_SHA256` and `DOCUMENT_SHA256` and verification outputs.
