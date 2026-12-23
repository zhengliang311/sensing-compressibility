Implemented P1-07 within the three-file whitelist. Existing dense APIs remain unchanged, with sparse fitting available through `sparse_graph_layers=True`.

### Production qualification

The synthetic **N = 10,458** benchmark completed successfully.

| Metric | Result |
|---|---:|
| Training rows | 2,000 |
| Peak RSS | 4.23 GiB |
| Runtime | 19 min 51 s |
| A-optimal placements | 7,321 / 7,321 |
| Resolved bandwidth | 10,455 |
| Training energy retained | 95.49% |
| Cold restart | Exact match |
| Exit code | 0 |

Adaptive decomposition escalated from 512 to 768 modes and then to dense `eigh`, avoiding silent energy truncation.

### Scientific parity and regression

- **179 tests passed**, including 172 existing tests and seven new tests. Nine deselected, zero skipped.
- Zero parity discrepancies at N = 80, 200, 600 and 1,000.
- All 16 placement comparisons matched exactly, with Jaccard = 1.
- Maximum Laplacian difference was `1.75e-14`. Maximum validation RMSE difference was `2.22e-16`.
- Abrupt worker termination preserved the failing stage, RSS and exit code.

The regression run used existing local split data and cached PyArrow dependencies.

**Remaining limitation:** The full 35,136-row × 10,458-site configuration exceeded the 12 GiB workspace allowance. It remains unqualified. The successful large run used equal graph weights and P2_phys placement.

[Production report](C:/Users/Liang/AppData/Local/Temp/p107_l2_18ziwraq/full/production_l2_benchmark.json) · [Parity report](C:/Users/Liang/AppData/Local/Temp/p107_l2_18ziwraq/five_layer_parity/sparse_parity_benchmark.json)

