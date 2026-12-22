# Sensing Compressibility

Code for *Universal Sensing Compressibility of Large-Scale Infrastructure Networks* (target: *Nature Communications*).

Current study design (2026-12-13, Chinese): [research plan](docs/sensing_compressibility_research_plan_20261213.md) · [execution and validation](docs/sensing_compressibility_unified_execution_20261213.md) · [evidence index](docs/sensing_compressibility_program_index_20260828.md).

Historical proposal and roadmap at `E:\本人亲自论文\Nature\`:
`感知可压缩性研究立项书.md` (proposal) and `执行方案_v1.md` (24-month roadmap).

## Quickstart

```bash
uv sync --all-extras
uv run pytest
uv run python scripts/hello_gsp.py
```

The hello-world demo reproduces Theorem 1 (Chen et al. 2015 bandlimited
sampling) on a synthetic stochastic block model under measurement noise:
D-/E-optimal selection amplifies noise ~10x less than uniform random at
`k = r`, confirming the sigma_min(U_r[S]) conditioning story.

## Layout

```
sensingcompress/
├── data/        unified HDF5 schema for traffic/grid/water/air/eco
├── theory/      GSP + submodular primitives
├── selectors/   random / D-optimal / E-optimal / (later) Gumbel-Softmax
└── viz/         Nature-style matplotlib rcparams
```
